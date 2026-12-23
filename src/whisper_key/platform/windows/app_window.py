# app_window.py
# Shows the app window: Edge (part of Windows) or Chrome without tabs or address
# bar, with its own empty profile, so it never touches the user's browsing.

import ctypes
import logging
import os
import subprocess
import webbrowser
from pathlib import Path

import win32con
import win32gui

logger = logging.getLogger(__name__)

_BROWSERS = [
    r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe',
    r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe',
    r'%ProgramFiles%\Google\Chrome\Application\chrome.exe',
    r'%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe',
    r'%LocalAppData%\Google\Chrome\Application\chrome.exe',
]
_OPTIONS = ['--window-size=1080,760', '--no-first-run', '--no-default-browser-check', '--disable-sync',
            '--disable-extensions', '--disable-background-networking', '--disable-component-update',
            '--disable-background-mode', '--disable-features=msEdgeSidebarV2,Translate,msImplicitSignin']


def open_window(address: str):
    profile = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'Mindwire' / 'window'
    for browser in map(os.path.expandvars, _BROWSERS):
        if os.path.isfile(browser):
            subprocess.Popen([browser, f'--app={address}', f'--user-data-dir={profile}', *_OPTIONS],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    webbrowser.open(address)


# Windows only lets the program in front hand that place to another one. Called by
# the command line before it asks the running app to show its window.
def allow_focus():
    ctypes.windll.user32.AllowSetForegroundWindow(-1)


# A normal browser tab adds the browser's name to the title, so an exact match is
# the app window.
def _find(title: str) -> list:
    found = []

    def check(window, _):
        if (win32gui.IsWindowVisible(window) and win32gui.GetWindowText(window) == title
                and win32gui.GetClassName(window).startswith('Chrome_WidgetWin')):
            found.append(window)
    win32gui.EnumWindows(check, None)
    return found


def is_open(title: str) -> bool:
    return bool(_find(title))


# Brings the window to the front. False when it is not open.
def focus(title: str) -> bool:
    windows = _find(title)
    if not windows:
        return False
    if win32gui.IsIconic(windows[0]):
        win32gui.ShowWindow(windows[0], win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(windows[0])
    except win32gui.error as e:
        logger.debug(f"Windows kept the app window in the background: {e}")
    return True
