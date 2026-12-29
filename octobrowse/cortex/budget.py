"""One set of bounds shared by source selection, workers and research tooling."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from threading import Event
from time import monotonic

MAX_DOCUMENTS = 12
MAX_TOTAL = 480_000
MAX_QUERY = 320
MAX_TERMS = 32
MAX_PASSAGE = 1_600
MAX_SCAN = 320
MAX_CANDIDATES = 64
MAX_PAIRS = 2_016
MAX_DOM_NODES = 16_000
MAX_INSPECTIONS = 12
MAX_RECEIPTS = 64
MAX_MODEL = 16_384
MAX_STATE = 2_048
Check = Callable[[], None]


class Cancelled(Exception):
    """A document changed, the task was replaced or its time budget expired."""


def proceed() -> None:
    """Default check for small, synchronous offline tests."""


@dataclass(frozen=True, slots=True)
class Budget:
    stop: Event
    deadline: float

    @classmethod
    def start(cls, seconds: float = 12.0) -> Budget:
        return cls(Event(), monotonic() + seconds)

    def check(self) -> None:
        if self.stop.is_set() or monotonic() >= self.deadline:
            raise Cancelled("Analysis stopped. Try fewer sources or a shorter question.")
