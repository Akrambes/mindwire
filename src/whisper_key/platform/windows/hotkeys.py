# hotkeys.py
# Listens for shortcuts everywhere in Windows. Wraps the global-hotkeys library and
# adds what it lacks: single side keys (Right Ctrl), Caps Lock combinations, and
# changing shortcuts while the app runs.

import ctypes
import logging
import threading
import time

from global_hotkeys.hotkey_checker import HotkeyChecker

logger = logging.getLogger(__name__)

# global-hotkeys library expects: 'control + window + shift' format
KEY_MAP = {
    'ctrl': 'control',
    'win': 'window',
    'windows': 'window',
    'cmd': 'window',
    'super': 'window',
    'esc': 'escape',
    'capslock': 'caps_lock',
    'caps': 'caps_lock',
}

# Bare left/right modifier keys can't be bindings in global-hotkeys: pressing
# Right Ctrl also sets the generic "control" modifier state, so a
# 'right_control' binding never matches its (modifiers + key) model. These are
# handled by a dedicated GetAsyncKeyState polling thread instead, which makes
# single-modifier push-to-talk keys (e.g. Right Ctrl) work.
_SIDED_MODIFIER_VKS = {
    'left_shift': 0xA0,
    'right_shift': 0xA1,
    'left_control': 0xA2,
    'right_control': 0xA3,
    'left_menu': 0xA4,
    'right_menu': 0xA5,
    'left_alt': 0xA4,
    'right_alt': 0xA5,
}

_POLL_INTERVAL_S = 0.02
_RELEASE_WAIT_S = 3.0

_checker = None           # the library's polling thread and its bindings
_modifier_bindings = []   # [(vk, press_cb, release_cb)]
_stopped = threading.Event()     # belongs to the current start()
_start_stop_lock = threading.RLock()

# ── CapsLock-in-hotkey support ────────────────────────────────────────────
# Pressing CapsLock toggles the caps state at OS level even inside a combo
# like Ctrl+CapsLock. When a hotkey contains caps_lock we restore the
# pre-press toggle state after the user releases the modifiers (restoring
# earlier, with Ctrl still held, would re-trigger the combo).

_CAPS_VK = 0x14
_MODIFIER_VKS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # shift, ctrl, alt, lwin, rwin
_caps_lock_guard = threading.Lock()
_caps_original = None   # pre-combo toggle state awaiting restore, or None


def _caps_toggled_on() -> bool:
    return bool(ctypes.windll.user32.GetKeyState(_CAPS_VK) & 1)


def _schedule_caps_restore():
    global _caps_original
    u32 = ctypes.windll.user32
    with _caps_lock_guard:
        if _caps_original is not None:
            return          # restore already pending (e.g. rapid start+stop)
        # the OS toggled caps as part of this combo press -> original = inverse
        _caps_original = not _caps_toggled_on()

    def worker():
        global _caps_original
        released = False
        for _ in range(1500):   # wait up to 30s for all modifiers to be released
            if not any(u32.GetAsyncKeyState(vk) & 0x8000 for vk in _MODIFIER_VKS):
                released = True
                break
            time.sleep(0.02)
        with _caps_lock_guard:
            want = _caps_original
            _caps_original = None
        # never send the synthetic CapsLock while modifiers are held - that
        # would re-trigger the combo and stop/start a recording by itself
        if released and want is not None and _caps_toggled_on() != want:
            u32.keybd_event(_CAPS_VK, 0, 0, 0)
            u32.keybd_event(_CAPS_VK, 0, 2, 0)

    threading.Thread(target=worker, daemon=True, name='caps-restore').start()


def _wrap_caps_restore(callback):
    def wrapped():
        _schedule_caps_restore()
        if callback:
            callback()
    return wrapped


def _normalize_hotkey(hotkey_str: str) -> str:
    keys = hotkey_str.lower().split('+')
    converted = [KEY_MAP.get(k.strip(), k.strip()) for k in keys]
    return ' + '.join(converted)


# Replaces every earlier binding. The library refuses to register a shortcut twice
# on one checker, so each call starts from a new one. Without this, pausing or
# changing shortcuts failed halfway and left the app with no shortcuts at all.
def register(bindings: list):
    global _checker, _modifier_bindings
    stop()
    checker = HotkeyChecker()
    _modifier_bindings = []
    for binding in bindings:
        hotkey_str = binding[0].strip().lower()
        if hotkey_str in _SIDED_MODIFIER_VKS:
            _modifier_bindings.append(
                (_SIDED_MODIFIER_VKS[hotkey_str], binding[1], binding[2])
            )
            logger.info(f"Using sided-modifier poller for hotkey: {hotkey_str}")
            continue
        normalized_key = _normalize_hotkey(hotkey_str)
        press, release = binding[1], binding[2]
        if 'caps_lock' in normalized_key:
            press = _wrap_caps_restore(press)
        checker.register_hotkey([normalized_key.replace(' ', '').split('+')],
                                press, release, False, None, None)
    _checker = checker


def _poll_loop(bindings: list, stopped: threading.Event):
    get_state = ctypes.windll.user32.GetAsyncKeyState
    down = {vk: False for vk, _, _ in bindings}
    while not stopped.is_set():
        for vk, press_cb, release_cb in bindings:
            is_down = bool(get_state(vk) & 0x8000)
            if is_down and not down[vk]:
                down[vk] = True
                if press_cb:
                    try:
                        press_cb()
                    except Exception:
                        logger.exception("sided-modifier press callback failed")
            elif not is_down and down[vk]:
                down[vk] = False
                if release_cb:
                    try:
                        release_cb()
                    except Exception:
                        logger.exception("sided-modifier release callback failed")
        stopped.wait(_POLL_INTERVAL_S)


# The pause shortcut registers everything again while its keys are still held. A
# fresh checker would see them as a new press and resume at once, so listening
# starts when the keys are up (or after a while, for a key that is stuck).
def _wait_for_release(stopped: threading.Event):
    get_state = ctypes.windll.user32.GetAsyncKeyState
    deadline = time.monotonic() + _RELEASE_WAIT_S
    while time.monotonic() < deadline and any(get_state(vk) & 0x8000 for vk in range(0x08, 0xFF)):
        if stopped.wait(_POLL_INTERVAL_S):
            return


def start():
    global _stopped
    _stopped = threading.Event()
    threading.Thread(target=_listen, args=(_checker, _modifier_bindings, _stopped),
                     daemon=True, name='shortcut-listener').start()


def _listen(checker, modifier_bindings: list, stopped: threading.Event):
    _wait_for_release(stopped)
    with _start_stop_lock:
        if stopped.is_set():
            return
        if checker:
            checker.start_checking_hotkeys()
    if modifier_bindings:
        _poll_loop(modifier_bindings, stopped)


def stop():
    with _start_stop_lock:
        _stopped.set()
        if _checker:
            _checker.shutdown_checker()


# Shortcut names the settings window may save. None means it is fine.
def find_problem(hotkey_str: str):
    if hotkey_str.strip().lower() in _SIDED_MODIFIER_VKS:
        return None
    try:
        HotkeyChecker()._is_valid_binding([_normalize_hotkey(hotkey_str).replace(' ', '').split('+')])
    except Exception:
        return f"'{hotkey_str}' has a key this app does not know."
    return None

