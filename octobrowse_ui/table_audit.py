"""Find the affected fields before looking through individual rows."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from octobrowse.table_audit import Audit, audit
from octobrowse.table_match import CHANGED, EQUAL, REVIEW, Join
from octobrowse.table_report import Report
from .table_compare import display, key_fields, locations, summary
from .table_widgets import Grid, column, field, line
from .trail_tools import wrap
from .widgets import button


class FieldChanges(QWidget):
    picked = pyqtSignal(int, int, int)

    def __init__(self):
        super().__init__()
        self.join: Join | None = None
        self.data: Audit | None = None
        self.positions = ()
        box = column(self)
        self.info = wrap("", "ReviewTotals")
        box.addWidget(self.info)
        box.addWidget(wrap("Only paired rows count here. Fields need unique, identical headings. "
                           "Map renamed or missing headings manually in Compare."))
        self.grid = Grid("Fields sorted by number of differences")
        self.grid.moved.connect(self._focus)
        self.grid.activated.connect(lambda _i: self.open_field())
        box.addWidget(self.grid, 1)
        self.hint = wrap("")
        self.inspect = button("Open in Compare", self.open_field, "Primary")
        actions = line(self.hint, self.inspect)
        actions.setStretch(0, 1)
        box.addLayout(actions)
        self.detail = Grid("Differences in the selected field")
        self.detail.activated.connect(lambda _i: self.open_field())
        box.addWidget(self.detail, 1)

    def setup(self, join: Join | None) -> None:
        self.join = join
        self.data = None
        self.positions = ()
        self.grid.show_rows()
        self.detail.show_rows()
        self.inspect.setEnabled(False)
        self.hint.clear()
        self.info.clear()

    def refresh(self) -> None:
        j = self.join
        if not j or self.data is not None:
            return
        d = self.data = audit(j)
        self.info.setText(f"{d.affected} of {d.matches} paired rows need review    ·    {d.differences} changed cells"
                          f"    ·    {d.reviewed} unit checks" if d.fields else "All fields are used as keys.")
        self.grid.show_rows(("Field A", "Field B", "Changed", "Check units", "Same amount", "Unchanged"), (
            (field(j.first, f.a) if f.a is not None else "—", field(j.second, f.b) if f.b is not None else "—",
             *((str(f.changed), str(f.units), str(f.equivalent), str(f.unchanged)) if f.complete else ("—",) * 4))
            for f in d.fields))

    def _focus(self, row: int, _col: int) -> None:
        if not self.data or not 0 <= row < len(self.data.fields):
            return
        j, item = self.join, self.data.fields[row]
        self.positions = ()
        self.detail.show_rows()
        self.inspect.setEnabled(item.complete)
        if not item.complete:
            self.hint.setText("No unique counterpart. Use Compare to select the two fields.")
            return
        pair = item.a, item.b
        changes = j.values(pair)
        self.positions = tuple(i for i, x in enumerate(changes) if x.state in (CHANGED, REVIEW, EQUAL))
        self.hint.setText("Changed, uncertain or restated values in paired rows." if self.positions
                          else "No differences in paired rows for this field.")
        self.detail.show_rows(("Key", "A", "B", "Result", "A origin", "B origin"), (
            (v.link.label, display(v.before), display(v.after), v.state, *locations(j, v.link, pair))
            for i in self.positions for v in (changes[i],)))

    def open_field(self) -> None:
        row = self.grid.currentIndex().row()
        if self.data and 0 <= row < len(self.data.fields):
            item = self.data.fields[row]
            if item.complete:
                pos = self.detail.currentIndex().row()
                self.picked.emit(item.a, item.b, self.positions[pos] if 0 <= pos < len(self.positions) else 0)

    def report(self) -> Report:
        j, d = self.join, self.data
        if not d or not d.fields:
            raise ValueError("Choose a key that leaves some value fields.")
        counts = (("Paired rows", d.matches), ("Rows with changes or unit checks", d.affected),
                  ("Changed cells", d.differences), ("Check units", d.reviewed),
                  ("Unmatched fields", sum(not f.complete for f in d.fields)))
        notes = (f"Keys   {key_fields(j)}", summary(j), self.info.text(),
                 "Only paired rows and unique, identical headings are counted. An em dash marks an unpaired field.")
        return Report("Field changes", counts, (j.first, j.second), notes, self.grid.sheet.names, self.grid.sheet.rows)
