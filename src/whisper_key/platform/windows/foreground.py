import ctypes
import ctypes.wintypes as wt
import logging
import os

logger = logging.getLogger(__name__)

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32
_psapi = ctypes.windll.psapi

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010


def get_foreground_app() -> dict:
    try:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return {}

        pid = wt.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == 0:
            return {}

        handle = _kernel32.OpenProcess(
            PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid.value
        )
        if not handle:
            return {}

        try:
            buf = ctypes.create_unicode_buffer(520)
            _psapi.GetModuleFileNameExW(handle, None, buf, 520)
            exe_path = buf.value
        finally:
            _kernel32.CloseHandle(handle)

        title_len = _user32.GetWindowTextLengthW(hwnd)
        title_buf = ctypes.create_unicode_buffer(title_len + 1)
        _user32.GetWindowTextW(hwnd, title_buf, title_len + 1)

        return {
            'exe': os.path.basename(exe_path).lower() if exe_path else '',
            'path': exe_path,
            'title': title_buf.value,
        }
    except Exception as e:
        logger.debug(f"Foreground app probe failed: {e}")
        return {}


# Programs with a visible window, for picking one in the app rules.
def list_open_apps() -> list:
    apps = {}

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def visit(hwnd, _):
        if not _user32.IsWindowVisible(hwnd) or not _user32.GetWindowTextLengthW(hwnd):
            return True
        path = _exe_path(hwnd)
        if path:
            apps[os.path.basename(path).lower()] = path
        return True

    _user32.EnumWindows(visit, 0)
    hidden = {'applicationframehost.exe', 'textinputhost.exe', 'explorer.exe', 'systemsettings.exe'}
    return sorted(name for name in apps if name not in hidden)


def _exe_path(hwnd) -> str:
    pid = wt.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = _kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid.value)
    if not handle:
        return ''
    try:
        buffer = ctypes.create_unicode_buffer(520)
        _psapi.GetModuleFileNameExW(handle, None, buffer, 520)
        return buffer.value
    finally:
        _kernel32.CloseHandle(handle)
