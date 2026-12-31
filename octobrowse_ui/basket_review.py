"""Review addresses and saved-copy counts. Only open_selected can start a network visit."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from PyQt6.QtCore import QUrl

from octobrowse.ferry_lesson import notices
from octobrowse.link_basket import Basket, Entry, eligible
from octobrowse.saved_pages import source_key
from octobrowse.session import MAX_SESSION_TABS
from octobrowse.tab_order import LIMIT
from octobrowse.workspace_plan import Present, address_key
from octobrowse.workspaces import MAX_WORKSPACE_TABS, MAX_WORKSPACES, normalize_workspaces

from .highlights import research_url
from .saved import STORAGE_ERRORS
from .trail_tools import standard
from .workspace_open import Window, destination, observe

if TYPE_CHECKING:
    from main import OctoBrowse

STALE = "The window changed. Refresh and review the list again."


def encoded(address: str) -> str:
    return QUrl(address).toString(QUrl.ComponentFormattingOption.FullyEncoded)


def normalized(address: str) -> str:
    """Use exactly the representation seen by standard tab and Saved Pages operations."""
    if not eligible(address):
        return ""
    url = destination(address)
    if url is None:
        return ""
    host = urlsplit(address).hostname or ""
    shown = url.host(QUrl.ComponentFormattingOption.FullyEncoded)
    if ":" not in host and shown != host.encode("idna").decode().lower():
        return ""
    result = research_url(url)
    return result if eligible(result) and destination(result) == url else ""


@dataclass(frozen=True, slots=True)
class Match:
    present: tuple[Present, ...]
    copies: int | None

    def description(self) -> str:
        if not self.present:
            return "Missing"
        sleeping = sum(tab.sleeping for tab in self.present)
        if len(self.present) == 1:
            return "Sleeping" if sleeping else "Open"
        return f"{len(self.present)} open" + (f" · {sleeping} asleep" if sleeping else "")


@dataclass(frozen=True, slots=True)
class Review:
    window: Window | None
    matches: dict[tuple, tuple[Present, ...]]
    copies: dict[str, int] | None

    def match(self, row: Entry) -> Match:
        count = self.copies.get(row.source, 0) if self.copies is not None else None
        return Match(self.matches.get(row.target.navigation, ()), count)

    def missing(self, basket: Basket) -> tuple[str, ...]:
        return tuple(row.address for row in basket.checked if not self.match(row).present)

    def plan(self, basket: Basket) -> tuple[str, ...]:
        if self.window is None:
            raise ValueError("The ferry example stays offline.")
        links = self.missing(basket)
        if not links or len(links) > MAX_WORKSPACE_TABS:
            raise ValueError(f"Check between 1 and {MAX_WORKSPACE_TABS} missing addresses.")
        if self.window.window_size + len(links) > LIMIT:
            raise ValueError(f"This selection would exceed {LIMIT} tabs.")
        if self.window.ordinary + len(links) > MAX_SESSION_TABS:
            raise ValueError(f"Choose fewer links. Session recovery keeps {MAX_SESSION_TABS} ordinary tabs.")
        return links


def review(browser: OctoBrowse, *, example: bool = False) -> Review:
    if not standard(browser):
        raise ValueError("Use a standard tab.")
    if example:
        return Review(None, {}, dict(Counter(source_key(p.page.url) for p in notices())))
    window = observe(browser)
    present = defaultdict(list)
    for tab in window.observed:
        present[address_key(tab.address)].append(tab)
    try:
        copies = dict(Counter(source_key(hit.url) for hit in browser.saved_pages.version_catalog()))
    except STORAGE_ERRORS:
        copies = None  # An unreadable library must never be labelled as empty.
    return Review(window, {key: tuple(group) for key, group in present.items()}, copies)


def _validate(browser: OctoBrowse, urls: tuple[str, ...]) -> tuple[QUrl, ...]:
    targets = []
    seen = set()
    for address in urls:
        key = address_key(address)
        if key in seen or not key or address != normalized(address) or browser.is_internal_url(address):
            raise ValueError("An address is unavailable. Review the list again.")
        seen.add(key)
        targets.append(QUrl(address, QUrl.ParsingMode.StrictMode))
    return tuple(targets)


def _real(browser: OctoBrowse, basket: Basket) -> None:
    if not standard(browser) or any("Ferry example" in row.origins for row in basket.checked):
        raise ValueError("Only reviewed addresses in a standard tab are available.")


def open_selected(browser: OctoBrowse, basket: Basket, before: Review, confirmed: tuple[str, ...]) -> int:
    """Recompute from the window, including sleeping tabs and generations, after confirmation."""
    _real(browser, basket)
    actual = review(browser)
    if before.window != actual.window or confirmed != actual.plan(basket) or confirmed != before.plan(basket):
        raise ValueError(STALE)
    targets = _validate(browser, confirmed)
    count = 0
    try:
        for url in targets:
            if not standard(browser) or browser.tabs.page_fullscreen:
                raise ValueError(STALE)
            browser._add_web_tab(url, url.host(), False, activate=False)
            count += 1
    except (ValueError, RuntimeError, OSError) as exc:
        raise ValueError(f"Opening stopped after {count} tabs. Check the window before retrying.") from exc
    if browser.save_settings() is False:
        raise ValueError(f"Opened {count} tabs. Session settings could not be saved.")
    return count


def save_new(browser: OctoBrowse, basket: Basket, name: str) -> dict:
    """Never replace or evict an existing workspace, even at the storage limit."""
    _real(browser, basket)
    previous = browser.workspaces
    if len(previous) >= MAX_WORKSPACES:
        raise ValueError(f"All {MAX_WORKSPACES} workspaces are in use. Manage workspaces before adding one.")
    record = basket.workspace(name)
    if any(w["name"].casefold() == record["name"].casefold() for w in previous):
        raise ValueError("A workspace with that name exists. Choose a new name.")
    _validate(browser, basket.urls)
    proposed = [*previous, record]
    if normalize_workspaces(proposed) != proposed:
        raise ValueError("The workspace list changed. Review your workspaces.")
    browser.workspaces = proposed
    saved = False
    try:
        saved = browser.save_settings() is not False
    finally:
        if not saved:
            browser.workspaces = previous
            browser.refresh_address_suggestions()
            browser.refresh_current_dashboard()
    if not saved:
        raise ValueError("The workspace could not be saved. Your previous list is unchanged.")
    return record
