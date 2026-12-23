# control_center
# The app window: status, history, words, rewrites, apps and settings in one
# place. ControlCenter runs it inside the app; open_from_command_line() opens the
# same window from "start.cmd --settings".

import json
import logging
import os
import threading
import time
import urllib.request
from pathlib import Path

from ..platform import app_window
from ..utils import get_user_app_data_path
from .api import ControlCenterApi
from .server import KEY_HEADER, ControlCenterServer

logger = logging.getLogger(__name__)

TITLE = 'Mindwire'
# The page asks for news every second or two. Browsers slow that down to once a
# minute for a window that is minimised.
SILENT_SECONDS = 90


class ControlCenter:
    def __init__(self, config_manager, state_manager=None):
        self.server = ControlCenterServer(ControlCenterApi(config_manager, state_manager))

    def start(self):
        self.server.start()
        _address_file().write_text(json.dumps({'pid': os.getpid(), 'port': self.server.port, 'key': self.server.key}),
                                   encoding='utf-8')

    def stop(self):
        self.server.stop()
        _address_file().unlink(missing_ok=True)

    def open(self, page: str = 'home'):
        if app_window.focus(TITLE):
            self.server.request_page(page)
        else:
            app_window.open_window(self.server.address(page))
            threading.Thread(target=self._bring_forward, daemon=True, name='focus-window').start()

    # A new window can open behind the program you are in.
    def _bring_forward(self):
        for _ in range(40):
            time.sleep(0.15)
            if app_window.focus(TITLE):
                return


def _address_file() -> Path:
    return Path(get_user_app_data_path()) / 'control_center.json'


# Asks the running app to open its window. False when the app is not running.
def _open_in_running_app(page: str) -> bool:
    try:
        saved = json.loads(_address_file().read_text(encoding='utf-8'))
        request = urllib.request.Request(f"http://127.0.0.1:{saved['port']}/api/window",
                                         data=json.dumps({'page': page}).encode(),
                                         headers={KEY_HEADER: saved['key']})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=5):
            return True
    except (OSError, ValueError, KeyError):
        return False


def open_from_command_line(page: str) -> int:
    app_window.allow_focus()
    if _open_in_running_app(page):
        return 0
    from ..config_manager import ConfigManager
    center = ControlCenter(ConfigManager())
    center.server.start()
    center.open(page)
    print("Mindwire is not running, so this window works on its own. Changes count from the next start.")
    print("Close the window, or press Ctrl+C here, to stop.")
    try:
        seen = False
        while time.monotonic() - center.server.last_request < SILENT_SECONDS:
            if app_window.is_open(TITLE):
                seen = True
            elif seen:
                break
            time.sleep(0.3)
    except KeyboardInterrupt:
        pass
    center.server.stop()
    return 0
