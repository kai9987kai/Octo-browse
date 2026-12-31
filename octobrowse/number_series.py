"""A shared table and chart model for the desktop, offline reports and command line."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .measurements import Quantity, difference
from .number_trails import Collection, Reading, Trail, Transition


@dataclass(frozen=True, slots=True)
class Row:
    trail: Trail
    index: int
    number: int

    @property
    def reading(self) -> Reading:
        return self.trail.readings[self.index]

    @property
    def compared(self) -> Transition:
        return self.trail.at(self.index)

    def limit_status(self, limit: Quantity | None) -> str:
        if limit is None:
            return ""
        delta = difference(limit, self.reading.value)
        if delta is None:
            return "—"
        if delta.amount == 0:
            return "At limit"
        return "Above" if delta.amount > 0 else "Below"


@dataclass(frozen=True, slots=True)
class Plot:
    """Heights in thousandths from the top, never used for decisions or calculations."""

    low: Quantity
    high: Quantity
    values: tuple[int | None, ...]
    limit: int | None


@dataclass(frozen=True, slots=True)
class Series:
    label: str
    rows: tuple[Row, ...]
    latest: bool
    limit: Quantity | None = None

    @classmethod
    def select(cls, data: Collection, source: Trail | None, limit: Quantity | None = None) -> Series:
        if source is None:
            rows = tuple(Row(t, len(t.readings) - 1, n) for n, t in enumerate(data.sources, 1))
        else:
            if source not in data.sources:
                raise ValueError("Choose a source from this search.")
            rows = tuple(Row(source, i, 1) for i in range(len(source.readings)))
        if not rows:
            raise ValueError("No saved editions for this selection.")
        return cls(data.label, rows, source is None, limit)

    def heading(self, row: Row) -> str:
        version = f"v{row.index + 1}"
        return f"Source {row.number} · {version}" if self.latest else version

    def crossings(self) -> tuple[int, ...]:
        if self.limit is None or self.latest:
            return ()
        return self.rows[0].trail.crossings(self.limit)

    def plot(self, kind: str = "") -> Plot | None:
        """Plot one dimension at a time. Gaps include missing, ambiguous and incompatible readings."""
        values = [row.reading.value for row in self.rows]
        counts = Counter(q.kind for q in values if q)
        if not counts:
            return None
        if kind not in counts:
            kind = self.limit.kind if self.limit and self.limit.kind in counts else counts.most_common(1)[0][0]
        points = [q.amount for q in values if q and q.kind == kind]
        limit = self.limit if self.limit and self.limit.kind == kind else None
        if limit:
            points.append(limit.amount)
        low, high = min(points), max(points)

        def y(q: Quantity | None) -> int | None:
            if not q or q.kind != kind:
                return None
            return (high - q.amount) * 1000 // (high - low) if high != low else 500

        return Plot(Quantity(kind, low), Quantity(kind, high), tuple(y(q) for q in values), y(limit))
