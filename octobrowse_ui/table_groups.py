"""Group just the visible rows in Explore. Each subtotal expands into the physical cells."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QSplitter, QWidget

from octobrowse.mix_check import percent
from octobrowse.table_groups import ORDERS, Grouping, group
from octobrowse.table_match import key_label
from octobrowse.table_report import Report
from octobrowse.tables import Table
from .table_explore import stats
from .table_widgets import Grid, column, field, fill, line, picker, sections
from .trail_tools import wrap
from .widgets import button, label


class Groups(QWidget):
    picked = pyqtSignal(int, int)

    def __init__(self):
        super().__init__()
        self.table: Table | None = None
        self.indices = ()
        self.data: Grouping | None = None
        self.selected = ()
        box = column(self)
        self.by = picker("Group visible rows by")
        self.amount = picker("Summarize this value")
        self.order = picker("Group order", ORDERS, width=124)
        self.order.setMaximumWidth(180)
        by = line(label("Group by"), self.by)
        by.setStretch(1, 1)
        amount = line(label("Value"), self.amount, self.order)
        amount.setStretch(1, 2)
        amount.setStretch(2, 1)
        self.inputs = sections(by, amount)
        box.addLayout(self.inputs)
        self.summary = wrap("", "ReviewTotals")
        box.addWidget(self.summary)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.grid = Grid("Groups. Select a row to inspect its members.")
        self.grid.moved.connect(self._focus)
        self.entries = Grid("Individual entries in this group")
        self.entries.activated.connect(lambda _index: self.reveal())
        self.splitter.addWidget(self.grid)
        self.splitter.addWidget(self.entries)
        box.addWidget(self.splitter, 1)
        self.inspect = button("Inspect row", self.reveal, "Primary")
        self.message = wrap("Choose a group to see its rows below.")
        row = line(self.message, self.inspect)
        row.setStretch(0, 1)
        box.addLayout(row)
        for combo in self.by, self.amount, self.order:
            combo.currentIndexChanged.connect(self.refresh)

    def setup(self, t: Table | None) -> None:
        self.table = t
        items = [field(t, i) for i in range(t.width)] if t else []
        fill(self.by, items)
        fill(self.amount, items, min(1, len(items) - 1))
        fill(self.order, ORDERS)
        self.update_rows(())

    def update_rows(self, indices: tuple[int, ...]) -> None:
        self.indices = indices
        self.refresh()

    def refresh(self) -> None:
        self.data = None
        self.selected = ()
        self.entries.show_rows()
        self.grid.show_rows()
        self.inspect.setEnabled(False)
        self.message.setText("Use Explore to filter rows before grouping. Each physical row contributes once.")
        t = self.table
        if not t or not self.indices:
            self.summary.setText("No rows in view. Reset your Explore filter first.")
            return
        by, amount = self.by.currentIndex(), self.amount.currentIndex()
        try:
            data = self.data = group(t, by, amount, self.indices, self.order.currentText())
        except ValueError as exc:
            self.summary.setText(str(exc))
            return
        p = data.summary
        blank = "  +  blank group" if data.nonempty < len(data.groups) else ""
        total = f"Sum {p.total.display()}" if p.total else "No complete sum across these rows"
        self.summary.setText(f"{p.rows} of {len(t.rows)} rows in Explore   ·   {data.nonempty} labels{blank}"
                             f"   ·   {total}. Check for subtotal rows.")
        self.grid.show_rows(("Group", "Rows", "Blanks", "Distinct", "Amounts", "Min", "Max", "Sum", "Share of sum"), (
            (key_label((g.label,)), str(g.summary.rows), str(g.summary.blanks), str(g.summary.different),
             *stats(t, amount, g.summary), percent(g.weight) if g.weight is not None else "—") for g in data.groups))

    def _focus(self, row: int, _column: int) -> None:
        if self.data and 0 <= row < len(self.data.groups):
            t = self.table
            by, c = self.by.currentIndex(), self.amount.currentIndex()
            self.selected = self.data.groups[row].members
            self.entries.show_rows(("Row", "Label origin", "Value origin", *t.headings),
                                   ((str(i + t.headers + 1), t.address(i, by), t.address(i, c), *t.rows[i])
                                    for i in self.selected))
            self.message.setText(f"Showing {len(self.selected)} member rows below. Inspect a value in Explore.")
            self.inspect.setEnabled(True)

    def reveal(self) -> None:
        pos = self.entries.currentIndex().row()
        if 0 <= pos < len(self.selected):
            self.picked.emit(self.selected[pos], self.amount.currentIndex())

    def report(self) -> Report:
        if not self.data:
            raise ValueError("Choose different label and value fields with visible rows.")
        t = self.table
        c = self.amount.currentIndex()
        counts = (("Visible rows", len(self.indices)), ("Groups", len(self.data.groups)))
        notes = (f"Group by {field(t, self.by.currentIndex())}   ·   value {field(t, c)}",
                 self.summary.text(), "Members list physical row numbers, including header rows in the numbering. "
                 "Shares require a complete nonnegative total greater than zero.")
        return Report("Group subtotals", counts, (t,), notes, (*self.grid.sheet.names, "Member rows"),
                      tuple((*row, ", ".join(str(i + t.headers + 1) for i in g.members))
                            for row, g in zip(self.grid.sheet.rows, self.data.groups, strict=True)))
