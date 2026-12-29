"""Exercise the actual lesson and its controls in an empty disposable profile."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, Qt, QTimer

from octobrowse.trail_lesson import DEPARTURE, TITLE
from octobrowse.version import __version__

from .trail_view import TrailDialog
from .widgets import label

if TYPE_CHECKING:
    from main import OctoBrowse


def start(browser: OctoBrowse) -> None:
    if getattr(browser.store, "isolated", False) is not True or browser.notes or browser.saved_pages.usage().copies:
        raise ValueError("This lesson needs an empty temporary profile.")
    browser.setWindowTitle(f"OctoBrowse {__version__}  ·  {TITLE}  ·  Temporary profile")
    badge = label("Temporary lesson", "PrivateBadge")
    badge.setToolTip("Closing discards the lesson profile. Exports you explicitly save are kept.")
    browser.statusBar().insertPermanentWidget(0, badge)
    dialog = TrailDialog(browser, example=True)
    browser._trails_demo = dialog
    dialog.setWindowTitle(f"Evidence Trails    /    {TITLE}    /    Temporary profile")
    if browser.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating):
        dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        dialog.move(-4500, -4500)
    QTimer.singleShot(0, dialog.show)


class DemoProbe(QObject):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.passed = False
        self.deadline = time.monotonic() + 30
        self.stage = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(90)

    def step(self) -> bool | None:
        dialog = self.browser._trails_demo
        if not dialog.isVisible() or not dialog.data or dialog._reading or dialog.delay.isActive():
            return None
        scan = dialog.data.scan
        if self.stage == 0:
            if (not dialog.example or not dialog.pack or len(dialog.pack.selected) != 2
                    or not dialog.pack.minimum or len(scan.tracks) != 6 or "23:15" not in dialog.excerpt.toPlainText()
                    or "Possible edit" not in dialog.observation.text() or dialog.quote.toPlainText() != DEPARTURE):
                return False
            dialog.last_match.click()
        elif self.stage == 1:
            if DEPARTURE not in dialog.excerpt.toPlainText() or dialog.versions.position() != 0:
                return False
            dialog.search.setText("Late tickets")
        else:
            row = dialog.cards.position()
            return (row is not None and scan.tracks[row].category == "returned"
                    and dialog.cards.rows.rowCount() == 1 and dialog.transfer.isEnabled()
                    and not dialog.jump.isEnabled() and not self.browser.notes
                    and not self.browser.saved_pages.usage().copies)
        self.stage += 1
        return None

    def check(self) -> None:
        try:
            result = self.step()
        except (AttributeError, RuntimeError, ValueError, IndexError):
            result = False
        if result is None and time.monotonic() < self.deadline:
            return
        self.timer.stop()
        self.passed = result is True
        self.browser._trails_demo.reject()
        self.browser.close()
