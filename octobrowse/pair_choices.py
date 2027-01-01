"""Explain all optimal orders, with the same eligible pairs and manual constraints as Page Map."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Iterable
from dataclasses import dataclass
from math import prod
from typing import Literal

from .landmarks import Matches, Outline, Pair, align

Role = Literal["fixed", "every", "tie", "shorter", "blocked"]
Score = tuple[int, int]  # length, number of ways


@dataclass(frozen=True, slots=True)
class Choice:
    pair: Pair
    role: Role
    loss: int | None = 0  # length lost by requiring this pair, or None when incompatible


@dataclass(frozen=True, slots=True)
class Review:
    selected: Matches
    items: tuple[Choice, ...]
    orders: int

    def without_ties(self) -> Matches:
        """Keep the intersection of longest orders. Leave all omissions visible to the pause rule."""
        return Matches(tuple(c.pair for c in self.items if c.role in ("fixed", "every")), self.selected.manual,
                       tuple(c.pair for c in self.items if c.role not in ("fixed", "every")), self.selected.repeated)


def _best(a: Score, b: Score) -> Score:
    if a[0] == b[0]:
        return a[0], a[1] + b[1]
    return max(a, b)


def _lengths(values: list[int]) -> list[Score]:
    """Best increasing prefix ending at each row, in O(n log n) time and O(n) space."""
    ranks = {v: i + 1 for i, v in enumerate(sorted(values))}
    tree = [(0, 0)] * (len(values) + 1)
    result = []
    for v in values:
        # Fenwick tree over the right positions, queried strictly before this position.
        i = ranks[v] - 1
        best = (0, 1)
        while i:
            best = _best(best, tree[i])
            i -= i & -i
        score = best[0] + 1, best[1]
        result.append(score)
        i = ranks[v]
        while i < len(tree):
            tree[i] = _best(score, tree[i])
            i += i & -i
    return result


def _classify(candidates: list[Pair]) -> tuple[int, list[Choice]]:
    if not candidates:
        return 1, []
    ahead = _lengths([y for _, y in candidates])
    behind = _lengths([-y for _, y in reversed(candidates)])
    length = max(size for size, _ in ahead)
    ways = sum(count for size, count in ahead if size == length)
    items: list[Choice] = []
    for pair, (left, a), (right, b) in zip(candidates, ahead, reversed(behind), strict=True):
        # A longest order through this pair splits uniquely into its left and right parts.
        loss = length - (left + right - 1)
        role: Role = "shorter" if loss else "every" if a * b == ways else "tie"
        items.append(Choice(pair, role, loss))
    return ways, items


def review(left: Outline, right: Outline, manual: tuple[Pair, ...] = ()) -> Review:
    selected = align(left, right, manual)
    items = [Choice(p, "fixed") for p in selected.manual]
    # align already checked monotonicity. A pair must fall in the same open interval on both sides.
    x = [p[0] for p in selected.manual]
    y = [p[1] for p in selected.manual]
    sections: list[list[Pair]] = [[] for _ in range(len(x) + 1)]
    for a, b in sorted((set(selected.pairs) | set(selected.excluded)) - set(selected.manual)):
        i, j = bisect_left(x, a), bisect_left(y, b)
        if i != j or (i < len(x) and (x[i] == a or y[i] == b)):
            items.append(Choice((a, b), "blocked", None))
        else:
            sections[i].append((a, b))
    counts = []
    for candidates in sections:
        ways, choices = _classify(candidates)
        counts.append(ways)
        items.extend(choices)
    return Review(selected, tuple(sorted(items, key=lambda c: c.pair)), prod(counts))


def headings(outline: Outline) -> tuple[int | None, ...]:
    """Nearest preceding heading, for context only. Do not infer the topic of a paragraph."""
    index: int | None = None
    result = []
    for i, block in enumerate(outline.blocks):
        result.append(index)
        if block.level:
            index = i
    return tuple(result)


def different_headings(outlines: tuple[Outline, Outline], items: Iterable[Choice]) -> frozenset[Pair]:
    """Flag differing preceding text when both headings are known. Ignore heading-to-heading matches."""
    a, b = outlines
    x, y = headings(a), headings(b)
    first = {i: block.key() for i, block in enumerate(a.blocks) if block.level}
    second = {j: block.key() for j, block in enumerate(b.blocks) if block.level}
    return frozenset((i, j) for i, j in (c.pair for c in items)
                     if i not in first and j not in second and x[i] in first and y[j] in second
                     and first[x[i]] != second[y[j]])
