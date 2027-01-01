"""Exact row keys and reviewable column pairing for two captured tables."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations

from .measurements import Quantity, difference, parse
from .tables import Table

Key = tuple[str, ...]
Pair = tuple[int, int]
Keys = tuple[Pair, ...]

MATCHED = "Paired"
LEFT = "Only A"
RIGHT = "Only B"
EMPTY = "Empty key"
REPEATED = "Repeated key"
SAME = "Same"
EQUAL = "Same amount"
CHANGED = "Changed"
REVIEW = "Check units"


def key_label(key: Key) -> str:
    """Keep simple labels readable. Escape literals that could impersonate another key."""
    if any(k == "(blank)" or k.startswith("[") or "·" in k for k in key):
        return json.dumps(key, ensure_ascii=False)
    return " · ".join(k or "(blank)" for k in key)


@dataclass(frozen=True, slots=True)
class Link:
    key: Key = field(repr=False)
    a: int | None
    b: int | None
    state: str
    counts: tuple[int, int]

    @property
    def label(self) -> str:
        return key_label(self.key)


@dataclass(frozen=True, slots=True)
class Join:
    first: Table = field(repr=False)
    second: Table = field(repr=False)
    keys: Keys
    links: tuple[Link, ...]

    @property
    def counts(self) -> Counter[str]:
        return Counter(link.state for link in self.links)

    def columns(self, pair: Pair) -> None:
        _validate(self.first, self.second, (pair,))
        if any(pair[0] == a or pair[1] == b for a, b in self.keys):
            raise ValueError("Choose a value column separate from the key on each side.")

    def values(self, pair: Pair) -> tuple[Change, ...]:
        self.columns(pair)
        return tuple(_compare(link, self.first.rows[link.a][pair[0]] if link.a is not None else None,
                              self.second.rows[link.b][pair[1]] if link.b is not None else None)
                     for link in self.links)


def _validate(a: Table, b: Table, keys: Keys) -> None:
    if not isinstance(keys, tuple) or not 1 <= len(keys) <= 3:
        raise ValueError("Choose one to three key fields.")
    for pair in keys:
        if (not isinstance(pair, tuple) or len(pair) != 2
                or any(type(c) is not int or not 0 <= c < t.width for c, t in zip(pair, (a, b), strict=True))):
            raise ValueError("Select a column in each table.")
    if any(len({p[i] for p in keys}) != len(keys) for i in range(2)):
        raise ValueError("Choose different key columns on each side.")


def _keys(table: Table, columns: tuple[int, ...]) -> tuple[Key, ...]:
    return tuple(tuple(row[col] for col in columns) for row in table.rows)


def align(first: Table, second: Table, keys: Keys) -> Join:
    """Full outer join preserving every occurrence. Empty and repeated groups never pair."""
    _validate(first, second, keys)
    left = _keys(first, tuple(p[0] for p in keys))
    right = _keys(second, tuple(p[1] for p in keys))
    a, b = Counter(left), Counter(right)
    positions = {k: j for j, k in enumerate(right) if b[k] == 1}
    used: set[int] = set()
    lines = []

    def status(key: Key) -> str:
        if not all(key):
            return EMPTY
        if a[key] > 1 or b[key] > 1:
            return REPEATED
        return MATCHED if a[key] and b[key] else LEFT if a[key] else RIGHT

    for i, key in enumerate(left):
        state = status(key)
        j = positions[key] if state == MATCHED else None
        if j is not None:
            used.add(j)
        lines.append(Link(key, i, j, state, (a[key], b[key])))
    for j, key in enumerate(right):
        if j not in used:
            lines.append(Link(key, None, j, status(key), (a[key], b[key])))
    return Join(first, second, keys, tuple(lines))


def common(first: Table, second: Table) -> Keys:
    """Suggest unambiguous, identical header paths. No positional rescue for unnamed columns."""
    a, b = (tuple(t.path(i) for i in range(t.width)) for t in (first, second))
    return tuple((i, b.index(path)) for i, path in enumerate(a)
                 if path and a.count(path) == b.count(path) == 1)


@dataclass(frozen=True, slots=True)
class Tip:
    columns: Keys
    paired: int
    unresolved: int


def suggestions(a: Table, b: Table) -> tuple[Tip, ...]:
    """Inspect at most 12 shared names, then pairs. Recommendations always require review."""
    pairs = common(a, b)[:12]
    if min(a.width, b.width) < 2 or not pairs:
        return ()
    results: list[Tip] = []
    singles, capacity = {}, {}
    left = {p: tuple(row[p[0]] for row in a.rows) for p in pairs}
    right = {p: tuple(row[p[1]] for row in b.rows) for p in pairs}

    def consider(cols: Keys, x: Counter, y: Counter, threshold: int) -> int:
        count = sum(1 for k, n in x.items() if n == 1 and y.get(k) == 1 and all(k))
        if count > threshold:
            issues = sum(n for k, n in x.items() if n > 1 or y.get(k, 0) > 1 or not all(k))
            issues += sum(n for k, n in y.items() if n > 1 or x.get(k, 0) > 1 or not all(k))
            results.append(Tip(cols, count, issues))
        return count

    for p in pairs:
        x, y = Counter(zip(left[p])), Counter(zip(right[p]))
        singles[p] = consider((p,), x, y, 0)
        # Adding a field can resolve duplicates but cannot recover an absent or blank key.
        capacity[p] = sum(min(n, y.get(k, 0)) for k, n in x.items() if k[0])
    if min(a.width, b.width) > 2:
        for p, q in combinations(pairs, 2):
            threshold = max(singles[p], singles[q])
            if min(capacity[p], capacity[q]) > threshold:
                consider((p, q), Counter(zip(left[p], left[q], strict=True)),
                         Counter(zip(right[p], right[q], strict=True)), threshold)
    return tuple(sorted(results, key=lambda t: (-t.paired, t.unresolved, len(t.columns), t.columns)))


@dataclass(frozen=True, slots=True)
class Change:
    link: Link
    before: str | None = field(repr=False)
    after: str | None = field(repr=False)
    state: str
    delta: Quantity | None


def _compare(link: Link, before: str | None, after: str | None) -> Change:
    if before is None or after is None:
        return Change(link, before, after, link.state, None)
    a, b = parse(before), parse(after)
    delta = difference(a, b)
    if before == after:
        state = SAME
    elif delta is not None:
        state = EQUAL if not delta.amount else CHANGED
    else:
        state = REVIEW if a is not None or b is not None else CHANGED
    return Change(link, before, after, state, delta)
