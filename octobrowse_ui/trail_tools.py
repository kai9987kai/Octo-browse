"""Shared boundaries for explicit, standard-window board operations."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from html import escape
from typing import TYPE_CHECKING

from PyQt6.QtGui import QColor, QFont, QTextCharFormat
from PyQt6.QtWidgets import (
    QBoxLayout, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from octobrowse.protected_backup import Check
from octobrowse.research_archive import ResearchLibrary
from octobrowse_ui.backups import ArchiveJob
from octobrowse_ui.widgets import ToolDialog, button, label

if TYPE_CHECKING:
    from main import OctoBrowse


def standard(browser: OctoBrowse) -> bool:
    """No hidden views, private source access, or fallback to the other profile."""
    if browser.shutting_down:
        return False
    try:
        tab = browser.current_browser()
        if tab is None or tab.property("private") is not False:
            return False
        profile = tab.page().profile()
        return profile is browser.profile_for_tab(False) and not profile.isOffTheRecord()
    except RuntimeError:
        return False  # Qt may have deleted a view before a queued result arrives.


def snapshot(browser: OctoBrowse) -> ResearchLibrary:
    return ResearchLibrary(tuple(deepcopy(browser.notes)), browser.settings.boards)


def single(text: str, limit: int = 96) -> str:
    line = " ".join(text.split())
    return line if len(line) <= limit else line[:limit - 1] + "…"


def tooltip(text: str) -> str:
    """Qt auto-detects rich text in tooltips. Treat imported labels literally."""
    return f"<p>{escape(text)}</p>"


def wrap(text: str, role: str = "Hint") -> QLabel:
    widget = label(text, role)
    widget.setWordWrap(True)
    return widget


def plain(title: str) -> QPlainTextEdit:
    field = QPlainTextEdit()
    field.setAccessibleName(title)
    field.setReadOnly(True)
    field.setUndoRedoEnabled(False)
    field.setTabChangesFocus(True)
    return field


def context(text: str, start: int, end: int, spans) -> tuple:
    before = ("…" if start > 160 else "") + text[max(0, start - 160):start]
    after = text[end:end + 220] + ("…" if end + 220 < len(text) else "")
    return ((before, False), *spans, (after, False))


def highlight(field: QPlainTextEdit, spans, ink: str, tint: str) -> None:
    """Insert original text directly. Offsets are Python text positions, never UTF-16 indices."""
    field.clear()
    cursor = field.textCursor()
    normal, mark = QTextCharFormat(), QTextCharFormat()
    mark.setForeground(QColor(ink))
    mark.setBackground(QColor(tint))
    mark.setFontWeight(QFont.Weight.Bold)
    for text, changed in spans:
        cursor.insertText(text, mark if changed else normal)
    cursor.setPosition(0)
    field.setTextCursor(cursor)
    field.setCurrentCharFormat(normal)
    field.verticalScrollBar().setValue(0)


class TrailWindow(ToolDialog):
    """One archive job owns a snapshot. A closed or private window never receives a result."""

    def __init__(self, browser: OctoBrowse, title: str, width: int = 1120, height: int = 770) -> None:
        super().__init__(browser, title, width, height)
        self.browser = browser
        self.colors = browser.colors
        self.job: ArchiveJob | None = None
        self._complete: Callable | None = None
        self._cancellable = True
        self._cancelled = False
        self._publishes_files = False
        self._leaving = False
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(18, 14, 18, 12)
        self.layout_box.setSpacing(10)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.body.setObjectName("TrailBody")
        self.body.setStyleSheet(f"QWidget#TrailBody {{background:{self.colors.panel};}}")
        self.scroll.setWidget(self.body)
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(2, 0, 2, 2)
        self.content.setSpacing(10)
        self.layout_box.addWidget(self.scroll, 1)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Operation in progress")
        self.progress.setRange(0, 0)
        self.progress.setFixedHeight(4)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.layout_box.addWidget(self.progress)
        self.footer = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.status = wrap("")
        self.status.setAccessibleName("Status")
        policy = self.status.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
        self.status.setSizePolicy(policy)
        self.footer.addWidget(self.status, 1)
        self.bar = QHBoxLayout()
        self.bar.addStretch()
        self.close_button = button("Close", self.reject)
        self.bar.addWidget(self.close_button)
        self.footer.addLayout(self.bar)
        self.layout_box.addLayout(self.footer)
        browser.tabs.currentChanged.connect(self.guard)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "bar"):
            stacked = event.size().width() < self.bar.minimumSize().width() + 295
            self.footer.setDirection(QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight)

    def guard(self) -> bool:
        if self._leaving:
            return False
        if not standard(self.browser):
            self._leaving = True
            self.body.hide()
            self.reject()
            self.status.clear()
            return False
        return True

    def work(self, message: str, operation: Callable[[Check], object], complete: Callable,
             *, cancellable: bool = True, publishes_files: bool = False) -> None:
        if self.job or not self.guard():
            return
        self._cancellable = cancellable
        self._cancelled = False
        self._publishes_files = publishes_files
        self.status.setText(message)
        self.progress.show()
        self.body.setEnabled(False)
        self.close_button.setText("Cancel" if cancellable else "Finishing…")
        self.close_button.setEnabled(cancellable)
        self._complete = complete
        self.job = job = ArchiveJob(operation, self)
        self.browser.archive_workers.append(job)
        job.finished.connect(self._received)
        job.start()

    def _received(self) -> None:
        job, complete = self.job, self._complete
        if job is None:
            return
        self.job = self._complete = None
        self.browser.archive_workers.remove(job)
        job.deleteLater()
        self.body.setEnabled(True)
        self.close_button.setText("Close")
        self.close_button.setEnabled(True)
        self.progress.hide()
        result, job.result = job.result, None
        if self._leaving:
            self.reject()
        elif self.guard():
            if job.problem:
                self.status.setText(single(job.problem, 240))
            elif self._cancelled and not self._publishes_files:
                # An interruption can arrive after the worker returned but
                # before Qt delivers the result. Don't advance the dialog.
                self.status.setText("Cancelled. Nothing was changed.")
            elif complete is not None:
                complete(result)

    def done(self, result: int) -> None:
        if self.job:
            if self._cancellable:
                self._cancelled = True
                self.job.requestInterruption()
                self.status.setText("Cancelling…")
            return
        self._leaving = True
        super().done(result)
