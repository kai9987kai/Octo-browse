"""Keyboard and pointer navigation over one or two bounded document tracks."""

from __future__ import annotations

from math import ceil

from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QWidget

from octobrowse.landmarks import Layout
from .map_session import MapSession


class Ribbon(QWidget):
    """The list offers the same selections with text labels and native navigation."""

    selected = pyqtSignal(int, int)
    activated = pyqtSignal()

    def __init__(self, session: MapSession) -> None:
        super().__init__()
        self.session = session
        self.side = self.row = 0
        self.marks: set[tuple[int, int]] = set()
        self._key = None
        self._ink: QPixmap | None = None
        session.cleared.connect(self.clear)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Reading positions")
        self.setAccessibleDescription("Arrows select a passage or pane. Home, End and Enter move to a passage.")
        self.setToolTip(
            "Lines join matching stops. Squares are manual pairs. Circles show your position.\n"
            "Click or use arrow keys to select. Press Enter to jump."
        )
        self.setFixedHeight(76)

    def clear(self):
        self._key = self._ink = None
        self.marks.clear()
        self.side = self.row = 0
        self.update()

    def show_row(self, side: int, row: int) -> None:
        self.side, self.row = side, row
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        outlines = self.session.outlines
        if not outlines or event.modifiers():
            return super().keyPressEvent(event)
        index = max(0, self.row)
        side = self.side
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            side = 0 if key == Qt.Key.Key_Up else len(outlines) - 1
            if side != self.side:
                match = self.session.matches.other(self.side, self.row)
                index = match if match is not None else self._nearest(side, self._x(self.side, index))
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            index += -1 if key == Qt.Key.Key_Left else 1
        elif key in (Qt.Key.Key_Home, Qt.Key.Key_End):
            index = 0 if key == Qt.Key.Key_Home else len(outlines[side].blocks) - 1
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit()
            return
        else:
            return super().keyPressEvent(event)
        self.selected.emit(side, min(len(outlines[side].blocks) - 1, max(0, index)))

    def _nearest(self, side: int, x: float) -> int:
        return min(range(len(self.session.outlines[side].blocks)), key=lambda i: abs(self._x(side, i) - x))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.session.outlines and event.button() == Qt.MouseButton.LeftButton:
            side = int(len(self.session.outlines) == 2 and event.position().y() >= self.height() / 2)
            self.selected.emit(side, self._nearest(side, event.position().x()))
            self.setFocus()

    def _position(self, layout: Layout, top: float) -> float:
        fraction = max(0.0, min(1.0, top / (layout.viewport + layout.extent)))
        return 27 + (self.width() - 40) * fraction

    def _x(self, side: int, row: int) -> float:
        layout = self.session.samples[side].layout
        return self._position(layout, layout.tops[row])

    def _draw_marks(self, p: QPainter, ys: tuple[int, ...]) -> None:
        """Draw the fixed geometry in batches. This layer never contains text or page images."""
        s = self.session
        c = s.browser.colors
        pairs, headings, paragraphs = [], [], []
        if s.matches:
            for a, b in s.matches.pairs:
                pairs.append(QLineF(self._x(0, a), ys[0], self._x(1, b), ys[1]))
        for side, outline in enumerate(s.outlines):
            for i, block in enumerate(outline.blocks):
                x, y = self._x(side, i), ys[side]
                target, size = (headings, 6) if block.level else (paragraphs, 2)
                target.append(QLineF(x, y - size, x, y + size))
        for lines, color in ((pairs, c.line), (paragraphs, c.subtle), (headings, c.text)):
            if lines:
                p.setPen(QPen(QColor(color), 1))
                p.drawLines(lines)
        if s.matches:
            green = QColor(c.success)
            p.setPen(QPen(green, 1.8))
            for a, b in s.manual:
                x, y = self._x(0, a), self._x(1, b)
                p.drawLine(QPointF(x, ys[0]), QPointF(y, ys[1]))
                p.fillRect(QRectF(x - 3, ys[0] - 3, 6, 6), green)
                p.fillRect(QRectF(y - 3, ys[1] - 3, 6, 6), green)

    def _layer(self, p: QPainter, ys: tuple[int, ...]) -> None:
        s = self.session
        scale = self.devicePixelRatioF()
        key = (self.width(), self.height(), scale, s.browser.colors,
               tuple(sample.revision for sample in s.samples), s.matches)
        if key != self._key:
            w, h = ceil(self.width() * scale), ceil(self.height() * scale)
            self._key = self._ink = None
            if 0 < w * h <= 1_048_576:
                image = QPixmap(w, h)
                if not image.isNull():
                    image.setDevicePixelRatio(scale)
                    image.fill(Qt.GlobalColor.transparent)
                    painter = QPainter(image)
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    self._draw_marks(painter, ys)
                    painter.end()
                    self._ink, self._key = image, key
        if self._ink is not None:
            p.drawPixmap(0, 0, self._ink)
        else:
            self._draw_marks(p, ys)

    def paintEvent(self, event) -> None:
        session = self.session
        if not session.samples:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = session.browser.colors
        ink, accent = QColor(colors.text), QColor(colors.accent)
        line, green = QColor(colors.line), QColor(colors.success)
        p.setPen(QPen(accent if self.hasFocus() else line, 1))
        p.setBrush(QColor(colors.field))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 7, 7)
        ys = (18, self.height() - 18) if session.matches else (self.height() // 2,)
        for side, sample in enumerate(session.samples):
            y = ys[side]
            p.setPen(QPen(accent if side == self.side else ink))
            p.drawText(8, y + 4, "AB"[side])
            p.setPen(QPen(line, 1.5))
            p.drawLine(27, y, self.width() - 13, y)
            now = self._position(sample.layout, sample.top)
            end = self._position(sample.layout, sample.top + sample.layout.viewport)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(colors.tint))
            p.drawRoundedRect(QRectF(now, y - 7, end - now, 14), 2, 2)
        self._layer(p, ys)
        for side, i in self.marks:
            p.fillRect(QRectF(self._x(side, i) - 2, ys[side] - 12, 4, 4), accent)
        if 0 <= self.side < len(ys) and 0 <= self.row < len(session.outlines[self.side].blocks):
            y, x = ys[self.side], self._x(self.side, self.row)
            p.setPen(QPen(green, 2))
            p.drawLine(QPointF(x, y - 10), QPointF(x, y + 10))
            if session.matches and (mate := session.matches.other(self.side, self.row)) is not None:
                other = 1 - self.side
                p.drawLine(QPointF(x, y), QPointF(self._x(other, mate), ys[other]))
        for side, sample in enumerate(session.samples):
            p.setBrush(accent)
            p.setPen(QPen(QColor(colors.field), 1.5))
            p.drawEllipse(QPointF(self._position(sample.layout, sample.top), ys[side]), 5, 5)
        p.end()
