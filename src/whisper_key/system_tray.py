# system_tray.py
# The icon next to the clock. A click opens the app window; the menu holds what
# you want without opening it: recent dictations, rewrites, microphone, mode and
# pause. Everything else lives in the app window.

import datetime
import logging
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from .brand import tray_icons
from .platform import console
from .theme import ACCENTS
from .utils import open_file

try:
    import pystray
    TRAY_AVAILABLE = True
except Exception:       # pystray also fails to import on a system without a display
    TRAY_AVAILABLE = False
    pystray = None

if TYPE_CHECKING:
    from .config_manager import ConfigManager
    from .state_manager import StateManager

STATUS = {'idle': 'Ready', 'recording': 'Listening', 'processing': 'Thinking', 'paused': 'Paused'}


class SystemTray:
    def __init__(self, state_manager: 'StateManager', tray_config: dict, config_manager: 'ConfigManager',
                 model_registry=None, console_config: dict = None, quit_app=None):
        self.state_manager = state_manager
        self.config_manager = config_manager
        self.model_registry = model_registry
        self.console_config = console_config or {}
        self.quit_app = quit_app or (lambda: None)
        self.open_window = lambda page='home': None     # set by main.py once the window exists
        self.logger = logging.getLogger(__name__)

        self.icon = None
        self.icons = tray_icons(ACCENTS['lime'])
        self.is_running = False
        self.current_state = 'idle'
        self.available = TRAY_AVAILABLE and tray_config.get('enabled', True)
        if not self.available:
            self.logger.warning("The tray icon is turned off or not available")

    # ── life cycle ──

    def start(self) -> bool:
        if not self.available or self.is_running:
            return self.is_running
        try:
            self.icon = pystray.Icon(name='mindwire', icon=self.icons[self.current_state], title='Mindwire',
                                     menu=self._create_menu())
            self.icon.run_detached()
            self.is_running = True
            print("   ✓ System tray icon is running...")
        except Exception as e:
            self.logger.error(f"Failed to start system tray: {e}")
        return self.is_running

    def stop(self):
        if not self.is_running:
            return
        self.is_running = False
        try:
            self.icon.stop()
        except Exception as e:
            self.logger.error(f"Error stopping system tray: {e}")

    def update_state(self, new_state: str):
        self.current_state = new_state
        self._show_state()

    def set_accent(self, color: str):
        self.icons = tray_icons(color)
        self._show_state()

    def _show_state(self):
        if not self.is_running:
            return
        try:
            self.icon.icon = self.icons[self.current_state]
            self.icon.title = f'Mindwire: {STATUS[self.current_state]}'
        except Exception as e:
            self.logger.error(f"Failed to update tray icon: {e}")
        self.refresh_menu()

    def refresh_menu(self):
        if not self.is_running:
            return
        try:
            self.icon.menu = self._create_menu()
        except Exception as e:
            self.logger.error(f"Failed to refresh tray menu: {e}")

    def notify(self, message: str, title: str = 'Mindwire'):
        if not self.is_running:
            return
        try:
            self.icon.notify(message, title)
        except Exception as e:
            self.logger.debug(f"Tray notify failed: {e}")

    # ── menu ──

    def _create_menu(self):
        item, separator = pystray.MenuItem, pystray.Menu.SEPARATOR
        paused = self.current_state == 'paused'
        entries = [
            item('Open Mindwire', self._action(self.open_window), default=True),
            separator,
            self._submenu('Recent', self._recent_items()),
            self._submenu('Rewrite selected text', self._rewrite_items()),
            separator,
            self._submenu('Microphone', self._microphone_items()),
            self._submenu('Mode', self._mode_items()),
            item('Resume shortcuts' if paused else 'Pause shortcuts',
                 self._action(self.state_manager.hotkey_listener.toggle_pause))
            if self.state_manager.hotkey_listener else None,
            separator,
            self._submenu('Help', self._help_items()),
            item('Restart', self._action(self.restart)),
            item('Exit', self._action(self.quit_app)),
        ]
        return pystray.Menu(*[entry for entry in entries if entry])

    # pystray passes the icon and the menu item to every action; ours need neither.
    def _action(self, function, *arguments):
        def run(icon=None, item=None):
            try:
                function(*arguments)
            except Exception as e:
                self.logger.error(f"Tray menu action failed: {e}", exc_info=True)
        return run

    def _submenu(self, label: str, items: list):
        return pystray.MenuItem(label, pystray.Menu(*items)) if items else None

    def _choice(self, label: str, selected: bool, function, *arguments):
        return pystray.MenuItem(label, self._action(function, *arguments), radio=True, checked=lambda _: selected)

    def _recent_items(self) -> list:
        items = []
        for index, text in enumerate(self.state_manager.get_recent_transcriptions()):
            # Windows menus treat & as "underline the next letter".
            label = (text if len(text) <= 52 else text[:50] + '…').replace('&', '&&').replace('\n', ' ')
            items.append(pystray.MenuItem(label, self._action(self.state_manager.recopy_recent_transcription, index)))
        if items:
            items += [pystray.Menu.SEPARATOR, pystray.MenuItem('All dictations', self._action(self.open_window, 'history'))]
        return items

    def _rewrite_items(self) -> list:
        items = []
        for transform in self.state_manager.list_transforms():
            name = str(transform.get('name') or '?')
            shortcut = str(transform.get('hotkey') or '').upper()
            items.append(pystray.MenuItem(f'{name[:1].upper()}{name[1:]}' + (f'\t{shortcut}' if shortcut else ''),
                                          self._action(self.state_manager.apply_transform, name)))
        return items

    def _microphone_items(self) -> list:
        current_host = self.state_manager.get_current_audio_host()
        current = self.state_manager.get_current_audio_device_id()
        items = [self._choice(device['name'], device['id'] == current, self._select_microphone, device)
                 for device in self.state_manager.get_available_audio_devices(current_host)]
        hosts = [self._choice(host['name'], host['name'] == current_host, self.state_manager.set_audio_host, host['name'])
                 for host in self.state_manager.get_available_audio_hosts()]
        if len(hosts) > 1:
            items += [pystray.Menu.SEPARATOR, self._submenu('Windows sound system', hosts)]
        return items

    def _select_microphone(self, device: dict):
        if self.state_manager.request_audio_device_change(device['id'], device['name']):
            self.config_manager.update_user_setting('audio', 'input_device', device['id'])
            self.refresh_menu()

    def _mode_items(self) -> list:
        active = self.state_manager.get_active_profile()
        return [self._choice(name.title(), name == active, self.state_manager.activate_profile, name)
                for name in self.state_manager.list_profiles()]

    def _help_items(self) -> list:
        folder = Path(self.config_manager.user_settings_path).parent
        items = [
            pystray.MenuItem('Check that everything works', self._action(self._run_in_console, '--doctor')),
            pystray.MenuItem('Test microphone and speech model', self._action(self._run_in_console, '--selftest')),
            pystray.MenuItem('Usage statistics', self._action(self._run_in_console, '--stats')),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem('Voice commands file', self._action(open_file, str(folder / 'commands.yaml'))),
            pystray.MenuItem('Settings folder', self._action(open_file, str(folder))),
            pystray.MenuItem('Log file', self._action(lambda: open_file(self.config_manager.get_log_file_path()))),
            pystray.MenuItem('Save a report for a bug', self._action(self._save_report)),
        ]
        if console.owns_console():
            items.append(pystray.MenuItem('Show console', self._action(console.show)))
        return items

    # ── actions ──

    def _run_in_console(self, option: str):
        # The program window closes when it is done, so wait for a key first.
        command = f'""{sys.executable.replace("pythonw.exe", "python.exe")}" -m whisper_key.main {option} & pause"'
        if sys.platform == 'win32':
            subprocess.Popen(f'cmd.exe /c {command}', creationflags=subprocess.CREATE_NEW_CONSOLE)
        else:
            subprocess.Popen([sys.executable, '-m', 'whisper_key.main', option])

    def _save_report(self):
        def work():
            from .bundle_logs import bundle_logs
            stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
            path = Path(self.config_manager.user_settings_path).parent / f'mindwire-report-{stamp}.zip'
            try:
                bundle_logs(str(path))
                open_file(str(path.parent))
            except Exception as e:
                self.logger.error(f"Bundle logs failed: {e}")
                self.notify(f"The report could not be saved: {e}")
        threading.Thread(target=work, daemon=True, name='bundle-logs').start()

    # Starts a new copy, which takes over, and quits this one. If the new copy does
    # not start, this one keeps running.
    def restart(self):
        packaged = os.environ.get('PYAPP', '')
        command = [packaged] if packaged and os.path.isfile(packaged) else [sys.executable] + sys.argv
        try:
            subprocess.Popen(command)
        except OSError as e:
            self.logger.error(f"Restart failed to relaunch: {e}")
            self.notify("Restart failed. Please start Mindwire again yourself.")
            return
        self.quit_app()

    def apply_console_settings(self):
        if not console.owns_console() or not self.available:
            return
        if self.console_config.get('start_hidden', False):
            console.hide()
        console.start_minimize_monitor(console.hide)
