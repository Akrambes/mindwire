# test_control_center.py
# The app window and everything behind it: its web server, saving settings, the
# spoken-versus-typed comparison and the drawings. Uses temporary folders only.

import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
import unittest.mock as mock
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

ON_WINDOWS = sys.platform == "win32"


class TextDiffTests(unittest.TestCase):
    def test_marks_cut_and_new_words(self):
        from whisper_key.text_diff import count_cut_words, diff_words
        parts = diff_words("um so meet on Monday sorry Tuesday", "So meet on Tuesday.")
        self.assertEqual([p['kind'] for p in parts], ['cut', 'same', 'cut', 'same'])
        self.assertEqual(count_cut_words("um so meet on Monday sorry Tuesday", "So meet on Tuesday."), 3)
        self.assertEqual(diff_words("get hub", "GitHub")[-1], {'kind': 'new', 'text': 'GitHub'})

    def test_capitals_and_punctuation_do_not_count(self):
        from whisper_key.text_diff import count_cut_words
        self.assertEqual(count_cut_words("let’s go", "Let's go."), 0)


class CorrectionTests(unittest.TestCase):
    def _accept(self, spoken, proposal):
        from whisper_key.text_postprocess import _accept_corrections
        return _accept_corrections(spoken, proposal)

    # The small model often drops only "sorry" and leaves both versions.
    def test_restarted_phrase_is_removed_whole(self):
        self.assertEqual(self._accept("meet on Monday, sorry, on Tuesday at five", "meet on Monday, on Tuesday at five"),
                         "meet on Tuesday at five")
        self.assertEqual(self._accept("in the blue box, sorry, in the red box", "in the blue box, in the red box"),
                         "in the red box")

    def test_restart_needs_the_same_word_nearby(self):
        text = "I walked on the long road by the sea, sorry, on foot"
        self.assertIn("walked on the long road by the", self._accept(text, text.replace("sorry, ", "")))

    def test_repeat_with_curly_apostrophe(self):
        from whisper_key.text_postprocess import _collapse_repeats
        self.assertEqual(_collapse_repeats("let’s let’s go"), "let’s go")


class TraceTests(unittest.TestCase):
    def test_every_step_is_recorded(self):
        from whisper_key.text_postprocess import postprocess
        trace = []
        result = postprocess("um we have we have a call", {
            'strip_filler_words': True, 'collapse_repeats': True, 'capitalize_first': True,
            'ensure_punctuation': True, 'ollama': {'enabled': True}}, trace)
        self.assertEqual(result, "We have a call.")
        self.assertEqual([t['step'] for t in trace],
                         ['strip_filler_words', 'collapse_repeats', 'capitalize_first', 'ensure_punctuation', 'ai'])
        self.assertEqual(trace[-1]['status'], 'not_needed')


class RewriteTests(unittest.TestCase):
    # A long selection must fit in the model's memory, or its beginning is lost.
    def test_long_text_gets_more_room(self):
        from whisper_key import text_postprocess
        with mock.patch.object(text_postprocess, '_ollama_polish', return_value='ok') as ask:
            text_postprocess.rewrite("Shorten", "word " * 3000, {'options': {'num_ctx': 2048}})
            self.assertGreater(ask.call_args[0][1]['options']['num_ctx'], 9000)
            self.assertEqual(ask.call_args[0][1]['max_chars'], 0)
            text_postprocess.rewrite("Shorten", "short", {'options': {'num_ctx': 2048}})
            self.assertEqual(ask.call_args[0][1]['options']['num_ctx'], 2048)


class InsightTests(unittest.TestCase):
    def test_week_streak_and_days(self):
        import datetime
        from whisper_key.stats import compute_insights
        today = datetime.date(2026, 3, 10)
        entries = [{'ts': f'2026-03-{day:02d}T10:00:00', 'chars': 2000, 'duration_s': 60} for day in (10, 9, 1)]
        result = compute_insights(entries, today)
        self.assertEqual(result['week']['dictations'], 2)
        self.assertEqual(result['total']['dictations'], 3)
        self.assertEqual(result['streak'], 2)
        self.assertEqual(len(result['days']), 14)
        self.assertGreater(result['week']['minutes_saved'], 0)


class DrawingTests(unittest.TestCase):
    def test_every_state_and_style_draws(self):
        from whisper_key.overlay_render import MAX_PILL_W, Frame, content_width, render
        for mode in ('listening', 'working', 'done', 'error', 'message'):
            for style in ('bars', 'wave', 'orb'):
                image = render(Frame(mode, 'Hello', '0:01', [0.2, 0.9], 0.3, style=style), 1.5)
                self.assertEqual(image.mode, 'RGBA')
                self.assertEqual(image.getpixel((0, 0))[3], 0)     # corner stays see-through
        self.assertLessEqual(content_width(Frame('listening', 'long ' * 80)), MAX_PILL_W)

    def test_tray_icons_differ_by_state(self):
        from whisper_key.brand import tray_icons
        icons = tray_icons('#c6ff3d')
        self.assertEqual(set(icons), {'idle', 'recording', 'processing', 'paused'})
        self.assertEqual(len({icon.tobytes() for icon in icons.values()}), 4)


@unittest.skipUnless(ON_WINDOWS, "needs the Windows parts of the app")
class SettingsSchemaTests(unittest.TestCase):
    def test_refuses_unknown_and_wrong_values(self):
        from whisper_key.control_center.settings_schema import check_value
        check_value('overlay.style', 'wave')
        for path, value in [('voice_commands.enabled', True), ('overlay.style', 'x'), ('history.enabled', 1),
                            ('vad.vad_silence_timeout_seconds', 100000), ('postprocess.ollama.model', 5)]:
            with self.assertRaises(ValueError, msg=path):
                check_value(path, value)

    def test_every_setting_exists_in_the_defaults(self):
        from ruamel.yaml import YAML
        from whisper_key.control_center.settings_schema import SCHEMA
        defaults = YAML(typ='safe').load((ROOT / 'src/whisper_key/config.defaults.yaml').read_text(encoding='utf-8'))
        for path in SCHEMA:
            value = defaults
            for part in path.split('.'):
                self.assertIn(part, value, path)
                value = value[part]


@unittest.skipUnless(ON_WINDOWS, "needs the Windows parts of the app")
class ControlCenterTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)
        patches = [mock.patch.dict('os.environ', {'APPDATA': self._folder.name})]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self._folder.cleanup)
        from whisper_key.config_manager import ConfigManager
        from whisper_key.control_center.api import ControlCenterApi
        from whisper_key.control_center.server import ControlCenterServer
        self.config = ConfigManager(quiet=True)
        self.api = ControlCenterApi(self.config)
        self.server = ControlCenterServer(self.api)
        self.server.start()
        self.addCleanup(self.server.stop)

    def _request(self, name, data=None, key=None, host=None):
        request = urllib.request.Request(f'http://127.0.0.1:{self.server.port}/{name}',
                                         data=json.dumps(data).encode() if data is not None else None)
        request.add_header('X-Mindwire-Key', self.server.key if key is None else key)
        if host:
            request.add_header('Host', host)
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_only_the_window_gets_in(self):
        self.assertEqual(self._request('api/status')[0], 200)
        self.assertEqual(self._request('api/status', key='wrong')[0], 403)
        self.assertEqual(self._request('api/status', key='')[0], 403)
        self.assertEqual(self._request('api/status', host='evil.example')[0], 403)
        self.assertEqual(self._request('', host='evil.example')[0], 404)
        self.assertEqual(self._request('api/get_status')[0], 400)
        self.assertEqual(self._request('../config.defaults.yaml')[0], 404)

    def test_page_files_are_served(self):
        for name in ('', 'app.js', 'app.css', 'icon.svg'):
            self.assertEqual(self._request(name)[0], 200, name)

    def test_setting_is_saved_and_read_back(self):
        from whisper_key.config_manager import ConfigManager
        status, body = self._request('api/settings', {'path': 'overlay.style', 'value': 'wave'})
        self.assertEqual(status, 200)
        self.assertEqual(ConfigManager(quiet=True).get_value('overlay.style'), 'wave')
        self.assertEqual(self._request('api/settings', {'path': 'overlay.style', 'value': 'x'})[0], 400)

    # A word added from the command line used to vanish when the app saved next.
    def test_saving_keeps_changes_made_elsewhere(self):
        from whisper_key.config_manager import ConfigManager
        from whisper_key.dictionary import add_word
        with contextlib.redirect_stdout(io.StringIO()):
            add_word('Siobhan')
        self.api.set_setting('overlay.style', 'orb')
        self.assertEqual(list(ConfigManager(quiet=True).get_value('whisper.hotwords')), ['Siobhan'])

    def test_the_same_shortcut_twice_is_refused(self):
        from whisper_key.control_center.api import ApiError
        self.api.set_setting('hotkey.rephrase_hotkey', 'ctrl+f13')
        with self.assertRaises(ApiError):
            self.api.set_setting('hotkey.command_hotkey', 'ctrl+f13')
        with self.assertRaises(ApiError):
            self.api.set_setting('hotkey.recording_hotkey', '')
        self.api.set_setting('hotkey.command_hotkey', '')

    def test_reset_keeps_names_and_replacements(self):
        self.api.save_names(['Siobhan'])
        self.api.save_fixes([{'phrase': 'get hub', 'replacement': 'GitHub'}])
        self.api.set_setting('appearance.theme', 'light')
        # Whether a model is on this computer needs the speech engine; not the point here.
        with mock.patch.object(self.api.models, 'is_model_cached', return_value=True):
            self.api.reset_settings()
        self.assertEqual(self.config.get_value('appearance.theme'), 'dark')
        self.assertEqual(self.api.get_words(), {'names': ['Siobhan'], 'fixes': [{'phrase': 'get hub', 'replacement': 'GitHub'}]})

    def test_app_rules_round_trip(self):
        rules = [{'index': i, **rule} for i, rule in enumerate(self.api.get_apps()['rules'])]
        saved = self.api.save_apps(rules + [{'apps': ['bank.exe'], 'delivery': 'private'}])['rules']
        self.assertEqual([r['delivery'] for r in saved[:-1]], [r['delivery'] for r in rules])
        self.assertEqual(saved[-1]['delivery'], 'private')

    def test_rewrites_keep_hidden_options(self):
        from whisper_key.transforms import TransformsManager
        manager = TransformsManager()
        manager.save([{'name': 'short', 'prompt': 'Shorten', 'model': 'gemma2:2b'}])
        self.api.save_rewrites([{'original': 'short', 'name': 'shorter', 'prompt': 'Line one\nLine two', 'hotkey': '', 'description': ''}])
        manager.reload_if_changed()
        self.assertEqual(dict(manager.list_transforms()[0]), {'name': 'shorter', 'prompt': 'Line one\nLine two', 'model': 'gemma2:2b'})

    def test_history_search_and_delete(self):
        from whisper_key.transcript_log import record_transcript
        record_transcript('Meet on Tuesday.', app='slack.exe', spoken='um meet on Monday sorry Tuesday')
        record_transcript('Buy milk.', app='notepad.exe')
        self.assertEqual(self.api.get_history(changed_only='1')['total'], 1)
        found = self.api.get_history(query='tuesday')['entries']
        self.assertEqual((len(found), found[0]['app'], found[0]['cut']), (1, 'Slack', 3))
        self.api.delete_history(found[0]['id'])
        self.assertEqual(self.api.get_history()['total'], 1)
        self.api.clear_history()
        self.assertEqual(self.api.get_history()['total'], 0)

    def test_parallel_saves_do_not_lose_each_other(self):
        from whisper_key.config_manager import ConfigManager
        changes = [('overlay.style', 'orb'), ('overlay.size', 'large'), ('appearance.accent', 'cyan'), ('appearance.theme', 'light')]
        threads = [threading.Thread(target=self.api.set_setting, args=change) for change in changes]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        fresh = ConfigManager(quiet=True)
        self.assertEqual([fresh.get_value(path) for path, _ in changes], [value for _, value in changes])


@unittest.skipUnless(ON_WINDOWS, "Windows shortcuts")
class ShortcutRegistrationTests(unittest.TestCase):
    # Pausing or changing shortcuts used to leave the app without any until a restart.
    def test_shortcuts_can_be_registered_again(self):
        from whisper_key.platform.windows import hotkeys
        bindings = [['ctrl + alt + f23', lambda: None, None, False]]
        try:
            for _ in range(3):
                hotkeys.register(bindings)
                hotkeys.start()
                hotkeys.stop()
        finally:
            hotkeys.stop()

    def test_impossible_shortcut_is_explained(self):
        from whisper_key.platform.windows import hotkeys
        self.assertIsNone(hotkeys.find_problem('ctrl+f13'))
        self.assertTrue(hotkeys.find_problem('ctrl+nosuchkey'))


if __name__ == '__main__':
    unittest.main()
