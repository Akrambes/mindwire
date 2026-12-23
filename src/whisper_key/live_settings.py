# live_settings.py
# Applies a saved setting to the running app, so changes made in the app window
# count from the next dictation instead of after a restart.

import logging

logger = logging.getLogger(__name__)

_CLIPBOARD = {'clipboard.auto_paste': 'auto_paste', 'clipboard.delivery_method': 'delivery_method'}
_SOUND = {'audio_feedback.enabled': 'enabled',
          'audio_feedback.transcription_complete_enabled': 'transcription_complete_enabled'}

# Read from the settings for every dictation, so saving them is enough.
_READ_FRESH = ('postprocess.', 'history.', 'audio.pause_media_on_record', 'audio.continuous_mode')


# Returns True when the new value is in use, False when it needs a restart.
def apply_setting(state_manager, path: str, value) -> bool:
    try:
        return _apply(state_manager, path, value)
    except Exception as e:
        logger.error(f"Could not apply {path} to the running app: {e}")
        return False


def _apply(state, path, value) -> bool:
    if path.startswith(_READ_FRESH):
        return True
    if path == 'whisper.model':
        return state.request_model_change(value)
    if path == 'whisper.language':
        state.whisper_engine.language = None if value == 'auto' else value
        return True
    if path == 'whisper.hotwords':
        state.whisper_engine.set_hotwords(value)
        return True
    if path in _CLIPBOARD:
        setattr(state.clipboard_manager, _CLIPBOARD[path], value)
        return True
    if path in _SOUND:
        state.audio_feedback.configure(**{_SOUND[path]: value})
        return True
    if path == 'vad.vad_silence_timeout_seconds':
        state.vad_manager.vad_silence_timeout_seconds = value
        if state.audio_recorder.continuous_vad:
            state.audio_recorder.continuous_vad.set_silence_timeout(value)
        return True
    if path.startswith('hotkey.'):
        state.hotkey_listener.change_hotkey_config(path.split('.')[1], value)
        return True
    if path.startswith(('overlay.', 'appearance.')):
        state.refresh_look()
        return True
    return False
