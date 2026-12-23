# api.py
# What the app window can ask for and change. Each public method in ROUTES takes
# the request's fields and returns plain data. Works in two situations: inside the
# running app (state_manager is set, changes apply at once) and on its own from
# "start.cmd --settings" while the app is closed.

import datetime
import threading
from pathlib import Path

from ruamel.yaml import YAML

from .. import autostart, live_settings, model_downloads, ollama, stats, transcript_log
from ..app_rules import AppRules
from ..model_registry import ModelRegistry
from ..platform import IS_WINDOWS, foreground, hotkeys, key_capture
from ..text_diff import count_cut_words, diff_words
from ..text_postprocess import postprocess, rewrite, warm_ollama_model
from ..theme import ACCENTS
from ..transforms import TransformsManager
from ..utils import get_version, open_file
from .settings_schema import LANGUAGES, MODEL, REQUIRED_SHORTCUTS, SCHEMA, SHORTCUT, check_value

HISTORY_PAGE = 60
MAX_TEXT = 5000

# How a rule for an app is stored, for each choice in the window.
DELIVERY_KEYS = ('suppress', 'auto_paste', 'auto_send')
DELIVERY = {
    'type': {'auto_paste': True, 'auto_send': False},
    'send': {'auto_paste': True, 'auto_send': True},
    'copy': {'auto_paste': False},
    'private': {'suppress': True},
    'default': {},
}


class ApiError(Exception):
    """A problem to show to the user as is."""


class ControlCenterApi:
    def __init__(self, config_manager, state_manager=None):
        self.config = config_manager
        self.state = state_manager
        self._save_lock = threading.Lock()
        self._capture_cancelled = threading.Event()
        self._restart_needed = False
        self.models = ModelRegistry(whisper_models_config=config_manager.config['whisper'].get('models', {}))

    # ── home ──

    def get_status(self) -> dict:
        self.config.reload_if_changed()
        cfg = self.config.config
        engine = self.state.whisper_engine if self.state else None
        return {
            'running': self.state is not None,
            'activity': self._activity(),
            'restart_needed': self._restart_needed,
            'version': get_version(),
            'shortcut': cfg['hotkey']['recording_hotkey'],
            'mode': cfg['hotkey']['recording_mode'],
            'rewrite_shortcut': cfg['hotkey'].get('rephrase_hotkey') or '',
            'appearance': {'accent': ACCENTS.get(cfg['appearance']['accent']), 'theme': cfg['appearance']['theme']},
            'speech': {'model': engine.model_key if engine else cfg['whisper']['model'],
                       'device': engine.device if engine else cfg['whisper']['device']},
        }

    # Separate from the status: asking a closed Ollama takes a second or two.
    def get_llm(self) -> dict:
        cfg = self._llm_config()
        return {'enabled': bool(cfg.get('enabled')), 'model': cfg.get('model'), **ollama.describe(cfg)}

    def _activity(self) -> str:
        if not self.state:
            return 'closed'
        return 'paused' if self.state.is_paused else self.state.get_current_state()

    def get_home(self) -> dict:
        entries = transcript_log.load_transcripts()
        return {
            'last': self._describe_entry(entries[0]) if entries else None,
            'history_enabled': self.config.config['history']['enabled'],
            'insights': stats.compute_insights(stats.load_stats(), datetime.date.today()),
        }

    def toggle_pause(self) -> dict:
        self._require_running()
        self.state.hotkey_listener.toggle_pause()
        return {'activity': self._activity()}

    # Runs a typed sentence through the real clean-up and explains every step.
    def try_cleaning(self, text: str) -> dict:
        text = self._text(text)
        cfg = self.config.get_postprocess_config()
        trace = []
        result = postprocess(text, cfg, trace)
        for step in trace:
            if step.get('after') is not None:
                step['parts'] = diff_words(step['before'], step['after'])
                # Only capitals or punctuation changed: mark those words as new.
                if all(part['kind'] == 'same' for part in step['parts']):
                    step['parts'] = [part for part in diff_words(step['before'], step['after'], exact=True)
                                     if part['kind'] != 'cut']
        return {'result': result, 'parts': diff_words(text, result), 'steps': trace,
                'ai_enabled': bool((cfg.get('ollama') or {}).get('enabled'))}

    # ── history ──

    def get_history(self, query: str = '', changed_only: bool = False, offset: int = 0) -> dict:
        wanted = str(query).lower().strip()
        found = [e for e in transcript_log.load_transcripts()
                 if (not wanted or wanted in (e['text'] + ' ' + e.get('app', '')).lower())
                 and (not changed_only or count_cut_words(e.get('spoken') or e['text'], e['text']))]
        page = found[int(offset):int(offset) + HISTORY_PAGE]
        return {'entries': [self._describe_entry(e) for e in page], 'total': len(found),
                'enabled': self.config.config['history']['enabled']}

    def _describe_entry(self, entry: dict) -> dict:
        text, spoken = entry['text'], entry.get('spoken') or entry['text']
        return {
            'id': transcript_log.entry_id(entry),
            'time': entry.get('timestamp', ''),
            'app': app_label(entry.get('app', '')),
            'text': text,
            'spoken': spoken,
            'parts': diff_words(spoken, text),
            'cut': count_cut_words(spoken, text),
            'words': len(text.split()),
            'seconds': entry.get('duration_s', 0),
        }

    def delete_history(self, id: str) -> dict:
        if not transcript_log.delete_transcript(id):
            raise ApiError('That dictation is already gone.')
        return {}

    def clear_history(self) -> dict:
        transcript_log.clear_transcripts()
        if self.state:
            self.state.forget_recent()
        return {}

    # ── words ──

    def get_words(self) -> dict:
        self.config.reload_if_changed()
        cfg = self.config.config
        return {
            'names': list(cfg['whisper'].get('hotwords') or []),
            'fixes': [{'phrase': str(f.get('phrase', '')), 'replacement': str(f.get('replacement', ''))}
                      for f in cfg['postprocess'].get('inline_formatting_replacements') or []],
        }

    def save_names(self, names: list) -> dict:
        cleaned = list(dict.fromkeys(str(n).strip()[:80] for n in names if str(n).strip()))
        self._save('whisper.hotwords', cleaned)
        return self.get_words()

    def save_fixes(self, fixes: list) -> dict:
        cleaned = [{'phrase': str(f['phrase']).strip()[:120], 'replacement': str(f['replacement'])[:200]}
                   for f in fixes if str(f.get('phrase', '')).strip()]
        # Without "extend", the first fix would switch off spoken punctuation.
        self._save('postprocess.inline_formatting_extend', True)
        self._save('postprocess.inline_formatting', True)
        self._save('postprocess.inline_formatting_replacements', cleaned)
        return self.get_words()

    # ── rewrites ──

    def get_rewrites(self) -> dict:
        return {'rewrites': [self._describe_rewrite(t) for t in self._transforms().list_transforms()]}

    def _describe_rewrite(self, transform: dict) -> dict:
        return {key: str(transform.get(key) or '') for key in ('name', 'description', 'hotkey', 'prompt')}

    # The window sends the whole list. "original" links an item to its old entry, so
    # options the window does not show (model, timeout) are kept.
    def save_rewrites(self, rewrites: list) -> dict:
        names = [str(r.get('name', '')).strip() for r in rewrites]
        if not all(names):
            raise ApiError('Every rewrite needs a name.')
        if len({n.lower() for n in names}) < len(names):
            raise ApiError('Two rewrites have the same name.')
        if not all(str(r.get('prompt', '')).strip() for r in rewrites):
            raise ApiError('Every rewrite needs an instruction.')
        used = self._shortcuts_in_use()
        for item in rewrites:
            shortcut = str(item.get('hotkey') or '').strip().lower()
            if shortcut:
                self._check_shortcut(shortcut, used)
                used[shortcut] = item['name']

        manager = self._transforms()
        old = {t.get('name'): t for t in manager.list_transforms()}
        saved = []
        for item in rewrites:
            entry = dict(old.get(item.get('original')) or {})
            entry.update({key: str(item.get(key) or '').strip() for key in ('name', 'description', 'hotkey', 'prompt')})
            saved.append({key: value for key, value in entry.items() if value != ''})
        manager.save(saved)
        if self.state:
            self.state.hotkey_listener.refresh_transforms()
            self.state.system_tray.refresh_menu()
        return self.get_rewrites()

    def try_rewrite(self, prompt: str, text: str) -> dict:
        result = rewrite(self._text(prompt), self._text(text), self._llm_config())
        if not result:
            raise ApiError('The language model did not answer. Is Ollama running?')
        return {'result': result}

    def _transforms(self) -> TransformsManager:
        manager = self.state.transforms_manager if self.state else TransformsManager()
        manager.reload_if_changed()
        return manager

    # ── apps ──

    def get_apps(self) -> dict:
        rules = []
        for rule in self._app_rules().rules:
            match = rule.get('match') or []
            rules.append({
                'apps': [match] if isinstance(match, str) else [str(m) for m in match],
                'delivery': delivery_of(rule),
                'plain': rule.get('capitalize_first') is False,
                'hint': str(rule.get('initial_prompt') or ''),
            })
        return {'rules': rules, 'open_apps': foreground.list_open_apps()}

    def save_apps(self, rules: list) -> dict:
        manager = self._app_rules()
        old = list(manager.rules)
        saved = []
        for item in rules:
            apps = [str(a).strip() for a in item.get('apps') or [] if str(a).strip()]
            if not apps:
                raise ApiError('Every rule needs at least one app.')
            index = item.get('index')
            rule = dict(old[index]) if isinstance(index, int) and 0 <= index < len(old) else {}
            rule['match'] = apps
            for key in (*DELIVERY_KEYS, 'capitalize_first', 'ensure_punctuation', 'initial_prompt'):
                rule.pop(key, None)
            rule.update(DELIVERY.get(item.get('delivery'), {}))
            if item.get('plain'):
                rule.update(capitalize_first=False, ensure_punctuation=False)
            if str(item.get('hint') or '').strip():
                rule['initial_prompt'] = str(item['hint']).strip()[:300]
            saved.append(rule)
        manager.save(saved)
        return self.get_apps()

    def _app_rules(self) -> AppRules:
        manager = self.state.app_rules if self.state else AppRules()
        manager.reload_if_changed()
        return manager

    # ── settings ──

    def get_settings(self) -> dict:
        self.config.reload_if_changed()
        return {
            'values': {path: self.config.get_value(path) for path in SCHEMA},
            'languages': LANGUAGES,
            'accents': ACCENTS,
            'speech_models': [self._describe_model(m) for m in self.models.whisper_models.values() if m.enabled],
            'microphones': self._microphones(),
            'autostart': autostart.is_enabled() if autostart.is_supported() else None,
            'can_record_shortcuts': IS_WINDOWS,
            'folder': str(Path(self.config.user_settings_path).parent),
        }

    def _describe_model(self, model) -> dict:
        return {'key': model.key, 'label': model.label,
                'downloaded': self.models.is_model_cached(model.key) and not model_downloads.status_of(model.key),
                'download': model_downloads.status_of(model.key)}

    def _microphones(self) -> dict:
        if not self.state:
            return {'devices': [], 'current': None}
        devices = [{'id': d['id'], 'name': d['name']} for d in self.state.get_available_audio_devices()]
        current = self.state.get_current_audio_device_id()
        # After a lost microphone the app records from whatever Windows offers.
        if current not in [d['id'] for d in devices]:
            devices.insert(0, {'id': current, 'name': 'Windows default'})
        return {'devices': devices, 'current': current}

    def get_level(self) -> dict:
        self._require_running()
        return {'level': self.state.audio_recorder.get_current_level()}

    def set_microphone(self, id) -> dict:
        self._require_running()
        device = next((d for d in self.state.get_available_audio_devices() if d['id'] == id), None)
        if not device:
            raise ApiError('That microphone is no longer connected.')
        if not self.state.request_audio_device_change(device['id'], device['name']):
            raise ApiError('The microphone is busy. Try again in a moment.')
        self.config.set_value('audio.input_device', device['id'])
        self.state.system_tray.refresh_menu()
        return self._microphones()

    def set_setting(self, path: str, value) -> dict:
        kind = SCHEMA.get(path)
        if kind == SHORTCUT:
            value = str(value or '').strip().lower()
        try:
            check_value(path, value)
        except ValueError as e:
            raise ApiError(str(e))
        if kind == SHORTCUT:
            if value:
                used = self._shortcuts_in_use()
                self._check_shortcut(value, {s: n for s, n in used.items() if n != path})
            elif path in REQUIRED_SHORTCUTS:
                raise ApiError('This shortcut cannot be empty.')
        if kind == MODEL and not self.models.is_model_cached(value):
            raise ApiError('Download this model first.')
        applied = self._save(path, value)
        return {'value': value, 'applied': applied, 'restart_needed': self._restart_needed}

    def _save(self, path: str, value) -> bool:
        with self._save_lock:
            if self.config.get_value(path) == value:
                return True
            self.config.set_value(path, value)
        if not self.state:
            return True
        applied = live_settings.apply_setting(self.state, path, value)
        self._restart_needed = self._restart_needed or not applied
        self.state.system_tray.refresh_menu()
        return applied

    def set_autostart(self, enabled: bool) -> dict:
        (autostart.enable if enabled else autostart.disable)()
        if autostart.is_enabled() != bool(enabled):
            raise ApiError('Windows did not accept the change.')
        return {'autostart': autostart.is_enabled()}

    def download_model(self, model: str) -> dict:
        known = self.models.get_model(model)
        if not known:
            raise ApiError('Unknown speech model.')
        if not known.is_local_path:
            model_downloads.start_download(known.key, known.source)
        return self._describe_model(known)

    # Waits for the next key combination. The app's own shortcuts are off meanwhile,
    # otherwise pressing the current one would start a recording.
    def record_shortcut(self) -> dict:
        self._capture_cancelled.clear()
        listener = self.state.hotkey_listener if self.state else None
        if listener:
            listener.stop_listening()
        try:
            return {'shortcut': key_capture.capture_shortcut(self._capture_cancelled)}
        finally:
            if listener and not listener.is_paused:
                listener.start_listening()

    def cancel_record_shortcut(self) -> dict:
        self._capture_cancelled.set()
        return {}

    def _shortcuts_in_use(self) -> dict:
        cfg = self.config.config['hotkey']
        used = {str(cfg.get(path.split('.')[1]) or '').lower(): path for path, kind in SCHEMA.items() if kind == SHORTCUT}
        used.pop('', None)
        return used

    def _check_shortcut(self, shortcut: str, used: dict):
        if shortcut in used:
            raise ApiError(f"{pretty_shortcut(shortcut)} is already used for something else.")
        problem = hotkeys.find_problem(shortcut)
        if problem:
            raise ApiError(problem)

    def preview_overlay(self) -> dict:
        self._require_running()
        self.state.preview_overlay()
        return {}

    def reset_settings(self) -> dict:
        self.config.reset_to_defaults()
        self._restart_needed = self.state is not None
        return self.get_settings()

    def wake_llm(self) -> dict:
        warm_ollama_model(self._llm_config())
        return {}

    # Used by "start.cmd --settings" while the app is running.
    def open_window(self, page: str = 'home') -> dict:
        self._require_running()
        self.state.system_tray.open_window(page)
        return {}

    def open_folder(self) -> dict:
        open_file(str(Path(self.config.user_settings_path).parent))
        return {}

    def restart(self) -> dict:
        self._require_running()
        self.state.system_tray.restart()
        return {}

    # ── helpers ──

    def _llm_config(self) -> dict:
        return self.config.get_postprocess_config().get('ollama') or {}

    def _require_running(self):
        if not self.state:
            raise ApiError('Start the app first.')

    def _text(self, text) -> str:
        text = str(text or '').strip()
        if not text:
            raise ApiError('Write something first.')
        return text[:MAX_TEXT]


def delivery_of(rule: dict) -> str:
    if rule.get('suppress'):
        return 'private'
    if rule.get('auto_paste') is False:
        return 'copy'
    if rule.get('auto_send'):
        return 'send'
    return 'type' if rule.get('auto_paste') else 'default'


def app_label(exe: str) -> str:
    known = {'msedge': 'Edge', 'winword': 'Word', 'olk': 'Outlook', 'code': 'VS Code',
             'windowsterminal': 'Terminal', 'whatsapp.root': 'WhatsApp', 'ms-teams': 'Teams'}
    name = exe.lower().removesuffix('.exe')
    return known.get(name, name[:1].upper() + name[1:])


def pretty_shortcut(shortcut: str) -> str:
    return ' + '.join(part.replace('_', ' ').capitalize() for part in shortcut.split('+'))


ROUTES = {
    ('GET', 'status'): 'get_status', ('GET', 'llm'): 'get_llm', ('POST', 'window'): 'open_window',
    ('GET', 'home'): 'get_home', ('POST', 'pause'): 'toggle_pause',
    ('POST', 'cleaning/try'): 'try_cleaning',
    ('GET', 'history'): 'get_history', ('POST', 'history/delete'): 'delete_history',
    ('POST', 'history/clear'): 'clear_history',
    ('GET', 'words'): 'get_words', ('POST', 'words/names'): 'save_names', ('POST', 'words/fixes'): 'save_fixes',
    ('GET', 'rewrites'): 'get_rewrites', ('POST', 'rewrites'): 'save_rewrites',
    ('POST', 'rewrites/try'): 'try_rewrite',
    ('GET', 'apps'): 'get_apps', ('POST', 'apps'): 'save_apps',
    ('GET', 'settings'): 'get_settings', ('POST', 'settings'): 'set_setting',
    ('POST', 'settings/reset'): 'reset_settings', ('POST', 'autostart'): 'set_autostart',
    ('GET', 'level'): 'get_level', ('POST', 'microphone'): 'set_microphone',
    ('POST', 'model/download'): 'download_model',
    ('POST', 'shortcut/record'): 'record_shortcut', ('POST', 'shortcut/cancel'): 'cancel_record_shortcut',
    ('POST', 'overlay/preview'): 'preview_overlay', ('POST', 'llm/wake'): 'wake_llm',
    ('POST', 'folder/open'): 'open_folder', ('POST', 'restart'): 'restart',
}
