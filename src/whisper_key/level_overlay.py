# level_overlay.py
# The status display: a small pill on top of every window that shows whether the
# app is listening, working or done. Runs in its own thread. The public methods
# only change what should be shown, so any thread may call them.

import logging
import math
import random
import threading
import time
from collections import deque

from .overlay_render import CANVAS_H, GLOW, SIZES, Frame, content_width, render

logger = logging.getLogger(__name__)

FRAMES_PER_SECOND = 30
LEVEL_GAIN = 14.0           # microphone levels are small numbers, about 0.01 to 0.1
LEVELS_KEPT = 24
EDGE_DISTANCE = 22          # points between the pill and the edge of the screen
FADE_SECONDS = 0.14
DONE_SECONDS, DONE_WITH_CUT_SECONDS, MESSAGE_SECONDS = 0.9, 1.6, 1.8
LONGEST_LABEL = 60


class LevelOverlay:
    def __init__(self, level_provider):
        self._level_provider = level_provider
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._closing = False
        self._frame = Frame('listening')
        self._started = 0.0          # when the current mode began
        self._hide_at = None         # when to leave by itself, None = stay
        self._shown = False
        self._previewing = False
        self._style, self._size, self._position, self._accent = 'bars', 'normal', 'bottom-center', '#c6ff3d'

    # ── called from any thread ──

    def start(self):
        threading.Thread(target=self._run, daemon=True, name='level-overlay').start()

    def configure(self, style: str, size: str, position: str, accent: str):
        with self._lock:
            self._style, self._size, self._position, self._accent = style, size, position, accent

    def show_recording(self, label: str = None):
        self._show('listening', label or '')

    def show_processing(self, label: str = 'Thinking'):
        self._show('working', label)

    def set_streaming_text(self, text: str):
        with self._lock:
            if self._shown and self._frame.mode == 'listening':
                self._frame.label = (text or '').strip()[-LONGEST_LABEL:]

    # words: how many were typed. cut: how many spoken words the clean-up removed.
    def flash_success(self, words: int = 0, cut: int = 0):
        label = f"{words} word{'' if words == 1 else 's'}" if words else 'Done'
        self._show('done', label, f'{cut} cut' if cut else '', DONE_WITH_CUT_SECONDS if cut else DONE_SECONDS)

    # Nothing was typed, so the user has to do something: stays longer than "12 words".
    def flash_copied(self, cut: int = 0):
        self._show('done', 'Copied, ready to paste', f'{cut} cut' if cut else '', MESSAGE_SECONDS)

    def flash_message(self, text: str):
        self._show('done', text, '', DONE_SECONDS)

    def flash_failure(self, message: str = None):
        self._show('error', message or 'That did not work', '', MESSAGE_SECONDS)

    def hide(self):
        with self._lock:
            self._previewing = False
            self._hide_at = time.monotonic()

    def shutdown(self):
        self._closing = True
        self._wake.set()

    # A pretend dictation: listening, thinking, done. A real one replaces it at once.
    def play_preview(self):
        with self._lock:
            if self._previewing:
                return
            self._previewing = True

        def play():
            steps = [(1.8, lambda: self._show('listening', '', preview=True)),
                     (0.9, lambda: self._show('working', 'Thinking', preview=True)),
                     (0.0, lambda: self._show('done', '24 words', '3 cut', DONE_WITH_CUT_SECONDS, preview=True))]
            for seconds, show in steps:
                show()
                time.sleep(seconds)
                if not self._previewing:
                    return
            self._previewing = False
        threading.Thread(target=play, daemon=True, name='overlay-preview').start()

    def _show(self, mode: str, label: str = '', detail: str = '', seconds: float = None, preview: bool = False):
        with self._lock:
            if preview and not self._previewing:
                return
            self._previewing = preview
            now = time.monotonic()
            self._frame = Frame(mode, label, detail)
            self._started = now
            self._hide_at = now + seconds if seconds else None
            self._shown = True
        self._wake.set()

    # ── display thread ──

    def _run(self):
        from .platform import overlay_window
        try:
            window = overlay_window.OverlayWindow()
        except Exception as e:
            logger.warning(f"Status display is not available: {e}")
            return
        render(Frame('working', 'Thinking', '0:00'), 1.0)     # load fonts now, not on first use
        while not self._closing:
            self._wake.wait()
            self._wake.clear()
            try:
                if not self._closing:
                    self._animate(window)
            except Exception as e:
                logger.error(f"Status display stopped drawing: {e}")
                self._shown = False
            window.hide()
        window.close()

    # From appearing to being gone again.
    def _animate(self, window):
        work_area, screen_scale = window.active_screen()
        levels = deque([0.0] * LEVELS_KEPT, maxlen=LEVELS_KEPT)
        width = opacity = 0.0
        while not self._closing:
            began = time.monotonic()
            with self._lock:
                frame, started, hide_at = self._frame, self._started, self._hide_at
                frame.accent, frame.style = self._accent, self._style
                position, scale = self._position, screen_scale * SIZES[self._size]
            leaving = hide_at is not None and began >= hide_at

            frame.time = began - started
            if frame.mode == 'listening':
                levels.append(self._voice_level(frame.time))
                frame.levels = list(levels)
                frame.detail = f'{int(frame.time) // 60}:{int(frame.time) % 60:02d}'

            # Glide to the width the new content needs.
            wanted = content_width(frame)
            width = wanted if not width else width + (wanted - width) * 0.38
            frame.width = width
            step = 1 / FRAMES_PER_SECOND / FADE_SECONDS
            opacity = max(0.0, opacity - step) if leaving else min(1.0, opacity + step)
            if leaving and opacity == 0.0:
                with self._lock:
                    if self._hide_at == hide_at:     # nothing new was asked for meanwhile
                        self._shown = False
                        return
                continue

            image = render(frame, scale)
            x, y = self._place(position, work_area, scale, image.width, 1 - opacity)
            window.present(image, x, y, opacity)
            window.handle_messages()
            time.sleep(max(0.0, 1 / FRAMES_PER_SECOND - (time.monotonic() - began)))

    def _voice_level(self, seconds: float) -> float:
        if self._previewing:
            return max(0.06, abs(math.sin(seconds * 6)) * random.uniform(0.35, 0.95))
        try:
            loud = float(self._level_provider())
        except Exception:
            loud = 0.0
        # Square root: quiet voices should move the meter too.
        return min(1.0, max(0.06, math.sqrt(max(0.0, loud) * LEVEL_GAIN) * 0.9))

    # Slides in by a few points from the nearest edge.
    def _place(self, position: str, area: tuple, scale: float, width: int, away: float) -> tuple:
        left, top, right, bottom = area
        gap = (EDGE_DISTANCE - GLOW) * scale        # the picture has its own empty border
        slide = 10 * scale * away
        vertical, horizontal = position.split('-')
        y = top + gap - slide if vertical == 'top' else bottom - gap - CANVAS_H * scale + slide
        x = {'left': left + gap, 'center': (left + right - width) / 2, 'right': right - gap - width}[horizontal]
        return round(x), round(y)
