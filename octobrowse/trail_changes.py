"""Exact changes between consecutive versions of each source on a single board.

A column holds bit sets of quotation rows. The index never duplicates a quote
or body, even if many cards refer to one passage. Missing checks stay unknown.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

from .trails import Check, Trails

KINDS = {
    "all": "All changes", "lost": "Match lost", "found": "Match found",
    "repeated": "Repetition changed", "spacing": "Spacing changed",
}


@dataclass(frozen=True, slots=True)
class Transition:
    before: int
    after: int
    version: int  # The one-based position of the newer copy within this source.
    lost: int
    found: int
    repeated: int
    spacing: int

    def rows(self, kind: str = "all") -> int:
        if kind == "all":
            return self.lost | self.found | self.repeated | self.spacing
        if kind not in KINDS:
            raise ValueError("Choose a known change type.")
        return getattr(self, kind)


@dataclass(frozen=True, slots=True)
class Changes:
    pairs: tuple[Transition, ...]
    retained: tuple[int, ...]
    partial_sources: int

    def count(self, kind: str = "all") -> int:
        return sum(t.rows(kind).bit_count() for t in self.pairs)


@dataclass(slots=True)
class _Column:
    known: int = 0
    exact: int = 0
    spacing: int = 0
    repeated: int = 0

    @property
    def missing(self) -> int:
        return self.known & ~(self.exact | self.spacing | self.repeated)


def changes(scan: Trails, *, check: Check | None = None) -> Changes:
    """Keep both sides of every change, the endpoints, and all partial sources."""
    if check:
        check()
    partial: set[tuple[int, ...]] = set()
    groups: dict[tuple[int, int, int, int], int] = {}
    for row, track in enumerate(scan.tracks):
        if check and not row % 128:
            check()
        if track.partial:
            partial.add(track.positions)
        if track.checked:
            key = track.checked, track.exact, track.spacing, track.repeated
            groups[key] = groups.get(key, 0) | (1 << row)
    columns = [_Column() for _ in scan.pages]
    for n, ((known, exact, spacing, repeated), rows) in enumerate(groups.items()):
        if check and not n % 32:
            check()
        while known:
            bit = known & -known
            column = columns[bit.bit_length() - 1]
            column.known |= rows
            if exact & bit:
                column.exact |= rows
            elif spacing & bit:
                column.spacing |= rows
            elif repeated & bit:
                column.repeated |= rows
            known ^= bit

    pairs, retain = [], set()
    for positions in scan.sources:
        if check:
            check()
        retain.update(positions if positions in partial else (positions[0], positions[-1]))
        for version, (i, j) in enumerate(pairwise(positions), 2):
            a, b = columns[i], columns[j]
            pair = Transition(
                i, j, version,
                (a.exact | a.spacing) & b.missing,
                a.missing & (b.exact | b.spacing),
                (a.repeated ^ b.repeated) & a.known & b.known,
                (a.exact & b.spacing) | (a.spacing & b.exact),
            )
            if pair.rows():
                pairs.append(pair)
                retain.update((i, j))
    return Changes(tuple(sorted(pairs, key=lambda t: t.after)), tuple(sorted(retain)), len(partial))
