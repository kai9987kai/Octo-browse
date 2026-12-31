"""A disposable harbour lesson. The desktop and frozen builds use the same buttons and reports."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, Qt, QTimer
from PyQt6.QtWidgets import QApplication

from octobrowse.ferry_lesson import FERRY, FIELD, SHUTTLE, TITLE
from octobrowse.version import __version__

from .link_basket import BasketDialog
from .number_report import NumberReport
from .number_trails import NumberDialog
from .widgets import label

if TYPE_CHECKING:
    from main import OctoBrowse


def start(browser: OctoBrowse) -> None:
    if (getattr(browser.store, "isolated", False) is not True or browser.notes or browser.workspaces
            or browser.saved_pages.usage().copies):
        raise ValueError("Start the ferry lesson in an empty temporary profile.")
    browser.setWindowTitle(f"OctoBrowse {__version__}  ·  {TITLE}  ·  Temporary profile")
    badge = label("Temporary lesson", "PrivateBadge")
    badge.setToolTip("Closing discards this temporary profile. Explicitly saved reports remain on disk.")
    browser.statusBar().insertPermanentWidget(0, badge)
    dialog = BasketDialog(browser, example=True)
    browser._number_demo = dialog
    dialog.setWindowTitle(f"Link Basket    /    {TITLE}    /    Temporary profile")
    if browser.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating):
        dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        dialog.move(-4500, -4500)
    dialog.list.preset.setCurrentIndex(4)
    dialog.status.setText("Choose With saved copies, click Select only, then Number Trails.")
    QTimer.singleShot(0, dialog.show)


class DemoProbe(QObject):
    """Check the full example without touching the clipboard, exporting files or opening a URL."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.passed = False
        self.stage = 0
        self.deadline = time.monotonic() + 40
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(100)

    def step(self) -> bool | None:
        basket = self.browser._number_demo
        current = QApplication.activeModalWidget()
        if self.stage == 0:
            if current is not basket or not basket.isVisible():
                return None
            if len(basket.basket.links) != 3 or basket.basket.links[0].count != 2 or basket.go.isEnabled():
                return False
            basket.list.apply.click()
            if basket.basket.urls != (FERRY, SHUTTLE):
                return False
            basket.list.remove.click()
            basket.list.undo.click()
            if basket.basket.urls != (FERRY, SHUTTLE) or not basket.numbers.isEnabled():
                return False
            QTimer.singleShot(0, basket.numbers.click)
        elif self.stage == 1:
            if not isinstance(current, NumberDialog) or current.job or not current.results.data:
                return None
            r = current.results
            if (r.data.copies != 9 or r.indices("change") != (2, 6) or r.indices("gap") != (3, 4)
                    or r.chart.plot.values[3:5] != (None, None) or not r.next_crossing.isEnabled()):
                return False
            r.next_crossing.click()
            if r.chart.index != 2 or "Crossing time: 75 min" not in r.detail.excerpt.toPlainText():
                return False
            r.detail.mark.click()
            r.select(6)
            if "−20 min" not in r.detail.comparison.text():
                return False
            QTimer.singleShot(0, current.report.click)
        elif self.stage == 2:
            if not isinstance(current, NumberReport):
                return None
            if FERRY in current.report.html() or "−15 min" not in current.preview.toPlainText():
                return False
            current.identify.click()
            if FERRY not in current.report.html():
                return False
            current.reject()
        elif self.stage == 3:
            if not isinstance(current, NumberDialog):
                return None
            current.results.switch.click()
            if current.results.table.rowCount() != 2 or not current.results.series.latest:
                return False
            current.results.select(1)
            current.results.switch.click()
            if current.results.detail.page.page.url != SHUTTLE:
                return False
            current.search.find.click()
        elif self.stage == 4:
            if not isinstance(current, NumberDialog) or current.job:
                return None
            index = current.index
            if index.table.rowCount() != 4 or index.table.item(0, 0).text() != "Seats available":
                return False
            index.filter.setText("Crossing")
            if index.table.rowCount() != 1 or current.search.field.currentText() != FIELD:
                return False
            index.trace.click()
        elif self.stage == 5:
            if not isinstance(current, NumberDialog) or current.job:
                return None
            if current.results.indices("crossing") != (2,):
                return False
            current.reject()
        else:
            if current is not basket or self.browser.archive_workers:
                return None
            return not (self.browser.workspaces or self.browser.notes or self.browser.saved_pages.usage().copies)
        self.stage += 1
        return None

    def check(self) -> None:
        try:
            result = self.step()
        except (ValueError, RuntimeError, AttributeError, IndexError, ImportError):
            result = False
        if result is None and time.monotonic() < self.deadline:
            return
        self.passed = result is True
        self.timer.stop()
        current = QApplication.activeModalWidget()
        if current is not None and current is not self.browser._number_demo:
            current.close()
        self.browser._number_demo.reject()
        self.browser.close()
