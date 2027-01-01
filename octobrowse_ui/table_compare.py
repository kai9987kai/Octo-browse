"""Choose exact row keys and inspect every pairing, addition, omission and ambiguity."""

from __future__ import annotations

from collections import Counter

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from octobrowse.table_match import (
    CHANGED, EMPTY, EQUAL, LEFT, MATCHED, REPEATED, REVIEW, RIGHT, SAME, Join, Keys, Link, Pair, align, suggestions,
)
from octobrowse.table_report import Report
from octobrowse.tables import Table
from .table_widgets import Grid, PairPicker, column, field, fill, line, picker
from .trail_tools import plain, single, wrap
from .widgets import ToolDialog, button, label


def key_fields(join: Join) -> str:
    return "  +  ".join(f"{field(join.first, a)} ↔ {field(join.second, b)}" for a, b in join.keys)


def summary(join: Join) -> str:
    counts = join.counts
    return "   ·   ".join(f"{counts[state]} {state[0].lower() + state[1:]}"
                          for state in (MATCHED, LEFT, RIGHT, REPEATED, EMPTY)
                          if counts[state])


def coordinate(t: Table, row: int | None, c: int) -> str:
    return "—" if row is None else t.address(row, c)


def locations(join: Join, link: Link, pair: Pair) -> tuple[str, str]:
    return coordinate(join.first, link.a, pair[0]), coordinate(join.second, link.b, pair[1])


def display(v: str | None) -> str:
    return "—" if v is None else v or "(blank)"


class Match(ToolDialog):
    """Suggestions only prefill the controls. Confirm an actual pairing after seeing the preview."""

    def __init__(self, parent: QWidget, a: Table, b: Table, previous: Keys = ()):
        super().__init__(parent, "Match rows", 825, 665)
        self.tables = a, b
        self.match: Join | None = None
        box = column(self)
        box.setContentsMargins(18, 15, 18, 15)
        box.addWidget(label("Which fields identify the same row?", "ReadingTitle"))
        box.addWidget(wrap("Use up to three pairs. Matches are case-sensitive after whitespace cleanup. "
                           "Repeated or blank keys stay separate. Check the meaning of suggested fields."))
        self.tips = suggestions(a, b)
        self.choose = picker("Suggested keys")
        fill(self.choose, ["Custom keys", *(
            f"{i + 1}.  {' + '.join(field(a, x) for x, _ in s.columns)}  ·  {s.paired} paired"
            for i, s in enumerate(self.tips))])
        self.choose.activated.connect(self._apply)
        box.addLayout(line(label("Suggestions"), self.choose))
        self.controls = []
        for i in range(3):
            left, right = (picker(f"Key {i + 1} in {name}") for name in ("A", "B"))
            box.addLayout(line(label(f"{i + 1}    A"), left, label("↔   B"), right))
            for combo in (left, right):
                combo.currentIndexChanged.connect(self._custom)
            self.controls.append((left, right))
        self.info = wrap("", "ReviewTotals")
        box.addWidget(self.info)
        self.grid = Grid("Preview of row keys")
        box.addWidget(self.grid, 1)
        self.use = button("Use these keys", self.accept, "Primary")
        box.addLayout(line(wrap("Row numbers count header rows."), None, button("Cancel", self.reject), self.use))
        best = previous or (self.tips[0].columns if self.tips else ())
        self.choose.setCurrentIndex(next((i for i, tip in enumerate(self.tips, 1) if tip.columns == best), 0))
        self._populate(best)

    def _apply(self, i: int) -> None:
        self._populate(self.tips[i - 1].columns if i > 0 else ())

    def _populate(self, keys: Keys) -> None:
        for i, controls in enumerate(self.controls):
            for side, combo in enumerate(controls):
                t = self.tables[side]
                fill(combo, ["Choose a field" if not i else "Unused", *(field(t, c) for c in range(t.width))],
                     keys[i][side] + 1 if i < len(keys) else 0)
        self._preview()

    def _custom(self) -> None:
        self.choose.setCurrentIndex(0)
        self._preview()

    def _preview(self) -> None:
        self.match = None
        try:
            keys = tuple((left.currentIndex() - 1, right.currentIndex() - 1) for left, right in self.controls
                         if left.currentIndex() or right.currentIndex())
            a, b = self.tables
            j = align(a, b, keys)
            self.match = j
            self.info.setText(summary(j))
            self.grid.show_rows(("Key", "A row", "B row", "Result", "Occurrences A / B"), (
                (link.label, str(link.a + a.headers + 1) if link.a is not None else "—",
                 str(link.b + b.headers + 1) if link.b is not None else "—",
                 link.state, f"{link.counts[0]} / {link.counts[1]}") for link in j.links))
        except ValueError as exc:
            self.info.setText(str(exc))
            self.grid.show_rows()
        self.use.setEnabled(self.match is not None)


class Linked(QWidget):
    """Common navigation to original cells, independent of display order and metric."""

    inspect = pyqtSignal(int, int, int)

    def __init__(self, title: str):
        super().__init__()
        self.join: Join | None = None
        self.pair: Pair | None = None
        self.indices: tuple[int, ...] = ()
        self.grid = Grid(title)
        self.grid.moved.connect(self._focus)
        self.first = button("Inspect A", lambda: self._reveal(0))
        self.second = button("Inspect B", lambda: self._reveal(1))
        self.address = wrap("")
        self.bottom = line(self.address, self.first, self.second)
        self.bottom.setStretch(0, 1)
        self._buttons()

    def _buttons(self, link: Link | None = None) -> None:
        self.first.setEnabled(link is not None and link.a is not None)
        self.second.setEnabled(link is not None and link.b is not None)
        if link is None:
            self.address.clear()
            return
        a, b = locations(self.join, link, self.pair)
        self.address.setText(f"A  {a}     ·     B  {b}")

    def _focus(self, row: int, _column: int) -> None:
        if 0 <= row < len(self.indices):
            self._buttons(self.join.links[self.indices[row]])

    def _reveal(self, side: int) -> None:
        i = self.grid.currentIndex().row()
        if self.join and self.pair and 0 <= i < len(self.indices):
            link = self.join.links[self.indices[i]]
            r = (link.a, link.b)[side]
            if r is not None:
                self.inspect.emit(side, r, self.pair[side])

    def clear_rows(self) -> None:
        self.indices = ()
        self.pair = None
        self.grid.show_rows()
        self._buttons()

    def notes(self) -> tuple[str, ...]:
        a, b = self.pair
        return (f"Row keys  ·  {key_fields(self.join)}",
                f"Field  ·  {field(self.join.first, a)} ↔ {field(self.join.second, b)}",
                f"Full comparison  ·  {summary(self.join)}. Addresses include headers.")


class Compare(Linked):
    def __init__(self):
        super().__init__("Compared values by key")
        self.changes = ()
        box = column(self)
        self.value = PairPicker("Compare")
        self.show_only = picker("Show changes", ("All results", "Differences", "Unpaired", CHANGED, SAME, EQUAL,
                                                  REVIEW, LEFT, RIGHT, REPEATED, EMPTY), width=148)
        self.options = options = line(self.value, self.show_only)
        options.setStretch(0, 4)
        options.setStretch(1, 1)
        box.addLayout(options)
        self.info = wrap("", "ReviewTotals")
        box.addWidget(self.info)
        box.addWidget(self.grid, 1)
        self.detail = plain("Selected change")
        self.detail.setFixedHeight(63)
        box.addWidget(self.detail)
        box.addLayout(self.bottom)
        self.value.changed.connect(self.refresh)
        self.show_only.currentIndexChanged.connect(self.refresh)
        self.grid.activated.connect(lambda index: self._reveal(int(index.column() == 2)))

    def setup(self, join: Join | None) -> None:
        self.join = join
        self.value.setup(join)
        if self.show_only.currentIndex():
            self.show_only.setCurrentIndex(0)
        else:
            self.refresh()

    def refresh(self) -> None:
        self.clear_rows()
        self.changes = ()
        self.detail.clear()
        self.info.clear()
        if self.join is None:
            return
        try:
            self.pair = self.value.pair
            self.changes = self.join.values(self.pair)
        except ValueError as exc:
            self.info.setText(str(exc))
            return
        choice = self.show_only.currentText()

        def included(change):
            if choice == "Differences":
                return change.state not in (SAME, EQUAL)
            if choice == "Unpaired":
                return change.link.state != MATCHED
            return choice in ("All results", change.state)

        counts = Counter(c.state for c in self.changes)
        self.indices = tuple(i for i, c in enumerate(self.changes) if included(c))
        self.info.setText(f"{len(self.indices)} in view   ·   Full field   {counts[CHANGED]} changed   ·   "
                          f"{counts[EQUAL]} same amount   ·   {counts[SAME]} unchanged   ·   "
                          f"{counts[REVIEW]} check units"
                          if self.indices else "No rows match this filter. Choose All results for the complete list.")
        self.grid.show_rows(("Key", "A", "B", "Result", "B − A", "A origin", "B origin"), (
            (c.link.label, display(c.before), display(c.after), c.state,
             c.delta.display(difference=True) if c.delta else "—", *locations(self.join, c.link, self.pair))
            for i in self.indices for c in (self.changes[i],)))

    def _focus(self, row: int, column: int) -> None:
        super()._focus(row, column)
        if 0 <= row < len(self.indices):
            c = self.changes[self.indices[row]]
            message = {REPEATED: "Select a second key to separate repeated values.",
                       EMPTY: "A key is missing. This row stays separate.",
                       REVIEW: "Units differ or a value is unreadable. No subtraction.",
                       EQUAL: "Different wording, equal after conversion."}.get(c.state, c.state)
            self.detail.setPlainText(f"{single(c.link.label, 240)}   ·   {message}\n"
                                     f"A   {display(c.before)}      →      B   {display(c.after)}")

    def report(self) -> Report:
        if not self.indices:
            raise ValueError("Select matching fields and a filter with results.")
        counts = Counter(self.changes[i].state for i in self.indices)
        return Report("Compare rows", tuple(sorted(counts.items())), (self.join.first, self.join.second),
                      (*self.notes(), f"Filter  ·  {self.show_only.currentText()}"),
                      self.grid.sheet.names, self.grid.sheet.rows)
