# settings_schema.py
# Every setting the app window may read or change, and what counts as a valid
# value. Anything not listed here can only be changed in the settings file.

from ..theme import ACCENTS

LANGUAGES = [
    ('auto', 'Detect automatically'), ('en', 'English'), ('ar', 'Arabic'), ('he', 'Hebrew'),
    ('es', 'Spanish'), ('fr', 'French'), ('de', 'German'), ('it', 'Italian'), ('pt', 'Portuguese'),
    ('nl', 'Dutch'), ('pl', 'Polish'), ('tr', 'Turkish'), ('ru', 'Russian'), ('uk', 'Ukrainian'),
    ('hi', 'Hindi'), ('ja', 'Japanese'), ('ko', 'Korean'), ('zh', 'Chinese'),
]

BOOL, TEXT, SHORTCUT, MODEL = 'bool', 'text', 'shortcut', 'model'

SCHEMA = {
    'whisper.model': MODEL,
    'whisper.language': [code for code, _ in LANGUAGES],
    'whisper.device': ['cuda', 'cpu'],

    'hotkey.recording_mode': ['toggle', 'push_to_talk'],
    'hotkey.recording_hotkey': SHORTCUT,
    'hotkey.stop_key': SHORTCUT,
    'hotkey.auto_send_key': SHORTCUT,
    'hotkey.cancel_combination': SHORTCUT,
    'hotkey.rephrase_hotkey': SHORTCUT,
    'hotkey.command_hotkey': SHORTCUT,
    'hotkey.pause_hotkey': SHORTCUT,

    'clipboard.auto_paste': BOOL,
    'clipboard.delivery_method': ['type', 'paste'],

    'audio.pause_media_on_record': BOOL,
    'audio.continuous_mode': BOOL,
    'vad.vad_realtime_enabled': BOOL,
    'vad.vad_silence_timeout_seconds': (5, 300),
    'audio_feedback.enabled': BOOL,
    'audio_feedback.transcription_complete_enabled': BOOL,

    'postprocess.inline_formatting': BOOL,
    'postprocess.strip_filler_words': BOOL,
    'postprocess.collapse_repeats': BOOL,
    'postprocess.capitalize_first': BOOL,
    'postprocess.ensure_punctuation': BOOL,
    'postprocess.ollama.enabled': BOOL,
    'postprocess.ollama.model': TEXT,
    'postprocess.ollama.keep_alive': ['5m', '30m', -1],

    'overlay.enabled': BOOL,
    'overlay.style': ['bars', 'wave', 'orb'],
    'overlay.size': ['small', 'normal', 'large'],
    'overlay.position': ['bottom-center', 'bottom-left', 'bottom-right',
                         'top-center', 'top-left', 'top-right'],
    'appearance.accent': list(ACCENTS),
    'appearance.theme': ['dark', 'light', 'system'],
    'history.enabled': BOOL,
}

# Shortcuts that may not be left empty.
REQUIRED_SHORTCUTS = {'hotkey.recording_hotkey', 'hotkey.stop_key'}


# Raises ValueError with a message the user can read.
def check_value(path: str, value):
    rule = SCHEMA.get(path)
    if rule is None:
        raise ValueError(f"'{path}' cannot be changed here.")
    if rule == BOOL:
        valid = isinstance(value, bool)
    elif isinstance(rule, list):
        # bool is a number in Python: without this, True would pass for 1.
        valid = not isinstance(value, bool) and value in rule
    elif isinstance(rule, tuple):
        valid = isinstance(value, (int, float)) and not isinstance(value, bool) and rule[0] <= value <= rule[1]
    else:
        valid = isinstance(value, str) and len(value) <= 120
    if not valid:
        raise ValueError(f"'{value}' is not a valid value for {path}.")
