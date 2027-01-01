"""Harbor Post. Three exercises using actual split tabs in a disposable profile."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PyQt6 import sip
from PyQt6.QtCore import QObject, QTimer, QUrl
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWidgets import QApplication

from octobrowse.post_lesson import EXAMPLES, ROOT, TITLE, page
from octobrowse.table_match import align
from octobrowse.version import __version__
from .map_demo import LocalOnly
from .tab_search import Document
from .table_lens import TableLens
from .widgets import button, label

if TYPE_CHECKING:
    from main import OctoBrowse


def start(browser: OctoBrowse) -> None:
    if (getattr(browser.store, "isolated", False) is not True or browser.notes or browser.workspaces
            or browser.saved_pages.usage().copies):
        raise ValueError("Start Harbor Post in an empty temporary profile.")
    browser._table_demo = Lesson(browser)


class Lesson(QObject):
    def __init__(self, b: OctoBrowse) -> None:
        super().__init__(b)
        self.browser = b
        self.docs: tuple[Document, ...] = ()
        self.index = 0
        b.setWindowTitle(f"OctoBrowse {__version__}  ·  {TITLE}  ·  Temporary profile")
        b.settings.compact_rail = True
        b._sync_rail_width()
        b.apply_browser_chrome_style()
        self.badge = label("Offline lesson", "PrivateBadge")
        self.buttons = tuple(button(name, lambda _=False, n=i: self.open(n))
                             for i, name in enumerate(("1  Rates", "2  Totals", "3  Tie")))
        for i, widget in enumerate((self.badge, *self.buttons)):
            b.statusBar().insertPermanentWidget(i, widget)
            widget.setEnabled(not i)
        self.network = LocalOnly(self)
        self.views = tuple(b.add_tab(QUrl("about:blank"), name) for name in ("April", "May"))
        for view in self.views:
            view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
            view.page().setUrlRequestInterceptor(self.network)
        if not b.tabs.split(*self.views):
            raise ValueError("Harbor Post needs two standard tabs.")
        self.pair = b.tabs.active_pair
        for i, view in enumerate(self.views):
            view.setHtml(page(i), QUrl(f"{ROOT}/dispatch/{i}"))
        self.deadline = time.monotonic() + 35
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.load)
        self.timer.start(80)

    def available(self) -> bool:
        b = self.browser
        return (not b.shutting_down and not b.tabs.page_fullscreen and b.tabs.active_pair is self.pair
                and all(not sip.isdeleted(v) and b.tabs.indexOf(v) >= 0 for v in self.views))

    def load(self) -> None:
        if not self.available() or time.monotonic() > self.deadline:
            self.timer.stop()
            return
        if not all(v.isVisible() and v.property("load_ok") and not v.property("loading")
                   and v.url().toString() == f"{ROOT}/dispatch/{i}"
                   and v.title() == f"{TITLE} · {('April', 'May')[i]}" for i, v in enumerate(self.views)):
            return
        self.timer.stop()
        self.docs = tuple(Document.capture(v, i) for i, v in enumerate(self.views))
        for btn in self.buttons:
            btn.setEnabled(True)
        self.open(0)

    def open(self, i: int) -> None:
        b = self.browser
        if (not self.available() or not self.docs or not all(doc.current(b) for doc in self.docs)
                or getattr(b, "_table_lens", None) is not None):
            b.set_status("Choose the original split, or open Table Lens and use Examples.")
            return
        self.index = i
        b.compare_pane_tables()
        if lens := getattr(b, "_table_lens", None):
            lens.session.ready.connect(self.show)

    def show(self) -> None:
        lens = getattr(self.browser, "_table_lens", None)
        if not lens:
            return
        lens.session.ready.disconnect(self.show)
        # Only preselect fields on the exact fictional sources we created.
        if (not self.available() or not all(doc.current(self.browser) for doc in self.docs)
                or tuple(doc.view for doc in lens.session.docs) != self.views):
            return
        i = self.index
        a, b = EXAMPLES[i]()
        for group, t in zip(lens.options, (a, b), strict=True):
            if i >= len(group) or group[i].table != t:
                return
        for combo in lens.pickers:
            combo.setCurrentIndex(i + 1)
        keys = ((0, 0), (1, 1)) if i == 1 else ((0, 0),)
        lens._set_join(align(a, b, keys))
        lens.tabs.setCurrentWidget(lens.totals if i == 1 else lens.mix)
        lens.status.setText((
            "1 of 3   ·   Drag the shared mix. Both routes improved. Close Table Lens and select 2 Totals below.",
            "2 of 3   ·   Try Paired, then All. Inspect North at dusk to check grams against kilograms.",
            "3 of 3   ·   Move the slider to each end, then Find tie. Neither shift wins for every mix.",
        )[i])


class DemoProbe(QObject):
    """Exercise all three live tables through the packaged application."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.stage = 0
        self.passed = False
        self.deadline = time.monotonic() + 55
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.check)
        self.clock.start(100)

    def step(self) -> bool | None:
        lesson = self.browser._table_demo
        lens = QApplication.activeModalWidget()
        if self.stage == 3:
            if lens is not None:
                return None
            return (not lesson.network.blocked and not self.browser.notes
                    and not self.browser.saved_pages.usage().copies
                    and self.browser.current_browser() is lesson.views[1])
        if not isinstance(lens, TableLens) or not lens.join or lens.session.busy:
            return None
        if self.stage == 0:
            m = lens.mix
            if not m.breakdown.reversal or "55% → 65%" not in m.dynamic.text():
                return False
            m.plot.setValue(100)
            if "27% → 37%" not in m.dynamic.text() or "Island" in m.report().render():
                return False
        elif self.stage == 1:
            t = lens.totals
            t.buttons[1].click()
            if "4300 g" not in t.result.text() or "North" not in t.report().render(True):
                return False
        else:
            lens.mix.plot.setValue(10)
            lens.mix.tie.click()
            if "Exact tie" not in lens.mix.dynamic.text():
                return False
            lens.mix.second.click()
            if lens.side != 1 or not lens.jump.isEnabled():
                return False
            self.stage = 3
            lens.jump.click()
            return None
        self.stage += 1
        lens.close_button.click()
        lesson.buttons[self.stage].click()
        return None

    def check(self) -> None:
        try:
            result = self.step()
        except (AttributeError, RuntimeError, IndexError, OSError, TypeError, ValueError):
            result = False
        if result is None and time.monotonic() < self.deadline:
            return
        self.passed = result is True
        self.clock.stop()
        if dialog := QApplication.activeModalWidget():
            dialog.close()
        self.browser.close()
