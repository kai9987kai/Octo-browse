"""In-memory reading positions. No browser, storage, URL or scripting authority."""

from __future__ import annotations

import math
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from .cortex.sources import check_plain
from .readability import MAX_READABLE_CHARS

MAX_BLOCKS = 800
MAX_BLOCK_CHARS = 4096
MAX_MANUAL = 32
MAX_POSITION = 1_000_000_000
READ_LINE = 0.18
Pair = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Block:
    text: str
    level: int = 0

    def __post_init__(self) -> None:
        check_plain(self.text, MAX_BLOCK_CHARS)
        if type(self.level) is not int or not 0 <= self.level <= 6:
            raise ValueError("Invalid heading level.")

    def key(self) -> str:
        """Leave case, punctuation, digits and diacritics intact."""
        return unicodedata.normalize("NFC", " ".join(self.text.split()))

    def distinctive(self) -> bool:
        needed = 4 if self.level else 12
        letter = False
        for c in self.text:
            if c.isalnum():
                needed -= 1
                letter = letter or c.isalpha()
                if letter and needed <= 0:
                    return True
        return False


@dataclass(frozen=True, slots=True)
class Outline:
    blocks: tuple[Block, ...]
    limited: bool = False

    def __post_init__(self) -> None:
        if (not isinstance(self.blocks, tuple) or not 0 < len(self.blocks) <= MAX_BLOCKS
                or not all(isinstance(b, Block) for b in self.blocks) or type(self.limited) is not bool
                or sum(len(b.text) for b in self.blocks) > MAX_READABLE_CHARS):
            raise ValueError("No usable outline within the page limits.")

    def find(self, query: str, *, headings: bool = False) -> tuple[int, ...]:
        tokens = unicodedata.normalize("NFC", query[:180]).casefold().split()
        found = []
        for i, block in enumerate(self.blocks):
            if headings and not block.level:
                continue
            if tokens:
                key = block.key().casefold()
                if not all(t in key for t in tokens):
                    continue
            found.append(i)
        return tuple(found)


@dataclass(frozen=True, slots=True)
class Matches:
    """A one-to-one, increasing spine for scrolling. Other matches remain available for inspection."""

    pairs: tuple[Pair, ...]
    manual: tuple[Pair, ...]
    excluded: tuple[Pair, ...]
    repeated: int

    def other(self, side: int, row: int) -> int | None:
        return next((pair[1 - side] for pair in self.pairs if pair[side] == row), None)


def _increasing(pairs: list[Pair]) -> tuple[Pair, ...]:
    """Longest increasing sequence of right indices in left order, with predecessors."""
    ends: list[int] = []
    indices: list[int] = []
    parent = []
    for i, (_, right) in enumerate(pairs):
        k = bisect_left(ends, right)
        parent.append(indices[k - 1] if k else -1)
        if k == len(ends):
            ends.append(right)
            indices.append(i)
        else:
            ends[k], indices[k] = right, i
    i = indices[-1] if indices else -1
    chain = []
    while i >= 0:
        chain.append(pairs[i])
        i = parent[i]
    return tuple(reversed(chain))


def align(left: Outline, right: Outline, manual: tuple[Pair, ...] = (), *, automatic: bool = True) -> Matches:
    """Keep all user ties and maximize exact unique matches in each remaining interval."""
    if not isinstance(manual, tuple) or len(manual) > MAX_MANUAL:
        raise ValueError(f"Choose up to {MAX_MANUAL} manual pairs.")
    for pair in manual:
        if (not isinstance(pair, tuple) or len(pair) != 2 or any(type(x) is not int for x in pair)
                or not 0 <= pair[0] < len(left.blocks) or not 0 <= pair[1] < len(right.blocks)):
            raise ValueError("Choose one passage in each page.")
    fixed = tuple(sorted(manual))
    ends = (*fixed, (len(left.blocks), len(right.blocks)))
    if any(i >= x or j >= y for (i, j), (x, y) in zip(fixed, ends[1:], strict=True)):
        raise ValueError("Manual pairs must follow the same order on both pages. Undo the last pair or choose another.")

    if left.limited or right.limited or automatic is not True:
        # A later occurrence may be beyond the scan boundary.
        return Matches(fixed, fixed, (), 0)
    a = [b.key() for b in left.blocks]
    b = [b.key() for b in right.blocks]
    first, second = Counter(a), Counter(b)
    repeated = sum(first[k] > 1 or second[k] > 1 for k in first.keys() & second.keys())
    columns = {key: j for j, key in enumerate(b) if second[key] == 1 and right.blocks[j].distinctive()}
    candidates = [
        (i, columns[key]) for i, key in enumerate(a)
        if key in columns and first[key] == 1 and left.blocks[i].distinctive()
        and bool(left.blocks[i].level) == bool(right.blocks[columns[key]].level)
    ]
    pairs = []
    start = prev = -1
    for x, y in ends:
        pairs.extend(_increasing([(i, j) for i, j in candidates if start < i < x and prev < j < y]))
        if x < len(a):
            pairs.append((x, y))
        start, prev = x, y
    used = set(pairs)
    return Matches(tuple(pairs), fixed, tuple(p for p in candidates if p not in used), repeated)


def coordinate(value: object) -> float:
    if type(value) not in (float, int) or not -MAX_POSITION <= value <= MAX_POSITION:
        raise ValueError("Invalid page position.")
    return float(value)


@dataclass(frozen=True, slots=True)
class Layout:
    """Positions in root CSS pixels. Multi-column pages may have non-increasing positions."""

    viewport: float
    extent: float
    tops: tuple[float, ...]

    def __post_init__(self) -> None:
        if (coordinate(self.viewport) <= 0 or coordinate(self.extent) < 0
                or not isinstance(self.tops, tuple) or not 0 < len(self.tops) <= MAX_BLOCKS):
            raise ValueError("Invalid page dimensions.")
        for value in self.tops:
            coordinate(value)

    def target(self, row: int) -> float:
        return max(0.0, min(self.extent, self.tops[row] - self.viewport * READ_LINE))

    def current(self, top: float) -> int:
        y = coordinate(top) + self.viewport * READ_LINE + 1.0
        earlier = [(value, i) for i, value in enumerate(self.tops) if value <= y]
        return max(earlier)[1] if earlier else self.tops.index(min(self.tops))


@dataclass(frozen=True, slots=True)
class Path:
    """Invertible piecewise-linear warp. Only interior, reachable landmarks count."""

    left: tuple[float, ...]
    right: tuple[float, ...]
    anchors: tuple[Pair, ...]

    def __post_init__(self) -> None:
        if (len(self.left) != len(self.right) or len(self.left) != len(self.anchors) + 2
                or len(self.anchors) < 2 or any(seq[0] != 0 or not all(
                    math.isfinite(seq[i]) and seq[i - 1] < seq[i] <= MAX_POSITION for i in range(1, len(seq))
                ) for seq in (self.left, self.right))):
            raise ValueError("Reading points need two distinct positions in increasing order.")

    def project(self, top: float, *, reverse: bool = False) -> float:
        a, b = (self.right, self.left) if reverse else (self.left, self.right)
        y = min(a[-1], max(0.0, coordinate(top)))
        i = min(len(a) - 1, bisect_right(a, y))
        return b[i - 1] + (b[i] - b[i - 1]) * ((y - a[i - 1]) / (a[i] - a[i - 1]))

    def uncertain(self, top: float, excluded: tuple[Pair, ...], *, reverse: bool = False) -> bool:
        """Flag gaps with reordered content, unmatched edges or sharply different spans."""
        a, b = (self.right, self.left) if reverse else (self.left, self.right)
        i = min(len(a) - 1, bisect_right(a, coordinate(top), lo=1))
        if min(abs(top - a[i - 1]), abs(top - a[i])) <= 2:
            return False
        if i == 1 or i == len(a) - 1:
            return True
        x, y = a[i] - a[i - 1], b[i] - b[i - 1]
        if max(x, y) > 2 * min(x, y):
            return True
        low, high = self.anchors[i - 2], self.anchors[i - 1]
        if high[0] - low[0] != high[1] - low[1]:
            return True
        return any(low[0] < u < high[0] or low[1] < v < high[1] for u, v in excluded)


def fit(first: Layout, second: Layout, pairs: Iterable[Pair]) -> Path | None:
    """Drop unreachable edges. Decline ambiguous multi-column arrangements instead of guessing."""
    a, b, used = [0.0], [0.0], []
    for i, j in pairs:
        if not 0 <= i < len(first.tops) or not 0 <= j < len(second.tops):
            raise ValueError("The layout changed.")
        x, y = first.target(i), second.target(j)
        if not (0 < x < first.extent and 0 < y < second.extent):
            continue
        if x <= a[-1] or y <= b[-1]:
            return None
        a.append(x)
        b.append(y)
        used.append((i, j))
    if len(used) < 2:
        return None
    return Path((*a, first.extent), (*b, second.extent), tuple(used))
