"""Temporary interactive lesson and an offline check of the packaged review dialogs."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, Qt, QTimer
from PyQt6.QtWidgets import QApplication

from octobrowse.trail_lesson import NIGHT, STATION, TITLE
from octobrowse.version import __version__
from octobrowse.workspaces import make_workspace

from .phrase_timeline import TimelineDialog
from .widgets import label

if TYPE_CHECKING:
    from main import OctoBrowse


def start(browser: OctoBrowse) -> None:
    if (getattr(browser.store, "isolated", False) is not True or browser.notes or browser.workspaces
            or browser.saved_pages.usage().copies):
        raise ValueError("This lesson needs an empty temporary profile.")
    browser.setWindowTitle(f"OctoBrowse {__version__}  ·  {TITLE}  ·  Temporary profile")
    badge = label("Temporary lesson", "PrivateBadge")
    badge.setToolTip("Closing discards the lesson profile. Files you explicitly export are kept.")
    browser.statusBar().insertPermanentWidget(0, badge)
    dialog = TimelineDialog(browser)
    browser._timeline_demo = dialog
    dialog.setWindowTitle(f"Phrase Timeline    /    {TITLE}    /    Temporary profile")
    if browser.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating):
        dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        dialog.move(-4500, -4500)
    QTimer.singleShot(0, dialog.show)
    QTimer.singleShot(0, dialog.search.try_example.click)


def _workspace(browser: OctoBrowse) -> bool:
    """Inspect a fictional split in the temporary window. Never submit a navigation."""
    from .workspace_plan import PlanDialog

    if browser.workspaces:
        return False
    original = browser.workspaces
    try:
        browser.workspaces = [make_workspace(TITLE, [
            {"url": NIGHT, "split": {"partner": 1, "layout": "columns", "share": 500}},
            {"url": STATION},
        ])]
        d = PlanDialog(browser)
        try:
            return bool(d.requested and d.requested.indices == (0, 1) and d.requested.pairs == 1)
        finally:
            d.reject()
            d.deleteLater()
    finally:
        browser.workspaces = original


class DemoProbe(QObject):
    """Follow the same asynchronous path as the interactive lesson. No files are exported."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.passed = False
        self.deadline = time.monotonic() + 40
        self.stage = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(100)

    def step(self) -> bool | None:
        from .trail_exchange import ExchangeDialog
        from .transfer_gaps import GapDialog

        d = self.browser._timeline_demo
        current = QApplication.activeModalWidget()
        if self.stage < 2:
            if not d.isVisible() or d.job or d._reading or d._delay.isActive() or not d.results.right.page:
                return None
            if not self.stage:
                if (d.results.data.copies != 6 or d.results.strip.columnCount() != 4
                        or "23:40" not in d.results.left.excerpt.toPlainText()
                        or "23:15" not in d.results.right.excerpt.toPlainText()):
                    return False
                d.results.strip.setCurrentCell(1, 3)
            else:
                if d.results.right.version.copy_id != 6 or not d.transfer.isVisible():
                    return False
                d.transfer.click()
        elif self.stage == 2:
            if not isinstance(current, ExchangeDialog) or current.job:
                return None
            if not current.example or len(current.selection.pair().pages) != 2:
                return False
            current.selection.review.click()
        elif self.stage == 3:
            if not isinstance(current, GapDialog):
                return None
            current.curve.setCurrentCell(0, 2)
            current.suggest.click()
            if len(current.additions) != 2 or "4 of 6" not in current.tally.text():
                return False
            current.apply.click()
        elif self.stage == 4:
            if not isinstance(current, ExchangeDialog) or current.job:
                return None
            if len(current.selection.pair().pages) != 4:
                return False
            current.selection.undo_additions.click()
            if len(current.selection.pair().pages) != 2 or current.saved:
                return False
            current.reject()
        else:
            if current is not d or self.browser.archive_workers:
                return None
            return _workspace(self.browser) and not self.browser.saved_pages.usage().copies and not self.browser.notes
        self.stage += 1
        return None

    def check(self) -> None:
        try:
            result = self.step()
        except (AttributeError, RuntimeError, ValueError, IndexError, ImportError):
            result = False
        if result is None and time.monotonic() < self.deadline:
            return
        self.timer.stop()
        self.passed = result is True
        current = QApplication.activeModalWidget()
        if current and current is not self.browser._timeline_demo:
            current.close()
        self.browser._timeline_demo.reject()
        self.browser.close()
