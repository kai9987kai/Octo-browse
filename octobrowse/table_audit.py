"""Field-wide differences after row matching. Never guess correspondence from column positions."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .table_match import CHANGED, EQUAL, MATCHED, REVIEW, SAME, Join, common


@dataclass(frozen=True, slots=True)
class Field:
    a: int | None
    b: int | None
    changed: int = 0
    units: int = 0
    equivalent: int = 0
    unchanged: int = 0

    @property
    def complete(self) -> bool:
        return self.a is not None and self.b is not None

    @property
    def compared(self) -> int:
        return self.changed + self.units + self.equivalent + self.unchanged


@dataclass(frozen=True, slots=True)
class Audit:
    fields: tuple[Field, ...]
    matches: int
    reviewed: int
    differences: int
    affected: int


def audit(join: Join) -> Audit:
    """Count only directly comparable row pairs. Show unpaired fields separately."""
    left = tuple(c for c in range(join.first.width) if all(k[0] != c for k in join.keys))
    right = tuple(c for c in range(join.second.width) if all(k[1] != c for k in join.keys))
    shared = {i: j for i, j in common(join.first, join.second) if i in left and j in right}
    fields = []
    affected = set()
    for i, j in shared.items():
        changes = join.values((i, j))
        counts = Counter(v.state for v in changes)
        fields.append(Field(i, j, counts[CHANGED], counts[REVIEW], counts[EQUAL], counts[SAME]))
        affected.update(v.link.a for v in changes if v.state in (CHANGED, REVIEW))
    fields.sort(key=lambda f: (f.changed + f.units, f.equivalent), reverse=True)
    fields.extend(Field(i, None) for i in left if i not in shared)
    fields.extend(Field(None, j) for j in right if j not in shared.values())
    return Audit(tuple(fields), join.counts[MATCHED], sum(f.units for f in fields),
                 sum(f.changed for f in fields), len(affected))
