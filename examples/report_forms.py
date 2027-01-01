"""Local form inputs and drill-downs for the two source reports. No browser state."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path

from examples import history_page, share_shifts, shift_page, table_history
from octobrowse.mix_check import percent
from octobrowse.number_report import validate_path
from octobrowse.table_match import CHANGED, align, common, key_label
from octobrowse.tables import Table

Line = tuple[str, ...]
Positions = tuple[tuple[int, int], ...]  # Ordered (input, logical row) pairs, never parsed display labels.
EMPTY = -1


@dataclass(frozen=True, slots=True, repr=False)
class Source:
    name: str  # Local display only. Never given to either report generator.
    table: Table
    columns: tuple[int, ...]  # Three key slots, then the value or the count and total.

    def fill_from(self, other: Source) -> Source:
        """Only fill blanks. Never infer a match by position or replace a manual choice."""
        matches = dict(common(other.table, self.table))
        columns = list(self.columns)
        for i, col in enumerate(other.columns):
            if columns[i] == EMPTY and (target := matches.get(col)) is not None and target not in columns:
                columns[i] = target
        return replace(self, columns=tuple(columns))


def practice(rates: bool) -> tuple[Source, ...]:
    if rates:
        study = share_shifts.example()
        return tuple(Source(name, table, (study.joined.keys[0][i], EMPTY, EMPTY, study.hits[i], study.totals[i]))
                     for i, (name, table) in enumerate((("Before.csv", study.joined.first),
                                                        ("After.tsv", study.joined.second))))
    return tuple(Source(name, e.table, (*e.keys, e.value)) for name, e in
                 zip(("April.csv", "May.tsv", "June.csv"), table_history.example().editions, strict=True))


@dataclass(frozen=True, slots=True, repr=False)
class Finding:
    overview: Line
    rows: tuple[Line, ...]
    origins: tuple[Positions, ...]

    def match(self, query: str, *, groups: bool) -> Finding | None:
        if any(query in text.casefold() for text in self.overview):
            return self
        if groups:
            subset = [(r, links) for r, links in zip(self.rows, self.origins, strict=True) if query in r[0].casefold()]
            if subset:
                rows, origins = zip(*subset, strict=True)
                return Finding(self.overview, rows, origins)
        return None


@dataclass(frozen=True, slots=True, repr=False)
class Review:
    title: str
    columns: Line
    evidence: Line
    items: tuple[Finding, ...]
    html: bytes = field(repr=False)


def history_review(history: table_history.History, details: bool) -> Review:
    counts = history.counts()
    title = "    ·    ".join(f"{k}  {counts[k]}" for k in (*history_page.KINDS, "Incomplete key rows"))
    records = []

    def reading(i: int, r: int | None, step: str) -> Line:
        edition = history.editions[i]
        t, col = edition.table, edition.value
        if r is None:
            return (f"{i+1:02}", step, "", "No source row", "")
        keys = "  ·  ".join(f"R{y+1}C{x+1}" for y, x in (t.position(r, k) for k in edition.keys))
        return (f"{i+1:02}", step, t.rows[r][col], t.address(r, col), keys)

    for track in history.tracks:
        head = (track.verdict, key_label(track.key), track.endpoints, str(track.steps.count(CHANGED)))
        rows = tuple(reading(i, r, step) for i, (at, step) in
                     enumerate(zip(track.rows, ("First", *track.steps), strict=True)) for r in at or (None,))
        origins = tuple(((i, r),) if r is not None else () for i, at in enumerate(track.rows) for r in at or (None,))
        records.append(Finding(head, rows, origins))
    for i, r in history.incomplete:
        head = ("Incomplete", key_label(history.editions[i].key(r)), "Unpaired", "—")
        records.append(Finding(head, (reading(i, r, "Incomplete key"),), (((i, r),),)))
    return Review(title, ("Finding", "Row key", "Endpoints", "Changes"),
                  ("Edition", "Step", "Reading", "Source", "Key positions"),
                  tuple(records), history_page.render(history, details=details))


def rates_review(study: share_shifts.Analysis, details: bool) -> Review:
    def cells(side: int, table: Table, row: int) -> str:
        return f"{table.address(row, study.hits[side])}  /  {table.address(row, study.totals[side])}"

    r = study.result
    minimum = percent(r.minimum_input) if r.minimum_input is not None else "unreachable"
    title = f"{r.verdict}    ·    Limit  {percent(r.limit)}    ·    Smallest input for a tie  {minimum}"
    records = []
    join = study.joined
    origins = tuple(((0, link.a), (1, link.b)) for link in join.links)
    for name, trial in (("Start", r.start), ("Lowest B − A", r.low), ("Nearest tie", r.tie), ("Highest B − A", r.high)):
        if trial is None:
            continue
        if trial is r.tie and trial.moved > r.limit:
            name += "  ·  outside limit"
        head = (name, percent(trial.a), percent(trial.b), percent(trial.gap, points=True), percent(trial.moved))
        rows = []
        for i, (link, group) in enumerate(zip(join.links, study.rates.groups, strict=True)):
            rows.append((key_label(link.key), percent(r.start.weights[i]), percent(trial.weights[i]),
                         f"{group.a.hits}/{group.a.total}", f"{group.b.hits}/{group.b.total}",
                         cells(0, join.first, link.a), cells(1, join.second, link.b)))
        records.append(Finding(head, tuple(rows), origins))
    return Review(title, ("Scenario", "Rate A", "Rate B", "Gap", "Moved"),
                  ("Group", "Start", "New share", "A", "B", "A count / total", "B count / total"),
                  tuple(records), shift_page.render(study, details))


def prepare(sources: tuple[Source, ...], *, rates: bool, details: bool, blend: int = 5000, limit: int = 700) -> Review:
    if rates and len(sources) != 2 or not rates and not 3 <= len(sources) <= 12:
        raise ValueError("Check the number of tables.")
    slots = (0, 1, 2)
    used = tuple(i for i in slots if any(s.columns[i] != EMPTY for s in sources))
    if not used or used != slots[:len(used)]:
        raise ValueError("Start with Key 1 and use keys in order.")
    fields = (*used, 3, 4) if rates else (*used, 3)
    for i, source in enumerate(sources, 1):
        if any(source.columns[j] == EMPTY for j in fields):
            raise ValueError(f"Fill the missing fields in table {i}. Use the same number of keys for every table.")
        if len({source.columns[j] for j in fields}) != len(fields):
            raise ValueError(f"Choose distinct columns in table {i}.")
    tables = tuple(s.table for s in sources)
    keys = tuple(tuple(s.columns[i] for s in sources) for i in used)
    values = tuple(s.columns[3] for s in sources)
    if rates:
        totals = tuple(s.columns[4] for s in sources)
        study = share_shifts.analyze(align(*tables, keys), values, totals,
                                     Fraction(blend, 10000), Fraction(limit, 10000))
        return rates_review(study, details)
    return history_review(table_history.trace(tables, keys, values), details)


def inspect(sources: tuple[Source, ...], links: Positions, *, rates: bool) -> tuple[Line, ...]:
    """Expand each selected source row, including unselected fields. Never reopen a path."""
    lines = []
    names = ("Key 1", "Key 2", "Key 3") + (("Count", "Total") if rates else ("Value",))
    for i, row in links:
        source = sources[i]
        roles = dict(zip(source.columns, names, strict=True))
        table = source.table
        name = "AB"[i] if rates else f"{i+1:02}"
        for c, text in enumerate(table.rows[row]):
            lines.append((name, source.name, roles.get(c, ""), table.headings[c], text, table.address(row, c)))
    return tuple(lines)


def compare_bytes(path: Path, data: bytes, *, create: bool) -> bool:
    """Never run an existing report. New reports are written once and read back."""
    path = path.absolute()
    validate_path(path, existing=not create)
    if create:
        with path.open("xb") as stream:
            stream.write(data)
    validate_path(path, existing=True)
    with path.open("rb") as stream:
        return stream.read(len(data) + 1) == data
