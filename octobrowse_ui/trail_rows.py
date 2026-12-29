"""Accessible, virtualized card and version lists for Evidence Trails."""

from __future__ import annotations

from PyQt6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate

from octobrowse.trails import CATEGORIES, LABELS, Track, Trails

from .chrome import Colors
from .trail_tools import single, tooltip

_TEXT = Qt.ItemDataRole.DisplayRole
_NAME = Qt.ItemDataRole.AccessibleTextRole
_DETAIL = Qt.ItemDataRole.AccessibleDescriptionRole
_CENTER = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft


class Rows(QAbstractListModel):
    """One list virtualizes the whole board. The other shows just the selected quote."""

    def __init__(self, parent: QListView, *, versions: bool) -> None:
        super().__init__(parent)
        self.versions = versions
        self.scan: Trails | None = None
        self.track: Track | None = None
        self.indices: tuple[int, ...] = ()

    def replace(self, scan: Trails | None, indices: tuple[int, ...], track: Track | None = None) -> None:
        self.beginResetModel()
        self.scan, self.indices, self.track = scan, indices, track
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.indices)

    def data(self, index, role=_TEXT):
        if (not index.isValid() or role not in (_TEXT, _NAME, _DETAIL, Qt.ItemDataRole.ToolTipRole)
                or not self.scan or not 0 <= index.row() < len(self.indices)):
            return None
        i = self.indices[index.row()]
        if self.track:
            page = self.scan.pages[i]
            text = f"Version {index.row() + 1}, {page.timestamp} · {LABELS[self.track.status(i)]} · {page.page.title}"
        else:
            row = self.scan.tracks[i]
            item = row.item
            ordinal = f"{item.number}.{item.index + 1}" if item.multiple else str(item.number)
            text = f"{ordinal}  {item.title} · {CATEGORIES[row.category]} · {single(item.quote or item.role, 144)}"
        return tooltip(text) if role == Qt.ItemDataRole.ToolTipRole else text


class Tile(QStyledItemDelegate):
    def __init__(self, parent: QListView, colors: Colors, rows: Rows) -> None:
        super().__init__(parent)
        self.p = colors
        self.rows = rows

    def sizeHint(self, option, index) -> QSize:
        height = max(18, option.fontMetrics.height())
        return QSize(146 if self.rows.versions else 112, 3 * height + 28)

    @staticmethod
    def _text(painter: QPainter, rect: QRect, text: str, color: str, bold: bool = False) -> None:
        font = painter.font()
        font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(color))
        text = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(rect.width(), 1))
        painter.drawText(rect, _CENTER, text)

    def paint(self, painter, option, index) -> None:
        rows, p = self.rows, self.p
        if not rows.scan or not 0 <= index.row() < len(rows.indices):
            return
        i = rows.indices[index.row()]
        painter.save()
        painter.setClipRect(option.rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(option.font)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        rect = option.rect.adjusted(3, 3, -3, -3)
        painter.setPen(QColor(p.accent if selected else p.line))
        painter.setBrush(QColor(p.tint if selected else p.hover if hovered else p.panel))
        painter.drawRoundedRect(rect, 8, 8)
        if selected:
            painter.fillRect(rect.x() + 1, rect.y() + 11, 3, rect.height() - 22, QColor(p.accent))
        height = (rect.height() - 14) // 3

        def line(n: int) -> QRect:
            return QRect(rect.x() + 12, rect.y() + 7 + height * n, rect.width() - 24, height)

        if rows.track:
            page = rows.scan.pages[i]
            state = rows.track.status(i)
            color = p.success if state in ("exact", "normalized") else p.danger if state == "missing" else p.subtle
            now = "  ·  Current" if index.row() == len(rows.indices) - 1 else ""
            self._text(painter, line(0), f"V{index.row() + 1}{now}", p.accent if selected else p.text, True)
            self._text(painter, line(1), page.timestamp[:10], p.subtle)
            self._text(painter, line(2), LABELS[state], color, True)
        else:
            track = rows.scan.tracks[i]
            item = track.item
            ordinal = f"{item.number}.{item.index + 1}" if item.multiple else str(item.number)
            self._text(painter, line(0), f"{ordinal}   {single(item.title)}", p.text, True)
            self._text(painter, line(1), single(item.quote or item.role), p.subtle)
            color = (p.success if track.category in ("current", "returned")
                     else p.danger if track.category in ("absent", "earlier") else p.subtle)
            self._text(painter, line(2), CATEGORIES[track.category], color, True)
            # The text reports status even when the glyphs are hidden.
            if rect.width() >= 240:
                indices = track.positions[-8:]
                for j, pos in enumerate(indices):
                    bit = 1 << pos
                    ink = (p.success if track.matches & bit else p.accent if track.repeated & bit
                           else p.danger if track.checked & bit else p.line)
                    x = rect.right() - 9 - 11 * (len(indices) - j)
                    painter.fillRect(x, line(2).center().y() - 4, 7, 9, QColor(ink))
        painter.restore()


class TrailList(QListView):
    def __init__(self, colors: Colors, *, versions: bool = False) -> None:
        super().__init__()
        self.rows = Rows(self, versions=versions)
        self.setModel(self.rows)
        self.setAccessibleName("Saved versions from oldest to current" if versions else "Board quotations")
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setItemDelegate(Tile(self, colors, self.rows))
        self.setSpacing(0)
        self.setStyleSheet(
            f"QListView {{background:{colors.base};border:1px solid {colors.line};border-radius:8px;padding:3px;}}"
            f"QListView:focus {{border-color:{colors.accent};}}"
        )
        if versions:
            self.setFlow(QListView.Flow.LeftToRight)
            self.setWrapping(False)
            self.setFixedHeight(3 * max(18, self.fontMetrics().height()) + 60)
            self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        else:
            self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setMinimumHeight(142)

    def select(self, row: int) -> None:
        idx = self.rows.index(row)
        self.setCurrentIndex(idx)
        self.scrollTo(idx, QAbstractItemView.ScrollHint.EnsureVisible)

    def position(self) -> int | None:
        row = self.currentIndex().row()
        return self.rows.indices[row] if 0 <= row < len(self.rows.indices) else None
