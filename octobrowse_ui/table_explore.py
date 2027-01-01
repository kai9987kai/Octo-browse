"""One-table exploration. Display order never becomes a source coordinate."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QLineEdit, QWidget

from octobrowse.measurements import parse
from octobrowse.table_report import Report
from octobrowse.table_values import COMPARE, FILTERS, ORDERS, Profile, profile, select
from octobrowse.tables import Table
from .chrome import Colors
from .table_widgets import Grid, column, field, fill, line, picker, sections
from .trail_tools import plain, single, wrap
from .widgets import button


class Strip(QWidget):
    """Pick an amount in the current order. The regular keyboard grid provides the same navigation."""

    chosen = pyqtSignal(int)

    def __init__(self, palette: Colors):
        super().__init__()
        self.p = palette
        self.setFixedHeight(70)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.values = ()
        self.current = -1
        self.setAccessibleName("Amount strip. Select a row in the grid to inspect it here.")
        self.setToolTip("One position per visible row. A dash marks an unreadable amount. Click to select.")
        self.hide()

    def display(self, t: Table | None, c: int, rows: tuple[int, ...], p: Profile | None) -> None:
        self.values = ()
        self.current = -1
        if t and p and p.low is not None and p.high is not None:
            low = parse(t.rows[p.low][c])
            high = parse(t.rows[p.high][c])
            span = high.amount - low.amount
            self.values = tuple(None if not q else (q.amount - low.amount) / span if span else .5
                                for i in rows for q in (parse(t.rows[i][c]),))
        self.setVisible(len(self.values) > 1)
        self.update()

    def mousePressEvent(self, event):
        if self.values and event.button() == Qt.MouseButton.LeftButton:
            index = int((event.position().x() - 8) * len(self.values) / max(1, self.width() - 16))
            self.chosen.emit(max(0, min(len(self.values) - 1, index)))

    def paintEvent(self, _event):
        if not self.values:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.p.base))
        p.drawRoundedRect(QRectF(self.rect()), 7, 7)
        step = (self.width() - 16) / len(self.values)
        for i, amount in enumerate(self.values):
            current = i == self.current
            x = 8 + (i + .5) * step
            if current:
                p.fillRect(QRectF(x - step / 2, 2, step, 66), QColor(self.p.tint))
            color = self.p.accent if current else self.p.success
            p.setPen(QPen(QColor(color if amount is not None else self.p.subtle), 2))
            if amount is None:
                p.drawLine(QPointF(x - 2, 58), QPointF(x + 2, 58))
            else:
                pos = QPointF(x, 54 - amount * 42)
                p.drawLine(QPointF(x, 60), pos)
                p.setBrush(QColor(color))
                radius = 5 if current else min(3.5, max(1.2, step * .35))
                p.drawEllipse(pos, radius, radius)
        p.end()


def stats(t: Table, c: int, p: Profile) -> tuple[str, str, str, str]:
    def text(r):
        return "—" if r is None else t.rows[r][c]

    family = ", ".join(f"{name} × {count}" for name, count in p.families)
    return family or "Text", text(p.low), text(p.high), p.total.display() if p.total else "—"


class Explore(QWidget):
    selected = pyqtSignal()

    def __init__(self, palette: Colors):
        super().__init__()
        box = column(self)
        self.table: Table | None = None
        self.indices = ()
        self.summary: Profile | None = None
        self.fields = picker("Explore field", width=105)
        self.mode = picker("Filter rows", FILTERS, 120)
        self.order = picker("Row order", ORDERS, 116)
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setMaxLength(256)
        self.query.setAccessibleName("Search the table or enter an amount")
        self.query.setMinimumWidth(105)
        self.reset = button("Reset", self.restore)
        fields = line(self.fields, self.mode)
        fields.setStretch(0, 5)
        fields.setStretch(1, 3)
        options = line(self.query, self.order, self.reset)
        options.setStretch(0, 2)
        options.setStretch(1, 1)
        self.controls = sections(fields, options)
        self.controls.setStretch(0, 4)
        self.controls.setStretch(1, 6)
        box.addLayout(self.controls)
        self.info = wrap("", "ReviewTotals")
        box.addWidget(self.info)
        self.chart = Strip(palette)
        box.addWidget(self.chart)
        self.grid = Grid("Table rows. Select a cell to see its original address.")
        box.addWidget(self.grid, 1)
        self.detail = plain("Original cell, including header rows")
        self.detail.setFixedHeight(64)
        box.addWidget(self.detail)
        self.grid.moved.connect(self._focus)
        self.chart.chosen.connect(lambda i: self.grid.focus_cell(i, self.fields.currentIndex() + 1))
        self.grid.horizontalHeader().sectionClicked.connect(self._sort)
        self.grid.horizontalHeader().setSectionsClickable(True)
        self.fields.currentIndexChanged.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.order.currentIndexChanged.connect(self.refresh)
        self.query.textChanged.connect(self.refresh)
        self.query.returnPressed.connect(self.grid.setFocus)

    def setup(self, table: Table | None) -> None:
        self.table = table
        fill(self.fields, (field(table, i) for i in range(table.width)) if table else ())
        self.restore()

    def restore(self) -> None:
        with QSignalBlocker(self.query), QSignalBlocker(self.mode), QSignalBlocker(self.order):
            self.query.clear()
            self.mode.setCurrentIndex(0)
            self.order.setCurrentIndex(0)
        self.refresh()

    def _sort(self, column: int) -> None:
        if not column:
            self.order.setCurrentIndex(0)
            return
        same = self.fields.currentIndex() == column - 1
        with QSignalBlocker(self.fields), QSignalBlocker(self.order):
            self.fields.setCurrentIndex(column - 1)
            self.order.setCurrentIndex(2 if same and self.order.currentIndex() == 1 else 1)
        self.refresh()

    def refresh(self) -> None:
        self.indices = ()
        self.summary = None
        self.detail.clear()
        self.info.clear()
        t, c = self.table, self.fields.currentIndex()
        self.fields.setToolTip(self.fields.currentData(Qt.ItemDataRole.ToolTipRole) or "")
        mode = self.mode.currentText()
        self.query.setPlaceholderText("e.g. 25 min" if mode in COMPARE else
                                      "Search all columns" if mode == "All cells" else "Search this field")
        self.query.setEnabled(mode != "Blank")
        try:
            if t is not None:
                text = self.query.text() if mode != "Blank" else ""
                self.indices = select(t, c, text, mode, order=self.order.currentText())
                s = self.summary = profile(t, c, self.indices)
                family, low, high, total = stats(t, c, s)
                parts = [f"{s.rows} of {len(t.rows)} rows", f"{s.different} distinct", f"{s.blanks} blank",
                         f"{s.repeated} in repeats"]
                if s.spanned:
                    parts.append(f"{s.spanned} merged")
                if s.families:
                    parts.append(single(family, 68))
                if s.low is not None:
                    parts.append(f"Range {low} – {high}")
                if s.total:
                    parts.append(f"Sum {total}")
                self.info.setText("   ·   ".join(parts) if s.rows else "No rows match. Reset to see the full table.")
        except ValueError as exc:
            self.info.setText(str(exc))
        self.chart.display(t, c, self.indices, self.summary)
        if not t or not self.indices:
            self.grid.show_rows()
            self.selected.emit()
            return
        self.grid.show_rows(("Row", *t.headings), ((str(i + t.headers + 1), *t.rows[i]) for i in self.indices),
                            current=(0, c + 1))

    def _focus(self, row: int, column: int) -> None:
        t = self.table
        if not t or not 0 <= row < len(self.indices):
            return
        self.chart.current = row
        self.chart.update()
        self.detail.setPlainText(self.note())
        self.selected.emit()

    def position(self) -> tuple[int, int]:
        current = self.grid.currentIndex()
        if not current.isValid() or current.row() >= len(self.indices):
            raise ValueError("Select a row first.")
        c = current.column() - 1 if current.column() else self.fields.currentIndex()
        return self.indices[current.row()], c

    def reveal(self, row: int, col: int) -> None:
        with QSignalBlocker(self.fields):
            self.fields.setCurrentIndex(col)
        self.restore()
        self.grid.focus_cell(row, col + 1)
        self.grid.setFocus()

    def note(self) -> str:
        i, c = self.position()
        t = self.table
        cell = t.cell(i, c)
        span = f"  ·  spans {cell.down} × {cell.across}" if max(cell.down, cell.across) > 1 else ""
        return (f"{t.caption or 'Table'}  ·  {t.address(i, c)}{span}  ·  {field(t, c)}\n"
                f"{cell.text or '(blank)'}")

    def report(self) -> Report:
        t, p = self.table, self.summary
        if not t or not p or not self.indices:
            raise ValueError("Choose a filter with at least one result.")
        c = self.fields.currentIndex()
        counts = (("Table rows", len(t.rows)), ("Rows in view", p.rows), ("Different nonblank values", p.different),
                  ("Blank", p.blanks), ("Rows with repeated values", p.repeated), ("Merged", p.spanned))
        notes = (f"Field {field(t, c)}  ·  {self.mode.currentText()}  ·  {self.order.currentText()}",
                 "Rows include headers in their numbering. Merged values fill the slots they span.",
                 "   ·   ".join(f"{name} {v}" for name, v in counts))
        if p.total:
            notes += (f"Sum in this view  ·  {p.total.display()}",)
        return Report("Explore", counts, (t,), notes, ("Row", "Field origin", *t.headings),
                      tuple((str(i + t.headers + 1), t.address(i, c), *t.rows[i]) for i in self.indices))


class Columns(QWidget):
    picked = pyqtSignal(int, int)

    def __init__(self):
        super().__init__()
        self.table = None
        self.profiles = ()
        box = column(self)
        box.addWidget(wrap("Full table, independent of Explore filters. Blank cells do not count as distinct. "
                           "Ranges use recognized amounts of one kind. Sums require every cell to be additive."))
        self.grid = Grid("Column profiles")
        box.addWidget(self.grid, 1)
        self.inspect = button("Explore field", self.open_field, "Primary")
        self.low = button("Lowest", lambda: self.open_field("low"))
        self.high = button("Highest", lambda: self.open_field("high"))
        self.hint = wrap("Select a field to explore it.")
        self.actions = sections(line(self.hint), line(self.low, self.high, self.inspect))
        self.actions.setStretch(0, 1)
        box.addLayout(self.actions)
        self.grid.moved.connect(self._focus)
        self.grid.activated.connect(lambda _index: self.open_field())

    def setup(self, t: Table | None) -> None:
        self.table = t
        self.profiles = ()
        if t is None:
            self.grid.show_rows()
            return
        self.profiles = tuple(profile(t, c, tuple(range(len(t.rows)))) for c in range(t.width))
        self.grid.show_rows(("Field", "Distinct", "Blanks", "In repeats", "Merged", "Amounts", "Min", "Max", "Sum"),
                            ((field(t, c), str(p.different), str(p.blanks), str(p.repeated), str(p.spanned),
                              *stats(t, c, p)) for c, p in enumerate(self.profiles)))

    def _focus(self, c: int, _col: int) -> None:
        p = self.profiles[c]
        self.low.setEnabled(p.low is not None)
        self.high.setEnabled(p.high is not None)
        self.hint.setText("Complete and unique. Check whether this field identifies a row."
                          if p.different == p.rows else "Double-click a field to inspect its values.")

    def open_field(self, target="") -> None:
        c = self.grid.currentIndex().row()
        if 0 <= c < len(self.profiles):
            p = self.profiles[c]
            i = p.low if target == "low" else p.high if target == "high" else 0
            if i is not None:
                self.picked.emit(i, c)

    def report(self) -> Report:
        t = self.table
        counts = (("Rows", len(t.rows)), ("Fields", t.width),
                  ("Complete unique fields", sum(p.different == p.rows for p in self.profiles)))
        return Report("Column profiles", counts, (t,), ("Full table. Ranges use recognized amounts only.",),
                      self.grid.sheet.names, self.grid.sheet.rows)
