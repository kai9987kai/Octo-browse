"""Bind a proposed order to this window and move only the reviewed QTabBar entries."""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING
from weakref import ReferenceType, ref

from PyQt6.QtCore import QSignalBlocker, QUrl
from PyQt6.QtWidgets import QWidget

from octobrowse.boards import web_key
from octobrowse.session import MAX_SESSION_TABS
from octobrowse.tab_order import LIMIT, Move, Preview, Slots, Tab

from .tab_search import skipped
from .trail_tools import standard

if TYPE_CHECKING:
    from main import OctoBrowse

STALE = "The window changed. Refresh and review the new order before applying."


@dataclass(frozen=True, slots=True)
class Position:
    view: ReferenceType[QWidget]
    generation: int | None
    overflow: bool = False


@dataclass(frozen=True, slots=True)
class Window:
    positions: tuple[Position, ...]
    slots: Slots
    board: str


@dataclass(frozen=True, slots=True)
class Receipt:
    """One session-only undo. No URL, title, text or strong view references."""

    expected: tuple[Position, ...]
    before: tuple[Position, ...]
    undo: tuple[Move, ...]


def _name(text: str) -> str:
    safe = "".join(c if unicodedata.category(c) not in ("Cc", "Cf", "Cs") else " " for c in text[:600])
    return " ".join(safe.split())[:240]


def _site(url: QUrl) -> str:
    host = QUrl.toAce(url.host()).data().decode("ascii") if ":" not in url.host() else f"[{url.host()}]"
    if not host:
        raise ValueError("This tab has an invalid host.")
    scheme, port = url.scheme(), url.port()
    suffix = "" if port in (-1, 443 if scheme == "https" else 80) else f":{port}"
    return f"{scheme}://{host}{suffix}"


def capture(browser: OctoBrowse) -> Window:
    """Read labels for eligible standard tabs only. Never ask a private page for any metadata."""
    tabs = browser.tabs
    if not standard(browser) or tabs.page_fullscreen:
        raise ValueError("Use a standard tab and leave page fullscreen to arrange tabs.")
    if tabs.count() > LIMIT:
        raise ValueError(f"Tab Organizer supports up to {LIMIT} tabs in this window.")
    board = browser.settings.boards.current
    cards: dict[str, int] = {}
    for n, (_, note) in enumerate(board.entries(browser.notes), 1):
        if key := web_key(note["url"]):
            cards.setdefault(key, n)
    entries: list[Tab | None] = []
    markers = []
    ordinary = 0
    current = browser.current_browser()
    for pos in range(tabs.count()):
        view = tabs.widget(pos)
        if view is None:
            raise ValueError(STALE)
        entries.append(None)
        markers.append(Position(ref(view), None))
        if view.property("private") is not False or view.property("ephemeral_path"):
            continue
        page = view.page()
        if page.profile() is not browser.profile_for_tab(False):
            continue
        url = view.url()
        address = url.toString()
        if not address or browser.is_internal_url(address):
            continue
        ordinary += 1
        if (view is current or view.property("pinned") or tabs.partner(view) is not None
                or skipped(browser, view) or not url.isValid()):
            continue
        generation = view.property("document_generation")
        if type(generation) is not int or generation < 0:
            continue
        try:
            site = _site(url)
            used = float(view.property("last_active") or 0)
        except (ValueError, TypeError, OverflowError):
            continue
        title = _name(str(view.property("raw_title") or "")) or site
        entries[-1] = Tab(title, site, used if math.isfinite(used) else 0, cards.get(web_key(address), 0),
                          ordinary > MAX_SESSION_TABS)
        # A fixed tab can move from an internal page to an ordinary page
        # without changing its place. This can shift the restore boundary.
        markers[-1] = Position(ref(view), generation, ordinary > MAX_SESSION_TABS)
    return Window(tuple(markers), tuple(entries), _name(board.name))


def _strip(browser: OctoBrowse, before: tuple[Position, ...], after: tuple[Position, ...],
           actions: tuple[Move, ...]) -> None:
    """QTabBar updates its stack normally. Suppress false tab switches on intermediate index changes."""
    tabs = browser.tabs
    original = [item.view() for item in before]
    target = [item.view() for item in after]
    if not standard(browser) or any(view is None for view in original):
        raise ValueError(STALE)
    expected = list(before)
    for start, end in actions:
        if (not 0 <= start < len(before) or not 0 <= end < len(before)
                or expected[start].generation is None):
            raise ValueError(STALE)
        expected.insert(end, expected.pop(start))
    if tuple(expected) != after or any(
        p.overflow != after[i].overflow or (p.generation is None and after[i] != p) for i, p in enumerate(before)
    ):
        raise ValueError(STALE)
    actual = [tabs.widget(i) for i in range(tabs.count())]
    if actual != original:
        raise ValueError(STALE)
    active = browser.current_browser()
    bar = tabs.tabBar()
    if bar.signalsBlocked():
        raise ValueError(STALE)
    updating = tabs.updatesEnabled()
    # Blocking the bar would desynchronise QTabWidget's internal stack. Its
    # move signals are synchronous, so no event loop runs between steps.
    with QSignalBlocker(tabs):
        tabs.setUpdatesEnabled(False)
        completed: list[Move] = []
        walked = original.copy()
        try:
            for start, end in actions:
                moved = walked[start]
                bar.moveTab(start, end)
                if tabs.count() != len(walked) or tabs.widget(end) is not moved:
                    raise ValueError(STALE)
                walked.insert(end, walked.pop(start))
                completed.append((start, end))
            if (browser.current_browser() is not active
                    or [tabs.widget(i) for i in range(tabs.count())] != target):
                raise ValueError(STALE)
        except (ValueError, RuntimeError):
            # Only reverse our own known prefix. Never replay indices after
            # another handler has independently opened, closed or moved a tab.
            for start, end in reversed(completed):
                if [tabs.widget(i) for i in range(tabs.count())] != walked:
                    break
                bar.moveTab(end, start)
                walked.insert(start, walked.pop(end))
            raise
        finally:
            tabs.setUpdatesEnabled(updating)
    tabs.refresh_split()


def apply(browser: OctoBrowse, window: Window, preview: Preview) -> Receipt:
    if (not preview.moves or capture(browser) != window or len(preview.order) != len(window.positions)
            or any(type(i) is not int for i in preview.order) or set(preview.order) != set(range(len(window.slots)))):
        raise ValueError(STALE)
    after = tuple(window.positions[i] for i in preview.order)
    _strip(browser, window.positions, after, preview.moves)
    return Receipt(after, window.positions, preview.undo)


def undo(browser: OctoBrowse, receipt: Receipt) -> None:
    if capture(browser).positions != receipt.expected:
        raise ValueError("The tab layout changed. Undo is no longer available.")
    _strip(browser, receipt.expected, receipt.before, receipt.undo)
