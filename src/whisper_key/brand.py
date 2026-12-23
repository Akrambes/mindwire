# brand.py
# Draws the VoxZero mark: a zero with a voice inside it. Used for the tray icon,
# which changes with the app's state and follows the user's accent colour. The
# app window uses the same shape as control_center/web/icon.svg.

from PIL import Image, ImageDraw

from .theme import CUT, INK, TEXT

# On a 64 by 64 grid, the same numbers as in icon.svg.
RING = (16, 9, 48, 55)
RING_WIDTH = 5
BARS = [(25.5, 9), (32, 21), (38.5, 13)]     # centre x, height
BAR_WIDTH = 3.8

GREY = '#7f8782'


def draw_mark(size: int, background: str, ring: str, bars: str) -> Image.Image:
    unit = size * 4 / 64
    image = Image.new('RGBA', (size * 4, size * 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([0, 0, 64 * unit - 1, 64 * unit - 1], radius=15 * unit, fill=background)
    draw.rounded_rectangle([v * unit for v in RING], radius=16 * unit, outline=ring, width=round(RING_WIDTH * unit))
    for x, height in BARS:
        box = [x - BAR_WIDTH / 2, 32 - height / 2, x + BAR_WIDTH / 2, 32 + height / 2]
        draw.rounded_rectangle([v * unit for v in box], radius=BAR_WIDTH / 2 * unit, fill=bars)
    return image.resize((size, size), Image.LANCZOS)


# One picture per state. Recording is the inverted icon, so it stands out from
# the corner of the eye.
def tray_icons(accent: str, size: int = 64) -> dict:
    return {
        'idle': draw_mark(size, INK, TEXT, accent),
        'recording': draw_mark(size, accent, INK, INK),
        'processing': draw_mark(size, INK, accent, accent),
        'paused': draw_mark(size, INK, GREY, CUT),
    }
