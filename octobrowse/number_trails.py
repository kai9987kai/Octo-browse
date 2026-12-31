"""Compare values in consecutive saved editions, preserving ambiguity and missing data."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from .measurements import Field, Quantity, difference, fields, key, label_text
from .phrase_match import Check
from .phrase_timeline import Edition, checked_copies
from .saved_pages import SavedPage, source_key

MAX_LABELS = 160
MAX_SAMPLES = 12


@dataclass(frozen=True, slots=True)
class Label:
    name: str
    editions: int
    sources: int
    occurrences: int
    clear: int
    comparisons: int
    equivalent: int
    changes: int


@dataclass(frozen=True, slots=True)
class Catalog:
    labels: tuple[Label, ...]
    scanned: int
    limited: bool


def discover(copies: Iterable[SavedPage], *, check: Check | None = None) -> Catalog:
    """Count real changes in one pass. Retain the last clear fields per source, never their context."""
    labels: dict[str, str] = {}
    pages: Counter[str] = Counter()
    sources: dict[str, set[str]] = {}
    counts: Counter[str] = Counter()
    clear: Counter[str] = Counter()
    comparisons: Counter[str] = Counter()
    equivalent: Counter[str] = Counter()
    changes: Counter[str] = Counter()
    previous: dict[str, dict[str, tuple[Quantity, str]]] = {}
    limited = False
    scanned = 0
    for copy in checked_copies(copies, check):
        scanned += 1
        source = source_key(copy.page.url)
        seen: set[str] = set()
        recognized: set[str] = set()
        current: dict[str, tuple[Quantity, str]] = {}
        for field in fields(copy.page.text, check=check):
            name = key(field.name)
            repeated = name in seen
            seen.add(name)
            if repeated:
                current.pop(name, None)
            if field.quantity is None:
                continue
            if name not in labels:
                if len(labels) == MAX_LABELS:
                    limited = True
                    continue
                labels[name] = field.name
                sources[name] = set()
            counts[name] += 1
            recognized.add(name)
            if not repeated:
                current[name] = (field.quantity, field.raw)
        for name in recognized:
            pages[name] += 1
            sources[name].add(source)
        earlier = previous.get(source, {})
        for name, (value, raw) in current.items():
            clear[name] += 1
            if name in earlier and earlier[name][0].kind == value.kind:
                comparisons[name] += 1
                if earlier[name][0] != value:
                    changes[name] += 1
                elif earlier[name][1] != raw:
                    equivalent[name] += 1
        # Replace the whole map. Absences, duplicate fields and unsupported
        # units break both edges, even when sources alternate in the library.
        previous[source] = current
    order = sorted(labels, key=lambda n: (-pages[n], -len(sources[n]), n))
    rows = tuple(Label(labels[n], pages[n], len(sources[n]), counts[n], clear[n],
                       comparisons[n], equivalent[n], changes[n]) for n in order)
    return Catalog(rows, scanned, limited)


@dataclass(frozen=True, slots=True)
class Reading:
    edition: Edition
    samples: tuple[Field, ...]

    @property
    def count(self) -> int:
        return sum(self.edition.counts)

    @property
    def single(self) -> Field | None:
        return self.samples[0] if self.edition.counts == (1, 0) else None

    @property
    def value(self) -> Quantity | None:
        item = self.single
        return item.quantity if item else None

    @property
    def display(self) -> str:
        if self.count == 0:
            return "No field"
        if self.count > 1:
            return f"{self.count:,} fields"
        item = self.single
        return item.raw if item else "Unrecognized"

    def inspect(self, copy: SavedPage | None, index: int) -> Field:
        """Verify identity and literal offsets before exposing a citation or starting a note."""
        text = self.edition.verify(copy).page.text
        if not 0 <= index < len(self.samples):
            raise ValueError("Choose an occurrence in this edition.")
        item = self.samples[index]
        if item.quantity is None:
            raise ValueError("This field has no supported value.")
        if (not 0 <= item.start < item.value_start < item.end <= len(text)
                or text[item.value_start:item.end] != item.raw
                or (item.literal and text[item.start:item.end] != item.literal)):
            raise ValueError("The quoted number has changed. Scan again.")
        return item


@dataclass(frozen=True, slots=True)
class Transition:
    status: str
    delta: Quantity | None = None

    @property
    def changed(self) -> bool:
        return self.delta is not None and self.delta.amount != 0

    @property
    def description(self) -> str:
        if self.delta and self.changed:
            return self.delta.display(difference=True)
        return self.status


@dataclass(frozen=True, slots=True)
class Choice:
    """One explicitly inspected occurrence. Never use it to fill an automatic gap."""

    reading: Reading
    occurrence: int

    @property
    def field(self) -> Field:
        if not 0 <= self.occurrence < len(self.reading.samples):
            raise ValueError("Choose an occurrence in this edition.")
        field = self.reading.samples[self.occurrence]
        if not field.quantity or not field.literal:
            raise ValueError("Choose a short field with a supported value.")
        return field

    def describe(self) -> str:
        extra = f" · field {self.occurrence + 1}" if self.reading.count > 1 else ""
        return f"#{self.reading.edition.copy_id}{extra} · {self.field.raw}"

    def compare(self, other: Choice) -> str:
        if key(self.field.name) != key(other.field.name):
            raise ValueError("Use the same field name.")
        delta = difference(self.field.quantity, other.field.quantity)
        change = delta.display(difference=True) if delta else "Different units"
        return f"Manual comparison   {self.describe()}   →   {other.describe()}   ·   {change}"


def transition(previous: Reading | None, current: Reading) -> Transition:
    """Withhold both adjacent edges for any gap. No interpolating through unknowns."""
    if not current.value:
        return Transition("Repeated label" if current.count > 1 else current.display)
    if previous is None:
        return Transition("First reading")
    if not previous.value:
        return Transition("After a gap")
    delta = difference(previous.value, current.value)
    if delta is None:
        return Transition("Different units")
    if delta.amount:
        return Transition("Increased" if delta.amount > 0 else "Decreased", delta)
    return Transition("Same value" if current.display == previous.display else "Equivalent value", delta)


@dataclass(frozen=True, slots=True)
class Trail:
    readings: tuple[Reading, ...]

    @property
    def latest(self) -> Edition:
        return self.readings[-1].edition

    def at(self, index: int) -> Transition:
        if not 0 <= index < len(self.readings):
            raise ValueError("No such edition.")
        return transition(self.readings[index - 1] if index else None, self.readings[index])

    def changes(self) -> tuple[int, ...]:
        return tuple(i for i in range(1, len(self.readings)) if self.at(i).changed)

    def crossings(self, target: Quantity) -> tuple[int, ...]:
        """Crossing means changing sides of an inclusive upper limit."""
        hits = []
        above = None
        for i, row in enumerate(self.readings):
            relative = difference(target, row.value)
            now = relative.amount > 0 if relative else None
            if above is not None and now is not None and above != now:
                hits.append(i)
            above = now
        return tuple(hits)

    def summary(self) -> str:
        valid = sum(row.value is not None for row in self.readings)
        count = len(self.changes())
        return f"{valid}/{len(self.readings)} clear readings · {count} {'change' if count == 1 else 'changes'}"


@dataclass(frozen=True, slots=True)
class Collection:
    label: str
    sources: tuple[Trail, ...]
    characters: int

    @property
    def copies(self) -> int:
        return sum(len(source.readings) for source in self.sources)

    def matches(self) -> tuple[Trail, ...]:
        return tuple(s for s in self.sources if any(row.count for row in s.readings))


def scan(copies: Iterable[SavedPage], label: str, *, check: Check | None = None) -> Collection:
    """Retain at most twelve short fields per copy, even for dense or repeated labels."""
    label = label_text(label)
    wanted = key(label)
    groups: dict[str, list[Reading]] = {}
    size = 0
    for copy in checked_copies(copies, check):
        size += len(copy.page.text)
        seen = usable = 0
        samples = []
        for item in fields(copy.page.text, wanted=wanted, check=check):
            seen += 1
            usable += item.quantity is not None
            if seen <= MAX_SAMPLES:
                samples.append(item)
        edition = Edition.capture(copy, (usable, seen - usable))
        source = source_key(edition.url)
        versions = groups.pop(source, [])
        versions.append(Reading(edition, tuple(samples)))
        groups[source] = versions
    return Collection(label, tuple(Trail(tuple(seq)) for seq in reversed(groups.values())), size)
