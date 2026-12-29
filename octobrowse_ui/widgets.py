"""Shared desktop controls for keyboard-driven browser tools."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QItemSelectionModel, Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent, QKeySequence, QResizeEvent, QShortcut
from PyQt6.QtWidgets import QDialog, QLabel, QLineEdit, QListWidget, QPushButton, QToolBar, QWidget


def label(text: str, role: str = "Hint") -> QLabel:
    widget = QLabel()
    widget.setObjectName(role)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setText(text)
    return widget


def button(text: str, callback: Callable, role: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(role)
    widget.setAutoDefault(False)
    widget.clicked.connect(callback)
    return widget


def shortcut(parent: QWidget, keys: str, callback: Callable) -> QShortcut:
    binding = QShortcut(QKeySequence(keys), parent)
    binding.activated.connect(callback)
    return binding


class SearchField(QLineEdit):
    """Navigate results without leaving the query or losing keyboard focus."""

    before_navigation = pyqtSignal()

    def __init__(self, results: QListWidget, placeholder: str) -> None:
        super().__init__()
        self.results = results
        self.setObjectName("SearchField")
        self.setClearButtonEnabled(True)
        self.setPlaceholderText(placeholder)
        self.setAccessibleName(placeholder)
        self.results.setObjectName("SearchResults")
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results.setTextElideMode(Qt.TextElideMode.ElideRight)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and not event.modifiers():
            self.before_navigation.emit()
            count = self.results.count()
            if count:
                offset = 1 if event.key() == Qt.Key.Key_Down else -1
                row = self.results.currentRow()
                for _ in range(count):
                    row = (row + offset) % count
                    if not self.results.isRowHidden(row):
                        self.results.setCurrentRow(row, QItemSelectionModel.SelectionFlag.ClearAndSelect)
                        break
            event.accept()
        else:
            super().keyPressEvent(event)


class ToolDialog(QDialog):
    """Constrain tools to the current display, including high-DPI laptops."""

    def __init__(self, parent: QWidget, title: str, width: int, height: int) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setObjectName("BrowserTool")
        self.setModal(True)
        available = self.screen().availableGeometry()
        self.resize(min(width, max(480, available.width() - 64)), min(height, max(400, available.height() - 80)))


class WorkspaceRail(QToolBar):
    """Keep each workspace action visible on shorter displays where possible."""

    _short = False

    def resizeEvent(self, event: QResizeEvent) -> None:
        short = event.size().height() < 630
        if short != self._short:
            self._short = short
            self.setStyleSheet("""
                QToolBar#WorkspaceRail { spacing: 1px; padding-top: 4px; padding-bottom: 4px; }
                QToolBar#WorkspaceRail::separator { margin-top: 2px; margin-bottom: 2px; }
                QToolBar#WorkspaceRail QToolButton {
                    min-height: 20px; max-height: 22px; padding-top: 2px; padding-bottom: 2px;
                }
            """ if short else "")
        super().resizeEvent(event)
