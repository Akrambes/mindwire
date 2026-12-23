# first_run.py
# Remembers whether the app has been started before, so the app window opens by
# itself exactly once. A flag file in the settings folder marks it.

import logging
from pathlib import Path

from .utils import get_user_app_data_path

logger = logging.getLogger(__name__)

_FLAG_FILE = 'first_run_complete.txt'


def is_first_run() -> bool:
    return not (Path(get_user_app_data_path()) / _FLAG_FILE).exists()


def mark_first_run_complete():
    try:
        path = Path(get_user_app_data_path())
        path.mkdir(parents=True, exist_ok=True)
        (path / _FLAG_FILE).write_text("ok", encoding='utf-8')
    except OSError as e:
        logger.warning(f"Could not write first-run flag: {e}")
