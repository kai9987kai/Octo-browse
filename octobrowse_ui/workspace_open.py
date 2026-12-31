"""Review standard tab addresses only. Never repurpose, close or activate an existing tab."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage

from octobrowse.tab_order import LIMIT
from octobrowse.workspace_plan import Opening, Plan, Present, address_key, plan
from octobrowse.workspaces import normalize_workspaces

from .highlights import research_url
from .trail_tools import standard

if TYPE_CHECKING:
    from main import OctoBrowse

STALE = "The workspace or window changed. Refresh and check the list again."


def destination(address: str) -> QUrl | None:
    if address_key(address) is None:
        return None
    url = QUrl(address, QUrl.ParsingMode.StrictMode)
    if not url.isValid() or url.userInfo() or not url.host() or address_key(research_url(url)) is None:
        return None
    return url


@dataclass(frozen=True, slots=True)
class Snapshot:
    workspace: dict
    plan: Plan
    active: int
    window_size: int
    ordinary: int
    identities: tuple[tuple[int, int, int, str], ...]


@dataclass(frozen=True, slots=True)
class Window:
    observed: tuple[Present, ...]
    active: int
    window_size: int
    ordinary: int
    identities: tuple[tuple[int, int, int, str], ...]


def observe(browser: OctoBrowse) -> Window:
    """The same standard-tab and profile boundaries serve all address-only tools."""
    if not standard(browser) or browser.tabs.page_fullscreen:
        raise ValueError("Use a standard tab and leave page fullscreen to open missing tabs.")
    if browser.tabs.count() > LIMIT:
        raise ValueError(f"Use a window with at most {LIMIT} tabs.")
    tabs = browser.tabs
    observed = []
    identities = []
    ordinary = 0
    for i in range(tabs.count()):
        view = tabs.widget(i)
        if view is None:
            raise ValueError(STALE)
        if view.property("private") is not False or view.property("ephemeral_path") or view.property("generated_page"):
            continue
        page = view.page()
        if page.profile() is not browser.profile_for_tab(False):
            continue
        url = view.url()
        if url.isEmpty() and view.property("loading"):
            url = page.requestedUrl()
        address = research_url(url)
        if not address or browser.is_internal_url(address):
            continue
        ordinary += 1
        if destination(address) is not None:
            identities.append((i, id(view), view.property("document_generation"), address))
            sleeping = page.lifecycleState() != QWebEnginePage.LifecycleState.Active
            observed.append(Present(i, address, sleeping))
    return Window(tuple(observed), id(browser.current_browser()), tabs.count(), ordinary, tuple(identities))


def capture(browser: OctoBrowse, identifier: str) -> Snapshot:
    window = observe(browser)
    record = browser.workspace_by_id(identifier)
    if not record or normalize_workspaces([record]) != [record]:
        raise ValueError(STALE)
    workspace = deepcopy(record)
    # Use the same Qt URL representation on both sides of the comparison.
    normalized = deepcopy(workspace)
    excluded = set()
    for i, entry in enumerate(normalized["tabs"]):
        url = destination(entry["url"])
        if url is None:
            excluded.add(i)
        else:
            entry["url"] = research_url(url)
    result = plan(normalized, window.observed, excluded=frozenset(excluded))
    return Snapshot(workspace, result, window.active, window.window_size, window.ordinary, window.identities)


def apply(browser: OctoBrowse, before: Snapshot, requested: Opening) -> int:
    """Recompute on click. Validate every URL before the first explicit load."""
    if capture(browser, before.workspace["id"]) != before:
        raise ValueError(STALE)
    if any(type(i) is not int for i in (*requested.indices, *requested.extra)):
        raise ValueError("Review the selected workspace tabs again.")
    missing = set(requested.indices) - set(requested.extra)
    if not missing or requested != before.plan.choose(missing, complete_pairs=bool(requested.extra)):
        raise ValueError("Review the selected workspace tabs again.")
    targets = {}
    for i in requested.indices:
        page = before.plan.places[i]
        url = destination(page.address)
        if url is None or browser.is_internal_url(page.address):
            raise ValueError("A selected address is unavailable.")
        targets[i] = url
    opened = {}
    try:
        for i, url in targets.items():
            place = before.plan.places[i]
            title = place.title or url.host()
            view = browser._add_web_tab(url, title, False, activate=False)
            opened[i] = view
            view.setProperty("pinned", place.pinned)
            browser.update_tab_title(view, title)
        if requested.pairs:
            browser.tabs.pair_background(before.workspace["tabs"], opened)
    except (ValueError, RuntimeError, OSError) as exc:
        raise ValueError(f"Opening stopped after {len(opened)} tabs. Check the window before retrying.") from exc
    if browser.save_settings() is False:
        raise ValueError(f"Opened {len(opened)} tabs. The session could not be saved. Check before retrying.")
    return len(opened)
