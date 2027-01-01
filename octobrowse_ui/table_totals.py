"""Reconcile a full column sum and test subsets without editing either original."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from octobrowse.table_match import LEFT, MATCHED, RIGHT, Join
from octobrowse.table_report import Report
from octobrowse.table_values import Bridge, reconcile
from .chrome import Colors
from .table_compare import Linked, display, locations
from .table_widgets import PairPicker, column, line, sections
from .trail_tools import wrap
from .widgets import button


class Waterfall(QWidget):
    """Each intermediate step starts exactly where the previous step ended."""

    chosen = pyqtSignal(int)

    def __init__(self, palette: Colors):
        super().__init__()
        self.p = palette
        self.setFixedHeight(130)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Select a column to try just those changes. The chart always shows the full comparison.")
        self.setAccessibleName("All changes from A to B. The buttons below try just one kind.")
        self.result: Bridge | None = None
        self.hide()

    def show_result(self, result: Bridge | None) -> None:
        self.result = result
        self.setVisible(result is not None)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.result:
            self.chosen.emit(max(0, min(4, int(event.position().x() * 5 / self.width()))))

    def paintEvent(self, event):
        b = self.result
        if not b:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        levels = (0, b.before, b.before + b.paired, b.after - b.removed, b.after, 0)
        low, high = min(levels), max(levels)
        width = self.width() / 5
        names = ("A total", "Paired", "Only B", "Only A", "B total")

        def y(v: int) -> float:
            return 17 + 62 * (high - v) / max(1, high - low)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.p.base))
        p.drawRoundedRect(QRectF(self.rect()), 7, 7)
        x0 = width * .22
        for i, name in enumerate(names):
            start, end = levels[i], levels[i + 1]
            amount = b.after if i == 4 else end - start
            endpoint = i in (0, 4)
            color = self.p.accent if endpoint else self.p.success if amount >= 0 else self.p.danger
            left = i * width + x0
            top, bottom = sorted((y(start), y(end)))
            p.fillRect(QRectF(left, top, width - 2 * x0, max(2, bottom - top)), QColor(color))
            if i < 4:
                x = (i + 1) * width
                p.setPen(QPen(QColor(self.p.subtle), 1, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(x - x0, y(end)), QPointF(x + x0, y(end)))
            p.setPen(QColor(self.p.subtle))
            p.drawText(QRectF(i * width, 85, width, 18), Qt.AlignmentFlag.AlignCenter, name)
            p.setPen(QColor(self.p.text))
            value = self.fontMetrics().elidedText(b.display(amount, signed=not endpoint),
                                                  Qt.TextElideMode.ElideRight, int(width) - 8)
            p.drawText(QRectF(i * width, 103, width, 21), Qt.AlignmentFlag.AlignCenter, value)
        p.end()


class Totals(Linked):
    def __init__(self, palette: Colors):
        super().__init__("Choose changes. Toggle the first column with Space.")
        self.bridge: Bridge | None = None
        box = column(self)
        self.fields = PairPicker("Sum")
        self.fields.changed.connect(self.refresh)
        box.addWidget(self.fields)
        self.chart = Waterfall(palette)
        self.chart.chosen.connect(self.preset)
        box.addWidget(self.chart)
        self.hint = wrap("Only add compatible values. Exclude any subtotal rows before importing a file.")
        box.addWidget(self.hint)
        self.buttons = tuple(button(title, lambda _=False, n=i: self.preset(n))
                             for i, title in enumerate(("None", "Paired", "Only B", "Only A", "All")))
        self.options = sections(line(wrap("Apply to A"), *self.buttons[:2]), line(*self.buttons[2:]))
        box.addLayout(self.options)
        self.result = wrap("", "ReviewTotals")
        box.addWidget(self.result)
        box.addWidget(self.grid, 1)
        box.addLayout(self.bottom)
        self.grid.sheet.checked.connect(self.update_total)

    def setup(self, join: Join | None) -> None:
        self.join = join
        self.fields.setup(join)
        self.refresh()

    def refresh(self) -> None:
        self.bridge = None
        self.clear_rows()
        self.chart.show_result(None)
        self.result.clear()
        for b in self.buttons:
            b.setEnabled(False)
        j = self.join
        if not j:
            return
        try:
            self.pair = self.fields.pair
            b = self.bridge = reconcile(j, self.pair)
        except ValueError as exc:
            self.result.setText(str(exc))
            return
        self.chart.show_result(b)
        for widget in self.buttons:
            widget.setEnabled(True)
        self.indices = tuple(range(len(j.links)))
        self.grid.show_rows(("Apply to A", "Group", "A", "B", "Effect", "A origin", "B origin"), (
            (v.link.label, v.state if v.link.state != MATCHED else MATCHED, display(v.before), display(v.after),
             b.display(b.changes[i]), *locations(j, v.link, self.pair))
            for i, v in enumerate(j.values(self.pair))), check=True)
        self.update_total()

    def preset(self, i: int) -> None:
        if self.bridge:
            group = (None, MATCHED, RIGHT, LEFT, "All")[i]
            self.grid.sheet.choose(n for n, link in enumerate(self.join.links)
                                   if group == "All" or link.state == group)

    def update_total(self) -> None:
        b = self.bridge
        if b:
            use = frozenset(self.grid.sheet.selected)
            amount = b.scenario(use)
            self.result.setText(f"Applied {len(use)} of {len(b.changes)}   ·   Trial sum "
                                f"{b.display(amount, signed=False)}   ·   Change from A {b.display(amount - b.before)}"
                                f"   ·   Remaining to B {b.display(b.after - amount)}")

    def report(self) -> Report:
        b = self.bridge
        if not b:
            raise ValueError("Choose a summable field in both tables.")
        selected = self.grid.sheet.selected
        counts = (("Rows in A", len(self.join.first.rows)), ("Rows in B", len(self.join.second.rows)),
                  ("Applied", len(selected)), ("Excluded", len(b.changes) - len(selected)))
        notes = (*self.notes(), f"Full sum  ·  A {b.display(b.before, signed=False)}  ·  paired {b.display(b.paired)}"
                 f"  ·  only B {b.display(b.added)}  ·  only A {b.display(b.removed)}"
                 f"  ·  B {b.display(b.after, signed=False)}", self.result.text(),
                 "Trial only. Source tables are unchanged. Check for subtotal rows before using a sum.")
        return Report("Reconcile totals", counts, (self.join.first, self.join.second), notes,
                      ("Applied", "Key", *self.grid.sheet.names[1:]),
                      tuple(("Yes" if i in selected else "No", *line) for i, line in enumerate(self.grid.sheet.rows)))
