"""Interactive common-weight comparison with a native plot, exact slider and accessible row view."""

from __future__ import annotations

from fractions import Fraction

from PyQt6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QSlider

from octobrowse.mix_check import Breakdown, Count, compare_rates, percent
from octobrowse.table_match import Join, Pair, common
from octobrowse.table_report import Report
from .chrome import Colors
from .table_compare import Linked, locations
from .table_widgets import PairPicker, column, field, line
from .trail_tools import wrap
from .widgets import button


def rate(c: Count) -> str:
    return f"{c.hits}/{c.total}  ·  {percent(c.rate)}"


def gap(result: Breakdown) -> str:
    return (f"Observed   A {rate(result.a)}    →    B {rate(result.b)}    ·    "
            f"{percent(result.b.rate - result.a.rate, points=True)} overall")


def parts(result: Breakdown) -> str:
    note = "Reversal. Every group moved against the overall change. " if result.reversal else ""
    return (f"{note}Within groups {percent(result.within, points=True)}   +   "
            f"change of mix {percent(result.mix, points=True)}.")


class Plot(QSlider):
    """The whole chart is a slider with two series. Operable by mouse, arrows, Home and End."""

    def __init__(self, palette: Colors):
        super().__init__(Qt.Orientation.Horizontal)
        self.p = palette
        self.setFixedHeight(131)
        self.setMinimumWidth(290)
        self.setRange(0, 100)
        self.setPageStep(10)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Share of B's group weights, from 0 to 100 percent")
        self.setToolTip("Click, drag or use arrow keys. Left uses A’s group shares. Right uses B’s.")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.result: Breakdown | None = None
        self.share = Fraction(1, 2)
        self.hide()

    def _pick(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.setValue(round((event.position().x() - 85) * 100 / (self.width() - 170)))
            event.accept()

    def mousePressEvent(self, event):
        self.setFocus()
        self._pick(event)

    def mouseMoveEvent(self, event):
        self._pick(event)

    def paintEvent(self, _event):
        r = self.result
        if not r:
            return
        canvas = QPainter(self)
        canvas.setRenderHint(QPainter.RenderHint.Antialiasing)
        left, right = 85, self.width() - 85
        x = left + float(self.share) * (right - left)
        canvas.setPen(QPen(QColor(self.p.accent if self.hasFocus() else self.p.line), 2 if self.hasFocus() else 1))
        canvas.setBrush(QColor(self.p.base))
        canvas.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)

        def y(value: Fraction) -> float:
            return 91 - 76 * float(value)

        center = Qt.AlignmentFlag.AlignCenter
        canvas.setPen(QColor(self.p.subtle))
        for tick in (0, 50, 100):
            yy = y(Fraction(tick, 100))
            canvas.drawText(QRectF(0, yy - 10, left, 20), center, f"{tick}%")
            canvas.setPen(QColor(self.p.line))
            canvas.drawLine(QPointF(left, yy), QPointF(right, yy))
            canvas.setPen(QColor(self.p.subtle))
        canvas.drawText(QRectF(0, 100, 170, 24), center, "A weights")
        canvas.drawText(QRectF(right - 85, 100, 170, 24), center, "B weights")
        canvas.drawLine(QPointF(x, 10), QPointF(x, 99))
        for i, (first, last, color) in enumerate(((r.a.rate, r.a_at_b, self.p.accent),
                                                  (r.b_at_a, r.b.rate, self.p.success))):
            pen = QPen(QColor(color), 2.5)
            if i:
                pen.setStyle(Qt.PenStyle.DashLine)
            canvas.setPen(pen)
            canvas.drawLine(QPointF(left, y(first)), QPointF(right, y(last)))
            canvas.drawLine(QPointF(right + 12, 29 + i * 34), QPointF(right + 42, 29 + i * 34))
            canvas.setPen(QColor(color))
            canvas.drawText(QRectF(right + 42, 18 + i * 34, 30, 22), center, "AB"[i])
            canvas.setBrush(QColor(color))
            yy = y((1 - self.share) * first + self.share * last)
            if not i:
                canvas.drawEllipse(QPointF(x, yy), 6, 6)
            else:
                canvas.drawRect(QRectF(x - 3, yy - 3, 6, 6))
        canvas.setPen(QColor(self.p.text))
        canvas.setBrush(QColor(self.p.text))
        canvas.drawRoundedRect(QRectF(x - 7, 94, 14, 6), 3, 3)
        canvas.end()


class Mix(Linked):
    recomputed = pyqtSignal()

    def __init__(self, palette: Colors):
        super().__init__("Group rates, group shares and contributions in percentage points")
        self.breakdown: Breakdown | None = None
        self.denominator: Pair | None = None
        box = column(self)
        self.hits = PairPicker("Count")
        self.totals = PairPicker("Total")
        self.inputs = line(self.hits, self.totals)
        box.addLayout(self.inputs)
        self.hits.changed.connect(self.refresh)
        self.totals.changed.connect(self.refresh)
        self.info = wrap("", "ReviewTotals")
        box.addWidget(self.info)
        self.plot = Plot(palette)
        self.plot.valueChanged.connect(lambda i: self.set_share(Fraction(i, 100)))
        box.addWidget(self.plot)
        self.dynamic = wrap("", "FieldName")
        self.half = button("50 / 50", lambda: self.set_share(Fraction(1, 2)))
        self.tie = button("Find tie", self.find_tie)
        readout = line(self.dynamic, self.half, self.tie)
        readout.setStretch(0, 1)
        box.addLayout(readout)
        self.hint = wrap("Each row must be one distinct group. Use whole counts and positive totals. "
                         "Both lines use the same blend of group shares. pp means percentage points. "
                         "This split is descriptive and cannot establish cause.")
        box.addWidget(self.hint)
        box.addWidget(self.grid, 1)
        box.addLayout(self.bottom)
        self.grid.setMinimumHeight(120)

    def setup(self, join: Join | None) -> None:
        self.join = join
        pairs = [p for p in common(join.first, join.second) if not any(
            p[0] == a or p[1] == b for a, b in join.keys)] if join else []
        self.hits.setup(join, pairs[0] if pairs else (-1, -1))
        self.totals.setup(join, pairs[1] if len(pairs) > 1 else (-1, -1))
        self.refresh()

    def refresh(self) -> None:
        self.clear_rows()
        self.breakdown = self.plot.result = self.denominator = None
        self.plot.hide()
        self.half.setEnabled(False)
        self.tie.setEnabled(False)
        self.dynamic.clear()
        self.info.clear()
        j = self.join
        if not j:
            return
        try:
            self.pair = self.hits.pair
            self.denominator = self.totals.pair
            r = self.breakdown = compare_rates(j, self.pair, self.denominator)
        except ValueError as exc:
            self.info.setText(str(exc))
            return
        self.info.setText(f"{gap(r)}\n{parts(r)}")
        self.indices = tuple(range(len(r.groups)))
        self.grid.show_rows(("Group", "A rate", "B rate", "Change", "Share A", "Share B", "Within", "Mix"), (
            (j.links[i].label, rate(g.a), rate(g.b), percent(g.change, points=True), percent(g.weight_a),
             percent(g.weight_b), percent(g.within, points=True), percent(g.mix, points=True))
            for i, g in enumerate(r.groups)))
        self.plot.result = r
        self.plot.show()
        self.half.setEnabled(True)
        self.tie.setEnabled(r.tie is not None)
        self.tie.setToolTip("Set the exact common-weight tie." if r.tie is not None else
                            "No unique tie between the A and B group shares.")
        self.set_share(Fraction(1, 2))

    def find_tie(self) -> None:
        if self.breakdown and self.breakdown.tie is not None:
            self.set_share(self.breakdown.tie)

    def set_share(self, value: Fraction) -> None:
        r = self.breakdown
        if not r:
            return
        a, b = r.standardize(value)
        self.plot.share = value
        with QSignalBlocker(self.plot):
            self.plot.setValue(round(value * 100))
        self.plot.update()
        tie = "   ·   Exact tie" if a == b else ""
        self.dynamic.setText(f"Shared mix   {percent(1 - value)} A + {percent(value)} B    ·    "
                             f"{percent(a)} → {percent(b)}    ·    {percent(b - a, points=True)}{tie}")
        self.plot.setAccessibleDescription(self.dynamic.text())
        self.recomputed.emit()

    def report(self) -> Report:
        j, r = self.join, self.breakdown
        if not r:
            raise ValueError("Choose valid count and total fields for every group.")
        a, b = self.denominator
        counts = (("Groups", len(r.groups)), ("Fields in A", j.first.width), ("Fields in B", j.second.width))
        notes = (*self.notes(), f"Total  ·  {field(j.first, a)} ↔ {field(j.second, b)}",
                 gap(r), parts(r), self.dynamic.text(), self.hint.text(),
                 "Within uses average group shares. Mix uses average group rates. Values are rounded for display.")
        return Report("Mix Check", counts, (j.first, j.second), notes,
                      (*self.grid.sheet.names, "Count A", "Count B", "Total A", "Total B"),
                      tuple((*row, *locations(j, link, self.pair), *locations(j, link, self.denominator))
                            for row, link in zip(self.grid.sheet.rows, j.links, strict=True)))
