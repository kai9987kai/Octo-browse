"""Decompose two aggregate rates with exact group weights and no causal assumptions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from .table_match import MATCHED, Join, Pair
from .table_values import independent
from .tables import Table


def percent(f: Fraction, *, points: bool = False) -> str:
    """Round once, at the display boundary. Don't hide tiny nonzero differences."""
    magnitude = abs(f) * 10_000
    hundredths = round(magnitude)
    sign = "−" if f < 0 else "+" if f and points else ""
    number = ("<0.01" if not hundredths and f else
              f"{hundredths // 100}.{hundredths % 100:02d}".rstrip("0").rstrip("."))
    return sign + number + (" pp" if points else "%")


@dataclass(frozen=True, slots=True)
class Count:
    hits: int
    total: int

    def __post_init__(self):
        if (type(self.hits) is not int or type(self.total) is not int
                or self.total <= 0 or not 0 <= self.hits <= self.total):
            raise ValueError("Each group needs a positive total and a count between zero and that total.")

    @property
    def rate(self) -> Fraction:
        return Fraction(self.hits, self.total)


@dataclass(frozen=True, slots=True)
class Group:
    a: Count
    b: Count
    weight_a: Fraction
    weight_b: Fraction

    @property
    def change(self) -> Fraction:
        return self.b.rate - self.a.rate

    @property
    def within(self) -> Fraction:
        return (self.weight_a + self.weight_b) * self.change / 2

    @property
    def mix(self) -> Fraction:
        return (self.weight_b - self.weight_a) * (self.a.rate + self.b.rate) / 2


@dataclass(frozen=True, slots=True)
class Breakdown:
    a: Count
    b: Count
    groups: tuple[Group, ...]
    within: Fraction
    mix: Fraction
    b_at_a: Fraction
    a_at_b: Fraction

    @property
    def reversal(self) -> bool:
        """Strict reversal only. No label for ties or groups moving in opposite directions."""
        return bool(self.groups) and all(g.change * (self.b.rate - self.a.rate) < 0 for g in self.groups)

    def standardize(self, amount_b: Fraction) -> tuple[Fraction, Fraction]:
        """Apply the same mixture of A and B group weights to both sets of rates."""
        if not isinstance(amount_b, Fraction) or not 0 <= amount_b <= 1:
            raise ValueError("Choose a mixture between the original A and B weights.")
        first = (1 - amount_b) * self.a.rate + amount_b * self.a_at_b
        second = (1 - amount_b) * self.b_at_a + amount_b * self.b.rate
        return first, second

    @property
    def tie(self) -> Fraction | None:
        """A unique tie on the shared-weight slider, including an endpoint."""
        left = self.b_at_a - self.a.rate
        right = self.b.rate - self.a_at_b
        return None if left == right or left * right > 0 else left / (left - right)


def _read(table: Table, row: int, hit: int, total: int) -> Count:
    values = (independent(table, row, hit), independent(table, row, total))
    if any(not re.fullmatch(r"[0-9]{1,12}", s) for s in values):
        raise ValueError("Choose two columns of whole counts, without units, separators or percentages.")
    return Count(*(int(s) for s in values))


def _combine(counts: list[Count]) -> Count:
    return Count(sum(c.hits for c in counts), sum(c.total for c in counts))


def compare_rates(join: Join, hits: Pair, totals: Pair) -> Breakdown:
    """Split the difference symmetrically using the mean weights and mean rates."""
    join.columns(hits)
    join.columns(totals)
    if hits[0] == totals[0] or hits[1] == totals[1]:
        raise ValueError("Choose a separate column for the total in each table.")
    if len(join.links) < 2 or any(link.state != MATCHED for link in join.links):
        raise ValueError("Match at least two groups, exactly once in each table. Check the keys and missing rows.")
    first = []
    second = []
    for link in join.links:
        if link.a is None or link.b is None:
            raise ValueError("A group has no counterpart.")
        first.append(_read(join.first, link.a, hits[0], totals[0]))
        second.append(_read(join.second, link.b, hits[1], totals[1]))
    a, b = _combine(first), _combine(second)
    groups = tuple(Group(c, d, Fraction(c.total, a.total), Fraction(d.total, b.total))
                   for c, d in zip(first, second, strict=True))
    within = sum((g.within for g in groups), Fraction())
    mix = sum((g.mix for g in groups), Fraction())
    b_at_a = sum((g.weight_a * g.b.rate for g in groups), Fraction())
    a_at_b = sum((g.weight_b * g.a.rate for g in groups), Fraction())
    return Breakdown(a, b, groups, within, mix, b_at_a, a_at_b)
