"""Subtotals with reversible row membership. No rounding, input editing or inferred identity."""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

from .measurements import parse
from .table_values import Profile, profile
from .tables import Table

ORDERS = ("First seen", "Most rows", "Largest sum", "Label order")


@dataclass(frozen=True, slots=True)
class Bucket:
    label: str = field(repr=False)
    members: tuple[int, ...]
    summary: Profile
    weight: Fraction | None


@dataclass(frozen=True, slots=True)
class Grouping:
    groups: tuple[Bucket, ...]
    summary: Profile
    nonempty: int


def group(table: Table, by: int, amount: int, rows: tuple[int, ...], order: str = ORDERS[0]) -> Grouping:
    """Keep blank group labels visible. Weight is available only for a nonnegative complete partition."""
    if not (0 <= by < table.width and 0 <= amount < table.width) or by == amount or order not in ORDERS:
        raise ValueError("Choose a group label and a different value column.")
    overall = profile(table, amount, rows)
    members: dict[str, list[int]] = {}
    for i in rows:
        members.setdefault(table.rows[i][by], []).append(i)
    total = overall.total
    if order == "Largest sum" and total is None:
        raise ValueError("Sorting by sum requires one complete additive column. Try Most rows.")
    shares = total and total.amount > 0 and parse(table.rows[overall.low][amount]).amount >= 0
    groups = []
    for label, group_rows in members.items():
        indices = tuple(group_rows)
        result = profile(table, amount, indices)
        ratio = Fraction(result.total.amount, total.amount) if shares else None
        groups.append(Bucket(label, indices, result, ratio))
    if order == "Largest sum":
        groups.sort(key=lambda x: x.summary.total.amount, reverse=True)
    elif order == "Most rows":
        groups.sort(key=lambda x: len(x.members), reverse=True)
    elif order == "Label order":
        groups.sort(key=lambda x: (not x.label, x.label.casefold()))
    return Grouping(tuple(groups), overall, len(members) - int("" in members))
