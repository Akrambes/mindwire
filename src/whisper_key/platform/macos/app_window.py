# app_window.py
# Shows the app window in the default browser. macOS has no simple way to find or
# focus it again, so every click opens it anew.

import webbrowser


def open_window(address: str):
    webbrowser.open(address)


def allow_focus():
    pass


def is_open(title: str) -> bool:
    return False


def focus(title: str) -> bool:
    return False
