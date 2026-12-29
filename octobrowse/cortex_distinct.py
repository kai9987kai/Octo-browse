"""Inspect the highest ranked match from a wording group the reader has not visited."""

from __future__ import annotations

from dataclasses import dataclass

from .cortex.inspection import Offer, Policy, Trail, offers, priority
from .cortex.ranking import Result


@dataclass(frozen=True, slots=True)
class GroupedMatch:
    inspected: int
    other: int
    rank: int


@dataclass(frozen=True, slots=True)
class DistinctPlan:
    offer: Offer | None = None
    rank: int = 0
    grouped: tuple[GroupedMatch, ...] = ()


def distinct_rank(result: Result, trail: Trail) -> DistinctPlan:
    """Follow the selected order. Never infer authorship or filter the original results.

    Positions in the returned plan refer only to this result's graph.
    No model call or text retention is needed. Repeated matches remain
    reviewable even when the inspection budget has been reached.
    """
    if result.insufficient:
        return DistinctPlan()
    graph = result.graph
    available = offers(graph, result.ranked, trail)
    visited = set(trail.visited)
    first = {graph.groups[i]: i for i in reversed(trail.visited)}
    eligible = (o for o in available if graph.rows[o.index].matched and graph.groups[o.index] not in first)
    choice = max(eligible, key=lambda o: priority(o, Policy.GREEDY), default=None)
    indices = {row.part.identifier: i for i, row in enumerate(graph.rows)}
    grouped = []
    position = 0
    for rank, row in enumerate(result.ranked, 1):
        i = indices[row.part.identifier]
        if choice and i == choice.index:
            position = rank
        group = graph.groups[i]
        if row.matched and group in first and i not in visited:
            grouped.append(GroupedMatch(first[group], i, rank))
    return DistinctPlan(choice, position, tuple(grouped))
