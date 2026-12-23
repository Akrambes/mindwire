# brand.py
# Draws the Mindwire mark: a wire that bends into an M, one colour going in and
# another coming out. Used for the tray icon, which changes with the app's state
# and follows the user's accent colour. The app window uses the same shape as
# control_center/web/icon.svg.

from PIL import Image, ImageDraw

from .theme import CUT, INK, TEXT

# On a 64 by 64 grid, the same numbers as in icon.svg. Both halves meet in the
# middle of the M.
WIRE_IN = [(8, 45), (15, 45), (22, 19), (32, 41)]
WIRE_OUT = [(32, 41), (42, 19), (49, 45), (56, 45)]
WIRE_WIDTH = 6

GREY = '#7f8782'


def draw_mark(size: int, background: str, wire_in: str, wire_out: str) -> Image.Image:
    unit = size * 4 / 64
    image = Image.new('RGBA', (size * 4, size * 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([0, 0, 64 * unit - 1, 64 * unit - 1], radius=15 * unit, fill=background)
    for points, colour in ((WIRE_IN, wire_in), (WIRE_OUT, wire_out)):
        scaled = [(x * unit, y * unit) for x, y in points]
        draw.line(scaled, fill=colour, width=round(WIRE_WIDTH * unit))
        # Pillow has no round line ends or corners, so each point gets a dot.
        radius = WIRE_WIDTH / 2 * unit
        for x, y in scaled:
            draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=colour)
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
