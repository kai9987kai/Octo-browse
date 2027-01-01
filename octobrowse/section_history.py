"""Compare text between two exact shared paragraphs in a run of saved editions."""

from __future__ import annotations

from dataclasses import dataclass

from .phrase_match import Check
from .revision_map import Place, RevisionMap

NO_BOUNDS = ("No common paragraph on both sides. Try a shorter interval or choose a paragraph "
             "farther from the edges. Both boundaries must be unique and keep their order.")


@dataclass(frozen=True, slots=True)
class Line:
    """A route back to the original paragraph, including its occurrence in the full edition."""
    row: int
    occurrence: int
    place: Place


@dataclass(frozen=True, slots=True)
class Section:
    reference: Line
    above: int
    below: int
    editions: tuple[tuple[Line, ...], ...]
    patterns: tuple[int, ...]  # 1-based and local to these boundaries

    def different(self, version: int, direction: int) -> int | None:
        if direction not in (-1, 1) or not 0 <= version < len(self.editions):
            raise ValueError("Choose a save and direction.")
        for i in range(version + direction, len(self.editions) if direction > 0 else -1, direction):
            if self.patterns[i] != self.patterns[version]:
                return i
        return None

    def target(self, selected: int) -> int:
        ref = self.reference.place.version
        if selected != ref:
            return selected
        for direction in (1, -1):
            other = self.different(ref, direction)
            if other is not None:
                return other
        return 0 if ref else len(self.patterns) - 1


def reference(chart: RevisionMap, row: int, version: int, occurrence: int) -> Line:
    if (type(row) is not int or not 0 <= row < len(chart.tracks) or type(version) is not int
            or not 0 <= version < len(chart.versions) or type(occurrence) is not int):
        raise ValueError("Select a saved paragraph.")
    track = chart.tracks[row]
    found = track.in_version(version)
    if not found and occurrence == 0:
        # From an absence, prefer a preceding save in a tie. Display the
        # actual reference explicitly, including the chosen occurrence.
        p = min(track.places, key=lambda item: abs(item.version - version))
        return Line(row, 1, p)
    if not 1 <= occurrence <= len(found):
        raise ValueError("Choose an occurrence in the selected save.")
    return Line(row, occurrence, found[occurrence - 1])


def section(chart: RevisionMap, row: int, version: int, occurrence: int = 1, *, check: Check | None = None) -> Section:
    """Keep the boundaries fixed, so changes of sequence refer to the same two landmarks."""
    ref = reference(chart, row, version, occurrence)
    n = len(chart.versions)
    full = (1 << n) - 1
    before = after = None
    for k, track in enumerate(chart.tracks):
        if check and k % 128 == 0:
            check()
        if k == row or track.present != full or track.repeated or track.turns or track.endpoints:
            continue
        pos = track.places[ref.place.version].paragraph
        if pos < ref.place.paragraph and (before is None or pos > before[0]):
            before = pos, k
        if pos > ref.place.paragraph and (after is None or pos < after[0]):
            after = pos, k
    if before is None or after is None:
        raise ValueError(NO_BOUNDS)
    above, below = before[1], after[1]
    starts, ends = (chart.tracks[i].places for i in (above, below))
    tables: list[list[Line | None]] = []
    for start, end in zip(starts, ends, strict=True):
        count = end.paragraph - start.paragraph - 1
        if count < 0:
            raise ValueError(NO_BOUNDS)
        tables.append([None] * count)
    examined = 0
    for k, track in enumerate(chart.tracks):
        last, number = -1, 0
        for p in track.places:
            if check and examined % 128 == 0:
                check()
            examined += 1
            number = number + 1 if last == p.version else 1
            last = p.version
            index = p.paragraph - starts[last].paragraph - 1
            if 0 <= index < len(tables[last]):
                tables[last][index] = Line(k, number, p)
    seen: dict[tuple[int, ...], int] = {}
    editions = []
    patterns = []
    for table in tables:
        if check:
            check()
        lines = tuple(item for item in table if item is not None)
        if len(lines) != len(table):
            raise ValueError("Incomplete paragraph history.")
        key = tuple(item.row for item in lines)
        patterns.append(seen.setdefault(key, len(seen) + 1))
        editions.append(lines)
    return Section(ref, above, below, tuple(editions), tuple(patterns))
