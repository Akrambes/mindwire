# ollama.py
# Asks the local Ollama program which language models exist and which one is
# loaded. Text requests live in text_postprocess.py.

import json
import urllib.request

# No proxy: this never leaves the computer, and Windows proxy detection is slow.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# Windows needs about 2 seconds to report that nothing answers. A shorter wait
# would make a busy Ollama look the same as a closed one.
_TIMEOUT_SECONDS = 4


def _get(cfg: dict, path: str) -> dict:
    endpoint = cfg.get('endpoint', 'http://127.0.0.1:11434').rstrip('/')
    with _OPENER.open(f"{endpoint}{path}", timeout=_TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def _full_name(model: str) -> str:
    return model if ':' in model else f"{model}:latest"


# state: "off" (not running), "missing" (model not downloaded), "asleep" or "ready".
def describe(cfg: dict) -> dict:
    wanted = _full_name(str(cfg.get('model', 'llama3.2')))
    try:
        installed = sorted(m['name'] for m in _get(cfg, '/api/tags').get('models') or [])
        loaded = {m['name'] for m in _get(cfg, '/api/ps').get('models') or []}
    except (OSError, ValueError, KeyError):
        return {'state': 'off', 'models': []}
    state = 'ready' if wanted in loaded else 'asleep' if wanted in installed else 'missing'
    return {'state': state, 'models': installed}
