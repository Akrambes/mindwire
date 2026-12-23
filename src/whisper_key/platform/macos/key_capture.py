# key_capture.py
# Recording a shortcut is not implemented on macOS. The app window falls back to
# typing the shortcut as text.


def capture_shortcut(cancelled, timeout: float = 10.0):
    raise NotImplementedError("Type the shortcut instead, for example fn+ctrl.")
