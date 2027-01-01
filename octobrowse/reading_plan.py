"""Find the fewest saves needed to inspect selected paragraph counts and adjacent order changes."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .phrase_match import Check
from .revision_map import MAX_PASSAGES, Reversal, RevisionMap
from .saved_pages import MAX_COPIES


@dataclass(frozen=True, slots=True)
class Need:
    """A closed interval. Either a constant count, including zero, or one side of a reversal."""

    first: int
    last: int
    row: int
    count: int
    turn: Reversal | None = None

    def describe(self) -> str:
        if self.turn:
            return (f"Rows {self.row + 1} and {self.turn.witness + 1} switch order "
                    f"from v{self.turn.before + 1} to v{self.turn.after + 1}.")
        where = f"in v{self.first + 1}" if self.first == self.last else f"from v{self.first + 1} to v{self.last + 1}"
        what = "is absent" if not self.count else f"appears {self.count} time{'s' if self.count != 1 else ''}"
        return f"Row {self.row + 1} {what} {where}."


@dataclass(frozen=True, slots=True)
class Included:
    """An explicit visit. This carries no assertion about the text at that visit."""

    last: int

    @property
    def first(self) -> int:
        return self.last

    def describe(self) -> str:
        return f"You included v{self.last + 1} in this plan."


@dataclass(frozen=True, slots=True)
class ReadingPlan:
    """Numeric evidence only. All save and row indices start at zero."""

    versions: int
    paragraphs: int
    rules: tuple[Need, ...]
    reasons: tuple[Need | Included, ...]  # one disjoint interval per interior stop
    stops: tuple[int, ...]  # includes both endpoints
    included: tuple[int, ...] = ()  # additional requests, including any already required by the evidence

    def evidence(self, i: int) -> Need | None:
        """The paragraph explaining this stop, if it was chosen for its count or order."""
        if 0 < i < len(self.stops) - 1:
            why = self.reasons[i - 1]
            if isinstance(why, Need):
                return why
        return None

    @property
    def suggested(self) -> tuple[int, ...]:
        return (0, *(rule.last for rule in self.reasons), self.versions - 1)

    def options(self, i: int) -> range:
        """Every way to replace just this stop, holding all the others fixed."""
        if type(i) is not int or not 0 <= i < len(self.stops):
            raise ValueError("Choose a stop in this plan.")
        if i == 0 or i == len(self.stops) - 1 or self.stops[i] in self.included:
            return range(self.stops[i], self.stops[i] + 1)
        prev, following = self.stops[i - 1], self.stops[i + 1]
        low, high = prev + 1, following - 1
        for rule in self.rules:
            # No other stop covers these intervals. The replacement must lie in all of them.
            if prev < rule.first and rule.last < following:
                low = max(low, rule.first)
                high = min(high, rule.last)
        return range(low, high + 1)

    def choose(self, i: int, version: int) -> ReadingPlan:
        if type(version) is not int or version not in self.options(i):
            raise ValueError("That save would leave a gap. Check the available choices again.")
        return replace(self, stops=(*self.stops[:i], version, *self.stops[i + 1:]))

    def including(self, visits: tuple[int, ...]) -> ReadingPlan:
        """Replace the reader's requests. Keep the original evidence for undo and scope changes."""
        if (not isinstance(visits, tuple) or len(visits) > self.versions
                or any(type(v) is not int or not 0 <= v < self.versions for v in visits)):
            raise ValueError("Choose saves within this interval.")
        included = tuple(sorted(set(visits) - {0, self.versions - 1}))
        return _cover(self.versions, self.paragraphs, self.rules, included)

    def reset(self) -> ReadingPlan:
        return self.including(()) if self.included else replace(self, stops=self.suggested)

    def text(self) -> str:
        """Counts and local row numbers. Never include a URL, title, query or source passage."""
        lines = [
            "Revision Map · Reading plan",
            f"{len(self.stops)} of {self.versions} saves for {self.paragraphs:,} selected "
            f"paragraph{'s' if self.paragraphs != 1 else ''}. Numbers refer to this interval.",
            "Includes both ends, every run of equal counts and both sides of adjacent order reversals.",
            "One reason per stop. Other content can change in saves outside this plan.",
            "", "v1 · First save",
        ]
        if self.included:
            lines.insert(-2, "Also requested   ·   " + ", ".join(f"v{v + 1}" for v in self.included))
        for stop, reason in zip(self.stops[1:-1], self.reasons, strict=True):
            lines.append(f"v{stop + 1} · {reason.describe()}")
        lines.append(f"v{self.versions} · Last save")
        return "\n".join(lines)


def plan(chart: RevisionMap, rows: tuple[int, ...], *, check: Check | None = None) -> ReadingPlan:
    """Choose the end of the first uncovered interval. Never materialize rows × editions.

    The first and last saves cover the outer runs. Each two consecutive count changes
    bound one interior run. At an equal deadline the latest start implies every wider
    constraint. Greedy choices witness disjoint required intervals, hence a lower
    bound met by the returned plan. The other constraints still govern alternatives.
    """
    n = len(chart.versions)
    if (not 2 <= n <= MAX_COPIES or not isinstance(rows, tuple)
            or not 1 <= len(rows) <= min(MAX_PASSAGES, len(chart.tracks))
            or any(type(i) is not int or not 0 <= i < len(chart.tracks) for i in rows)
            or len(set(rows)) != len(rows)):
        raise ValueError("Choose distinct paragraphs from this map.")
    by_end: list[Need | None] = [None] * n

    def require(start: int, end: int, row: int, turn: Reversal | None = None) -> None:
        if not 0 < start <= end < n - 1:
            return  # An endpoint already witnesses this interval.
        other = by_end[end]
        # Prefer an order witness over an equal singleton, then the first paragraph in the map.
        if other and (other.first, bool(other.turn), -other.row) >= (start, bool(turn), -row):
            return
        count = len(chart.tracks[row].in_version(start))
        by_end[end] = Need(start, end, row, count, turn)

    for k, row in enumerate(rows):
        if check and k % 64 == 0:
            check()
        track = chart.tracks[row]
        changes = track.variations
        if type(changes) is not int or not 0 <= changes < 1 << n or changes & 1:
            raise ValueError("Invalid paragraph count history.")
        previous = 0
        while changes:
            bit = changes & -changes
            start = bit.bit_length() - 1
            if previous:
                require(previous, start - 1, row)
            changes ^= bit
            previous = start
        for turn in track.turns:
            require(turn.before, turn.before, row, turn)
            require(turn.after, turn.after, row, turn)
    if check:
        check()
    rules = tuple(rule for rule in by_end if rule is not None)
    return _cover(n, len(rows), rules, ())


def _cover(n: int, paragraphs: int, rules: tuple[Need, ...], included: tuple[int, ...]) -> ReadingPlan:
    # An existing one-save witness at this deadline explains a requested visit better.
    by_end: dict[int, Need | Included] = {r.last: r for r in rules}
    for v in included:
        if v not in by_end or by_end[v].first < v:
            by_end[v] = Included(v)
    reasons = []
    stops = [0]
    for end in sorted(by_end):
        rule = by_end[end]
        if rule.first > stops[-1]:
            reasons.append(rule)
            stops.append(end)
    stops.append(n - 1)
    return ReadingPlan(n, paragraphs, rules, tuple(reasons), tuple(stops), included)
