"""One explicit read of the current document or both panes, held only while the lens is open."""

from __future__ import annotations

import secrets
import weakref
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any

from PyQt6 import sip
from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QWidget

from . import table_script as script
from .article_guard import public_title
from .highlights import WORLD, research_url
from .tab_search import Document

if TYPE_CHECKING:
    from main import OctoBrowse

CHANGED = "The source or table changed. Read the page again to check its cells."
INELIGIBLE = "Choose a loaded standard web page without sign-in, password or payment controls."


class TableSession(QObject):
    ready = pyqtSignal()
    cleared = pyqtSignal(str)
    located = pyqtSignal(int)

    def __init__(self, browser: OctoBrowse, panel: QWidget) -> None:
        super().__init__(panel)
        self.browser = browser
        self.panel = panel
        self.pair = None
        self.docs: tuple[Document, ...] = ()
        self.keys: tuple[str, ...] = ()
        self.scans: tuple[script.Scan, ...] = ()
        self.connections: list[tuple[Any, Callable]] = []
        self.serial = 0
        self.sent = 0
        self.busy = False
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(lambda: self.clear("The table read timed out. Try a smaller public page."))

    def clear(self, reason: str = "") -> None:
        self.timeout.stop()
        self.serial += 1
        self.busy = False
        for signal, slot in self.connections:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        self.connections.clear()
        for i in range(self.sent):
            doc = self.docs[i]
            try:
                if (doc.view.property("private") is False and doc.view.page() is doc.page
                        and doc.page.lifecycleState() == QWebEnginePage.LifecycleState.Active):
                    doc.page.runJavaScript(script.dispose(self.keys[i]), WORLD)
            except RuntimeError:
                pass
        self.sent = 0
        self.docs = self.keys = self.scans = ()
        self.pair = None
        self.cleared.emit(reason)

    def _eligible(self, doc: Document) -> bool:
        if (doc.view.property("private") is not False or not doc.current(self.browser)
                or doc.page.profile() is not self.browser.profile_for_tab(False)
                or doc.page.profile().isOffTheRecord() or not doc.view.isVisible()):
            return False
        public_title(research_url(doc.view.url()), doc.view.title())
        return True

    def valid(self) -> bool:
        try:
            b = self.browser
            return bool(
                self.docs and self.panel.isVisible() and not b.shutting_down and not b.tabs.page_fullscreen
                and any(doc.view is b.current_browser() for doc in self.docs)
                and (self.pair is None or b.tabs.active_pair is self.pair)
                and all(self._eligible(doc) for doc in self.docs)
            )
        except (ValueError, RuntimeError):
            return False

    def _verify(self, *_args) -> bool:
        if self.valid():
            return True
        if self.docs:
            self.clear(CHANGED)
        return False

    def _changed(self, *_args) -> None:
        self.clear(CHANGED)

    def _listen(self, signal, slot: Callable) -> None:
        signal.connect(slot)
        self.connections.append((signal, slot))

    def read(self, both: bool = False) -> None:
        if self.busy:
            return
        self.clear()
        pair = self.browser.tabs.active_pair if both else None
        if both and not pair:
            self.clear("Split two loaded standard pages to read both panes.")
            return
        views = (pair.widget(0).view, pair.widget(1).view) if pair else (self.browser.current_browser(),)
        if not all(views):
            self.clear(INELIGIBLE)
            return
        self.pair = pair
        self.docs = tuple(Document.capture(view, i) for i, view in enumerate(views))
        self.keys = tuple(secrets.token_hex(16) for _ in views)
        if not self.valid():
            self.clear(INELIGIBLE)
            return
        self._listen(self.browser.tabs.companionChanged, self._verify)
        self._listen(self.browser.tabs.currentChanged, self._verify)
        for doc in self.docs:
            for signal in (doc.page.loadStarted, doc.page.urlChanged, doc.page.renderProcessTerminated,
                           doc.page.lifecycleStateChanged, doc.page.titleChanged):
                self._listen(signal, self._changed)
        self._batch({i: script.capture(key) for i, key in enumerate(self.keys)})

    def show_cell(self, pane: int, item: script.Item, row: int, column: int) -> None:
        if self.busy or not self._verify():
            return
        if not 0 <= pane < len(self.scans) or not any(x is item for x in self.scans[pane].items):
            self.clear(CHANGED)
            return
        r, c = item.table.position(row, column)
        self._batch({pane: script.jump(self.keys[pane], item.index, r, c)}, pane)

    def _batch(self, requests: dict[int, str], jump: int | None = None) -> None:
        self.serial += 1
        serial = self.serial
        ref = weakref.ref(self)
        replies: dict[int, object] = {}
        self.busy = True
        self.timeout.start(4500)

        def returned(i: int, result: object) -> None:
            s = ref()
            if s is None or sip.isdeleted(s) or serial != s.serial or not s._verify():
                return
            replies[i] = result
            if len(replies) != len(requests):
                return
            s.timeout.stop()
            s.busy = False
            if jump is not None:
                if result is True:
                    s.located.emit(jump)
                else:
                    s.clear(CHANGED)
                return
            try:
                s.scans = tuple(script.parse(key, replies[j]) for j, key in enumerate(s.keys))
            except ValueError as exc:
                s.clear(str(exc))
                return
            s.ready.emit()

        for i, source in requests.items():
            if self.serial != serial:
                break
            try:
                if jump is None:
                    self.sent += 1
                self.docs[i].page.runJavaScript(source, WORLD, partial(returned, i))
            except RuntimeError:
                self.clear(CHANGED)
                break
