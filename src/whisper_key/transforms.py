import logging
import shutil
import time
from pathlib import Path
from typing import List, Optional

import pyperclip
from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import LiteralScalarString

# `keyboard` is imported lazily inside the methods that need it. The chain
# .platform → .platform.windows pulls in win32api, which doesn't exist on Linux.
# Keeping the import lazy means transforms.py is importable on CI (Linux smoke
# tests) and from tools that only need to read transforms.yaml metadata.
from .text_postprocess import rewrite
from .utils import get_user_app_data_path, resolve_asset_path

USER_FILE = "transforms.yaml"
DEFAULTS_FILE = "transforms.defaults.yaml"


# Several lines are written as a readable block instead of one line full of \n.
def _block_text(value):
    return LiteralScalarString(value) if isinstance(value, str) and "\n" in value else value


class TransformsManager:
    def __init__(self, ollama_config_provider=None):
        self.logger = logging.getLogger(__name__)
        self.transforms: list = []
        self._mtime = 0.0
        self._path: Optional[Path] = None
        self.ollama_config_provider = ollama_config_provider
        self._load()

    def _load(self):
        user_path = Path(get_user_app_data_path()) / USER_FILE
        if not user_path.exists():
            defaults = Path(resolve_asset_path(DEFAULTS_FILE))
            if defaults.exists():
                shutil.copy2(defaults, user_path)
        if not user_path.exists():
            return
        self._path = user_path
        self._reload_from_disk()

    def _reload_from_disk(self):
        if not self._path:
            return
        try:
            with open(self._path, encoding="utf-8") as f:
                data = YAML().load(f) or {}
            self.transforms = data.get("transforms", []) or []
            self._mtime = self._path.stat().st_mtime
            self.logger.info(f"Loaded {len(self.transforms)} transforms")
        except Exception as e:
            self.logger.error(f"Failed to load transforms: {e}")

    def reload_if_changed(self):
        if not self._path:
            return
        try:
            mtime = self._path.stat().st_mtime
        except OSError:
            return
        if mtime != self._mtime:
            self.logger.info("Transforms file changed; reloading")
            self._reload_from_disk()

    # Replaces the whole list. Comments at the top of the file stay.
    def save(self, transforms: list):
        yaml = YAML()
        yaml.indent(mapping=2, sequence=4, offset=2)
        with open(self._path, encoding="utf-8") as f:
            data = yaml.load(f) or {}
        data["transforms"] = [{key: _block_text(value) for key, value in t.items()} for t in transforms]
        with open(self._path, "w", encoding="utf-8") as f:
            yaml.dump(data, f)
        self._reload_from_disk()

    def list_transforms(self) -> list:
        return list(self.transforms)

    def transforms_with_hotkeys(self) -> list:
        return [t for t in self.transforms if t.get('hotkey')]

    def find(self, name: str) -> Optional[dict]:
        if not name:
            return None
        for t in self.transforms:
            if t.get('name', '').lower() == name.lower():
                return t
        return None

    # Rewrites the selected text in the active app. Returns None when it worked,
    # otherwise what went wrong, in words for the user.
    def apply(self, name: str) -> Optional[str]:
        self.reload_if_changed()
        transform = self.find(name)
        if not transform or not transform.get('prompt'):
            return f"No rewrite called '{name}'"
        if not self.ollama_config_provider:
            return "Rewriting needs Ollama"

        from .platform import keyboard as kb
        try:
            original_clipboard = pyperclip.paste()
        except Exception:
            original_clipboard = ''
        try:
            kb.send_hotkey('ctrl', 'c')
            time.sleep(0.12)
            selection = pyperclip.paste()
            if not selection or selection == original_clipboard:
                return "Select some text first"

            cfg = dict(self.ollama_config_provider() or {})
            cfg.update({key: transform[key] for key in ('model', 'timeout') if transform.get(key) is not None})
            result = rewrite(transform['prompt'], selection, cfg)
            if not result:
                return "Rewriting failed. Is Ollama running?"

            pyperclip.copy(result)
            time.sleep(0.05)
            kb.send_hotkey('ctrl', 'v')
            time.sleep(0.2)
        except Exception as e:
            self.logger.error(f"Transform '{name}' failed: {e}")
            return "Rewriting failed"
        finally:
            try:
                pyperclip.copy(original_clipboard)
            except Exception:
                pass
        self.logger.info(f"Transform '{name}' applied: {len(selection)} → {len(result)} chars")
        print(f"   ✓ Transform '{name}' applied")
        return None
