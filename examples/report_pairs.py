"""Compare the full rows behind one Table Reports finding without rereading any file."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from itertools import combinations

from examples.report_forms import EMPTY, Finding, Line, Source
from octobrowse.table_match import EQUAL, MATCHED, SAME, align, common

Origin = tuple[int, int]  # (edition, source row), both zero-based
Pair = tuple[Origin, Origin]


def choices(finding: Finding, reading: int, *, rates: bool) -> tuple[tuple[Pair, ...], int]:
    """Prefer the selected reading and its predecessor. Never select one of several duplicate rows."""
    if not 0 <= reading < len(finding.origins):
        return (), 0
    selected = finding.origins[reading]
    if rates:
        if len(selected) == 2 and selected[0][0] == 0 and selected[1][0] == 1:
            return ((selected[0], selected[1]),), 0
        return (), 0
    if len(selected) != 1:
        return (), 0
    positions = [location for group in finding.origins for location in group]
    counts = Counter(i for i, _ in positions)
    usable = sorted(p for p in positions if counts[p[0]] == 1)
    at = selected[0]
    if len(usable) < 2 or at not in usable:
        return (), 0
    pairs = tuple(combinations(usable, 2))
    i = usable.index(at)
    preferred = (usable[i - 1], at) if i else (at, usable[1])
    return pairs, pairs.index(preferred)


@dataclass(frozen=True, slots=True, repr=False)
class Field:
    name: str
    basis: str
    state: str
    a: str
    b: str
    delta: str
    address_a: str
    address_b: str

    @property
    def summary(self) -> Line:
        return self.name, self.basis, self.state, self.a, self.b, self.delta

    @property
    def attention(self) -> bool:
        return self.state not in (SAME, EQUAL)


def compare(sources: tuple[Source, ...], pair: Pair, *, rates: bool) -> tuple[Field, ...]:
    """Bind by explicit role first, then by unique full header path. Retain every unmatched column."""
    (i, r), (j, s) = pair
    if not 0 <= i < j < len(sources):
        raise ValueError("Pick two different editions in order.")
    a, b = sources[i], sources[j]
    roles = ("Key 1", "Key 2", "Key 3") + (("Count", "Total") if rates else ("Value",))
    for source, row in ((a, r), (b, s)):
        fields = [c for c in source.columns if c != EMPTY]
        if (not 0 <= row < len(source.table.rows) or len(source.columns) != len(roles)
                or source.columns[0] == EMPTY or EMPTY in source.columns[3:]
                or any(not 0 <= c < source.table.width for c in fields) or len(set(fields)) != len(fields)):
            raise ValueError("Inspect the original rows and field choices.")
    if any((x == EMPTY) != (y == EMPTY) for x, y in zip(a.columns, b.columns, strict=True)):
        raise ValueError("Check the key choices in both editions.")
    assigned = [(x, y, role) for x, y, role in zip(a.columns, b.columns, roles, strict=True) if x != EMPTY]
    keys = tuple((x, y) for x, y, role in assigned if role.startswith("Key "))
    joined = align(a.table, b.table, keys)
    link = next((item for item in joined.links if item.a == r and item.b == s and item.state == MATCHED), None)
    if link is None:
        raise ValueError("A complete, unique row key must match on both sides.")
    one = replace(joined, links=(link,))
    left, right = set(a.columns), set(b.columns)
    extra = [(x, y, "Heading") for x, y in common(a.table, b.table) if x not in left and y not in right]
    result = []
    for x, y, role in (*assigned, *extra):
        left.add(x)
        right.add(y)
        name = a.table.headings[x]
        if name != b.table.headings[y]:
            name += " → " + b.table.headings[y]
        state, delta = SAME, ""
        if (x, y) not in keys:
            change, = one.values((x, y))
            state = change.state
            if change.delta is not None:
                delta = change.delta.display(difference=True)
        result.append(Field(name, role, state, a.table.rows[r][x], b.table.rows[s][y], delta,
                            a.table.address(r, x), b.table.address(s, y)))
    for col, name in enumerate(a.table.headings):
        if col not in left:
            result.append(Field(name, "Unpaired", "Check A", a.table.rows[r][col], "", "",
                                a.table.address(r, col), ""))
    for col, name in enumerate(b.table.headings):
        if col not in right:
            result.append(Field(name, "Unpaired", "Check B", "", b.table.rows[s][col], "",
                                "", b.table.address(s, col)))
    return tuple(result)
