"""Deterministic coverage and the shared, label-free inputs to offline selector experiments."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .budget import MAX_INSPECTIONS
from .evidence import Graph
from .features import Row
from .sources import Kind, SourceType
from .tutorial import FOLLOW_UP

SIGNALS = (
    "bias", "rank", "lexical", "query_match", "new_terms", "new_document", "new_wording", "other_side",
    "first_disagreement", "figure", "date", "negation", "correction", "count_match", "date_match",
    "question", "primary_label", "secondary_label", "earlier_version", "duplicate", "already_seen",
    "attribution", "proximity", "direct_phrase", "new_site", "coverage_interaction",
)
DEFAULT_LIMIT = 4


class Policy(str, Enum):
    COVERAGE = "Coverage first"
    GREEDY = "Rank order"
    ORIGINAL = "Original"


@dataclass(frozen=True, slots=True)
class Trail:
    visited: tuple[int, ...] = ()
    limit: int = DEFAULT_LIMIT

    def __post_init__(self) -> None:
        if (type(self.limit) is not int or not 1 <= self.limit <= MAX_INSPECTIONS or len(self.visited) > self.limit
                or not isinstance(self.visited, tuple) or any(type(i) is not int or i < 0 for i in self.visited)
                or len(set(self.visited)) != len(self.visited)):
            raise ValueError("Invalid inspection budget or duplicate entry.")

    def visit(self, graph: Graph, index: int) -> Trail:
        if type(index) is not int or not 0 <= index < len(graph.rows):
            raise ValueError("Missing passage.")
        return Trail((*self.visited, index), self.limit)

    def undo(self) -> Trail:
        return Trail(self.visited[:-1], self.limit)


@dataclass(frozen=True, slots=True)
class Coverage:
    seen: tuple[str, ...] = field(repr=False)
    missing: tuple[str, ...] = field(repr=False)
    sources: int
    distinct: int
    counterpart: bool
    primary: bool


@dataclass(frozen=True, slots=True)
class Offer:
    index: int
    # Every selector can see these same quantities before spending one inspection.
    features: tuple[float, ...]
    reason: str


def coverage(graph: Graph, trail: Trail) -> Coverage:
    if any(index >= len(graph.rows) for index in trail.visited):
        raise ValueError("Inspection belongs to an unavailable graph.")
    visited = [graph.rows[i] for i in trail.visited]
    matches = {t for row in visited for t in row.matched}
    seen = tuple(t for t in graph.query_terms if t in matches)
    gaps = tuple(t for t in graph.query_terms if t not in matches)
    sources = len({r.part.source.identity for r in visited})
    groups = {graph.groups[i] for i in trail.visited}
    counterpart = any(graph.groups[j] not in groups for i in trail.visited for j in graph.conflict_links[i])
    primary = any(r.part.source.label == SourceType.PRIMARY for r in visited)
    return Coverage(seen, gaps, sources, len(groups), counterpart, primary)


def follow_up(graph: Graph, trail: Trail) -> str:
    summary = coverage(graph, trail)
    if not any(r.matched for r in graph.rows):
        return "Insufficient evidence. Add a source that addresses your question or use different search terms."
    keys = {(d.kind, d.key) for d in graph.timeline}
    lesson = {(Kind.EXAMPLE, "station"), (Kind.EXAMPLE, "journal"), (Kind.EXAMPLE, "relay")}
    if keys == lesson:
        return FOLLOW_UP
    if summary.counterpart:
        return "Inspect the other account. Check whether both passages refer to the same unit, time and population."
    if graph.differences:
        return "Compare the original figures or wording. Look for a correction, different scope or a newer version."
    if graph.repeated and len(graph.timeline) > 1 and summary.distinct < 2:
        return "Find an independently worded account. A reprint may repeat the same underlying observation."
    if summary.sources < 2:
        return "Check a second account or version. One passage alone cannot corroborate its own claim."
    if summary.missing:
        return "Which source addresses the remaining terms? Try synonyms or add an article you have checked."
    if not summary.primary:
        return "Check original records or methods. Label a primary source only if you know its role."
    return "Verify methods, scope and dates against the quoted originals. Term coverage cannot establish accuracy."


def offers(graph: Graph, ranked: tuple[Row, ...], trail: Trail) -> tuple[Offer, ...]:
    """The next decision sees no gold labels, future feedback, publisher trust or browsing events."""
    summary = coverage(graph, trail)
    order = {row.part.identifier: i for i, row in enumerate(ranked)}
    if len(ranked) != len(graph.rows) or set(order) != {r.part.identifier for r in graph.rows}:
        raise ValueError("Inspection and rank must address the same candidate set.")
    if len(trail.visited) >= trail.limit:
        return ()
    sources = {graph.rows[i].part.source.identity for i in trail.visited}
    sites = {graph.rows[i].part.source.url.split("/")[2] for i in trail.visited}
    groups = {graph.groups[i] for i in trail.visited}
    visited = set(trail.visited)
    remaining = set(summary.missing)
    options = []
    for index, row in enumerate(graph.rows):
        if index in visited:
            continue
        doc, f = row.part.source, row.features
        novel = graph.groups[index] not in groups
        new_doc = doc.identity not in sources
        new_site = doc.url.split("/")[2] not in sites
        other = novel and bool(visited & graph.conflict_links[index])
        linked = bool(graph.conflict_links[index])
        new = remaining.intersection(row.matched)
        delta = len(new) / max(1, len(graph.query_terms))
        rank = 1 / (1.0 + order[row.part.identifier] / 4)
        signals = (1.0, rank, row.simple, f[2], delta, new_doc, novel, other, linked and not other, f[15], f[16],
                   f[18], f[20], f[48], f[49], f[53], f[34], f[35], f[41], f[38], not novel,
                   f[19], f[5], f[4], new_site, novel * f[2])
        reasons = []
        if not novel:
            reasons.append("similar wording already inspected")
        if other:
            reasons.append("another side of a possible difference")
        elif linked:
            reasons.append("a detail differs elsewhere")
        if new:
            reasons.append(f"covers {len(new)} new question terms")
        if new_doc and trail.visited:
            reasons.append("a different document")
        if not reasons:
            reasons.append("next passage in rank order")
        options.append(Offer(index, tuple(map(float, signals)), " · ".join(reasons)))
    return tuple(options)


def priority(offer: Offer, policy: Policy) -> float:
    f = offer.features
    if policy == Policy.ORIGINAL:
        return -offer.index
    if policy == Policy.GREEDY:
        return f[1]
    if policy != Policy.COVERAGE:
        raise ValueError("Unknown selection policy.")
    return (0.34 * f[4] + 0.18 * f[2] + 0.20 * f[1] + 0.09 * f[3] + 0.08 * f[5] + 0.26 * f[7]
            + 0.08 * f[8] + 0.06 * f[12] + 0.04 * f[24] - 0.45 * f[20])


def suggest(graph: Graph, ranked: tuple[Row, ...], trail: Trail, policy: Policy = Policy.COVERAGE) -> Offer | None:
    eligible = [o for o in offers(graph, ranked, trail)
                if graph.rows[o.index].matched and (policy != Policy.COVERAGE or o.features[6])]
    return max(eligible, key=lambda o: priority(o, policy), default=None)
