# transcript_log.py
# Append-only journal of every successful transcription. Backs the
# `--history` browser window so users can search their dictation history.
# Separate from `stats.jsonl` (which only stores metadata) — this file
# contains the actual transcribed text and is auto-rotated to keep the
# last ~2000 entries.

import datetime
import hashlib
import json
import logging
import threading
from pathlib import Path

from .utils import get_user_app_data_path

logger = logging.getLogger(__name__)

# Newline-delimited JSON — one transcript per line.
_LOG_FILE = 'transcripts.jsonl'
_MAX_ENTRIES = 2000

# Serialise append + rotate. Continuous mode and rapid voice commands can fire
# deliveries back-to-back from different threads; without this an append could
# interleave with the read-truncate-rewrite rotation and drop or corrupt lines.
_write_lock = threading.Lock()


# Called from state_manager._transcription_pipeline after every successful
# delivery. Silent no-op for empty text (which means a failed/silent recording).
# spoken: the words before clean-up, kept only when they differ, so the user can
# see and get back whatever the clean-up removed.
def record_transcript(text: str, app: str = '', duration_s: float = 0.0, spoken: str = ''):
    if not text:
        return
    entry = {
        'timestamp': datetime.datetime.now().isoformat(timespec='seconds'),
        'text': text,
        'app': app,
        'duration_s': round(duration_s, 2),
        'chars': len(text),
    }
    if spoken and spoken != text:
        entry['spoken'] = spoken
    path = Path(get_user_app_data_path()) / _LOG_FILE
    try:
        with _write_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(entry, ensure_ascii=False) + '\n')
            _maybe_rotate(path)
    except Exception as e:
        logger.debug(f"Transcript log write failed: {e}")


# Reads the journal back into a list of dicts, newest-first. Used by the
# history window. Silently skips malformed lines so a single corrupted entry
# doesn't break the whole UI.
def load_transcripts() -> list:
    path = Path(get_user_app_data_path()) / _LOG_FILE
    entries = []
    if not path.exists():
        return entries
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if obj.get('text'):
                        entries.append(obj)
                except json.JSONDecodeError:
                    pass
    except Exception as e:
        logger.warning(f"Failed to load transcripts: {e}")
    return list(reversed(entries))


def entry_id(entry: dict) -> str:
    return hashlib.sha1(f"{entry.get('timestamp')}|{entry.get('text')}".encode('utf-8')).hexdigest()[:12]


def delete_transcript(wanted_id: str) -> bool:
    path = Path(get_user_app_data_path()) / _LOG_FILE
    if not path.exists():
        return False
    with _write_lock:
        lines = path.read_text(encoding='utf-8').splitlines()
        kept = [line for line in lines if not _is_entry(line, wanted_id)]
        if len(kept) == len(lines):
            return False
        path.write_text(''.join(line + '\n' for line in kept), encoding='utf-8')
    return True


def _is_entry(line: str, wanted_id: str) -> bool:
    try:
        return entry_id(json.loads(line)) == wanted_id
    except (json.JSONDecodeError, AttributeError):
        return False


def clear_transcripts():
    with _write_lock:
        (Path(get_user_app_data_path()) / _LOG_FILE).unlink(missing_ok=True)


# Cap the journal at roughly _MAX_ENTRIES. We allow it to grow to 1.2× before
# truncating to amortise the cost — counting lines on every write would dominate
# the actual transcription work.
def _maybe_rotate(path: Path):
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
        if len(lines) > _MAX_ENTRIES * 1.2:
            trimmed = lines[-_MAX_ENTRIES:]
            path.write_text('\n'.join(trimmed) + '\n', encoding='utf-8')
    except Exception:
        pass
