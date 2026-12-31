"""Keyboard and pointer surface for a Number Trails table. No page engine or external assets."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from octobrowse.number_series import Plot, Series

from .chrome import Colors
from .trail_tools import tooltip


class NumberPlot(QWidget):
    """The full table stays available to screen readers and for densely spaced editions."""

    chosen = pyqtSignal(int)

    def __init__(self, colors: Colors) -> None:
        super().__init__()
        self.colors = colors
        self.series: Series | None = None
        self.plot: Plot | None = None
        self.index = 0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Saved readings chart")
        self.setMouseTracking(True)
        self.setMinimumHeight(136)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def load(self, series: Series | None) -> None:
        self.series = series
        self.plot = series.plot() if series else None
        self.index = 0
        self.select(0)
        self.setVisible(bool(self.plot))

    def describe(self, index: int) -> str:
        if not self.series:
            return ""
        row = self.series.rows[index]
        return "   ·   ".join(filter(None, (
            self.series.heading(row), row.reading.edition.stamp, row.reading.display,
            row.compared.description, row.limit_status(self.series.limit),
        )))

    def select(self, index: int) -> None:
        self.index = index
        self.setToolTip("")
        self.setAccessibleDescription(self.describe(index) + ". Use Left or Right to select a row.")
        self.update()

    def bounds(self) -> QRectF:
        # Keep space for scale labels, but let unusually wide numbers elide on a narrow display.
        width = 60
        if self.plot:
            width = max(self.fontMetrics().horizontalAdvance(value.display())
                        for value in (self.plot.high, self.plot.low))
        left = min(self.width() * .34, max(74, width + 30))
        return QRectF(left, 24, max(self.width() - left - 24, 1), self.height() - 49)

    def position(self, x: float) -> int:
        area = self.bounds()
        fraction = min(1.0, max(0.0, (x - area.left()) / area.width()))
        return round(fraction * (len(self.plot.values) - 1)) if self.plot else 0

    def mouseMoveEvent(self, event) -> None:
        if self.plot:
            self.setToolTip(tooltip(self.describe(self.position(event.position().x()))))
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.plot:
            self.chosen.emit(self.position(event.position().x()))
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if self.plot and not event.modifiers():
            last = len(self.plot.values) - 1
            target = {
                Qt.Key.Key_Left: self.index - 1, Qt.Key.Key_Right: self.index + 1,
                Qt.Key.Key_Home: 0, Qt.Key.Key_End: last,
            }.get(event.key())
            if target is not None:
                self.chosen.emit(min(last, max(0, target)))
                return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        plot, series = self.plot, self.series
        if not series or not plot:
            return
        c = self.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(c.accent if self.hasFocus() else c.line), 1.3))
        p.setBrush(QColor(c.base))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 9, 9)
        area = self.bounds()
        n = len(plot.values)
        step = area.width() / max(n - 1, 1)

        def x(i: int) -> float:
            return area.left() + i * step if n > 1 else area.center().x()

        def y(pos: int) -> float:
            return area.top() + pos * area.height() / 1000

        p.setPen(QPen(QColor(c.line), 1, Qt.PenStyle.DotLine))
        for line in (0, 500, 1000):
            p.drawLine(QPointF(area.left(), y(line)), QPointF(area.right(), y(line)))
        p.setPen(QColor(c.subtle))
        labels = [(500, plot.low)] if plot.low == plot.high else [(0, plot.high), (1000, plot.low)]
        for line, value in labels:
            width = int(area.left()) - 24
            short = self.fontMetrics().elidedText(value.display(), Qt.TextElideMode.ElideRight, width)
            p.drawText(QRectF(10, y(line) - 13, width, 26), Qt.AlignmentFlag.AlignCenter, short)
        if plot.limit is not None:
            p.setPen(QPen(QColor(c.danger), 1.6, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(area.left(), y(plot.limit)), QPointF(area.right(), y(plot.limit)))
        active = x(self.index)
        p.setPen(QPen(QColor(c.accent), 1.2, Qt.PenStyle.DotLine))
        p.drawLine(QPointF(active, 11), QPointF(active, self.height() - 11))
        previous = None
        radius = min(4.5, max(1.6, step / 4))
        for i, pos in enumerate(plot.values):
            point = QPointF(x(i), y(pos) if pos is not None else y(1000) + 8)
            if pos is None:
                p.setPen(QPen(QColor(c.subtle), 2))
                p.drawLine(point - QPointF(radius, 0), point + QPointF(radius, 0))
                previous = None
                continue
            p.setPen(QPen(QColor(c.success), 2.6))
            if previous is not None and not series.latest:
                p.drawLine(previous, point)
            p.setBrush(QColor(c.success))
            p.drawEllipse(point, radius, radius)
            previous = point
        pos = plot.values[self.index]
        marker = QPointF(active, y(pos) if pos is not None else y(1000) + 8)
        p.setBrush(QColor(c.accent if pos is not None else c.base))
        p.setPen(QPen(QColor(c.base), 4))
        p.drawEllipse(marker, 6.5, 6.5)
        p.setPen(QPen(QColor(c.accent), 2))
        p.drawEllipse(marker, 7, 7)
        p.end()
