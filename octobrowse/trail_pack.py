"""Bounded selection of unmodified Saved Pages versions for a research transfer."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from .trails import Check, Trails

MAX_TRIALS = 30_000
MAX_STATES = 4_096


@dataclass(frozen=True, slots=True)
class Coverage:
    quotes: int
    located: int
    strongest: int
    copies: int
    characters: int

    @property
    def unresolved(self) -> int:
        return self.quotes - self.located


@dataclass(frozen=True, slots=True)
class Plan:
    selected: tuple[int, ...]
    last_matches: tuple[int, ...]
    greedy: tuple[int, ...]
    minimum: bool
    trials: int


def coverage(scan: Trails, selected: Iterable[int]) -> Coverage:
    """Measure only known matches on explicitly chosen source positions."""
    positions = set(selected)
    if not positions.issubset(scan.related):
        raise ValueError("Select only versions of sources on this board.")
    mask = sum(1 << i for i in positions)
    return Coverage(
        sum(bool(t.item.quote) for t in scan.tracks),
        sum(bool(t.matches & mask) for t in scan.tracks),
        sum(bool(t.strongest & mask) for t in scan.tracks),
        len(positions),
        sum(len(scan.pages[i].page.text) for i in positions),
    )


def _indices(bits: int) -> tuple[int, ...]:
    values = []
    while bits:
        bit = bits & -bits
        values.append(bit.bit_length() - 1)
        bits ^= bit
    return tuple(values)


def _group(
    requirements: set[int], lengths: dict[int, int], budget: int, check: Check | None,
) -> tuple[int, int, int, bool, int]:
    """Minimize copies, then characters, then prefer later logical positions.

    Each requirement is a set of interchangeable versions of one source.
    Transpose the sets for coverage operations. Start with two full-coverage
    answers, so exhaustion can never discard a quotation.
    """
    last = required = 0
    for bits in requirements:
        last |= 1 << (bits.bit_length() - 1)
        if bits.bit_count() == 1:
            required |= bits
    remaining = sorted(bits for bits in requirements if not bits & required)
    if not remaining:
        return required, last, required, True, 0
    targets: dict[int, int] = defaultdict(int)
    for row, bits in enumerate(remaining):
        if check and not row % 64:
            check()
        for i in _indices(bits):
            targets[i] |= 1 << row
    # Versions with identical coverage need only one representative.
    representatives: dict[int, int] = {}
    for i, mask in targets.items():
        old = representatives.get(mask)
        if old is None or (lengths[i], -i) < (lengths[old], -old):
            representatives[mask] = i
    goal = (1 << len(remaining)) - 1
    missing = goal
    greedy = 0
    while missing:
        if check:
            check()
        mask, i = min(representatives.items(), key=lambda x: (
            -(x[0] & missing).bit_count(), lengths[x[1]], -x[1],
        ))
        greedy |= 1 << i
        missing &= ~mask

    def cost(bits: int) -> tuple[int, int, int]:
        return bits.bit_count(), sum(lengths[i] for i in _indices(bits)), -bits

    # Compare both heuristics *without* the mandatory positions. They
    # have already satisfied a subset of requirements common to both.
    incumbent = min(cost(last & ~required), cost(greedy))
    trials = 0
    states = {0: (0, 0, 0)}
    done = True
    for mask, i in sorted(representatives.items(), key=lambda x: (-x[0].bit_count(), x[1])):
        if not done:
            break
        for have, (count, size, tie) in list(states.items()):
            if trials >= budget or len(states) >= MAX_STATES:
                done = False
                break
            if check and not trials % 128:
                check()
            trials += 1
            combined = have | mask
            if combined == have:
                continue
            candidate = count + 1, size + lengths[i], tie - (1 << i)
            if combined == goal:
                incumbent = min(incumbent, candidate)
            elif candidate[0] < incumbent[0] and (combined not in states or candidate < states[combined]):
                states[combined] = candidate
    return required | -incumbent[2], last, greedy | required, done, trials


def plan(scan: Trails, *, budget: int = MAX_TRIALS, check: Check | None = None) -> Plan:
    """Combine independent sources. No selected index can come from another source."""
    if not 0 <= budget <= MAX_TRIALS:
        raise ValueError("Invalid selection budget.")
    groups: dict[tuple[int, ...], set[int]] = defaultdict(set)
    for track in scan.tracks:
        if track.strongest:
            groups[track.positions].add(track.strongest)
    sizes = {i: len(p.page.text) for i, p in enumerate(scan.pages)}
    best = last = greedy = trials = 0
    proven = not scan.partial
    for masks in groups.values():
        if check:
            check()
        picked, recent, simple, complete, spent = _group(masks, sizes, budget - trials, check)
        best |= picked
        last |= recent
        greedy |= simple
        proven &= complete
        trials += spent
    if any(t.matches and not t.strongest & best for t in scan.tracks):
        raise ValueError("Selection did not preserve the strongest known matches.")
    return Plan(_indices(best), _indices(last), _indices(greedy), proven, trials)
