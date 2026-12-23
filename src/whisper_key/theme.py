# theme.py
# Colours shared by everything the app draws: the status display, the tray icon,
# the fallback window and the app window (which gets the accent through its API).

INK = '#080a09'        # background
PANEL = '#111412'
LINE = '#262b27'
TEXT = '#eef2ec'
DIM = '#8d968e'
CUT = '#ff6b57'        # words the app removed, and errors

ACCENTS = {
    'lime': '#c6ff3d',
    'cyan': '#54e0ff',
    'violet': '#b79bff',
    'amber': '#ffc145',
    'white': '#f4f6f2',
}
DEFAULT_ACCENT = 'lime'


def accent_color(name: str) -> str:
    return ACCENTS.get(name, ACCENTS[DEFAULT_ACCENT])


def rgb(hex_color: str) -> tuple:
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
