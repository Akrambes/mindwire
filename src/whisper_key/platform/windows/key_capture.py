# key_capture.py
# Records the shortcut a user presses, using the same key names the shortcut
# listener understands. A web page cannot do this itself: browsers never see the
# Windows key, and report Caps Lock and media keys inconsistently.

import ctypes
import threading
import time

from global_hotkeys.keycodes import vk_key_names

_user32 = ctypes.windll.user32
_DOWN = 0x8000
_POLL_SECONDS = 0.01

_MODIFIERS = [('ctrl', 0x11), ('shift', 0x10), ('alt', 0x12), ('win', 0x5B), ('win', 0x5C)]
_SIDED = {0xA0: 'left_shift', 0xA1: 'right_shift', 0xA2: 'left_control', 0xA3: 'right_control',
          0xA4: 'left_alt', 0xA5: 'right_alt'}
_FRIENDLY = {'caps_lock': 'capslock', 'escape': 'esc'}
_VK_CAPS, _VK_COMMA = 0x14, 0xBC
_VK_MASK = 0xE8     # unassigned key: stops a lone Win press from opening Start

_SKIP = {0x10, 0x11, 0x12, 0x5B, 0x5C, _VK_COMMA, *_SIDED}
_KEYS = {vk: _FRIENDLY.get(name, name) for name, vk in reversed(list(vk_key_names.items()))
         if isinstance(vk, int) and vk not in _SKIP and name.strip()}


def _is_down(vk: int) -> bool:
    return bool(_user32.GetAsyncKeyState(vk) & _DOWN)


# Waits for the user to press a combination and let go. Returns e.g.
# "ctrl+capslock", or None when nothing was pressed in time or it was cancelled.
def capture_shortcut(cancelled: threading.Event, timeout: float = 10.0):
    caps_was_on = _user32.GetKeyState(_VK_CAPS) & 1
    deadline = time.monotonic() + timeout
    modifiers, key, sided, masked = [], None, None, False
    # Whatever is still held from before (such as Enter on the button) is not the answer.
    ignored = {vk for vk in _KEYS if _is_down(vk)}

    while time.monotonic() < deadline and not cancelled.is_set():
        time.sleep(_POLL_SECONDS)
        ignored = {vk for vk in ignored if _is_down(vk)}
        down_modifiers = [name for name, vk in _MODIFIERS if _is_down(vk)]
        down_keys = [vk for vk in _KEYS if vk not in ignored and _is_down(vk)]

        for name in down_modifiers:
            if name not in modifiers:
                modifiers.append(name)
        if down_keys:
            key = down_keys[0]
        if 'win' in down_modifiers and not masked:
            _user32.keybd_event(_VK_MASK, 0, 0, 0)
            _user32.keybd_event(_VK_MASK, 0, 2, 0)
            masked = True
        sided = next((name for vk, name in _SIDED.items() if _is_down(vk)), sided)

        if (modifiers or key) and not down_modifiers and not down_keys:
            break
    else:
        return None

    if key == _VK_CAPS and (_user32.GetKeyState(_VK_CAPS) & 1) != caps_was_on:
        _user32.keybd_event(_VK_CAPS, 0, 0, 0)
        _user32.keybd_event(_VK_CAPS, 0, 2, 0)
    if key is None and len(modifiers) == 1 and sided:
        return sided
    order = [name for name in ('ctrl', 'shift', 'alt', 'win') if name in modifiers]
    return '+'.join(order + ([_KEYS[key]] if key else []))
