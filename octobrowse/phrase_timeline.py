"""Observed phrase counts per saved version. No network, index writes or inference."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .phrase_match import Check, Phrases, Span, TextIndex
from .saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, SavedPage, SavedPages, source_key, validate_stored_page

FILTERS = {
    "any": "Either phrase", "changes": "Count changed", "both": "Both in one version",
    "switch": "A only → B only", "lost": "A disappeared", "returned": "A returned",
    "all": "All saved sources",
}


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Edition:
    copy_id: int
    saved_at: float
    stamp: str
    title: str
    url: str
    text_sha256: str
    counts: tuple[int, int]

    @classmethod
    def capture(cls, copy: SavedPage, counts: tuple[int, int]) -> Edition:
        page = copy.page
        return cls(copy.id, copy.saved_at, copy.timestamp, page.title, page.url, _fingerprint(page.text), counts)

    def verify(self, copy: SavedPage | None) -> SavedPage:
        if (not copy or copy.id != self.copy_id or copy.saved_at != self.saved_at
                or copy.page.url != self.url or copy.page.title != self.title
                or _fingerprint(copy.page.text) != self.text_sha256):
            raise ValueError("The saved version changed. Run the search again.")
        return copy

    def locate(self, copy: SavedPage, query: Phrases, which: int, occurrence: int = 1,
               *, check: Check | None = None) -> Span:
        self.verify(copy)
        if which not in (0, 1) or not 1 <= occurrence <= self.counts[which]:
            raise ValueError("Choose a recorded occurrence.")
        return TextIndex(copy.page.text, query, check).locate(which, occurrence)


@dataclass(frozen=True, slots=True)
class History:
    editions: tuple[Edition, ...]

    @property
    def latest(self) -> Edition:
        return self.editions[-1]

    def positions(self, mode: str) -> tuple[int, ...]:
        """For a transition, the position is always the later edition."""
        if mode not in FILTERS:
            raise ValueError("Unknown phrase filter.")
        seen_a = False
        previous = (0, 0)
        found = []
        for i, edition in enumerate(self.editions):
            a, b = edition.counts
            old_a, old_b = previous
            if (mode == "all" or (mode == "any" and (a or b)) or (mode == "both" and a and b)
                    or (mode == "changes" and i and edition.counts != previous)
                    or (mode == "switch" and old_a and not old_b and b and not a)
                    or (mode == "lost" and old_a and not a)
                    or (mode == "returned" and seen_a and not old_a and a)):
                found.append(i)
            previous = edition.counts
            seen_a |= a > 0
        return tuple(found)

    def summary(self, which: int) -> str:
        matched = [i for i, e in enumerate(self.editions, 1) if e.counts[which]]
        if not matched:
            return "No matches"
        total = sum(e.counts[which] for e in self.editions)
        dates = f"v{matched[0]}" if len(matched) == 1 else f"first v{matched[0]}, last v{matched[-1]}"
        return f"{total:,} in {len(matched)} of {len(self.editions)} versions · {dates}"

    def describe(self, index: int) -> str:
        if index == 0:
            return "First saved version"
        old, new = self.editions[index - 1].counts, self.editions[index].counts
        if old == new:
            return "Same counts"
        return "   ·   ".join(
            f"{name} {a:,} → {b:,}" for name, a, b in zip("AB", old, new, strict=True) if a != b
        )

@dataclass(frozen=True, slots=True)
class Timeline:
    query: Phrases
    sources: tuple[History, ...]
    characters: int

    @property
    def copies(self) -> int:
        return sum(len(source.editions) for source in self.sources)

    def filtered(self, mode: str) -> tuple[History, ...]:
        return tuple(source for source in self.sources if source.positions(mode))


def checked_copies(copies: Iterable[SavedPage], check: Check | None) -> Iterator[SavedPage]:
    """Apply the same identity, date and resource limits to each offline scan."""
    seen: set[int] = set()
    size = 0
    if check:
        check()
    for copy in copies:
        if check:
            check()
        size += len(copy.page.text)
        if len(seen) >= MAX_COPIES or size > MAX_TOTAL_CHARS:
            raise ValueError("Saved Pages exceeds the supported search limits.")
        if type(copy.id) is not int or copy.id <= 0 or copy.id in seen:
            raise ValueError("Expected distinct saved copy IDs.")
        if type(copy.saved_at) not in (float, int) or not 0 <= copy.saved_at < 253402300800:
            raise ValueError("Invalid saved date.")
        seen.add(copy.id)
        validate_stored_page(copy.page)
        yield copy
    if check:
        check()


def scan(copies: Iterable[SavedPage], query: Phrases, *, check: Check | None = None) -> Timeline:
    """Read each body once. Keep even the versions with zero occurrences."""
    by_key: dict[str, list[Edition]] = {}
    size = 0
    for copy in checked_copies(copies, check):
        page = copy.page
        size += len(page.text)
        key = source_key(page.url)
        counts = TextIndex(page.text, query, check).counts()
        # Refresh insertion order by latest logical version, never by clock time.
        versions = by_key.pop(key, [])
        versions.append(Edition.capture(copy, counts))
        by_key[key] = versions
    return Timeline(query, tuple(History(tuple(seq)) for seq in reversed(by_key.values())), size)


def scan_file(path: str | Path, query: Phrases, *, url: str = "", check: Check | None = None) -> Timeline:
    with closing(SavedPages.read_versions(path, url=url)) as stream:
        return scan(stream, query, check=check)
