"""Temporary-session welcome and close review. Only installed on an explicit isolated launch."""

from __future__ import annotations

import sqlite3
import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QMessageBox, QVBoxLayout

from .trail_tools import standard, wrap
from .widgets import ToolDialog, button, label

if TYPE_CHECKING:
    from pathlib import Path

    from main import OctoBrowse

NOTICE = (
    "OctoBrowse uses a separate folder on disk and removes it on normal exit. "
    "Tabs, history, notes, settings and saved pages in this session go away. "
    "Downloads, exports and changes you make on websites stay."
)


def cleanup_warning(directory: Path) -> None:
    """Only the person who opened the temporary session sees the path."""
    box = QMessageBox()
    box.setWindowTitle("Temporary session")
    box.setIcon(QMessageBox.Icon.Warning)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText("OctoBrowse could not finish removing the temporary profile. Some data may remain.")
    box.setInformativeText(str(directory))
    box.exec()


class SessionPanel(ToolDialog):
    def __init__(self, owner: TemporarySession, closing: bool):
        browser = owner.browser
        super().__init__(browser, "Temporary session", 656, 359 if closing else 395)
        self.owner = owner
        self.closing = closing
        self.public = standard(browser)
        self.counts = ()
        colors = browser.colors
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        scope = label("TEMPORARY SESSION")
        scope.setStyleSheet(f"color:{colors.accent}; font-weight:600; letter-spacing:1px")
        layout.addWidget(scope)
        layout.addWidget(label("Before you close" if closing else "Work in a separate profile", "PaletteTitle"))
        layout.addWidget(wrap(NOTICE, "Body"))
        if self.public:
            try:
                copies = browser.saved_pages.usage().copies
            except (OSError, sqlite3.Error, RuntimeError):
                copies = "?"
            self.counts = (len(browser.notes), copies, len(browser.bookmarks), len(browser.todos))
            summary = QFrame()
            summary.setObjectName("SessionCounts")
            summary.setStyleSheet(f"QFrame#SessionCounts {{background:{colors.tint};border-radius:12px;}}")
            bar = QHBoxLayout(summary)
            bar.setContentsMargins(16, 12, 12, 12)
            for text, n in zip(("Notes", "Saved copies", "Bookmarks", "Tasks"), self.counts, strict=True):
                column = QVBoxLayout()
                column.setSpacing(3)
                number = label(str(n), "PaletteTitle")
                number.setAccessibleName(f"{text} in this session, {n}")
                column.addWidget(number)
                column.addWidget(label(text))
                bar.addLayout(column, 1)
            layout.addWidget(summary)
            self.hint = wrap("Backups cover notes, boards and saved pages. Save other work separately."
                             if closing else "Try a transfer here before adding it to your usual profile. "
                             "Websites can still see your visits.")
            layout.addWidget(self.hint)
            tools = QGridLayout()
            tools.setHorizontalSpacing(10)
            tools.setVerticalSpacing(8)
            if not closing:
                self.transfer = button("Guided Transfer…", lambda: self.route(browser.open_guided_transfer))
                self.trails = button("Evidence Trails…", lambda: self.route(browser.open_evidence_trails))
                tools.addWidget(self.transfer, 0, 0)
                tools.addWidget(self.trails, 0, 1)
            self.research = button("Research Backup…", lambda: self.route(browser.open_research_backup))
            self.pages = button("Page backups…", lambda: self.route(browser.open_page_backups))
            self.pages.setAccessibleName("Saved Pages backup and restore")
            tools.addWidget(self.research, 1, 0)
            tools.addWidget(self.pages, 1, 1)
            layout.addLayout(tools)
        else:
            layout.addWidget(wrap("Return to a standard tab to review counts or use the backup tools.", "EmptyState"))
        layout.addStretch()
        footer = QHBoxLayout()
        self.keep = button("Keep working" if closing else "Continue to browser", self.reject, "Primary")
        self.keep.setDefault(True)
        if closing:
            self.end = button("End session", self.accept, "Danger")
            self.end.setAccessibleName("End temporary session")
            footer.addWidget(self.end)
            footer.addStretch()
        else:
            footer.addWidget(wrap("Reopen this panel from the status bar."), 1)
        footer.addWidget(self.keep)
        layout.addLayout(footer)
        self.keep.setFocus()

    def route(self, action) -> None:
        if self.owner.panel is self and standard(self.owner.browser):
            self.reject()
            action()


class TemporarySession(QObject):
    def __init__(self, browser: OctoBrowse):
        if getattr(browser.store, "isolated", False) is not True or hasattr(browser, "_temporary_session"):
            raise ValueError("A new temporary profile is required.")
        super().__init__(browser)
        self.browser = browser
        self.panel: SessionPanel | None = None
        self.ending = False
        browser._temporary_session = self
        browser.setWindowTitle(browser.windowTitle() + "   ·   Temporary session")
        self.badge = button("Temporary session…", lambda: self.show())
        self.badge.setToolTip(NOTICE)
        self.badge.setAccessibleDescription(NOTICE)
        browser.statusBar().insertPermanentWidget(0, self.badge)
        browser.installEventFilter(self)
        browser.tabs.currentChanged.connect(self.refresh)
        QTimer.singleShot(0, self.welcome)

    def welcome(self) -> None:
        if self.panel is None:
            self.show()

    def refresh(self) -> None:
        if self.panel is not None and self.panel.public != standard(self.browser):
            self.show(self.panel.closing)

    def show(self, closing: bool = False) -> None:
        if self.ending or self.browser.shutting_down:
            return
        if self.panel is not None:
            self.panel.reject()
        dialog = SessionPanel(self, closing)
        self.panel = dialog
        if self.browser.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating):
            dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            dialog.move(-4000, -4000)
        dialog.finished.connect(self.finished)
        dialog.show()

    def finished(self, result: int) -> None:
        panel = self.panel
        if panel is None or self.sender() is not panel:
            return
        self.panel = None
        panel.deleteLater()
        if panel.closing and result == panel.DialogCode.Accepted.value:
            self.ending = True
            QTimer.singleShot(0, self.browser.close)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Close and not self.ending and not self.browser.shutting_down:
            event.ignore()
            if not self.panel or not self.panel.closing:
                self.show(closing=True)
            return True
        return False


class TemporaryProbe(QObject):
    """Exercise the disposable profile, dismiss, cancel and confirm paths in a frozen build."""

    def __init__(self, browser: OctoBrowse):
        super().__init__(browser)
        self.owner = browser._temporary_session
        self.passed = False
        self.deadline = time.monotonic() + 20
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(100)

    def exercise(self) -> bool:
        owner, b = self.owner, self.owner.browser
        panel = owner.panel
        if (not panel or panel.closing or panel.counts != (0, 0, 0, 0)
                or any((b.settings.openai_api_key, b.settings.news_api_key, b.settings.weather_api_key))
                or not b.store.isolated or not owner.badge.isVisible()):
            return False
        panel.keep.click()
        owner.badge.click()
        if not owner.panel or owner.panel.closing:
            return False
        owner.panel.reject()
        if b.close() or not owner.panel or not owner.panel.closing:
            return False
        owner.panel.keep.click()
        if owner.ending or not b.isVisible() or b.close() or not owner.panel or not owner.panel.closing:
            return False
        owner.panel.end.click()
        return owner.ending

    def check(self) -> None:
        if not self.owner.panel and time.monotonic() < self.deadline:
            return
        self.timer.stop()
        try:
            self.passed = self.exercise()
        except (AttributeError, RuntimeError, ValueError):
            self.passed = False
        if not self.passed:
            self.owner.ending = True
            if self.owner.panel:
                self.owner.panel.reject()
            self.owner.browser.close()
