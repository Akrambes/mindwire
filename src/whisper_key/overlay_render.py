# overlay_render.py
# Draws one frame of the status display as a transparent picture. Pure drawing:
# no window, no timing and no app state, so it can be tested and used to make the
# preview in the settings. level_overlay.py decides what to show and when.

import math
from dataclasses import dataclass, field
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from .theme import CUT, DIM, INK, LINE, TEXT, rgb

# Sizes in points; everything is multiplied by the scale of the screen and the
# size the user picked.
PILL_H = 46
GLOW = 20               # room around the pill for its glow
MAX_PILL_W = 560
CANVAS_H = PILL_H + 2 * GLOW
WAVE_W = 92
SUPERSAMPLE = 3         # the pill is drawn larger and shrunk, for smooth edges

SIZES = {'small': 0.82, 'normal': 1.0, 'large': 1.25}


@dataclass
class Frame:
    mode: str                    # listening | working | done | error | message
    label: str = ''
    detail: str = ''             # right side: timer or "3 cut"
    levels: list = field(default_factory=list)   # recent voice levels, 0..1, newest last
    time: float = 0.0            # seconds since this mode began
    accent: str = '#c6ff3d'
    style: str = 'bars'
    width: float = 0.0           # pill width in points; 0 = fit the content


@lru_cache(maxsize=32)
def _font(size: int, bold: bool):
    names = (['seguisb.ttf', 'segoeuib.ttf'] if bold else ['segoeui.ttf']) + ['HelveticaNeue.ttc', 'Helvetica.ttc']
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _state_color(frame: Frame) -> str:
    return CUT if frame.mode == 'error' else frame.accent


# Width the pill needs for its content, in points.
def content_width(frame: Frame) -> float:
    label = _font(150, True).getlength(frame.label) / 10
    detail = _font(140, False).getlength(frame.detail) / 10
    lead = _lead_width(frame)
    wanted = 20 + lead + (14 + label if frame.label else 0) + (14 + detail if frame.detail else 0) + 20
    return min(wanted, MAX_PILL_W)


def _lead_width(frame: Frame) -> float:
    if frame.mode in ('listening', 'working') and frame.style != 'orb':
        return WAVE_W
    return 18


# The picture is the pill plus room for its glow on every side.
def render(frame: Frame, scale: float) -> Image.Image:
    needed = content_width(frame)
    width = frame.width or needed
    pill_w, pill_h, glow = round(width * scale), round(PILL_H * scale), round(GLOW * scale)
    image = _pill(pill_w, pill_h, glow, _state_color(frame), scale)

    padding, gap, margin = round(20 * scale), round(12 * scale), round(6 * scale)
    lead_w = round(_lead_width(frame) * scale)
    lead = _lead(frame, lead_w, pill_h, margin, scale)
    x = glow + padding
    image.alpha_composite(lead, (x - margin, glow))
    x += lead_w + gap

    # While the pill is still growing the text would stick out, so it fades in.
    ready = max(0.0, 1 - max(0.0, needed - width) / 30)
    if not ready:
        return image
    draw = ImageDraw.Draw(image)
    middle, right = glow + pill_h / 2, glow + pill_w - padding
    if frame.detail:
        font = _font(round(14 * scale), False)
        color = CUT if 'cut' in frame.detail else DIM
        draw.text((right, middle), frame.detail, font=font, fill=_faded(color, ready), anchor='rm')
        right -= font.getlength(frame.detail) + gap
    if frame.label:
        font = _font(round(15 * scale), True)
        room = right - x if needed == MAX_PILL_W else float('inf')
        draw.text((x, middle), _fit(frame.label, font, room), font=font, fill=_faded(TEXT, ready), anchor='lm')
    return image


# The text sits on the dark pill, so mixing with its colour looks like fading.
def _faded(color: str, amount: float) -> tuple:
    return (*_mix(INK, color, amount), 255)


# Live text can be longer than the pill: keep the end, which is what was just said.
def _fit(text: str, font, room: float) -> str:
    if font.getlength(text) <= room:
        return text
    while text and font.getlength('…' + text) > room:
        text = text[1:]
    return '…' + text


# Body, edge and glow. The middle is one stretched column, so the pill can change
# width on every frame without blurring the glow again.
def _pill(width: int, height: int, glow: int, color: str, scale: float) -> Image.Image:
    side = height + glow
    ends = _pill_ends(height, glow, color, round(scale, 3))
    image = Image.new('RGBA', (width + 2 * glow, height + 2 * glow))
    image.paste(ends.crop((0, 0, side, ends.height)), (0, 0))
    image.paste(ends.crop((ends.width - side, 0, ends.width, ends.height)), (image.width - side, 0))
    middle = image.width - 2 * side
    if middle > 0:
        column = ends.crop((side, 0, side + 1, ends.height)).resize((middle, ends.height))
        image.paste(column, (side, 0))
    return image


@lru_cache(maxsize=16)
def _pill_ends(height: int, glow: int, color: str, scale: float) -> Image.Image:
    k = SUPERSAMPLE
    size = (height * 2 + 2 * glow + 2, height + 2 * glow)
    box = [glow * k, glow * k, (size[0] - glow) * k, (size[1] - glow) * k]
    mask = Image.new('L', (size[0] * k, size[1] * k))
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=height * k // 2, fill=255)
    mask = mask.resize(size, Image.LANCZOS)

    halo = mask.filter(ImageFilter.GaussianBlur(glow * 0.42)).point(lambda v: int(v * 0.34))
    shadow = mask.filter(ImageFilter.GaussianBlur(glow * 0.3)).point(lambda v: int(v * 0.5))
    image = Image.new('RGBA', size, (*rgb(color), 0))
    image.putalpha(halo)
    dark = Image.new('RGBA', size, (0, 0, 0, 0))
    dark.putalpha(shadow)
    image = Image.alpha_composite(image, dark)

    body = Image.new('RGBA', size, (*rgb(INK), 255))
    body.putalpha(mask.point(lambda v: int(v * 0.96)))
    image = Image.alpha_composite(image, body)

    line = max(1, round(1.2 * scale)) * k
    edge = Image.new('L', (size[0] * k, size[1] * k))
    ImageDraw.Draw(edge).rounded_rectangle(box, radius=height * k // 2, outline=255, width=line)
    edge = edge.resize(size, Image.LANCZOS)
    rim = Image.new('RGBA', size, (*_mix(LINE, color, 0.35), 255))
    rim.putalpha(edge)
    return Image.alpha_composite(image, rim)


def _mix(first: str, second: str, amount: float) -> tuple:
    return tuple(round(a + (b - a) * amount) for a, b in zip(rgb(first), rgb(second)))


# The moving part on the left. margin: extra room on both sides for its glow.
def _lead(frame: Frame, width: int, height: int, margin: int, scale: float) -> Image.Image:
    k = 2       # runs on every frame, so a little less smoothing than the pill
    mask = Image.new('L', (width * k, height * k))
    draw = ImageDraw.Draw(mask)
    unit = scale * k
    cx, cy = width * k / 2, height * k / 2

    if frame.mode == 'done':
        _check(draw, cx, cy, unit, min(1.0, frame.time / 0.22))
    elif frame.mode == 'error':
        draw.line([cx, cy - 7 * unit, cx, cy + 2 * unit], fill=255, width=round(2.6 * unit))
        _dot(draw, cx, cy + 6.5 * unit, 1.7 * unit)
    elif frame.mode == 'message':
        _dot(draw, cx, cy, 4.5 * unit)
    elif frame.style == 'orb':
        _orb(draw, frame, cx, cy, unit)
    elif frame.style == 'wave':
        _wave(draw, frame, width * k, cy, unit)
    else:
        _bars(draw, frame, width * k, cy, unit)

    shape = mask.resize((width, height), Image.BOX)
    width += 2 * margin
    mask = Image.new('L', (width, height))
    mask.paste(shape, (margin, 0))
    glow = mask.filter(ImageFilter.GaussianBlur(3 * scale)).point(lambda v: int(v * 0.7))
    image = Image.new('RGBA', (width, height), (*rgb(_state_color(frame)), 0))
    image.putalpha(ImageChops.lighter(mask, glow))
    return image


def _dot(draw, x: float, y: float, r: float):
    draw.ellipse([x - r, y - r, x + r, y + r], fill=255)


# Draws itself from left to right.
def _check(draw, cx: float, cy: float, unit: float, progress: float):
    points = [(cx - 7 * unit, cy + 0.5 * unit), (cx - 2 * unit, cy + 5.5 * unit), (cx + 7 * unit, cy - 5 * unit)]
    first = min(1.0, progress * 2.4)
    second = max(0.0, (progress - 0.42) / 0.58)
    path = [points[0], _between(points[0], points[1], first)]
    if second:
        path.append(_between(points[1], points[2], second))
    draw.line(path, fill=255, width=round(2.6 * unit), joint='curve')
    for x, y in path:
        _dot(draw, x, y, 1.3 * unit)


def _between(a: tuple, b: tuple, amount: float) -> tuple:
    return a[0] + (b[0] - a[0]) * amount, a[1] + (b[1] - a[1]) * amount


# While listening: how loud the last moments were. While working: a pulse that
# travels across, independent of the microphone.
def _strength(frame: Frame, position: float) -> float:
    if frame.mode == 'working':
        head = (frame.time * 0.9) % 1.5 - 0.25
        return 0.10 + 0.62 * math.exp(-((position - head) / 0.14) ** 2)
    if not frame.levels:
        return 0.05
    index = position * (len(frame.levels) - 1)
    low = int(index)
    high = min(low + 1, len(frame.levels) - 1)
    return frame.levels[low] + (frame.levels[high] - frame.levels[low]) * (index - low)


def _bars(draw, frame: Frame, width: float, cy: float, unit: float):
    count = 16
    step = width / count
    thick = 2.9 * unit
    for i in range(count):
        tall = max(thick, 30 * unit * _strength(frame, i / (count - 1)))
        x = step * (i + 0.5)
        draw.rounded_rectangle([x - thick / 2, cy - tall / 2, x + thick / 2, cy + tall / 2],
                               radius=thick / 2, fill=255)


def _wave(draw, frame: Frame, width: float, cy: float, unit: float):
    for amplitude, speed, alpha, thick in ((0.55, -5.0, 90, 1.4), (1.0, 7.0, 255, 2.2)):
        points = []
        for i in range(61):
            position = i / 60
            taper = math.sin(math.pi * position) ** 0.8
            tall = 15 * unit * _strength(frame, position) * amplitude
            points.append((position * width, cy + taper * tall * math.sin(position * 17 - frame.time * speed)))
        draw.line(points, fill=alpha, width=round(thick * unit), joint='curve')


def _orb(draw, frame: Frame, cx: float, cy: float, unit: float):
    if frame.mode == 'working':
        start = frame.time * 300 % 360
        r = 7 * unit
        draw.arc([cx - r, cy - r, cx + r, cy + r], start, start + 250, fill=255, width=round(2.4 * unit))
        return
    level = frame.levels[-1] if frame.levels else 0
    _dot(draw, cx, cy, (4 + 5 * level) * unit)
