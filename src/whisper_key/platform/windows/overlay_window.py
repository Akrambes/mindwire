# overlay_window.py
# A borderless window that shows a transparent picture on top of everything and
# lets mouse clicks through. Uses a layered window with per-pixel transparency:
# that is the only way to get soft edges and glow on Windows. All methods must be
# called from the thread that created the window.

import ctypes
import ctypes.wintypes as wt
import logging

import numpy as np

logger = logging.getLogger(__name__)

# Own handles to the DLLs, so the types declared here do not leak to other modules.
_user32 = ctypes.WinDLL('user32', use_last_error=True)
_gdi32 = ctypes.WinDLL('gdi32', use_last_error=True)
_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
_shcore = ctypes.WinDLL('shcore')

_WS_POPUP = 0x80000000
_EX_STYLE = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000  # layered, click-through, topmost, tool window, never active
_ULW_ALPHA = 2
_SW_HIDE, _SW_SHOW_NO_ACTIVATE = 0, 4
_PM_REMOVE = 1
_MONITOR_NEAREST = 2
_PER_MONITOR_V2 = ctypes.c_void_p(-4)
_HWND_TOPMOST = wt.HWND(-1)
_SWP_NOSIZE_NOMOVE_NOACTIVATE = 0x1 | 0x2 | 0x10

_WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class _WNDCLASS(ctypes.Structure):
    _fields_ = [('style', wt.UINT), ('lpfnWndProc', _WNDPROC), ('cbClsExtra', ctypes.c_int),
                ('cbWndExtra', ctypes.c_int), ('hInstance', wt.HINSTANCE), ('hIcon', wt.HANDLE),
                ('hCursor', wt.HANDLE), ('hbrBackground', wt.HANDLE), ('lpszMenuName', wt.LPCWSTR),
                ('lpszClassName', wt.LPCWSTR)]


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [('BlendOp', ctypes.c_ubyte), ('BlendFlags', ctypes.c_ubyte),
                ('SourceConstantAlpha', ctypes.c_ubyte), ('AlphaFormat', ctypes.c_ubyte)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', wt.DWORD), ('biWidth', wt.LONG), ('biHeight', wt.LONG), ('biPlanes', wt.WORD),
                ('biBitCount', wt.WORD), ('biCompression', wt.DWORD), ('biSizeImage', wt.DWORD),
                ('biXPelsPerMeter', wt.LONG), ('biYPelsPerMeter', wt.LONG), ('biClrUsed', wt.DWORD),
                ('biClrImportant', wt.DWORD)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('rcMonitor', wt.RECT), ('rcWork', wt.RECT), ('dwFlags', wt.DWORD)]


def _declare(function, result, *arguments):
    function.restype, function.argtypes = result, arguments


_declare(_kernel32.GetModuleHandleW, wt.HMODULE, wt.LPCWSTR)
_declare(_user32.DefWindowProcW, ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_declare(_user32.RegisterClassW, wt.ATOM, ctypes.POINTER(_WNDCLASS))
_declare(_user32.CreateWindowExW, wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
         ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
_declare(_user32.DestroyWindow, wt.BOOL, wt.HWND)
_declare(_user32.ShowWindow, wt.BOOL, wt.HWND, ctypes.c_int)
_declare(_user32.SetWindowPos, wt.BOOL, wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT)
_declare(_user32.GetDC, wt.HDC, wt.HWND)
_declare(_user32.ReleaseDC, ctypes.c_int, wt.HWND, wt.HDC)
_declare(_user32.GetForegroundWindow, wt.HWND)
_declare(_user32.MonitorFromWindow, wt.HMONITOR, wt.HWND, wt.DWORD)
_declare(_user32.GetMonitorInfoW, wt.BOOL, wt.HMONITOR, ctypes.POINTER(_MONITORINFO))
_declare(_user32.UpdateLayeredWindow, wt.BOOL, wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
         wt.HDC, ctypes.POINTER(wt.POINT), wt.COLORREF, ctypes.POINTER(_BLENDFUNCTION), wt.DWORD)
_declare(_user32.SetThreadDpiAwarenessContext, ctypes.c_void_p, ctypes.c_void_p)
_declare(_shcore.GetDpiForMonitor, ctypes.c_long, wt.HMONITOR, ctypes.c_int, ctypes.POINTER(wt.UINT), ctypes.POINTER(wt.UINT))
_declare(_gdi32.CreateCompatibleDC, wt.HDC, wt.HDC)
_declare(_gdi32.CreateDIBSection, wt.HBITMAP, wt.HDC, ctypes.POINTER(_BITMAPINFOHEADER), wt.UINT,
         ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD)
_declare(_gdi32.SelectObject, wt.HGDIOBJ, wt.HDC, wt.HGDIOBJ)
_declare(_gdi32.DeleteObject, wt.BOOL, wt.HGDIOBJ)
_declare(_gdi32.DeleteDC, wt.BOOL, wt.HDC)


class OverlayWindow:
    def __init__(self):
        # Real pixels instead of a stretched, blurry window on scaled screens.
        _user32.SetThreadDpiAwarenessContext(_PER_MONITOR_V2)
        instance = _kernel32.GetModuleHandleW(None)
        self._procedure = _WNDPROC(lambda *args: _user32.DefWindowProcW(*args))
        name = f'MindwireStatus{id(self)}'
        window_class = _WNDCLASS(lpfnWndProc=self._procedure, hInstance=instance, lpszClassName=name)
        if not _user32.RegisterClassW(ctypes.byref(window_class)):
            raise ctypes.WinError(ctypes.get_last_error())
        self._window = _user32.CreateWindowExW(_EX_STYLE, name, 'Mindwire status', _WS_POPUP,
                                               0, 0, 1, 1, None, None, instance, None)
        if not self._window:
            raise ctypes.WinError(ctypes.get_last_error())
        self._screen_dc = _user32.GetDC(None)
        self._memory_dc = _gdi32.CreateCompatibleDC(self._screen_dc)
        self._bitmap = self._bits = None
        self._size = None
        self._visible = False

    # The screen the user is working on, without the taskbar, and its scaling.
    def active_screen(self) -> tuple:
        monitor = _user32.MonitorFromWindow(_user32.GetForegroundWindow(), _MONITOR_NEAREST)
        info = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
        _user32.GetMonitorInfoW(monitor, ctypes.byref(info))
        dpi_x, dpi_y = wt.UINT(96), wt.UINT(96)
        _shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
        work = info.rcWork
        return (work.left, work.top, work.right, work.bottom), dpi_x.value / 96

    def present(self, image, x: int, y: int, opacity: float = 1.0):
        if image.size != self._size:
            self._make_bitmap(*image.size)
        # Windows wants blue-green-red order with colours already multiplied by alpha.
        pixels = np.asarray(image, dtype=np.uint16)
        alpha = pixels[..., 3:4]
        ready = np.concatenate([pixels[..., 2::-1] * alpha // 255, alpha], axis=2).astype(np.uint8)
        ctypes.memmove(self._bits, ready.tobytes(), ready.size)

        blend = _BLENDFUNCTION(0, 0, max(0, min(255, round(opacity * 255))), 1)
        _user32.UpdateLayeredWindow(self._window, self._screen_dc, ctypes.byref(wt.POINT(x, y)),
                                    ctypes.byref(wt.SIZE(*image.size)), self._memory_dc,
                                    ctypes.byref(wt.POINT(0, 0)), 0, ctypes.byref(blend), _ULW_ALPHA)
        if not self._visible:
            _user32.ShowWindow(self._window, _SW_SHOW_NO_ACTIVATE)
            # Other always-on-top windows may have been raised since last time.
            _user32.SetWindowPos(self._window, _HWND_TOPMOST, 0, 0, 0, 0, _SWP_NOSIZE_NOMOVE_NOACTIVATE)
            self._visible = True

    def _make_bitmap(self, width: int, height: int):
        self._free_bitmap()
        header = _BITMAPINFOHEADER(biSize=ctypes.sizeof(_BITMAPINFOHEADER), biWidth=width, biHeight=-height,
                                   biPlanes=1, biBitCount=32)
        self._bits = ctypes.c_void_p()
        self._bitmap = _gdi32.CreateDIBSection(self._screen_dc, ctypes.byref(header), 0,
                                               ctypes.byref(self._bits), None, 0)
        if not self._bitmap:
            raise ctypes.WinError(ctypes.get_last_error())
        self._previous = _gdi32.SelectObject(self._memory_dc, self._bitmap)
        self._size = (width, height)

    def _free_bitmap(self):
        if self._bitmap:
            _gdi32.SelectObject(self._memory_dc, self._previous)
            _gdi32.DeleteObject(self._bitmap)
            self._bitmap = None

    def hide(self):
        if self._visible:
            _user32.ShowWindow(self._window, _SW_HIDE)
            self._visible = False

    # Windows calls a window "not responding" when it never reads its messages.
    def handle_messages(self):
        message = wt.MSG()
        while _user32.PeekMessageW(ctypes.byref(message), None, 0, 0, _PM_REMOVE):
            _user32.TranslateMessage(ctypes.byref(message))
            _user32.DispatchMessageW(ctypes.byref(message))

    def close(self):
        self._free_bitmap()
        _gdi32.DeleteDC(self._memory_dc)
        _user32.ReleaseDC(None, self._screen_dc)
        _user32.DestroyWindow(self._window)
