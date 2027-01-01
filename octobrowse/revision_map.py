"""Exact paragraph histories for a chosen run of saved editions. No browser or network access."""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from operator import attrgetter
from pathlib import Path

from .phrase_match import Check
from .phrase_timeline import Edition, checked_copies
from .saved_pages import MAX_COPIES, SavedPage, SavedPages, source_key

MAX_PASSAGES = 20_000
MAX_PLACES = 80_000
TOO_LARGE = ("This interval exceeds 20,000 distinct paragraphs or 80,000 occurrences. "
             "Choose a shorter interval.")
STALE = "Saved versions changed. Read the interval again."
GAP = re.compile(r"\n{2,}")

# Each exact paragraph has one of these mutually exclusive count histories.
KINDS = {
    "between": "Only between",
    "returned": "Returned",
    "added": "Added by end",
    "lost": "Gone by end",
    "counts": "Count varied",
    "throughout": "Same count",
}
FILTERS = {
    "changed": "All changes",
    "hidden": "Same end counts, varied inside",
    "order": "Order reversed",
    "order_ends": "Order reversed at ends",
    "repeats": "Repeated in a save",
    **KINDS,
    "all": "All paragraphs",
}


def paragraphs(text: str) -> Iterator[tuple[int, int]]:
    """Preserve every code point inside nonblank paragraphs, including single newlines."""
    start = 0
    for gap in GAP.finditer(text):
        end = gap.start()
        if text[start:end].strip():
            yield start, end
        start = gap.end()
    if text[start:].strip():
        yield start, len(text)


@dataclass(frozen=True, slots=True)
class Version:
    edition: Edition
    byline: str
    site_name: str
    language: str
    method: str

    @classmethod
    def capture(cls, copy: SavedPage, paragraphs: int, distinct: int) -> Version:
        page = copy.page
        return cls(Edition.capture(copy, (paragraphs, distinct)), page.byline, page.site_name,
                   page.language, page.method)

    def verify(self, copy: SavedPage | None) -> SavedPage:
        current = self.edition.verify(copy)
        page = current.page
        if (page.byline, page.site_name, page.language, page.method) != (
                self.byline, self.site_name, self.language, self.method):
            raise ValueError(STALE)
        return current


@dataclass(frozen=True, slots=True)
class Place:
    version: int
    paragraph: int  # one-based for display
    start: int      # zero-based Python characters in this exact stored body
    end: int        # exclusive


@dataclass(frozen=True, slots=True)
class Reversal:
    before: int
    after: int
    witness: int    # index of one other unique passage whose relative order reversed


@dataclass(frozen=True, slots=True)
class Track:
    text: str = field(repr=False)
    places: tuple[Place, ...]
    kind: str
    present: int
    repeated: int
    variations: int  # one bit per edition where the count differs from the preceding save
    turns: tuple[Reversal, ...]
    endpoints: Reversal | None

    def in_version(self, i: int) -> tuple[Place, ...]:
        if i < 0 or i > self.places[-1].version or not self.present & (1 << i):
            return ()
        key = attrgetter("version")
        lo = bisect_left(self.places, i, key=key)
        return self.places[lo:bisect_right(self.places, i, lo=lo, key=key)]

    def counts(self, n: int) -> tuple[int, ...]:
        counts = [0] * n
        for p in self.places:
            counts[p.version] += 1
        return tuple(counts)

    @property
    def changed(self) -> bool:
        return bool(self.variations or self.turns or self.endpoints)

    def matches(self, mode: str, n: int) -> bool:
        if mode == "hidden":
            return bool(self.variations) and len(self.in_version(0)) == len(self.in_version(n - 1))
        if mode == "changed":
            return self.changed
        if mode == "order":
            return bool(self.turns or self.endpoints)
        if mode == "order_ends":
            return self.endpoints is not None
        if mode == "repeats":
            return bool(self.repeated)
        return mode in ("all", self.kind)


@dataclass(frozen=True, slots=True)
class RevisionMap:
    versions: tuple[Version, ...]
    tracks: tuple[Track, ...]  # first appearance, then document order
    characters: int
    occurrences: int

    def select(self, mode: str = "changed", query: str = "", *, check: Check | None = None) -> tuple[int, ...]:
        return tuple(i for batch in self.matches(mode, query, check=check) for i in batch)

    def matches(self, mode: str, query: str, *, check: Check | None = None) -> Iterator[tuple[int, ...]]:
        """Yield even empty batches. A negative search should be as interruptible as a positive one."""
        if mode not in FILTERS or not isinstance(query, str) or len(query) > 200:
            raise ValueError("Choose a map filter and up to 200 characters.")
        term = query.casefold()
        rows: list[int] = []
        chars = 0
        for i, track in enumerate(self.tracks):
            if check and not chars:
                check()
            if track.matches(mode, len(self.versions)) and (not term or term in track.text.casefold()):
                rows.append(i)
            chars += len(track.text)
            if i % 128 == 127 or chars >= 48_000:
                yield tuple(rows)
                rows.clear()
                chars = 0
        if chars:
            yield tuple(rows)

    def locate(self, copy: SavedPage | None, row: int, version: int, occurrence: int = 1) -> Place:
        if (type(row) is not int or not 0 <= row < len(self.tracks)
                or type(version) is not int or not 0 <= version < len(self.versions)):
            raise ValueError("Choose an existing paragraph and version.")
        track = self.tracks[row]
        hits = track.in_version(version)
        if type(occurrence) is not int or not 1 <= occurrence <= len(hits):
            raise ValueError("Choose a recorded occurrence.")
        place = hits[occurrence - 1]
        body = self.versions[version].verify(copy).page.text
        if not 0 <= place.start < place.end <= len(body) or body[place.start:place.end] != track.text:
            raise ValueError(STALE)
        return place


def _witnesses(before: dict[int, int], after: dict[int, int]) -> dict[int, int]:
    """Linear passes over the shared unique rows in original reading order.

    Any earlier row with a greater new position is a witness. Keeping the
    greatest is sufficient. A suffix minimum finds the other side of each
    inversion, even when a paragraph kept its original absolute position.
    """
    ids = [row for row in before if row in after]
    result = {}
    if ids:
        high, low = ids[0], ids[-1]
        for row in ids:
            if after[row] < after[high]:
                result[row] = high
            else:
                high = row
        for row in reversed(ids):
            if after[row] > after[low]:
                result.setdefault(row, low)
            else:
                low = row
    return result


def _track(text: str, places: list[Place], turns: list[Reversal], endpoints: Reversal | None, n: int) -> Track:
    counts = Counter(p.version for p in places)
    present = repeated = variations = 0
    for i, count in counts.items():
        present |= 1 << i
        if count > 1:
            repeated |= 1 << i
        if i and counts[i - 1] != count:
            variations |= 1 << i
        if i + 1 < n and i + 1 not in counts:
            variations |= 1 << (i + 1)
    if 0 not in counts:
        kind = "added" if n - 1 in counts else "between"
    elif n - 1 not in counts:
        kind = "lost"
    elif len(counts) < n:
        kind = "returned"
    else:
        kind = "counts" if variations else "throughout"
    return Track(text, tuple(places), kind, present, repeated, variations, tuple(turns), endpoints)


def scan(copies: Iterable[SavedPage], *, check: Check | None = None) -> RevisionMap:
    """Scan exactly one source in logical save order. Fail closed on partial or excessive input."""
    versions: list[Version] = []
    rows: dict[str, int] = {}
    hits: list[list[Place]] = []
    turns: list[list[Reversal]] = []
    first: dict[int, int] = {}
    previous: dict[int, int] = {}
    source = ""
    total = size = 0
    for i, copy in enumerate(checked_copies(copies, check)):
        if not i:
            source = source_key(copy.page.url)
        elif source_key(copy.page.url) != source:
            raise ValueError("Choose versions of a single saved source.")
        body = copy.page.text
        size += len(body)
        positions: dict[int, int] = {}
        count = 0
        for count, (a, b) in enumerate(paragraphs(body), 1):
            if check and count % 128 == 0:
                check()
            text = body[a:b]
            row = rows.setdefault(text, len(rows))
            total += 1
            if total > MAX_PLACES or len(rows) > MAX_PASSAGES:
                raise ValueError(TOO_LARGE)
            if row == len(hits):
                hits.append([])
                turns.append([])
            hits[row].append(Place(i, count, a, b))
            positions[row] = count if row not in positions else 0
        versions.append(Version.capture(copy, count, len(positions)))
        unique = {row: pos for row, pos in positions.items() if pos}
        if i:
            for row, witness in _witnesses(previous, unique).items():
                turns[row].append(Reversal(i - 1, i, witness))
        else:
            first = unique
        previous = unique
    n = len(versions)
    if n < 2:
        raise ValueError("Choose at least two versions of the same page.")
    ends = _witnesses(first, previous)
    tracks = []
    for text, row in rows.items():
        if check and row % 128 == 0:
            check()
        witness = Reversal(0, n - 1, ends[row]) if row in ends else None
        tracks.append(_track(text, hits[row], turns[row], witness, n))
    return RevisionMap(tuple(versions), tuple(tracks), size, total)


def scan_file(path: str | Path, url: str, ids: tuple[int, ...], *, check: Check | None = None) -> RevisionMap:
    """Pin the requested interval by saved IDs. Reject gaps or disappearing ends."""
    source_key(url)
    if (not isinstance(ids, tuple) or not 2 <= len(ids) <= MAX_COPIES
            or any(type(x) is not int or x < 1 for x in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Choose the first and last saved versions.")

    def interval(stream: Iterator[SavedPage]) -> Iterator[SavedPage]:
        found = 0
        for copy in stream:
            if check:
                check()
            if not found and copy.id != ids[0]:
                continue
            if copy.id != ids[found]:
                raise ValueError(STALE)
            yield copy
            found += 1
            if found == len(ids):
                return
        raise ValueError(STALE)

    with closing(SavedPages.read_versions(path, url=url)) as stream:
        return scan(interval(stream), check=check)
