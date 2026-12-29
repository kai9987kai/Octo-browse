"""Optional, separate checks of two questions over exactly the current candidate set."""

from __future__ import annotations

from dataclasses import dataclass, field

from .cortex.budget import MAX_CANDIDATES, MAX_QUERY, MAX_TERMS, Check, proceed
from .cortex.inspection import Trail
from .cortex.ranking import Result, supported
from .cortex.sources import check_plain
from .cortex_serving import prepare, terms

_MARKS = "?？؟"


def questions(query: str) -> tuple[str, str]:
    """Show the exact split for confirmation. No rewriting or interpretation."""
    check_plain(query, MAX_QUERY)
    query = query.strip()
    if "||" in query:
        if query.count("||") != 1 or "|||" in query:
            raise ValueError("Use one divider between two questions.")
        a, b = query.split("||")
    else:
        marks = [i for i, ch in enumerate(query) if ch in _MARKS]
        if len(marks) != 2 or marks[1] != len(query) - 1:
            raise ValueError("Enter two questions, or put || between them.")
        a, b = query[:marks[0] + 1], query[marks[0] + 1:]
    a, b = a.strip(), b.strip()
    for part in (a, b):
        check_plain(part, MAX_QUERY)
    if not terms(a) or not terms(b) or len(set(terms(a)) | set(terms(b))) > MAX_TERMS:
        raise ValueError("Each question needs specific terms within the shared limit.")
    return a, b


@dataclass(frozen=True, slots=True)
class PairRequest:
    serial: int
    result: Result = field(repr=False)

    def __post_init__(self) -> None:
        if type(self.serial) is not int or self.result.request.serial != self.serial:
            raise ValueError("The original analysis changed.")


@dataclass(frozen=True, slots=True)
class Match:
    index: int
    rank: int
    hits: int
    total: int


@dataclass(frozen=True, slots=True)
class PairPlan:
    request: PairRequest = field(repr=False)
    a: tuple[Match, ...]
    b: tuple[Match, ...]

    def next_match(self, result: Result, trail: Trail) -> tuple[str, Match] | None:
        """Start with A on even steps and B on odd ones. Never fill a slot with a repeat."""
        graph = result.graph
        if self.request.result is not result or any(i >= len(graph.rows) for i in trail.visited):
            raise ValueError("These checks belong to a different result.")
        if len(trail.visited) >= trail.limit:
            return None
        seen = {graph.groups[i] for i in trail.visited}
        sides = (("A", self.a), ("B", self.b))
        for label, hits in (sides[::-1] if len(trail.visited) % 2 else sides):
            for match in hits:
                if graph.groups[match.index] not in seen:
                    return label, match
        return None


def plan_pair(task: PairRequest, check: Check = proceed) -> PairPlan:
    """Use the same lexical guard for each offered row, requiring two terms if available.

    This deterministic worker sees neither the broader source pool nor new content.
    It preserves the original graph, labels and ranks, including a joint abstention.
    """
    check()
    result = task.result
    a, b = questions(result.request.query)
    rows = result.graph.rows
    if not 0 < len(rows) <= MAX_CANDIDATES or rows != result.original:
        raise ValueError("Expected a current candidate set.")
    pool = tuple(row.part for row in rows)
    index = {p.identifier: i for i, p in enumerate(pool)}
    if len(index) != len(pool) or any(not result.request.selection.resolves(p) for p in pool):
        raise ValueError("The original citations changed.")

    def score(query: str) -> tuple[Match, ...]:
        check()
        total = len(terms(query))
        ranked = sorted(prepare(query, pool, check), key=lambda r: -r.simple)
        check()
        return tuple(Match(index[row.part.identifier], rank, len(row.matched), total)
                     for rank, row in enumerate(ranked, 1)
                     if len(row.matched) >= min(2, total) and supported((row,)))

    return PairPlan(task, score(a), score(b))
