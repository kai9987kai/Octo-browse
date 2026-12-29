"""Conservative reading hints for a missing quote. Never used as matches or to change a note."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher

from .readability import MAX_READABLE_CHARS
from .trails import Check

_WORD = re.compile(r"[^\W_]+")
_BOUNDARY = re.compile(r"(?<=[.!?。！？])\s+|\n{2,}")
MAX_CANDIDATES = 48
MAX_LENGTH = 1_000
MAX_SENTENCES = 3_000


@dataclass(frozen=True, slots=True)
class Wording:
    start: int
    end: int
    text: str
    different_numbers: bool


def possible_edit(quote: str, text: str, *, check: Check | None = None) -> Wording | None:
    """Suggest one substantially overlapping sentence or abstain on close alternatives.

    Apply only *after* a failed full-quote check. All offsets refer to the
    unmodified saved text, never a normalized or generated paraphrase.
    """
    if not 0 < len(quote) <= MAX_LENGTH or not 0 < len(text) <= MAX_READABLE_CHARS:
        return None
    original = _WORD.findall(quote.casefold())
    if not 5 <= len(original) <= 90 or len({w for w in original if w.isalpha()}) < 3:
        return None
    source = Counter(original)
    wanted = tuple(w for w in original if w.isdigit())
    left = hits = 0
    best = second = 0.0
    suggestion = None
    # A sentinel handles the final sentence without changing its offsets.
    stops = ((m.start(), m.end()) for m in _BOUNDARY.finditer(text))
    for n in range(MAX_SENTENCES):
        if check and n % 32 == 0:
            check()
        right, following = next(stops, (len(text), len(text)))
        start = left
        left = following
        if 0 < right - start <= MAX_LENGTH:
            raw = text[start:right]
            segment = raw.strip()
            start += len(raw) - len(raw.lstrip())
            tokens = _WORD.findall(segment.casefold())
            length = len(original) + len(tokens)
            if tokens == original:
                # Punctuation, accent-insensitive or case-only alterations are
                # not reliable enough to prefer one sentence over another.
                return None
            if len(tokens) <= 120 and 2 * sum((source & Counter(tokens)).values()) >= 0.78 * length:
                hits += 1
                if hits > MAX_CANDIDATES:
                    return None
                spans = SequenceMatcher(None, original, tokens, autojunk=False).get_matching_blocks()
                ratio = 2 * sum(m.size for m in spans) / length
                if max(m.size for m in spans) >= 3 and ratio >= 0.78:
                    if ratio > best:
                        second, best = best, ratio
                        numbers = tuple(w for w in tokens if w.isdigit())
                        suggestion = Wording(start, start + len(segment), segment, wanted != numbers)
                    else:
                        second = max(second, ratio)
        if left >= len(text):
            return suggestion if best - second >= 0.08 else None
    return None
