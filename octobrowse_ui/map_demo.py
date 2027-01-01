"""A temporary walk through two real panes and six fictional saved versions."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PyQt6 import sip
from PyQt6.QtCore import QObject, QTimer, QUrl
from PyQt6.QtWebEngineCore import QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PyQt6.QtWidgets import QApplication

from octobrowse.ridge_article import article
from octobrowse.ridge_lesson import CAR, GLASS, RIDGE, TITLE, TURN, VAULT, chapters
from octobrowse.version import __version__
from .revision_map import RevisionDialog, show_revisions
from .revision_report import Review
from .tab_search import Document
from .widgets import button, label

if TYPE_CHECKING:
    from main import OctoBrowse


class LocalOnly(QWebEngineUrlRequestInterceptor):
    """Keep even an accidental reload of the two lesson tabs offline."""

    def __init__(self, parent):
        super().__init__(parent)
        self.blocked = 0

    def interceptRequest(self, info):
        if info.requestUrl().scheme() not in {"about", "data"}:
            info.block(True)
            self.blocked += 1


def start(browser: OctoBrowse) -> None:
    if (getattr(browser.store, "isolated", False) is not True or browser.notes or browser.workspaces
            or browser.saved_pages.usage().copies):
        raise ValueError("Start Ridge Line in an empty temporary profile.")
    browser._map_demo = Lesson(browser)


class Lesson(QObject):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        browser.setWindowTitle(f"OctoBrowse {__version__}  ·  {TITLE}  ·  Temporary profile")
        browser.settings.compact_rail = True
        browser._sync_rail_width()
        browser.apply_browser_chrome_style()
        self.badge = label("Offline lesson", "PrivateBadge")
        self.badge.setToolTip("The two guides stay offline. Closing discards this profile. Files you export remain.")
        self.go = button("Next stop →", self.next_stop, "Primary")
        self.go.setToolTip("Jump to a heading in the first guide. Matching moves the other pane too.")
        self.go.setEnabled(False)
        self.saves = button("Explore six saves", lambda: show_revisions(browser, example=True))
        self.saves.setToolTip("Find the glass carriage that disappears and returns between editions.")
        for i, widget in enumerate((self.badge, self.go, self.saves)):
            browser.statusBar().insertPermanentWidget(i, widget)

        self.index = 0
        self.network = LocalOnly(self)
        self.views = tuple(browser.add_tab(QUrl("about:blank"), f"Guide {n}", private=False) for n in (1, 6))
        for view in self.views:
            view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
            view.page().setUrlRequestInterceptor(self.network)
        # Create the pair before waiting for a renderer. A hidden, freshly created
        # background tab can defer even its about:blank load under heavy pressure.
        if not browser.tabs.split(*self.views):
            raise ValueError("The lesson needs two standard tabs in the temporary window.")
        self.pair = browser.tabs.active_pair
        self.generations = tuple(v.property("document_generation") for v in self.views)
        for view, n in zip(self.views, (1, 6), strict=True):
            view.setHtml(article(n), QUrl(f"{RIDGE}/{n}"))
        self.deadline = time.monotonic() + 30
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.load)
        self.timer.start(60)
        self.settle = QTimer(self)
        self.settle.timeout.connect(self.ready)

    def load(self) -> None:
        b = self.browser
        if (b.shutting_down or any(sip.isdeleted(v) or b.tabs.indexOf(v) < 0 for v in self.views)
                or b.tabs.active_pair is not self.pair or b.tabs.page_fullscreen):
            self.timer.stop()
            return
        if time.monotonic() > self.deadline:
            self.timer.stop()
            b.set_status("Guide loading took too long. Explore six saves is still available.")
            return
        if not all(v.isVisible() and not v.property("loading") and v.property("load_ok")
                   and v.property("document_generation") and v.url().toString() == f"{RIDGE}/{n}"
                   and v.title() == f"Ridge Line · Guide {n}" for v, n in zip(self.views, (1, 6), strict=True)):
            return
        self.timer.stop()
        self.guides = tuple(Document.capture(view, i) for i, view in enumerate(self.views))
        b.match_pane_scrolling()
        session = b._page_map.session
        session.ready.connect(self.enable)
        session.cleared.connect(self.disable)
        if session.samples:
            self.enable()

    def original_pages(self, docs: tuple[Document, ...]) -> bool:
        return (tuple(d.view for d in docs) == self.views
                and all(guide.current(self.browser) for guide in self.guides))

    def enable(self):
        self.disable()
        s = self.browser._page_map.session
        if not self.original_pages(s.docs):
            return
        self.stable = None
        self.deadline = time.monotonic() + 5
        self.settle.start(100)

    def ready(self):
        # The dock can change both viewport sizes *after* the first capture.
        # Wait for the visible pages to reflect the new layout before guiding a jump.
        s = self.browser._page_map.session
        if not s.samples or not self.original_pages(s.docs) or not s.valid() or time.monotonic() > self.deadline:
            self.settle.stop()
            return
        sizes = tuple((v.width(), v.height(), sample.revision) for v, sample in zip(self.views, s.samples, strict=True))
        if sizes != self.stable or any(abs(v.height() / v.zoomFactor() - sample.layout.viewport) > 2
                                      for v, sample in zip(self.views, s.samples, strict=True)):
            self.stable = sizes
            s.schedule()
            return
        self.settle.stop()
        self.stops = tuple(i for i, block in enumerate(s.outlines[0].blocks) if block.level == 2)
        if tuple(s.outlines[0].blocks[i].text for i in self.stops) != tuple(title for title, _ in chapters(1)):
            return
        self.index = 0
        self.go.setText("Next stop →")
        self.go.setEnabled(bool(self.stops))

    def disable(self):
        self.settle.stop()
        self.go.setEnabled(False)

    def next_stop(self):
        dock = self.browser._page_map
        if (self.go.isEnabled() and self.original_pages(dock.session.docs)
                and dock.session.valid() and dock.session.busy != "jump"):
            dock.reveal(0, self.stops[self.index])
            dock.jump()
            self.index = (self.index + 1) % len(self.stops)
            self.go.setText("Next stop →" if self.index else "First stop ↺")


class DemoProbe(QObject):
    """The same native controls run inside a frozen binary. No files, clipboard or external requests."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.passed = False
        self.stage = 0
        self.deadline = time.monotonic() + 45
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(100)

    def step(self) -> bool | None:
        lesson = self.browser._map_demo
        current = QApplication.activeModalWidget()
        if self.stage == 0:
            if not lesson.go.isEnabled():
                return None
            if len(lesson.stops) != 8 or not self.browser._page_map.session.linked:
                return False
            lesson.go.click()
        elif self.stage == 1:
            session = self.browser._page_map.session
            if not session.past[0] or not all(sample.top > 0 for sample in session.samples):
                return None
            lesson.go.click()
        elif self.stage == 2:
            dock = self.browser._page_map
            if len(dock.session.past[0]) < 2:
                return None
            if dock.detail.toPlainText() != CAR:
                return False
            QTimer.singleShot(0, lesson.saves.click)
        elif self.stage == 3:
            if not isinstance(current, RevisionDialog) or current.job or not current.data:
                return None
            mode = current.index.mode
            mode.setCurrentIndex(mode.findData("returned"))
            current.index.filter()
            if current.detail.strip.counts != (1, 1, 0, 0, 1, 1) or GLASS not in current.detail.quote.toPlainText():
                return False
            mode.setCurrentIndex(mode.findData("order"))
            current.index.filter()
            if TURN not in current.detail.summary.text() or VAULT not in current.detail.proof.text():
                return False
            QTimer.singleShot(0, current.report.click)
        elif self.stage == 4:
            if not isinstance(current, Review):
                return None
            if RIDGE in current.report.html() or TURN in current.report.html():
                return False
            current.identify.click()
            if RIDGE not in current.report.html() or VAULT not in current.report.html():
                return False
            current.reject()
        elif self.stage == 5:
            if not isinstance(current, RevisionDialog):
                return None
            current.reject()
        else:
            return not (lesson.network.blocked or self.browser.notes or self.browser.saved_pages.usage().copies)
        self.stage += 1
        return None

    def check(self):
        try:
            result = self.step()
        except (RuntimeError, AttributeError, IndexError, TypeError, ValueError, OSError):
            result = False
        if result is None and time.monotonic() < self.deadline:
            return
        self.passed = result is True
        self.timer.stop()
        current = QApplication.activeModalWidget()
        if current is not None:
            current.close()
        self.browser.close()
