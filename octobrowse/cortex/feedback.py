"""Explicit feedback only. Receipts are short-lived, session-local and never serialized."""

from __future__ import annotations

import math
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from itertools import groupby
from time import monotonic

from .budget import MAX_RECEIPTS
from .features import Row
from .sources import Passage, Selection

LIMIT = 127
LIFETIME = 600
MAX_SCOPE = 2**63 - 1


class Cue(IntEnum):
    REVISION = 0
    QUOTATION = 1
    NUMBER = 2
    DATE = 3
    ATTRIBUTION = 4
    BRIEF = 5
    DETAILED = 6
    GENERAL = 7

    @property
    def title(self) -> str:
        return ("Corrections", "Direct quotes", "Figures", "Dated text", "Reported text", "Brief excerpts",
                "Detailed excerpts", "Other excerpts")[self.value]


class Rule(str, Enum):
    STATIC = "No adjustment"
    DECAY = "Simple decay"
    LANTERN = "LANTERN · experimental"


class Vote(IntEnum):
    HELPFUL = 1
    DISMISS = 0
    UNHELPFUL = -1


def cue(row: Row) -> Cue:
    f = row.features
    if f[20]:
        return Cue.REVISION
    if f[51]:
        return Cue.QUOTATION
    if f[16]:
        return Cue.DATE
    if f[15]:
        return Cue.NUMBER
    if f[19]:
        return Cue.ATTRIBUTION
    if f[11] < 0.23:
        return Cue.BRIEF
    if f[11] > 0.5:
        return Cue.DETAILED
    return Cue.GENERAL


def _mix(score: int, reward: int, rate: int) -> int:
    value = (128 - rate) * score + rate * LIMIT * reward
    rounded = (abs(value) + 64) // 128
    return max(-LIMIT, min(rounded if value >= 0 else -rounded, LIMIT))


def rate_index(score: int, slow: int, reward: int, lag: int) -> int:
    """Twelve cells. Destination ages are counted in accepted votes, never wall-clock habits."""
    agreement = int(score * reward > 0) + int(slow * reward > 0)
    return (6 if lag >= 4 else 0) + (3 if abs(score) >= 45 else 0) + agreement


@dataclass(frozen=True, slots=True)
class Record:
    simple: int = 0
    adaptive: int = 0
    slow: int = 0
    votes: int = 0

    def __post_init__(self) -> None:
        if (not all(type(x) is int and -LIMIT <= x <= LIMIT for x in (self.simple, self.adaptive, self.slow))
                or type(self.votes) is not int or not 0 <= self.votes <= 65535
                or (not self.votes and any((self.simple, self.adaptive, self.slow)))):
            raise ValueError("Invalid preference counter.")

    def update(self, vote: Vote, lag: int, *, rates: tuple[int, ...] | None = None) -> Record:
        if not isinstance(vote, Vote) or type(lag) is not int or lag < 0:
            raise ValueError("Invalid reward.")
        if vote == Vote.DISMISS:
            return self
        if rates is None:
            from .rates import RATES

            rates = RATES
        if len(rates) != 12 or not all(type(r) is int and 4 <= r <= 96 for r in rates):
            raise ValueError("Unsupported update rule.")
        idx = rate_index(self.adaptive, self.slow, vote.value, lag)
        return Record(_mix(self.simple, vote.value, 16), _mix(self.adaptive, vote.value, rates[idx]),
                      _mix(self.slow, vote.value, 8), min(65535, self.votes + 1))

    def value(self, rule: Rule) -> int:
        if rule == Rule.STATIC:
            return 0
        if rule == Rule.DECAY:
            return self.simple
        if rule == Rule.LANTERN:
            return self.adaptive
        raise ValueError("Unknown preference rule.")


@dataclass(frozen=True, slots=True)
class Preferences:
    counters: tuple[Record, ...] = field(default_factory=lambda: (Record(),) * len(Cue), repr=False)

    def __post_init__(self) -> None:
        if (not isinstance(self.counters, tuple) or len(self.counters) != len(Cue)
                or not all(isinstance(r, Record) for r in self.counters)):
            raise ValueError("Invalid preference dimensions.")

    def update(self, key: Cue, vote: Vote, lag: int) -> Preferences:
        if not isinstance(key, Cue):
            raise ValueError("Unknown preference bucket.")
        values = list(self.counters)
        values[key] = values[key].update(vote, lag)
        return Preferences(tuple(values))

    @property
    def count(self) -> int:
        return sum(r.votes for r in self.counters)


@dataclass(frozen=True, slots=True)
class Adjustment:
    state: Preferences = field(repr=False)
    rule: Rule

    def __post_init__(self) -> None:
        if not isinstance(self.rule, Rule) or not isinstance(self.state, Preferences):
            raise ValueError("Invalid personalization choice.")

    def offset(self, row: Row) -> float:
        if not row.matched or row.features[2] < 0.5:
            return 0.0
        return self.state.counters[cue(row)].value(self.rule) * (0.025 / LIMIT)

    def apply(self, rows: tuple[Row, ...], score: Callable[[Row], float]) -> tuple[Row, ...]:
        """Never cross an adjacent question-term boundary. Each adjustment is at most 0.025."""
        if self.rule == Rule.STATIC or not self.state.count:
            return rows
        changed: list[Row] = []
        for _, run in groupby(rows, key=lambda row: row.matched):
            changed.extend(sorted(run, key=lambda row: -(score(row) + self.offset(row))))
        return tuple(changed)


@dataclass(frozen=True, slots=True, repr=False)
class Receipt:
    token: str
    identifier: str
    identity: str
    generation: int
    serial: int
    scope: int
    born: float
    sequence: int
    key: Cue


@dataclass(frozen=True, slots=True)
class Reward:
    key: Cue
    vote: Vote
    lag: int


class ReceiptBook:
    """A finite, single-use capability for the exact suggestion shown to this window."""

    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        self.clock = clock
        self._entries: dict[str, Receipt] = {}
        self._spent: set[str] = set()
        self.sequence = 0

    def clear(self) -> None:
        self._entries.clear()
        self._spent.clear()
        self.sequence = 0

    def __len__(self) -> int:
        return len(self._entries)

    def issue(self, row: Row, serial: int, scope: int) -> Receipt | None:
        part = row.part
        if (type(serial) is not int or serial < 0 or type(scope) is not int or not 0 <= scope <= MAX_SCOPE
                or not row.matched):
            return None
        for receipt in self._entries.values():
            if (receipt.identifier, receipt.serial, receipt.scope) == (part.identifier, serial, scope):
                return None if receipt.token in self._spent else receipt
        if len(self._entries) >= MAX_RECEIPTS:
            return None
        receipt = Receipt(secrets.token_hex(12), part.identifier, part.source.identity, part.source.generation,
                          serial, scope, self.clock(), self.sequence, cue(row))
        self._entries[receipt.token] = receipt
        return receipt

    def redeem(self, token: str, vote: Vote, serial: int, scope: int, selection: Selection,
               displayed: Passage, *, enabled: bool, private: bool) -> Reward | None:
        if (enabled is not True or private is not False or not isinstance(vote, Vote)
                or type(token) is not str or len(token) != 24 or token in self._spent):
            return None
        receipt = self._entries.get(token)
        if (not receipt or receipt.serial != serial or receipt.scope != scope
                or receipt.identifier != displayed.identifier or receipt.generation != displayed.source.generation
                or receipt.identity != displayed.source.identity or not selection.resolves(displayed)):
            return None
        age = self.clock() - receipt.born
        if not math.isfinite(age) or not 0 <= age <= LIFETIME:
            return None
        self._spent.add(token)
        reward = Reward(receipt.key, vote, self.sequence - receipt.sequence)
        if vote != Vote.DISMISS:
            self.sequence += 1
        return reward
