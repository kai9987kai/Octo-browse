"""Measure omissions against the full board scan and plan additions without dropping a copy."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .saved_pages import MAX_COPIES
from .trail_changes import Changes, Transition, changes
from .trails import Check, Trails


def _selection(scan: Trails, selected: Iterable[int]) -> frozenset[int]:
    picked = frozenset(selected)
    if any(type(i) is not int for i in picked) or not picked.issubset(scan.related):
        raise ValueError("Only select copies for the reviewed sources.")
    return picked


@dataclass(frozen=True, slots=True)
class Omissions:
    """Only original consecutive pairs can be complete. Never bridge an omitted edition."""

    missing: tuple[Transition, ...]
    latest: tuple[int, ...]
    total_changes: int
    missing_changes: int
    partial_sources: int

    @property
    def included(self) -> int:
        return self.total_changes - self.missing_changes

    @property
    def description(self) -> str:
        text = (f"{self.included:,} of {self.total_changes:,} observed quote changes included"
                f"   ·   Latest copies omitted   {len(self.latest)}")
        if self.partial_sources:
            text += "   ·   Partial scan"
        return text


def omissions(scan: Trails, events: Changes, selected: Iterable[int]) -> Omissions:
    fixed = _selection(scan, selected)
    missing = tuple(pair for pair in events.pairs if pair.before not in fixed or pair.after not in fixed)
    latest = tuple(i for i in scan.latest if i not in fixed)
    return Omissions(missing, latest, events.count(), sum(t.rows().bit_count() for t in missing),
                     events.partial_sources)


@dataclass(frozen=True, slots=True)
class Proposal:
    added: tuple[int, ...]
    retained: int
    latest: int
    characters: int


@dataclass(frozen=True, slots=True)
class Review:
    fixed: frozenset[int]
    events: Changes
    options: tuple[Proposal, ...]

    def for_limit(self, maximum: int) -> Proposal:
        if type(maximum) is not int or not 0 <= maximum < len(self.options):
            raise ValueError("Choose a number of additional copies within the available range.")
        return self.options[maximum]


def review(scan: Trails, selected: Iterable[int], *, check: Check | None = None) -> Review:
    """Optimize every extra-copy limit on disjoint chains of editions.

    For a fixed spend, only the immediately preceding inclusion can affect
    the next transition. Keep the best prefix for each spend and last bit.
    Each new source starts with edge weight zero. O(n²) time, O(n) states.
    """
    positions = scan.related
    if (len(scan.pages) > MAX_COPIES or len(positions) != len(set(positions))
            or any(not group for group in scan.sources)
            or any(not 0 <= i < len(scan.pages) for i in positions)):
        raise ValueError("Invalid board version history.")
    fixed = _selection(scan, selected)
    events = changes(scan, check=check)
    weights = {t.after: t.rows().bit_count() for t in events.pairs}
    # Scores are ordered by retained changes, latest copies, lower
    # character cost and later positions. Fixed copies always cost zero.
    states = {(0, False): (0, 0, 0, 0)}
    for group in scan.sources:
        for pos in group:
            if check:
                check()
            weight = weights.get(pos, 0)
            latest = int(pos == group[-1])
            price = int(pos not in fixed)
            size = len(scan.pages[pos].page.text) if price else 0
            bit = 1 << pos if price else 0
            following: dict[tuple[int, bool], tuple[int, int, int, int]] = {}
            for (spent, previous), score in states.items():
                if price:
                    key = spent, False
                    if key not in following or following[key] < score:
                        following[key] = score
                hits, recent, cost, mask = score
                take = hits + (weight if previous else 0), recent + latest, cost - size, mask | bit
                key = spent + price, True
                if key not in following or following[key] < take:
                    following[key] = take
            states = following

    # At most k additions. A redundant copy with no benefit is never proposed.
    best = (-1, 0, 0, 0, 0)
    options = []
    for limit in range(len(positions) - len(fixed) + 1):
        if check:
            check()
        for last in (True, False):
            if (limit, last) in states:
                hits, recent, cost, mask = states[limit, last]
                best = max(best, (hits, recent, -limit, cost, mask))
        retained, current, _, size, bits = best
        added = tuple(i for i in positions if bits & (1 << i))
        options.append(Proposal(added, retained, current, -size))
    return Review(fixed, events, tuple(options))
