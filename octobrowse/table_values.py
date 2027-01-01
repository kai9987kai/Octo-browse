"""Search a frozen grid, summarize a selection and reconcile a change in a column sum."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from operator import eq, ge, gt, le, lt

from .measurements import Quantity, parse
from .table_match import EMPTY, LEFT, MATCHED, REPEATED, RIGHT, Join, Pair
from .tables import Table

COMPARE = {"Above": gt, "At least": ge, "Below": lt, "At most": le, "Same amount as": eq}
FILTERS = ("All cells", "Contains", "Blank", "Repeated", "Unique", "Readable amounts", *COMPARE)
ORDERS = ("Source order", "Ascending", "Descending")
NONADDITIVE = frozenset({"Clock", "Percentage", "Celsius", "Fahrenheit"})


def select(table: Table, column: int, query: str = "", mode: str = "All cells", *,
           order: str = "Source order") -> tuple[int, ...]:
    """Return data row numbers, never a renumbered citation."""
    if not 0 <= column < table.width or mode not in FILTERS or order not in ORDERS or len(query) > 256:
        raise ValueError("Choose a column, filter and order from the list.")
    values = [row[column] for row in table.rows]
    counts = Counter(values)
    needle = query.strip().casefold()
    target = parse(query.strip()) if mode in COMPARE else None
    if mode in COMPARE and target is None:
        raise ValueError("Enter one amount with its unit, such as 25 min or 10%.")
    amounts = [parse(v) for v in values]
    if target is not None and not any(q and q.kind == target.kind for q in amounts):
        raise ValueError("No comparable amounts in this column. Check the unit.")

    def include(i: int) -> bool:
        v, q = values[i], amounts[i]
        if target is not None:
            return bool(q and q.kind == target.kind and COMPARE[mode](q.amount, target.amount))
        if mode == "All cells":
            return not needle or any(needle in c.casefold() for c in table.rows[i])
        if needle not in v.casefold():
            return False
        if mode == "Contains":
            return True
        if mode == "Blank":
            return not v
        if mode == "Repeated":
            return bool(v) and counts[v] > 1
        if mode == "Unique":
            return bool(v) and counts[v] == 1
        return q is not None

    hits = [i for i in range(len(values)) if include(i)]
    if order == ORDERS[0]:
        return tuple(hits)
    reverse = order == ORDERS[2]
    kinds = {q.kind for i in hits if (q := amounts[i])}
    # Order a comparable series numerically. Mixed families get a literal sort.
    numeric = len(kinds) == 1 and all(not values[i] or amounts[i] is not None for i in hits)
    if numeric:
        ordered = sorted((i for i in hits if values[i]), key=lambda i: amounts[i].amount, reverse=reverse)
    else:
        ordered = sorted((i for i in hits if values[i]), key=lambda i: values[i].casefold(), reverse=reverse)
    return tuple(ordered + [i for i in hits if not values[i]])


@dataclass(frozen=True, slots=True)
class Profile:
    rows: int
    blanks: int
    different: int
    repeated: int
    spanned: int
    families: tuple[tuple[str, int], ...]
    low: int | None
    high: int | None
    total: Quantity | None


def profile(table: Table, column: int, rows: tuple[int, ...]) -> Profile:
    if (not 0 <= column < table.width or len(set(rows)) != len(rows)
            or any(not 0 <= i < len(table.rows) for i in rows)):
        raise ValueError("Choose distinct rows from the table.")
    values = [table.rows[i][column] for i in rows]
    counts = Counter(v for v in values if v)
    spanned = sum((c := table.cell(i, column)).down > 1 or c.across > 1 for i in rows)
    amounts = {i: q for i, v in zip(rows, values, strict=True) if (q := parse(v))}
    kinds = Counter(q.kind for q in amounts.values())
    low = high = total = None
    if len(kinds) == 1:
        low = min(amounts, key=lambda i: amounts[i].amount)
        high = max(amounts, key=lambda i: amounts[i].amount)
        kind = next(iter(kinds))
        if not spanned and len(amounts) == len(rows) and kind not in NONADDITIVE:
            total = Quantity(kind, sum(q.amount for q in amounts.values()))
    return Profile(len(rows), values.count(""), len(counts), sum(c for c in counts.values() if c > 1),
                   spanned, tuple(sorted(kinds.items())), low, high, total)


def independent(table: Table, index: int, column: int) -> str:
    cell = table.cell(index, column)
    if cell.down != 1 or cell.across != 1:
        raise ValueError("Choose unmerged amounts. A merged value could be counted more than once.")
    return cell.text


@dataclass(frozen=True, slots=True)
class Bridge:
    kind: str
    before: int
    after: int
    changes: tuple[int, ...]
    paired: int
    removed: int
    added: int

    def display(self, amount: int, *, signed: bool = True) -> str:
        return Quantity(self.kind, amount).display(difference=signed)

    def scenario(self, selected: frozenset[int]) -> int:
        """Sum A with just the selected changes applied, including additions and removals."""
        if any(type(i) is not int or not 0 <= i < len(self.changes) for i in selected):
            raise ValueError("Select changes in this comparison.")
        return self.before + sum(self.changes[i] for i in selected)


def reconcile(join: Join, pair: Pair) -> Bridge:
    """Sum every row of both tables once. Never treat a blank or bad reading as zero."""
    join.columns(pair)
    if join.counts[EMPTY] or join.counts[REPEATED]:
        raise ValueError("Resolve empty or repeated row keys before comparing totals.")
    kind = ""

    def value(table: Table, i: int | None, column: int) -> int:
        nonlocal kind
        if i is None:
            return 0  # Absent row, never a missing value.
        amount = parse(independent(table, i, column))
        if not amount or (kind and amount.kind != kind):
            raise ValueError("Every row needs a readable amount of the same kind on both sides.")
        if amount.kind in NONADDITIVE:
            raise ValueError("Clocks, percentages and temperatures are not added together.")
        kind = amount.kind
        return amount.amount

    totals: Counter[str] = Counter()
    changes = []
    before = after = 0
    for link in join.links:
        a = value(join.first, link.a, pair[0])
        b = value(join.second, link.b, pair[1])
        before += a
        after += b
        totals[link.state] += b - a
        changes.append(b - a)
    return Bridge(kind, before, after, tuple(changes), totals[MATCHED], totals[LEFT], totals[RIGHT])
