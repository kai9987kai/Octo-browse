"""A keyboard-accessible native list with color-coded research cards."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import QModelIndex, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QKeyEvent, QPainter, QPen
from PyQt6.QtWidgets import QListWidget, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from .chrome import Colors, colors
from .highlights import COLORS

DATA = Qt.ItemDataRole.UserRole
_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


@dataclass(frozen=True, slots=True)
class CardDisplay:
    note_id: str
    role: str
    color: int
    host: str
    title: str
    excerpt: str


def _font(base: QFont, size: int, bold: bool = False) -> QFont:
    font = QFont(base)
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return font


class CardDelegate(QStyledItemDelegate):
    def __init__(self, parent: QListWidget) -> None:
        super().__init__(parent)
        self.colors: Colors = colors(False)
        self.labels: dict[str, str] = {}

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        return QSize(0, 120)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        card = index.data(DATA)
        if not isinstance(card, CardDisplay):
            return
        p = self.colors
        active = option.state & QStyle.StateFlag.State_Selected
        hover = option.state & QStyle.StateFlag.State_MouseOver
        box = option.rect.adjusted(2, 3, -4, -5)
        if box.width() <= 40:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(p.tint if active else p.panel))
        focused = option.state & QStyle.StateFlag.State_HasFocus
        painter.setPen(QPen(QColor(p.accent if active or hover else p.line), 2 if focused else 1))
        painter.drawRoundedRect(box, 10, 10)
        left, top, width = box.x() + 13, box.y() + 10, box.width() - 26
        painter.setFont(_font(option.font, 11, True))
        pill_width = painter.fontMetrics().horizontalAdvance(card.role) + 18
        pill = QRect(left, top, pill_width, 20)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(COLORS[card.color]))
        painter.drawRoundedRect(pill, 6, 6)
        painter.setPen(QColor("#19223b"))
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, card.role)
        status = self.labels.get(card.note_id, "")
        status_width = painter.fontMetrics().horizontalAdvance(status) + 11 if status else 0
        if status:
            painter.setPen(QColor(p.success if status == "Marked" else p.subtle))
            painter.drawText(QRect(left, top, width, 20), _RIGHT, status)
        painter.setPen(QColor(p.subtle))
        painter.setFont(_font(option.font, 12))
        host = QRect(left + pill_width + 9, top, width - pill_width - status_width - 9, 20)
        if host.width() > 15:
            painter.drawText(host, _LEFT, painter.fontMetrics().elidedText(
                card.host, Qt.TextElideMode.ElideMiddle, host.width()
            ))
        painter.setPen(QColor(p.text))
        painter.setFont(_font(option.font, 14, True))
        painter.drawText(QRect(left, top + 24, width, 23), _LEFT, painter.fontMetrics().elidedText(
            card.title, Qt.TextElideMode.ElideRight, width
        ))
        painter.setPen(QColor(p.subtle))
        painter.setFont(_font(option.font, 13))
        metrics = QFontMetrics(painter.font())
        preview = card.excerpt
        first = metrics.elidedText(preview, Qt.TextElideMode.ElideRight, width)
        if first != preview:
            first = first.removesuffix("…")
            split = first.rfind(" ")
            if split > len(first) // 2:
                first = first[:split]
        rest = preview[len(first):].strip()
        painter.drawText(QRect(left, top + 49, width, 20), _LEFT, first)
        painter.drawText(QRect(left, top + 68, width, 20), _LEFT,
                         metrics.elidedText(rest, Qt.TextElideMode.ElideRight, width))
        painter.restore()


class CardList(QListWidget):
    move_requested = pyqtSignal(int)
    remove_requested = pyqtSignal()
    edit_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("BoardCards")
        self.setAccessibleName("Board cards")
        self.setAccessibleDescription("Enter locates a quote. Ctrl+Up and Ctrl+Down reorder. Delete removes a card.")
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.delegate = CardDelegate(self)
        self.setItemDelegate(self.delegate)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.move_requested.emit(-1 if event.key() == Qt.Key.Key_Up else 1)
        elif event.key() == Qt.Key.Key_Delete and not event.modifiers():
            self.remove_requested.emit()
        elif event.key() == Qt.Key.Key_F2 and not event.modifiers():
            self.edit_requested.emit()
        else:
            super().keyPressEvent(event)
