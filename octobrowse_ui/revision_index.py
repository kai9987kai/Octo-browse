"""Virtualized paragraph index and keyboard navigation over saved versions."""

from __future__ import annotations

import time
from collections.abc import Iterator

from PyQt6.QtCore import QAbstractListModel, QRect, QSignalBlocker, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (
    QComboBox, QHBoxLayout, QLineEdit, QListView, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from octobrowse.revision_map import FILTERS, KINDS, RevisionMap, Track
from .trail_tools import single
from .widgets import label


def description(track: Track) -> str:
    text = KINDS[track.kind]
    if track.turns or track.endpoints:
        text += "   ·   Order reversed"
    if track.repeated:
        text += "   ·   Repeats"
    return text


def color(c, track: Track, i: int) -> QColor:
    return QColor(c.accent if track.repeated & (1 << i) else c.success if track.present & (1 << i) else c.line)


class Paragraphs(QAbstractListModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.chart: RevisionMap | None = None
        self.ids: tuple[int, ...] = ()

    def replace(self, chart: RevisionMap | None, rows: tuple[int, ...]):
        self.beginResetModel()
        self.chart, self.ids = chart, rows
        self.endResetModel()

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.ids)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not self.chart or not index.isValid() or not 0 <= index.row() < len(self.ids):
            return None
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            track = self.chart.tracks[self.ids[index.row()]]
            return f"{description(track)}. {track.present.bit_count()} saves. {single(track.text[:250], 200)}"
        return None


class PassageCard(QStyledItemDelegate):
    """Only paint visible rows. Render all imported text with drawText, never HTML."""

    def __init__(self, parent, colors):
        super().__init__(parent)
        self.colors = colors

    def sizeHint(self, option, index):
        return QSize(150, max(76, option.fontMetrics.height() * 2 + 34))

    def paint(self, painter, option, index):
        painter.save()
        model = index.model()
        track = model.chart.tracks[model.ids[index.row()]]
        c, outer = self.colors, option.rect
        selected = option.state & QStyle.StateFlag.State_Selected
        painter.fillRect(outer, QColor(c.tint if selected else c.field))
        painter.setPen(QColor(c.line))
        painter.drawLine(outer.bottomLeft(), outer.bottomRight())
        if selected:
            painter.fillRect(QRect(outer.x(), outer.y(), 4, outer.height()), QColor(c.accent))
        area = outer.adjusted(12, 6, -12, -6)
        font = QFont(option.font)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        alignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        box = QRect(area.x(), area.y(), area.width(), metrics.height() + 2)
        text = single(track.text[:220], 180)
        painter.setPen(QColor(c.text))
        painter.drawText(box, alignment, metrics.elidedText(text, Qt.TextElideMode.ElideRight, area.width()))
        painter.setFont(option.font)
        painter.setPen(QColor(c.accent if selected else c.subtle))
        subtitle = description(track)
        line = box.translated(0, box.height() + 2)
        short = option.fontMetrics.elidedText(subtitle, Qt.TextElideMode.ElideRight, area.width())
        painter.drawText(line, alignment, short)
        n = len(model.chart.versions)
        width = min(area.width(), n * 38)
        start = area.bottom() - 7
        for i in range(n):
            x, right = width * i // n, width * (i + 1) // n
            painter.fillRect(area.x() + x, start, max(1, right - x - int(n * 4 < width)), 5, color(c, track, i))
        if selected and option.state & QStyle.StateFlag.State_HasFocus:
            painter.setPen(QPen(QColor(c.accent), 1, Qt.PenStyle.DotLine))
            painter.drawRect(outer.adjusted(1, 1, -1, -1))
        painter.restore()


class Index(QWidget):
    selected = pyqtSignal(int)

    def __init__(self, colors):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.mode = QComboBox()
        self.mode.setAccessibleName("Which paragraphs to list")
        self.mode.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mode.setMinimumContentsLength(12)
        for key, text in FILTERS.items():
            self.mode.addItem(text, key)
        self.total = label("")
        row = QHBoxLayout()
        row.addWidget(self.mode, 1)
        row.addWidget(self.total)
        box.addLayout(row)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter whole paragraphs")
        self.search.setAccessibleName("Filter the paragraph index by substring")
        self.search.setMaxLength(200)
        self.search.setClearButtonEnabled(True)
        box.addWidget(self.search)
        self.list = QListView()
        self.list.setObjectName("RevisionList")
        self.list.setStyleSheet(
            f"QListView#RevisionList {{background: {colors.field}; color: {colors.text}; "
            f"border: 1px solid {colors.line}; border-radius: 7px;}}"
            f"QListView#RevisionList:focus {{border: 1px solid {colors.accent};}}"
        )
        self.list.setAccessibleName("Paragraphs in order of first appearance")
        self.list.setUniformItemSizes(True)
        self.list.setMinimumSize(225, 206)
        self.list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.model = Paragraphs(self.list)
        self.list.setModel(self.model)
        self.list.setItemDelegate(PassageCard(self.list, colors))
        self.list.selectionModel().currentChanged.connect(self.choose)
        box.addWidget(self.list, 1)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.filter)
        self.slice = QTimer(self)
        self.slice.setSingleShot(True)
        self.slice.timeout.connect(self.advance)
        self.pending: Iterator[tuple[int, ...]] | None = None
        self.found: list[int] = []
        self.take_focus = False
        self.search.textChanged.connect(self.changed)
        self.search.returnPressed.connect(self.focus_first)
        self.mode.currentIndexChanged.connect(lambda: self.filter())
        self.chart: RevisionMap | None = None
        self._keep = -1

    def show_map(self, chart: RevisionMap | None, query: str = "") -> None:
        self.chart = None
        self.stop()
        self.model.replace(None, ())
        with QSignalBlocker(self.search):
            self.search.setText(query[:200])
        self.mode.setCurrentIndex(self.mode.findData(
            "all" if chart and (query or not any(t.changed for t in chart.tracks)) else "changed"
        ))
        self.total.clear()
        self._keep = -1
        self.chart = chart
        if chart:
            self.filter()

    def focus_first(self):
        if self.timer.isActive():
            self.filter()
        if self.pending:
            self.take_focus = True
        elif self.model.ids:
            self.list.setFocus()

    def trace(self, row: int):
        self.timer.stop()
        with QSignalBlocker(self.mode), QSignalBlocker(self.search):
            self.mode.setCurrentIndex(self.mode.findData("all"))
            self.search.clear()
        self._keep = row
        self.filter()
        self.list.scrollTo(self.list.currentIndex())

    def stop(self):
        self.timer.stop()
        self.slice.stop()
        self.take_focus = False
        self.pending = None
        self.found.clear()

    def changed(self):
        self.stop()
        if self.chart:
            self.timer.start(160)

    def filter(self) -> None:
        self.stop()
        if not self.chart:
            return
        mode, query = self.mode.currentData(), self.search.text()
        if mode == "all" and not query:
            self.publish(tuple(range(len(self.chart.tracks))))
        else:
            self.pending = self.chart.matches(mode, query)
            self.advance()

    def advance(self) -> None:
        if self.pending is None or self.chart is None:
            return
        deadline = time.perf_counter() + 0.005
        for batch in self.pending:
            self.found.extend(batch)
            if time.perf_counter() >= deadline:
                if self.model.ids:
                    self.model.replace(None, ())
                    self.selected.emit(-1)
                if self.pending is not None:
                    self.total.setText("Filtering…")
                    self.slice.start(1)
                return
        rows = tuple(self.found)
        self.pending = None
        self.found.clear()
        self.publish(rows)

    def publish(self, rows):
        self.total.setText(f"{len(rows):,} / {len(self.chart.tracks):,}")
        self.model.replace(self.chart, rows)
        if rows:
            self.list.setCurrentIndex(self.model.index(rows.index(self._keep) if self._keep in rows else 0))
            if self.take_focus and self.search.hasFocus():
                self.list.setFocus()
        else:
            self.selected.emit(-1)
        self.take_focus = False

    def choose(self, index):
        if self.chart and index.isValid() and 0 <= index.row() < len(self.model.ids):
            self._keep = self.model.ids[index.row()]
            self.selected.emit(self._keep)


class Strip(QWidget):
    """An exact cell per edition. The adjacent native combo provides the same values as text."""
    selected = pyqtSignal(int)

    def __init__(self, colors):
        super().__init__()
        self.colors = colors
        self.counts: tuple[int, ...] = ()
        self.track: Track | None = None
        self.current = 0
        self.setAccessibleName("Saved count history")
        self.setAccessibleDescription("Left and Right select an edition. Home and End jump to the ends.")
        self.setToolTip("Choose a save with the mouse or arrow keys. A dash means no match.")
        self.setFixedHeight(74)
        self.setMinimumWidth(268)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_track(self, track: Track | None, n: int) -> None:
        self.track = track
        self.counts = track.counts(n) if track else ()
        self.current = 0
        self.update()

    def show_version(self, i: int) -> None:
        if 0 <= i < len(self.counts):
            self.current = i
            self.update()

    def keyPressEvent(self, event):
        if self.counts and not event.modifiers():
            keys = {Qt.Key.Key_Left: self.current - 1, Qt.Key.Key_Right: self.current + 1,
                    Qt.Key.Key_Home: 0, Qt.Key.Key_End: len(self.counts) - 1}
            if event.key() in keys:
                self.selected.emit(max(0, min(len(self.counts) - 1, keys[event.key()])))
                return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if self.counts and event.button() == Qt.MouseButton.LeftButton:
            target = int(len(self.counts) * event.position().x() / self.width())
            self.selected.emit(max(0, min(len(self.counts) - 1, target)))
            self.setFocus()

    def paintEvent(self, event):
        if not self.track:
            return
        painter = QPainter(self)
        c, n = self.colors, len(self.counts)
        scale = max(self.counts)
        labelled = self.width() // n > painter.fontMetrics().horizontalAdvance(f"v{n}") + 12
        for i, value in enumerate(self.counts):
            x = self.width() * i // n
            w = self.width() * (i + 1) // n - x
            if i == self.current:
                painter.fillRect(x, 0, w, self.height(), QColor(c.tint))
            gap = min(5, w // 6)
            h = 3 + 15 * value // scale
            painter.fillRect(x + gap, 42 - h, w - 2 * gap, h, color(c, self.track, i))
            if labelled:
                painter.setPen(QColor(c.text))
                painter.drawText(QRect(x, 1, w, 20), Qt.AlignmentFlag.AlignCenter, str(value) if value else "–")
                painter.drawText(QRect(x, 45, w, 22), Qt.AlignmentFlag.AlignCenter, f"v{i + 1}")
            if i == self.current:
                painter.fillRect(x, self.height() - 4, w, 4, QColor(c.accent))
        if self.hasFocus():
            painter.setPen(QPen(QColor(c.accent), 1, Qt.PenStyle.DotLine))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()
