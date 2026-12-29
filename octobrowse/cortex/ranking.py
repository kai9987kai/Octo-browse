"""Research requests are scoped to one explicitly selected, immutable source set."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .budget import MAX_QUERY, Check, proceed
from .evidence import Graph, build_graph
from .features import Row, prepare
from .feedback import Adjustment, cue
from .model import Matrix, ModelError, utility
from .sources import Selection, check_plain, collect


class Order(str, Enum):
    ORIGINAL = "Original"
    SIMPLE = "Cortex"
    PICO = "PICO · experimental"


@dataclass(frozen=True, slots=True)
class Request:
    serial: int
    selection: Selection = field(repr=False)
    query: str = field(repr=False)
    order: Order = Order.ORIGINAL
    adjustment: Adjustment | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if (type(self.serial) is not int or self.serial < 0 or not isinstance(self.order, Order)
                or (self.adjustment is not None and not isinstance(self.adjustment, Adjustment))):
            raise ValueError("Invalid research request.")
        check_plain(self.query, MAX_QUERY)


@dataclass(frozen=True, slots=True)
class Result:
    request: Request = field(repr=False)
    original: tuple[Row, ...] = field(repr=False)
    ranked: tuple[Row, ...] = field(repr=False)
    scanned: int
    clipped: bool
    backend: str
    insufficient: bool
    graph: Graph = field(repr=False)
    scores: tuple[float, ...] = field(default=(), repr=False)
    static: tuple[Row, ...] = field(default=(), repr=False)

    def current(self, serial: int, selection: Selection) -> bool:
        return self.request.serial == serial and self.request.selection == selection

    def explanation(self, row: Row) -> str:
        rank = self.original.index(row) + 1
        if self.request.order == Order.ORIGINAL:
            return f"Original score {row.baseline}  ·  {row.reason}"
        factor = ""
        if self.request.adjustment and not self.insufficient:
            offset = self.request.adjustment.offset(row)
            if offset:
                factor = f"  ·  {cue(row).title} {offset:+.3f} by preference"
        if self.scores:
            return f"Original #{rank}  ·  PICO relevance {self.scores[rank - 1]:.2f}  ·  {row.reason}{factor}"
        return f"Original #{rank}  ·  {row.reason}{factor}"


def supported(rows: tuple[Row, ...]) -> bool:
    return any(r.matched and (r.features[2] >= 0.5 or r.features[4]) for r in rows)


def combined(row: Row, relevance: float) -> float:
    """One bounded adjustment. A policy cannot promote an unrelated passage over a match."""
    return 0.68 * row.simple + 0.32 * relevance * min(1.0, 2.0 * row.features[2])


def rerank(rows: tuple[Row, ...], logits: Matrix) -> tuple[tuple[Row, ...], tuple[float, ...]]:
    if len(rows) != len(logits):
        raise ModelError("Incomplete prediction.")
    scores = tuple(utility(values) for values in logits)
    indices = sorted(range(len(rows)), key=lambda i: -combined(rows[i], scores[i]))
    return tuple(rows[i] for i in indices), scores


def analyze(request: Request, check: Check = proceed) -> Result:
    pool, clipped = collect(request.selection, request.query, check)
    rows = prepare(request.query, pool, check)
    check()
    enough = supported(rows)
    ranked, backend = rows, "Original lexical order"
    scores: tuple[float, ...] = ()
    if request.order != Order.ORIGINAL:
        ranked, backend = tuple(sorted(rows, key=lambda r: -r.simple)), "Deterministic Cortex"
    if request.order == Order.PICO:
        if not enough:
            backend += " · PICO abstained"
        else:
            try:
                from .inference import NATIVE, predict

                prediction = predict(tuple(row.features for row in rows), check)
                ranked, scores = rerank(rows, prediction.logits)
                backend = NATIVE
            except (ModelError, ImportError, OSError):
                backend += " · PICO unavailable"
    check()
    static = ranked
    if request.adjustment and request.order != Order.ORIGINAL and enough and request.adjustment.state.count:
        values = {r.part.identifier: combined(r, scores[i]) if scores else r.simple for i, r in enumerate(rows)}
        ranked = request.adjustment.apply(static, lambda row: values[row.part.identifier])
        backend += f"   ·   {request.adjustment.rule.value}"
    graph = build_graph(request.query, rows, check, documents=request.selection.documents)
    return Result(request, rows, ranked, len(pool), clipped or any(p.source.clipped for p in pool),
                  backend, not enough, graph, scores, static)
