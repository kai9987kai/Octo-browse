"""Compact, keyboard-selectable counts with text equivalents for the visual bars."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QHeaderView, QStyle, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
)

from .chrome import Colors
from .trail_tools import tooltip


@dataclass(frozen=True, slots=True)
class Column:
    title: str
    note: str
    values: tuple[int, ...]


class _Bars(QStyledItemDelegate):
    def paint(self, painter, option, index) -> None:
        super().paint(painter, option, index)
        fraction = index.data(Qt.ItemDataRole.UserRole)
        if not fraction:
            return
        brush = index.data(Qt.ItemDataRole.ForegroundRole)
        selected = option.state & QStyle.StateFlag.State_Selected
        color = QColor("#ffffff") if selected else brush.color()
        rect = option.rect
        length = max(2, round((rect.width() - 18) * fraction))
        painter.fillRect(rect.x() + 9, rect.bottom() - 6, length, 3, color)


class CountStrip(QTableWidget):
    """One selectable column per step. Each row explicitly defines its denominator."""

    def __init__(self, colors: Colors) -> None:
        super().__init__()
        self.colors = colors
        self.setItemDelegate(_Bars(self))
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectColumns)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.horizontalHeader().sectionClicked.connect(lambda column: self.setCurrentCell(0, column))
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.setShowGrid(False)
        self.setCornerButtonEnabled(False)
        self.setStyleSheet(
            f"QTableWidget {{background:{colors.panel};border:1px solid {colors.line};border-radius:7px;}}"
            f"QHeaderView::section {{background:{colors.base};color:{colors.subtle};border:none;padding:3px;}}"
            f"QTableCornerButton::section {{background:{colors.base};border:none;}}"
            f"QTableWidget::item {{border:2px solid {colors.panel};border-radius:5px;padding-bottom:3px;}}"
            f"QTableWidget::item:selected {{color:white;background:{colors.primary};}}"
            f"QTableWidget:focus {{border:1px solid {colors.accent};}}"
        )

    def populate(self, columns: list[Column], labels: list[str], scales: list[int], index: int) -> None:
        with QSignalBlocker(self):
            self.clear()
            self.setColumnCount(len(columns))
            self.setRowCount(len(labels))
            self.verticalHeader().setFixedWidth(max(32, max(map(self.fontMetrics().horizontalAdvance, labels)) + 20))
            self.setVerticalHeaderLabels(labels)
            for i, column in enumerate(columns):
                heading = QTableWidgetItem(column.title)
                hint = tooltip(column.note)
                heading.setToolTip(hint)
                self.setHorizontalHeaderItem(i, heading)
                for row, (count, total) in enumerate(zip(column.values, scales, strict=True)):
                    item = QTableWidgetItem(f"{count:,}")
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    item.setToolTip(hint)
                    info = f"{column.title}, {labels[row]}, {count}. {column.note}"
                    item.setData(Qt.ItemDataRole.AccessibleTextRole, info)
                    if count:
                        item.setForeground(QColor(self.colors.accent if row == 0 else self.colors.success))
                        item.setData(Qt.ItemDataRole.UserRole, count / total)
                        font = item.font()
                        font.setBold(True)
                        item.setFont(font)
                    else:
                        item.setForeground(QColor(self.colors.subtle))
                    self.setItem(row, i, item)
            self.setCurrentCell(0, index)
            self._fit()

    def _fit(self) -> None:
        if not self.columnCount():
            return
        header = self.horizontalHeader()
        width = (self.width() - self.verticalHeader().width() - 2) // self.columnCount()
        header.setDefaultSectionSize(max(self.fontMetrics().horizontalAdvance("120,000") + 20, width))
        self.verticalHeader().setDefaultSectionSize(max(34, self.fontMetrics().height() + 16))
        height = header.sizeHint().height() + self.verticalHeader().length() + 4
        if header.length() > self.width() - self.verticalHeader().width() - 2:
            height += self.horizontalScrollBar().sizeHint().height()
        self.setFixedHeight(height)
        if self.currentItem():
            self.scrollToItem(self.currentItem())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()
