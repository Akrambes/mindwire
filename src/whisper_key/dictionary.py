# dictionary.py
# Adds, removes and lists the names Whisper should listen for, from the command
# line. The app window has its own page for the same list.

import logging
from pathlib import Path
from typing import List, Optional

from ruamel.yaml import YAML

from .utils import get_user_app_data_path

logger = logging.getLogger(__name__)
USER_SETTINGS = "user_settings.yaml"


def list_hotwords() -> List[str]:
    user_path = Path(get_user_app_data_path()) / USER_SETTINGS
    if not user_path.exists():
        return []
    try:
        with open(user_path, encoding='utf-8') as f:
            data = YAML().load(f) or {}
        return list((data.get('whisper') or {}).get('hotwords') or [])
    except Exception as e:
        logger.warning(f"Could not read hotwords: {e}")
        return []


def add_word(word: str) -> bool:
    word = (word or '').strip()
    if not word:
        return False
    user_path = Path(get_user_app_data_path()) / USER_SETTINGS
    yaml = YAML()
    if user_path.exists():
        with open(user_path, encoding='utf-8') as f:
            data = yaml.load(f) or {}
    else:
        data = {}
    whisper = data.setdefault('whisper', {})
    current = list(whisper.get('hotwords') or [])
    if word in current:
        print(f"   '{word}' already in dictionary")
        return False
    current.append(word)
    whisper['hotwords'] = current
    with open(user_path, 'w', encoding='utf-8') as f:
        yaml.dump(data, f)
    print(f"   ✓ Added '{word}' to whisper.hotwords ({len(current)} total)")
    return True


def remove_word(word: str) -> bool:
    word = (word or '').strip()
    if not word:
        return False
    user_path = Path(get_user_app_data_path()) / USER_SETTINGS
    if not user_path.exists():
        return False
    yaml = YAML()
    with open(user_path, encoding='utf-8') as f:
        data = yaml.load(f) or {}
    whisper = data.get('whisper') or {}
    current = list(whisper.get('hotwords') or [])
    if word not in current:
        print(f"   '{word}' not found in dictionary")
        return False
    current.remove(word)
    whisper['hotwords'] = current
    data['whisper'] = whisper
    with open(user_path, 'w', encoding='utf-8') as f:
        yaml.dump(data, f)
    print(f"   ✓ Removed '{word}' from dictionary ({len(current)} left)")
    return True


def show_dictionary() -> int:
    words = list_hotwords()
    if not words:
        print("Dictionary is empty. Add words with: start.cmd --add-word NAME")
        return 0
    print(f"\nMindwire — Dictionary ({len(words)} word{'s' if len(words) != 1 else ''})\n")
    for w in sorted(words, key=str.lower):
        print(f"  • {w}")
    print()
    print("Edit via:")
    print("  start.cmd --add-word NAME")
    print("  start.cmd --remove-word NAME")
    print(f"  Or open {Path(get_user_app_data_path()) / USER_SETTINGS} directly\n")
    return 0
