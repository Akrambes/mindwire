# text_diff.py
# Word-level comparison of what was said and what was typed. The app window and
# the status display use it to show exactly which words the clean-up removed.

import re
from difflib import SequenceMatcher


def _loose_key(token: str) -> str:
    return re.sub(r"[^\w']+", '', token.lower().replace('’', "'"))


# Returns parts in reading order: "same" and "new" carry the typed text, "cut"
# carries spoken words that were dropped. Case and punctuation do not count,
# unless exact is set.
def diff_words(spoken: str, typed: str, exact: bool = False) -> list:
    old, new = re.findall(r'\S+\s*', spoken or ''), re.findall(r'\S+\s*', typed or '')
    key = str.strip if exact else _loose_key
    matcher = SequenceMatcher(None, [key(t) for t in old], [key(t) for t in new], autojunk=False)
    parts = []
    for kind, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if kind == 'equal':
            parts.append({'kind': 'same', 'text': ''.join(new[new_start:new_end])})
            continue
        if old_end > old_start:
            parts.append({'kind': 'cut', 'text': ''.join(old[old_start:old_end]).rstrip() + ' '})
        if new_end > new_start:
            parts.append({'kind': 'new', 'text': ''.join(new[new_start:new_end])})
    return parts


def count_cut_words(spoken: str, typed: str) -> int:
    return sum(len(p['text'].split()) for p in diff_words(spoken, typed) if p['kind'] == 'cut')
