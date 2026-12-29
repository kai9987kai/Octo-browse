"""Compare positions within a single immutable analysis. No second source scan."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .cortex.budget import MAX_CANDIDATES, Check, proceed
from .cortex.features import Row
from .cortex.model import ModelError
from .cortex.ranking import Order, Result, rerank, supported


class PolicyStatus(Enum):
    OPTIONAL = "Include the experimental policy to see its positions."
    DECLINED = "Insufficient evidence. The policy abstained."
    UNAVAILABLE = "PICO unavailable. Cortex is the deterministic fallback."
    READY = "PICO is experimental. Ranks do not verify a claim."


@dataclass(frozen=True, slots=True)
class Comparison:
    result: Result = field(repr=False)
    include_pico: bool = False

    def __post_init__(self) -> None:
        if type(self.include_pico) is not bool:
            raise ValueError("Choose whether to include PICO.")

    @property
    def serial(self) -> int:
        return self.result.request.serial


@dataclass(frozen=True, slots=True)
class Positions:
    """One-based positions, indexed by Original row. No document or user text."""

    shown: tuple[int, ...]
    cortex: tuple[int, ...]
    pico: tuple[int, ...]
    status: PolicyStatus

    def __post_init__(self) -> None:
        if (not isinstance(self.shown, tuple) or not 1 <= len(self.shown) <= MAX_CANDIDATES
                or not isinstance(self.status, PolicyStatus) or not isinstance(self.pico, tuple)
                or bool(self.pico) != (self.status == PolicyStatus.READY)):
            raise ValueError("Incomplete comparison positions.")
        expected = list(range(1, len(self.shown) + 1))
        for order in ((self.shown, self.cortex, self.pico) if self.pico else (self.shown, self.cortex)):
            if (not isinstance(order, tuple) or len(order) != len(expected)
                    or any(type(i) is not int for i in order) or sorted(order) != expected):
                raise ValueError("Positions must be complete and unique.")


def compare(task: Comparison, check: Check = proceed) -> Positions:
    """Re-use static scores. Infer only if requested and a usable PICO order is absent."""
    check()
    result = task.result
    rows = result.original
    if not 1 <= len(rows) <= MAX_CANDIDATES or rows != result.graph.rows:
        raise ValueError("The analysis has changed.")
    by_id = {r.part.identifier: i for i, r in enumerate(rows)}
    if len(by_id) != len(rows) or result.insufficient == supported(rows):
        raise ValueError("Inconsistent analysis.")
    for row in rows:
        check()
        if not result.request.selection.resolves(row.part):
            raise ValueError("The original citations changed.")

    def positions(order: tuple[Row, ...]) -> tuple[int, ...]:
        indices = [0] * len(rows)
        if len(order) != len(rows):
            raise ValueError("Incomplete ordering.")
        for rank, row in enumerate(order, 1):
            i = by_id.get(row.part.identifier)
            if i is None or rows[i] is not row or indices[i]:
                raise ValueError("A passage has changed.")
            indices[i] = rank
        return tuple(indices)

    shown = positions(result.ranked)
    cortex = positions(tuple(sorted(rows, key=lambda r: -r.simple)))
    pico: tuple[int, ...] = ()
    status = PolicyStatus.OPTIONAL
    if result.insufficient:
        status = PolicyStatus.DECLINED
    elif result.scores:
        if result.request.order != Order.PICO or len(result.scores) != len(rows):
            raise ValueError("Incomplete policy result.")
        pico = positions(result.static)
        status = PolicyStatus.READY
    elif task.include_pico:
        try:
            from .cortex.inference import predict

            predictions = predict(tuple(r.features for r in rows), check)
            pico = positions(rerank(rows, predictions.logits)[0])
            status = PolicyStatus.READY
        except (ModelError, ImportError, OSError):
            status = PolicyStatus.UNAVAILABLE
    elif result.request.order == Order.PICO:
        status = PolicyStatus.UNAVAILABLE
    check()
    return Positions(shown, cortex, pico, status)
