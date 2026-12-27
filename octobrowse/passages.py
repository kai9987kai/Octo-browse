"""Bounded literal passage search for a temporary, profile-local tab scan."""

from __future__ import annotations

from dataclasses import dataclass

from .library_index import fold_search_text, original_offset
from .readability import MAX_READABLE_CHARS

MAX_PHRASE = 200
MAX_EXCERPTS = 10
_CONTEXT = 105


@dataclass(frozen=True, slots=True)
class Passage:
    before: str
    exact: str
    after: str


@dataclass(frozen=True, slots=True)
class Matches:
    count: int
    passages: tuple[Passage, ...]


def find_passages(text: str, phrase: str, *, case_sensitive: bool = False) -> Matches:
    """Count literal, non-overlapping hits and keep only separated excerpts.

    Folded offsets can differ from source positions. Use the original spelling
    inside each excerpt and when handing a phrase back to WebEngine Find.
    """
    phrase = phrase.strip()
    if not phrase or len(phrase) > MAX_PHRASE:
        return Matches(0, ())
    body = text[:MAX_READABLE_CHARS]
    haystack = body if case_sensitive else fold_search_text(body)
    needle = phrase if case_sensitive else fold_search_text(phrase)
    if not needle:
        return Matches(0, ())
    count = haystack.count(needle)
    passages: list[Passage] = []
    offset = 0
    while len(passages) < min(MAX_EXCERPTS, count):
        index = haystack.find(needle, offset)
        if index == -1:
            break
        start, end = index, index + len(needle)
        if not case_sensitive:
            start = original_offset(body, haystack, start)
            # A query can stop partway through an expansion, e.g. "stras"
            # in "Straße". Include that whole source character. Preserve
            # decomposed accents attached to the final letter as well.
            boundary = end
            end = original_offset(body, haystack, boundary)
            if (end < len(body) and not body[end].isascii() and len(fold_search_text(body[end])) > 1
                    and original_offset(body, haystack, boundary - 1) == end):
                end += 1
        before = body[max(0, start - _CONTEXT):start]
        after = body[end:end + _CONTEXT]
        exact = body[start:end]
        # A very long run of removed combining marks must never defeat the
        # excerpt limit or turn a tiny query into an unbounded Find command.
        passages.append(Passage(
            ("…" if start > _CONTEXT else "") + before,
            exact if len(exact) <= 2 * MAX_PHRASE else exact[:2 * MAX_PHRASE] + "…",
            after + ("…" if end + _CONTEXT < len(body) else ""),
        ))
        offset = index + len(needle) + _CONTEXT
    return Matches(count, tuple(passages))
