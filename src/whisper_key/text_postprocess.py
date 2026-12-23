import json
import logging
import re
import threading
import urllib.error
import urllib.request
from difflib import SequenceMatcher

logger = logging.getLogger(__name__)

# Proxy-free opener for the local Ollama endpoint: Windows WPAD proxy
# auto-detection can add seconds per urllib request, and a localhost LLM
# call should never traverse a proxy anyway.
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

_SENTENCE_END = ('.', '!', '?', '"', "'", ')', ']', ':', ';', ',', '…')

INLINE_FORMAT_REPLACEMENTS = [
    (r'\bnew paragraph\b', '\n\n'),
    (r'\bnew line\b', '\n'),
    # Trailing space baked in so absorb mode doesn't glue words together
    # ("hello comma world" → "hello, world", not "hello,world"). With absorb OFF
    # the extra space is normalized away by the cleanup pass below.
    (r'\b(?:full stop|period)\b', '. '),
    (r'\bcomma\b', ', '),
    (r'\bquestion mark\b', '? '),
    (r'\bexclamation (?:mark|point)\b', '! '),
    (r'\bcolon\b', ': '),
    (r'\bsemi[- ]?colon\b', '; '),
    (r'\bopen (?:quote|quotes)\b', ' "'),
    (r'\bclose (?:quote|quotes)\b', '" '),
    (r'\bopen paren(?:thesis)?\b', ' ('),
    (r'\bclose paren(?:thesis)?\b', ') '),
    (r'\bopen bracket\b', ' ['),
    (r'\bclose bracket\b', '] '),
    (r'\bdash\b', ' — '),
    (r'\bhyphen\b', '-'),
]


# trace: pass a list to get a record of every step that changed the text and of
# every question put to the LLM. The app window uses it to explain the result.
def postprocess(text: str, config: dict, trace: list = None) -> str:
    if not text or not config:
        return text

    rules = [
        ('inline_formatting', lambda t: _apply_inline_formatting(t, config)),
        ('strip_filler_words', _strip_fillers),
        ('collapse_repeats', _collapse_repeats),
        ('strip_trailing_period', _strip_trailing_period),
        ('capitalize_first', _capitalize_first),
        ('ensure_punctuation', _ensure_punctuation),
    ]
    for name, apply in rules:
        if not config.get(name, False):
            continue
        before, text = text, apply(text)
        if trace is not None and text != before:
            trace.append({'step': name, 'before': before, 'after': text})

    ollama_cfg = config.get('ollama') or {}
    if ollama_cfg.get('enabled', False):
        text = _apply_self_corrections(text, ollama_cfg, trace)

    return text


def _strip_trailing_period(text: str) -> str:
    stripped = text.rstrip()
    if not stripped:
        return text
    trailing = text[len(stripped):]
    if stripped.endswith('.') and not stripped.endswith('..'):
        return stripped[:-1] + trailing
    return text


# Build the (pattern, replacement) list to apply. With no user config, this is
# just the built-in English map. A user can supply their own phrases via
# postprocess.inline_formatting_replacements — essential for non-English dictation
# (e.g. Polish), where Whisper won't emit the English trigger words. By default a
# user list REPLACES the English defaults; set inline_formatting_extend: true to
# append to them instead. User phrases are matched as whole, case-insensitive,
# regex-escaped words, so no regex injection or ReDoS is possible.
def _resolve_inline_replacements(config: dict):
    cfg = config or {}
    custom = cfg.get('inline_formatting_replacements') or []

    entries = []
    if not custom or cfg.get('inline_formatting_extend', False):
        entries.extend(INLINE_FORMAT_REPLACEMENTS)

    for item in custom:
        if not isinstance(item, dict):
            continue
        phrase = str(item.get('phrase', '')).strip()
        if not phrase:
            continue
        replacement = str(item.get('replacement', ''))
        entries.append((r'\b' + re.escape(phrase) + r'\b', replacement))
    return entries


def _apply_inline_formatting(text: str, config: dict = None) -> str:
    cfg = config or {}
    # When you SPEAK a cue word, Whisper also inserts its own punctuation around it
    # based on prosody (e.g. "hello comma world" → "Hello, comma, world."), so a bare
    # swap leaves artifacts ("Hello,, world."). With absorb on, each phrase also eats
    # the runs of commas/periods/whitespace hugging it, and the replacement's own
    # spacing wins — so define replacements like ", " or " → ". Off by default.
    absorb = cfg.get('inline_formatting_absorb_punctuation', False)
    for pattern, replacement in _resolve_inline_replacements(cfg):
        # Absorb only spaces/tabs/commas/periods around the cue — NOT newlines, so
        # "new paragraph"/"new line" (\n) breaks survive a following cue's absorb.
        effective = r'[ \t,.]*(?:' + pattern + r')[ \t,.]*' if absorb else pattern
        # Literal replacement via a function repl: avoids re interpreting \1, \g<>,
        # or stray backslashes in user-provided replacement strings.
        text = re.sub(effective, lambda _m, r=replacement: r, text, flags=re.IGNORECASE)
    text = re.sub(r' +([.,!?:;])', r'\1', text)
    text = re.sub(r'\(\s+', '(', text)
    text = re.sub(r'\s+\)', ')', text)
    text = re.sub(r' {2,}', ' ', text)
    return text.strip()


def _strip_fillers(text: str) -> str:
    # "like" and "you know" are usually real words ("I don't like it", "do you
    # know him"), so they only count as filler when spoken as an aside, which
    # Whisper marks with a comma on both sides.
    cleaned = re.sub(r',\s*(?:like|you know)\s*,\s*', ' ', text, flags=re.IGNORECASE)
    cleaned = re.sub(r'\b(?:um|uh|erm|uhm|hmm)\b,?\s*', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s{2,}', ' ', cleaned).strip()
    return cleaned or text


# Doubling these is emphasis, not a stutter ("very very good", "no, no").
_EMPHASIS_WORDS = {'very', 'really', 'so', 'much', 'more', 'no', 'yes', 'bye', 'ha'}

# One to five words said twice in a row, separated by a space or comma only. A
# full stop in between means two sentences, so that is left alone.
_REPEAT = re.compile(r"\b([^\W\d][\w'’]*(?: [^\W\d][\w'’]*){0,4})(?:,? +\1\b)+(?!['’])", re.IGNORECASE)


# "we have we have a call" → "we have a call".
def _collapse_repeats(text: str) -> str:
    def keep_once(match):
        phrase = match.group(1)
        return match.group(0) if phrase.lower() in _EMPHASIS_WORDS else phrase
    return _REPEAT.sub(keep_once, text)


def _capitalize_first(text: str) -> str:
    stripped = text.lstrip()
    if not stripped:
        return text
    leading = text[: len(text) - len(stripped)]
    return leading + stripped[0].upper() + stripped[1:]


def _ensure_punctuation(text: str) -> str:
    stripped = text.rstrip()
    if not stripped:
        return text
    trailing = text[len(stripped):]
    if stripped.endswith(_SENTENCE_END):
        return text
    return stripped + '.' + trailing


# ---------------------------------------------------------------------------
# Spoken self-corrections ("on Monday, sorry, Tuesday" → "on Tuesday")
# ---------------------------------------------------------------------------

# Finds a possible correction. Everyday uses ("I'm sorry", "sorry for the delay")
# are excluded so they never cost an LLM call.
_CORRECTION_CUE = re.compile(
    r"(?<!i'm )(?<!am )(?<!we're )(?<!are )(?<!say )(?<=[\w,.] )sorry\b(?! (?:for|that|about|to|i|if|but)\b)"
    r"|(?<=\w[, ] )(?:i mean|actually|wait|no),? (?=\w)|(?<=\w,)(?: i mean| actually| wait| no),? (?=\w)"
    r"|\bscratch that\b|\bor rather\b",
    re.IGNORECASE)

# How many words before each cue may be dropped. "no"/"actually"/"wait" are
# common in normal speech, so they get a short reach.
_CUE_REACH = [
    (('sorry',), 10), (('i', 'mean'), 6), (('scratch', 'that'), 10), (('or', 'rather'), 6),
    (('no',), 3), (('actually',), 3), (('wait',), 3),
]

_WORDS_BEFORE_CUE = 14
_WORDS_AFTER_CUE = 12
_MAX_CUES = 4


# The LLM is only asked when a correction cue was spoken, and only sees the words
# around it: small models handle a short snippet well but drop content from long
# text, and dictations without a cue then need no LLM time at all.
def _apply_self_corrections(text: str, cfg: dict, trace: list = None) -> str:
    def note(**details):
        if trace is not None:
            trace.append({'step': 'ai', **details})

    cues = list(_CORRECTION_CUE.finditer(text))[-_MAX_CUES:]
    if not cues:
        note(status='not_needed')
        return text

    # A cold load takes longer than any acceptable wait, and giving up mid-load
    # makes Ollama abort the load, so an unloaded model is skipped, not awaited.
    if not is_ollama_model_loaded(cfg):
        logger.info("Cleanup model not in memory; self-correction skipped")
        warm_ollama_model(cfg)
        note(status='asleep')
        return text

    # Last cue first, so earlier match positions stay valid after a removal.
    for cue in reversed(cues):
        if text[cue.start():cue.end()] != cue.group(0):
            continue
        before = re.search(r'(?:\S+\s+){0,%d}\S*$' % _WORDS_BEFORE_CUE, text[:cue.start()])
        after = re.match(r'\s*(?:\S+\s*){0,%d}' % _WORDS_AFTER_CUE, text[cue.end():])
        start, end = before.start(), cue.end() + after.end()
        snippet = text[start:end]
        proposal = _ollama_polish(snippet, cfg)
        accepted = _accept_corrections(snippet, proposal) if proposal else snippet
        text = text[:start] + accepted + text[end:]
        note(status='asked' if proposal else 'no_answer', cue=cue.group(0).strip(' ,'),
             before=snippet.strip(), proposal=proposal, after=accepted.strip())
    return text


# A removal counts as a self-correction when it is "wrong words + cue", e.g.
# "Monday no" in "on Monday no Tuesday". A few words may follow the cue because
# the speaker often restarts the phrase ("with the sorry with the ...").
def _is_spoken_correction(removed: list) -> bool:
    for cue, reach in _CUE_REACH:
        for i in range(1, len(removed) - len(cue) + 1):
            if tuple(removed[i:i + len(cue)]) != cue:
                continue
            after = len(removed) - i - len(cue)
            # "No, no, I want..." is insistence, not a correction.
            if i <= reach and after <= min(3, i) and set(removed[:i]) != {'no'}:
                return True
    return False


# Words people start over with: "on Monday, sorry, on Tuesday".
_CLEAR_CUES = {('sorry',), ('i', 'mean'), ('no', 'wait'), ('scratch', 'that'), ('or', 'rather')}
_RESTART_WORDS = {'on', 'at', 'in', 'to', 'by', 'for', 'from', 'with', 'the'}


# Small models often drop just the cue: "on Monday, on Tuesday". When the words
# after the cue start over with a word from right before it, everything between
# the two was the mistake. Returns where the mistake starts.
def _restart_position(spoken: list, start: int, end: int) -> int:
    removed = tuple(spoken[start:end])
    if removed not in _CLEAR_CUES or spoken[end] not in _RESTART_WORDS:
        return start
    for position in range(start - 2, max(-1, start - 5), -1):
        if spoken[position] == spoken[end]:
            return position
    return start


# The small LLM only PROPOSES. The result is the user's own words minus the
# removals that are real self-corrections; anything else it dropped, added or
# reworded is ignored, so nothing the user said can silently disappear.
def _accept_corrections(spoken_text: str, proposal: str) -> str:
    def key(token):
        return re.sub(r"[^\w']+", '', token.lower().replace('’', "'"))

    spoken = re.findall(r'\S+\s*', spoken_text)
    spoken_keys = [key(token) for token in spoken]
    matcher = SequenceMatcher(None, spoken_keys, [key(t) for t in proposal.split()], autojunk=False)

    kept = []
    for kind, start, end, _, _ in matcher.get_opcodes():
        # end < len: something must follow, or there is no corrected version.
        if kind == 'delete' and end < len(spoken):
            earlier = _restart_position(spoken_keys, start, end)
            if kept[earlier - start:] == spoken[earlier:start]:
                del kept[len(kept) - (start - earlier):]
                start = earlier
        if kind == 'delete' and end < len(spoken) and _is_spoken_correction(spoken_keys[start:end]):
            logger.info(f"Self-correction applied ({end - start} words removed)")
            # Keep the capital when the removed words opened a sentence.
            if spoken[start][0].isupper() and (not kept or kept[-1].rstrip()[-1] in '.!?'):
                spoken[end] = spoken[end][0].upper() + spoken[end][1:]
        else:
            kept.extend(spoken[start:end])
    return ''.join(kept)


# Lead-ins small models add despite being told not to ("Here is the cleaned text:").
_POLISH_PREAMBLE = re.compile(
    r"^(?:here(?:'s| is) (?:the|your) (?:cleaned|corrected|polished)[^\n:]*|cleaned text|output)\s*:\s*",
    re.IGNORECASE)


# ---------------------------------------------------------------------------
# Keeping the cleanup model in memory
# ---------------------------------------------------------------------------

_warm_lock = threading.Lock()
_warm_thread = None
_WARM_TIMEOUT_SECONDS = 180


# True when Ollama reports the configured model as loaded. Any failure counts as
# "not loaded" so a stopped Ollama never holds up a dictation.
def is_ollama_model_loaded(cfg: dict) -> bool:
    if _warm_thread is not None and _warm_thread.is_alive():
        return False
    return _ollama_reports_loaded(cfg)


def _ollama_reports_loaded(cfg: dict) -> bool:
    endpoint = cfg.get('endpoint', 'http://localhost:11434').rstrip('/')
    wanted = cfg.get('model', 'llama3.2')
    wanted = wanted if ':' in wanted else f"{wanted}:latest"
    try:
        with _LOCAL_OPENER.open(f"{endpoint}/api/ps", timeout=2) as resp:
            models = json.loads(resp.read()).get('models') or []
        return any(m.get('name') == wanted for m in models)
    except (urllib.error.URLError, OSError, ValueError) as e:
        logger.info(f"Cleanup model check failed ({e})")
        return False


# Loads the model in the background if needed. Called when a recording starts, so
# the load usually finishes while the user is still talking.
def warm_ollama_model(cfg: dict):
    global _warm_thread

    def load():
        if _ollama_reports_loaded(cfg):
            return
        endpoint = cfg.get('endpoint', 'http://localhost:11434').rstrip('/')
        # Same options as the real request: a different num_ctx forces a reload.
        payload = {'model': cfg.get('model', 'llama3.2'), 'stream': False,
                   'options': dict(cfg.get('options') or {})}
        if cfg.get('keep_alive') is not None:
            payload['keep_alive'] = cfg['keep_alive']
        try:
            req = urllib.request.Request(
                f"{endpoint}/api/generate",
                data=json.dumps(payload).encode('utf-8'),
                headers={'Content-Type': 'application/json'},
            )
            with _LOCAL_OPENER.open(req, timeout=_WARM_TIMEOUT_SECONDS) as resp:
                resp.read()
            logger.info("Cleanup model loaded")
        except (urllib.error.URLError, OSError, ValueError) as e:
            logger.warning(f"Cleanup model could not be loaded ({e})")

    with _warm_lock:
        if _warm_thread is not None and _warm_thread.is_alive():
            return
        _warm_thread = threading.Thread(target=load, daemon=True, name='ollama-warm')
        _warm_thread.start()


# Rewrites text the user selected, following an instruction. Unlike clean-up, the
# user asked for this and waits for it, so long texts and a sleeping model are fine.
def rewrite(instruction: str, text: str, cfg: dict) -> str:
    request = f"{instruction}\n\n{text}"
    cfg = {**cfg, 'prompt': '{text}', 'max_chars': 0, 'timeout': max(60.0, float(cfg.get('timeout', 0)))}
    # Room for the request and an answer of the same length, at about 3 characters
    # per token. Raised only when needed: another size makes Ollama reload the model.
    options = dict(cfg.get('options') or {})
    needed = len(request) // 3 + len(text) // 3 + 256
    if needed > int(options.get('num_ctx') or 2048):
        options['num_ctx'] = min(16384, needed)
    return _ollama_polish(request, {**cfg, 'options': options})


def _ollama_polish(text: str, cfg: dict) -> str:
    endpoint = cfg.get('endpoint', 'http://localhost:11434').rstrip('/')
    model = cfg.get('model', 'llama3.2')
    prompt_template = cfg.get(
        'prompt',
        "Polish this dictation. Fix punctuation and capitalization only. Do not change wording or add anything. Output ONLY the polished text:\n\n{text}",
    )
    timeout = float(cfg.get('timeout', 5))

    # Long dictations: a small LLM gets increasingly likely to paraphrase,
    # truncate, or hallucinate as the text grows, and cleanup adds seconds of
    # latency. Whisper already punctuates well, so beyond this size we skip the
    # LLM and rely on the deterministic regex pipeline.
    max_chars = int(cfg.get('max_chars', 1000))
    if max_chars > 0 and len(text) > max_chars:
        logger.info(f"Skipping LLM cleanup: transcript {len(text)} chars > max_chars {max_chars}")
        return ''

    # Scale the timeout with input size (generation time grows with output
    # length); the configured value stays the floor for short texts.
    timeout = max(timeout, min(20.0, 2.0 + len(text) / 100.0))

    if '{text}' in prompt_template:
        final_prompt = prompt_template.replace('{text}', text)
    else:
        final_prompt = f"{prompt_template}\n\n{text}"

    payload = {
        'model': model,
        'prompt': final_prompt,
        'stream': False,
    }

    # Optional Ollama runtime knobs from config: num_ctx/num_predict/temperature
    # via `options`, and `keep_alive` to control how long the model stays in VRAM
    # (e.g. "30m", 0 to evict immediately, -1 to keep forever).
    options = cfg.get('options') or {}
    if isinstance(options, dict):
        options = dict(options)
        # Make sure the output token budget always covers the full text —
        # a fixed num_predict silently truncates long dictations.
        needed_tokens = int(len(text) / 2.5) + 64
        configured = int(options.get('num_predict') or 0)
        options['num_predict'] = max(configured, needed_tokens)
        payload['options'] = options
    keep_alive = cfg.get('keep_alive')
    if keep_alive is not None:
        payload['keep_alive'] = keep_alive

    try:
        req = urllib.request.Request(
            f"{endpoint}/api/generate",
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
        )
        with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read())
        polished = (data.get('response') or '').strip()
        if not _POLISH_PREAMBLE.match(text):
            polished = _POLISH_PREAMBLE.sub('', polished)
        # Small models often wrap their answer in quotes; strip them when the
        # original dictation wasn't itself quoted.
        if (len(polished) > 1 and polished[0] == polished[-1] and polished[0] in ('"', "'")
                and not text.strip().startswith(('"', "'"))):
            polished = polished[1:-1].strip()
        if polished:
            logger.debug("Ollama polish applied")
            return polished
    except (urllib.error.URLError, OSError, ValueError) as e:
        logger.warning(f"Ollama post-edit unavailable ({e}); using raw transcript")
    return ''
