"""A visible, explicit Map session. One bounded batch of renderer requests at a time."""

from __future__ import annotations

import secrets
import weakref
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any

from PyQt6 import sip
from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QWidget

from octobrowse.landmarks import Matches, Outline, Pair, Path, align, coordinate, fit
from . import map_script as script
from .article_guard import public_title
from .highlights import WORLD, research_url
from .tab_search import Document

if TYPE_CHECKING:
    from main import OctoBrowse
    from .split import SplitPair

CHANGED = "The page or pane changed. Read it again to make a new map."
INELIGIBLE = "Choose a loaded standard web article outside private, sign-in and payment pages."
MAX_RETURNS = 32
REPLY_MS = 4500
DISPATCH_MS = 150


@dataclass(frozen=True, slots=True)
class _Landing:
    """One programmatic move, including the actual pixel the renderer chose."""

    pane: int
    original: float
    actual: float | None = None


class MapSession(QObject):
    """Two views retain their identities, even when the user swaps or stacks the panes."""

    ready = pyqtSignal()
    cleared = pyqtSignal(str)
    measured = pyqtSignal()
    state = pyqtSignal()
    located = pyqtSignal(int, int)

    def __init__(self, browser: OctoBrowse, panel: QWidget) -> None:
        super().__init__(panel)
        self.browser = browser
        self.panel = panel
        self.serial = 0
        self.pair: SplitPair | None = None
        self.docs: tuple[Document, ...] = ()
        self.keys: tuple[str, ...] = ()
        self.outlines: tuple[Outline, ...] = ()
        self.samples: tuple[script.Sample, ...] = ()
        self.connections: list[tuple[Any, Callable]] = []
        self.manual: tuple[Pair, ...] = ()
        self.automatic = True
        self.skip_ties = False
        self.matches: Matches | None = None
        self.path: Path | None = None
        self.past: list[list[float]] = []
        self.future: list[list[float]] = []
        self.driver = 0
        self.link_generation = 0
        self._landing: _Landing | None = None
        self.requested: int | None = None
        self.started: set[int] = set()
        self.linked = self.paused = self.dirty = self.follow = False
        self.cautious = True
        self.busy = ""
        self.watch = QTimer(self)
        self.watch.setInterval(850)
        self.watch.timeout.connect(self._poll)
        self.clock = QTimer(self)
        self.clock.setInterval(42)
        self.clock.setSingleShot(True)
        self.clock.timeout.connect(self._measure)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.setTimerType(Qt.TimerType.PreciseTimer)
        self.timeout.timeout.connect(self._expire)

    def _expire(self) -> None:
        # A stalled GUI thread can deliver an overdue timer before the already queued
        # Chromium reply. Reserve the last part of the measurement budget for Qt to
        # dispatch that reply. Never reissue a request or retry a scroll command.
        if self.busy == "measure" and self.timeout.interval() != DISPATCH_MS:
            self.timeout.start(DISPATCH_MS)
        elif self.busy:
            self.clear("Page Map timed out. Try reading the page again.")

    def _listen(self, signal, slot: Callable) -> None:
        signal.connect(slot)
        self.connections.append((signal, slot))

    def clear(self, reason: str = "") -> None:
        self.serial += 1
        for timer in (self.watch, self.clock, self.timeout):
            timer.stop()
        for signal, slot in self.connections:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        self.connections.clear()
        if self.pair is not None and not sip.isdeleted(self.pair):
            self.pair.scroll.map_driver = None
        for i in self.started:
            doc, key = self.docs[i], self.keys[i]
            try:
                if (doc.view.property("private") is False and doc.view.page() is doc.page
                        and doc.page.lifecycleState() == QWebEnginePage.LifecycleState.Active):
                    doc.page.runJavaScript(script.dispose(key), WORLD)
            except RuntimeError:
                pass
        self.started.clear()
        self._landing = None
        self.requested = None
        self.cautious = self.automatic = True
        self.skip_ties = False
        self.pair = self.matches = self.path = None
        self.outlines = self.samples = self.manual = self.docs = self.keys = ()
        self.past.clear()
        self.future.clear()
        self.linked = self.paused = self.dirty = self.follow = False
        self.busy = ""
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
            tabs = self.browser.tabs
            return bool(
                self.docs and self.panel.isVisible() and not self.browser.shutting_down and not tabs.page_fullscreen
                and any(d.view is self.browser.current_browser() for d in self.docs)
                and (self.pair is None or tabs.active_pair is self.pair)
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

    def read(self, both: bool) -> None:
        self.clear()
        current = self.browser.current_browser()
        pair = self.browser.tabs.active_pair if both else None
        if both and not pair:
            self.clear("Split two loaded standard pages before mapping both panes.")
            return
        views = (pair.widget(0).view, pair.widget(1).view) if pair else (current,)
        if not all(views):
            self.clear(INELIGIBLE)
            return
        self.pair = pair
        self.docs = tuple(Document.capture(view, i) for i, view in enumerate(views))
        self.keys = tuple(secrets.token_hex(16) for _ in views)
        if not self.valid():
            self.clear(INELIGIBLE)
            return
        self.driver = views.index(current)
        self._listen(self.browser.tabs.companionChanged, self._verify)
        for i, doc in enumerate(self.docs):
            for signal in (doc.page.loadStarted, doc.page.urlChanged, doc.page.renderProcessTerminated,
                           doc.page.lifecycleStateChanged, doc.page.titleChanged):
                self._listen(signal, self._changed)
            self._listen(doc.page.scrollPositionChanged, partial(self._scrolled, i))
            self._listen(doc.page.contentsSizeChanged, self.schedule)
        if pair:
            pair.scroll.map_driver = self._driver
            self._listen(pair.link_button.toggled, self._proportional)
        self._batch("read", {i: script.capture(key) for i, key in enumerate(self.keys)}, self._opened)

    def _batch(self, operation: str, requests: dict[int, str], done: Callable[[dict], None]) -> None:
        """Invalidate earlier callbacks on user action. Never queue a stream of scroll requests."""
        if not self._verify():
            return
        self.serial += 1
        token = self.serial
        ref = weakref.ref(self)
        results: dict[int, object] = {}
        self.busy = operation
        self.clock.stop()
        self.timeout.start(REPLY_MS - DISPATCH_MS if operation == "measure" else REPLY_MS)

        def returned(i: int, result: object) -> None:
            session = ref()
            if session is None or sip.isdeleted(session) or session.serial != token or not session._verify():
                return
            results[i] = result
            if len(results) != len(requests):
                return
            session.timeout.stop()
            session.busy = ""
            try:
                done(results)
            except ValueError as exc:
                session.clear(str(exc))
            if session.dirty and not session.busy:
                session.schedule()

        for i, source in requests.items():
            if token != self.serial:
                break
            try:
                if operation == "read":
                    self.started.add(i)
                self.docs[i].page.runJavaScript(source, WORLD, partial(returned, i))
            except RuntimeError:
                self.clear(CHANGED)
                break

    def _opened(self, data: dict) -> None:
        values = [script.parse(key, data[i]) for i, key in enumerate(self.keys)]
        self.outlines, self.samples = zip(*values, strict=True)
        self.past = [[] for _ in values]
        self.future = [[] for _ in values]
        if self.pair:
            self.matches = align(*self.outlines)
            self._fit()
        self.watch.start()
        self.ready.emit()

    def _fit(self) -> None:
        if self.matches is not None:
            self.path = fit(self.samples[0].layout, self.samples[1].layout, self.matches.pairs)
            if self.path is None:
                self.linked = self.paused = False

    def set_pairs(self, pairs: tuple[Pair, ...], *, automatic: bool | None = None,
                  skip_ties: bool | None = None) -> None:
        if len(self.outlines) == 2 and self._verify():
            use_text = self.automatic if automatic is None else automatic
            skip = self.skip_ties if skip_ties is None else skip_ties
            if use_text and skip:
                from octobrowse.pair_choices import review

                self.matches = review(*self.outlines, pairs).without_ties()
            else:
                self.matches = align(*self.outlines, pairs, automatic=use_text)
            self.skip_ties = skip
            self.automatic = use_text
            self.manual = pairs
            self.link_generation += 1
            self._fit()
            self.state.emit()
            self.schedule(sync=True)

    def _driver(self, view: QWidget) -> None:
        for i, doc in enumerate(self.docs):
            if doc.view is view and i != self.driver:
                self.driver = i
                self.link_generation += 1
                self.follow = False
                self.paused = False
                self.state.emit()

    def _proportional(self, enabled: bool) -> None:
        if enabled:
            self.link(False)

    def link(self, enabled: bool) -> None:
        if enabled and not (self.path and self.pair and self._verify()):
            return
        if enabled:
            self.pair.link_button.setChecked(False)
        self.linked = enabled
        self._landing = None
        self.link_generation += 1
        self.paused = False
        self.follow = False
        self.state.emit()
        self.schedule(sync=enabled)

    def _scrolled(self, i: int, *_args) -> None:
        if self.linked and i == self.driver:
            self.follow = True
        self.schedule()

    def schedule(self, *_args, sync: bool = False) -> None:
        if self.samples:
            if sync:
                # Explicit links, edits and jumps always get a fresh projection.
                self._landing = None
                self.follow = self.linked
            self.dirty = True
            if not self.busy and not self.clock.isActive():
                self.clock.start()

    def locate(self, i: int) -> None:
        """Queue a new reading. A position sampled before the button press may be out of date."""
        if 0 <= i < len(self.samples) and self._verify():
            self.requested = i
            self.schedule()

    def _poll(self) -> None:
        if not self.busy and not self.dirty:
            self._measure(idle=True)

    def _measure(self, *, idle: bool = False) -> None:
        if self.busy or not self.samples:
            return
        self.dirty = False
        requests = {i: script.measure(key, self.samples[i].revision, idle=idle) for i, key in enumerate(self.keys)}
        requested, self.requested = self.requested, None
        # This read can answer only requests made before dispatch. A driver scroll
        # in flight marks the next batch dirty and keeps its own follow request.
        sync, self.follow = self.follow, False
        generation = self.link_generation

        def received(replies: dict) -> None:
            self._positions(replies, generation, sync)
            if requested is not None and self.samples:
                sample = self.samples[requested]
                self.located.emit(requested, sample.layout.current(sample.top))

        self._batch("measure", requests, received)

    def _positions(self, replies: dict, generation: int, sync: bool) -> None:
        values = tuple(script.Sample.read(replies[i], len(o.blocks), self.samples[i])
                       for i, o in enumerate(self.outlines))
        layout_changed = any(a.layout is not b.layout for a, b in zip(self.samples, values, strict=True))
        changed = values != self.samples
        self.samples = values
        move = self._landing
        if move and (layout_changed or values[move.pane].top != move.actual
                     or values[1 - move.pane].top != move.original):
            self._landing = None
        if layout_changed:
            self._fit()
            self.state.emit()
        if changed:
            self.measured.emit()
        if generation == self.link_generation and self.path and self.linked and (sync or layout_changed):
            self._follow()

    def _follow(self) -> None:
        i, j = self.driver, 1 - self.driver
        current, target = self.samples[i], self.samples[j]
        # Chromium can send the follower's scroll signal after the user has
        # switched sides. Sending its rounded pixel back through a much steeper
        # inverse can move the original by a paragraph without user input.
        if self._landing and self._landing.pane == i:
            return
        paused = self.cautious and self.path.uncertain(current.top, self.matches.excluded, reverse=bool(i))
        if paused != self.paused:
            self.paused = paused
            self.state.emit()
        if not paused:
            top = self.path.project(current.top, reverse=bool(i))
            if abs(top - target.top) > 0.75:
                move = script.move(self.keys[j], revision=target.revision, top=top)
                self._landing = _Landing(j, current.top)
                self._batch("follow", {j: move}, self._followed)

    def _followed(self, replies: dict) -> None:
        pane, result = next(iter(replies.items()))
        move, self._landing = self._landing, None
        if not isinstance(result, dict):
            raise ValueError(CHANGED)
        if result.get("resized") is True:
            self.schedule(sync=True)
        else:
            coordinate(result.get("before"))
            landed = result.get("landed")
            if move and move.pane == pane and landed is not None:
                previous = self.samples[pane]
                sample = script.Sample.read(landed, len(self.outlines[pane].blocks), previous)
                if sample.revision != previous.revision:
                    raise ValueError(CHANGED)
                self._landing = _Landing(pane, move.original, sample.top)

    def jump(self, i: int, row: int | None = None, *, history: int = 0) -> None:
        """Walk through exact row jumps without accessing or changing the browser's Back list."""
        if not 0 <= i < len(self.samples) or self.busy == "jump" or not self._verify():
            return
        if history:
            stack = (self.past if history < 0 else self.future)[i]
            if not stack:
                return
            move = script.move(self.keys[i], top=stack[-1])
        elif row is not None and 0 <= row < len(self.outlines[i].blocks):
            move = script.move(self.keys[i], row=row)
        else:
            return
        self.requested = None
        self._driver(self.docs[i].view)

        def moved(replies: dict) -> None:
            result = replies[i]
            if not isinstance(result, dict):
                raise ValueError(CHANGED)
            before = coordinate(result.get("before"))
            # The command can complete before scrollPositionChanged. Never show the
            # pre-jump reading line to a subsequent Here or Back action.
            landed = result.get("landed")
            if isinstance(landed, dict) and landed.get("revision") == self.samples[i].revision:
                sample = script.Sample.read(landed, len(self.outlines[i].blocks), self.samples[i])
                self.samples = (*self.samples[:i], sample, *self.samples[i + 1:])
            if history:
                stack.pop()
            else:
                self.future[i].clear()
            prior = (self.future if history < 0 else self.past)[i]
            prior.append(before)
            del prior[:-MAX_RETURNS]
            self.state.emit()
            self.schedule(sync=True)

        self._batch("jump", {i: move}, moved)
