"""Stable tab arrangement, with an exact minimum number of single-tab moves.

An entry identifies one view by its position in the snapshot. Equal titles
and duplicate URLs never collapse two views into one. An empty position is
an immovable tab. No document content or browsing history is needed.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from enum import Enum

LIMIT = 500


class Order(str, Enum):
    SITE = "Group by site"
    BOARD = "Research board order"
    TITLE = "Title A–Z"
    RECENT = "Last used first"


@dataclass(frozen=True, slots=True)
class Tab:
    title: str
    site: str
    active_at: float
    card: int = 0
    overflow: bool = False


Slots = tuple[Tab | None, ...]
Move = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Preview:
    order: tuple[int, ...]
    moves: tuple[Move, ...]
    changed: int

    @property
    def undo(self) -> tuple[Move, ...]:
        return tuple((end, start) for start, end in reversed(self.moves))


def _keep(values: list[int]) -> set[int]:
    """Reconstruct a longest increasing subsequence with deterministic ties."""
    lengths: list[int] = []
    prior: dict[int, int | None] = {}
    for value in values:
        pos = bisect_left(lengths, value)
        prior[value] = lengths[pos - 1] if pos else None
        if pos < len(lengths):
            lengths[pos] = value
        else:
            lengths.append(value)
    result = set()
    if lengths:
        last: int | None = lengths[-1]
        while last is not None:
            result.add(last)
            last = prior[last]
    return result


def moves(order: tuple[int, ...], fixed: set[int]) -> tuple[Move, ...]:
    """Move each non-anchor exactly once. Never drag an excluded view.

    All views that stay undragged must have the same relative order both
    before and after. Requiring the fixed views in that subsequence splits
    the maximum-size problem into independent gaps. Insert the remaining
    views immediately before their right neighbour from right to left.
    """
    size = len(order)
    if (size > LIMIT or any(type(i) is not int for i in (*order, *fixed))
            or set(order) != set(range(size)) or not fixed.issubset(order)
            or any(order[i] != i for i in fixed)):
        raise ValueError("The arrangement must keep every tab and all held positions.")
    start = 0
    keep = fixed.copy()
    for stop in (*sorted(fixed), size):
        keep.update(_keep([v for v in order[start:stop] if start <= v < stop]))
        start = stop + 1
    actions = []
    work = list(range(size))
    for i in reversed(range(size)):
        original = order[i]
        if original not in keep:
            pos = work.index(original)
            work.pop(pos)
            target = work.index(order[i + 1]) if i < size - 1 else len(work)
            work.insert(target, original)
            actions.append((pos, target))
    if tuple(work) != order:
        raise ValueError("Could not safely plan this tab order.")
    return tuple(actions)


def arrange(slots: Slots, chosen: set[int], mode: Order) -> Preview:
    """Sort only checked positions, independently on either side of the session limit."""
    if (len(slots) > LIMIT or not isinstance(mode, Order)
            or any(type(i) is not int or not 0 <= i < len(slots) or slots[i] is None for i in chosen)):
        raise ValueError("Select available tabs in this window.")
    order = list(range(len(slots)))

    def rank(i: int, sites: dict[str, int]) -> str | float | int:
        tab = slots[i]
        assert tab
        if mode == Order.TITLE:
            return tab.title.casefold()
        if mode == Order.RECENT:
            return -tab.active_at
        if mode == Order.BOARD:
            return tab.card if tab.card else float("inf")
        return sites[tab.site]

    for overflow in (False, True):
        indices = [i for i, tab in enumerate(slots) if tab and i in chosen and tab.overflow == overflow]
        sites = dict.fromkeys(slots[i].site for i in indices)
        by_site = {site: index for index, site in enumerate(sites)}
        ordered = sorted(indices, key=lambda i, s=by_site: rank(i, s))
        for position, original in zip(indices, ordered, strict=True):
            order[position] = original
    changed = sum(i != v for i, v in enumerate(order))
    result = tuple(order)
    return Preview(result, moves(result, set(range(len(slots))) - chosen), changed)
