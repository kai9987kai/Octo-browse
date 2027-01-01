"""One-way-at-a-time, opt-in proportional scrolling for visible split panes."""

from __future__ import annotations

import weakref
from collections.abc import Callable
from typing import TYPE_CHECKING

from PyQt6 import sip
from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWebEngineCore import QWebEngineScript
from PyQt6.QtWidgets import QWidget

if TYPE_CHECKING:
    from .split import SplitPair

_WORLD = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
_READ = """(() => {
    const root = document.scrollingElement;
    if (!root || root.scrollHeight <= root.clientHeight) return null;
    return Math.min(1, Math.max(0, root.scrollTop / (root.scrollHeight - root.clientHeight)));
})()"""


class ScrollLink(QObject):
    """Read only a scroll fraction. Never send source text or URLs to the other page."""

    def __init__(self, pair: SplitPair) -> None:
        super().__init__(pair)
        self.pair = pair
        self.sender_view: QWidget | None = None
        self.enabled = False
        self.map_driver: Callable[[QWidget], None] | None = None
        self.generation = 0
        self.waiting = False
        self.dirty = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(32)
        self.timer.timeout.connect(self._read)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.cancel()
        if enabled:
            self.driver(self.pair.tabs.currentWidget())
            self.schedule(self.sender_view)

    def cancel(self) -> None:
        self.generation += 1
        self.timer.stop()
        self.waiting = self.dirty = False
        self.sender_view = None

    def driver(self, view: QWidget) -> None:
        # Only the active or directly manipulated side may drive the link.
        # Ignore programmatic scroll events from the following pane.
        if self.map_driver is not None:
            self.map_driver(view)
        if self.enabled and self.sender_view is not view:
            self.cancel()
            self.sender_view = view

    def _visible(self) -> bool:
        return bool(
            self.enabled and self.sender_view and self.pair.isVisible()
            and self.pair.tabs.active_pair is self.pair and not self.pair.tabs.page_fullscreen
        )

    def schedule(self, view: QWidget) -> None:
        if view is self.sender_view and self._visible():
            self.dirty = True
            if not self.waiting and not self.timer.isActive():
                self.timer.start()

    def _read(self) -> None:
        if not self._visible():
            return
        self.waiting = True
        self.dirty = False
        token = self.generation
        ref = weakref.ref(self)

        def received(fraction: object) -> None:
            link = ref()
            if link is not None and not sip.isdeleted(link) and token == link.generation:
                link._apply(fraction)

        self.sender_view.page().runJavaScript(_READ, _WORLD, received)

    def _apply(self, fraction: object) -> None:
        self.waiting = False
        if not self._visible():
            return
        if type(fraction) in (float, int) and 0 <= fraction <= 1:
            target = self.pair.other(self.sender_view)
            target.page().runJavaScript(f"""(() => {{
                const root = document.scrollingElement;
                if (root) root.scrollTo({{
                    top: {float(fraction)} * Math.max(0, root.scrollHeight - root.clientHeight),
                    left: root.scrollLeft, behavior: 'instant'
                }});
            }})()""", _WORLD)
        if self.dirty:
            self.schedule(self.sender_view)
