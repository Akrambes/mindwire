# model_downloads.py
# Downloads a speech model when the user asks for one in the app window. Runs in
# its own process: the app itself starts in offline mode, and that is decided
# once per process.

import logging
import os
import subprocess
import sys
import threading

logger = logging.getLogger(__name__)

_CODE = "import sys; from faster_whisper import download_model; download_model(sys.argv[1])"

_lock = threading.Lock()
_status = {}    # model key -> "downloading" | "failed"


def status_of(model_key: str):
    return _status.get(model_key)


def start_download(model_key: str, source: str):
    with _lock:
        if _status.get(model_key) == 'downloading':
            return
        _status[model_key] = 'downloading'
    threading.Thread(target=_download, args=(model_key, source), daemon=True, name='model-download').start()


def _download(model_key: str, source: str):
    env = {**os.environ, 'HF_HUB_OFFLINE': '0'}
    try:
        result = subprocess.run([sys.executable, '-c', _CODE, source], env=env, capture_output=True,
                                text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        failed = result.returncode != 0
        if failed:
            logger.error(f"Download of {model_key} failed: {result.stderr[-500:]}")
    except OSError as e:
        logger.error(f"Download of {model_key} could not start: {e}")
        failed = True
    with _lock:
        if failed:
            _status[model_key] = 'failed'
        else:
            _status.pop(model_key, None)
