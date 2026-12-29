"""Local command discovery. Search queries and invocation history stay out of settings."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

MAX_PINS = 8


def load_pins(values: object) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple)):
        return ()
    result = []
    for value in values[:MAX_PINS]:
        if (isinstance(value, str) and 1 <= len(value) <= 80 and value.isprintable()
                and value.strip() == value and value not in result):
            result.append(value)
    return tuple(result)


@dataclass(frozen=True, slots=True)
class CommandInfo:
    label: str
    keywords: str
    group: str
    detail: str
    key: str = ""


def _near(term: str, word: str) -> bool:
    """Suggest a single insertion, deletion, substitution or adjacent transposition."""
    if not (5 <= len(term) <= 32 and term.isalpha() and abs(len(term) - len(word)) <= 1):
        return False
    if len(term) != len(word):
        short, long = sorted((term, word), key=len)
        i = next((i for i, char in enumerate(short) if char != long[i]), len(short))
        return short[i:] == long[i + 1:]
    differences = [i for i, ch in enumerate(term) if word[i] != ch]
    if len(differences) < 2:
        return True
    if len(differences) == 2:
        a, b = differences
        return b == a + 1 and word[a] == term[b] and word[b] == term[a]
    return False


def rank_commands(
    entries: Sequence[CommandInfo], query: str, pins: tuple[str, ...] = (),
) -> tuple[list[int], bool]:
    """Retain every original token match. Offer corrections only after zero exact results."""
    tokens = tuple(dict.fromkeys(query.casefold().split()))
    phrase = " ".join(tokens)
    favorite = {name: i for i, name in enumerate(pins)}
    scores = []
    for index, entry in enumerate(entries):
        title = entry.label.casefold()
        key = entry.key.casefold()
        fields = f"{title} {entry.key} {entry.key.replace('+', ' ')} {entry.keywords} {entry.group} {entry.detail}"
        haystack = fields.casefold()
        if not all(t in haystack for t in tokens):
            continue
        # Keep the explicitly local variant ahead of its cloud sibling for
        # the same generic request, as in the original command order.
        if (not tokens or phrase in (title, key) or phrase.replace(" ", "+") == key
                or title == f"{phrase} on device"):
            rank = 0
        elif title.startswith(phrase):
            rank = 1
        elif all(t in title for t in tokens):
            rank = 2
        elif any(t in title for t in tokens):
            rank = 3
        else:
            rank = 4
        scores.append((rank, favorite.get(entry.label, MAX_PINS), index))
    if scores or not tokens or len(tokens) > 6:
        return [index for _, _, index in sorted(scores)], False
    suggestions = []
    for index, entry in enumerate(entries):
        title = entry.label.casefold()
        words = title.split()
        if all(t in title or any(_near(t, word) for word in words) for t in tokens):
            similarity = SequenceMatcher(None, phrase, title, autojunk=False).ratio()
            suggestions.append((-similarity, index))
    return [index for _, index in sorted(suggestions)], bool(suggestions)
