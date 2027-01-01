"""Real Chromium checks for tab boundaries, document changes and reversibility in Page Map."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_map_smoke import FIELD, MOVE, PRIVATE, article, at, ready, settled
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import js, load, wait_until

STATE = QWebEnginePage.LifecycleState
HIDDEN = "hidden-draft-7acac1"
SENSITIVE = "sensitive-article-6bbc2e"
QUERY = "temporary-filter-68180"
FLAG = "typeof globalThis.__octoMap"


def cleared(d):
    wait_until(lambda: not d.session.docs and not d.session.busy, "fully invalidate the map")
    assert not d.session.outlines and not d.session.manual and not d.session.matches and not d.session.samples
    assert not d.session.past and not d.session.future and not d.session.connections
    assert not d.search.text() and not d.detail.toPlainText() and not d.list.count()
    assert not d.session.watch.isActive() and not d.session.timeout.isActive()


def controls(browser, private):
    guarded = tab(browser, "account", f"<p>{SENSITIVE}</p><input type=password>")
    browser.open_page_map()
    d = browser._page_map
    cleared(d)
    assert js(guarded, FLAG) == "undefined"
    for path in ("checkout", "article?token=abc", "story#sign-in"):
        load(guarded, f"<h2>{SENSITIVE}</h2>", f"https://guarded.example.test/{path}")
        d.read_tab.click()
        cleared(d)
        assert js(guarded, FLAG) == "undefined"
    html = f"""<!doctype html><title>Top level only</title><link rel="icon" href="data:,">
    <h1>One heading</h1><p>Read “go to a new site” as plain text.</p>
    <iframe srcdoc="<p>{HIDDEN}</p>"></iframe><details><p>{HIDDEN}</p></details>
    <aside><p>{HIDDEN}</p></aside><p role="textbox">{HIDDEN}</p>
    <p data-sensitive>{HIDDEN}</p><p style="display:none">{HIDDEN}</p>
    <p style="opacity:0">{HIDDEN}</p><p hidden>{HIDDEN}</p><div inert><h1>{HIDDEN}</h1></div>
    <p><input value="{FIELD}"><span role="combobox">{HIDDEN}</span></p>"""
    load(guarded, html, "https://public.example.test/entry")
    d.read_tab.click()
    ready(d)
    assert len(d.session.outlines[0].blocks) == 2
    assert HIDDEN not in repr(d.session.outlines[0].blocks)
    d.pin.click()
    d.search.setText(QUERY)
    assert js(guarded, FLAG) == "object"
    js(guarded, "document.querySelector('input').type='password'")
    cleared(d)
    assert js(guarded, FLAG) == "undefined"
    d.read_tab.click()
    cleared(d)
    js(guarded, "document.querySelector('input').type='text'")
    d.read_tab.click()
    ready(d)
    js(guarded, "document.querySelector('h1').textContent='Replacement'")
    d.go.click()
    cleared(d)
    d.read_tab.click()
    ready(d)
    load(guarded, html, "https://public.example.test/entry")
    cleared(d)
    assert js(guarded, FLAG) == "undefined"
    d.read_tab.click()
    browser.tabs.setCurrentWidget(private)
    cleared(d)
    d.read_tab.click()
    cleared(d)
    assert js(private, FLAG) == "undefined"
    d.close()
    return guarded


def pair_lifecycle(browser, sleeping):
    left = tab(browser, "coast", article(0))
    right = tab(browser, "shore", article(1))
    wait_until(lambda: not sleeping.page().isVisible(), "background tab")
    sleeping.page().setLifecycleState(STATE.Frozen)
    wait_until(lambda: sleeping.page().lifecycleState() == STATE.Frozen, "freeze background tab")
    browser.tabs.setCurrentWidget(left)
    assert browser.tabs.split(left, right)
    browser.tabs.setCurrentWidget(left)
    browser.toggle_find_bar()
    browser.find_bar.setText("Harbour")
    wait_until(lambda: "/" in browser.find_toolbar.count.text(), "start Find")
    browser.match_pane_scrolling()
    d = browser._page_map
    ready(d, 2)
    settled(d.session)
    assert d.session.linked and d.session.cautious
    js(left, MOVE % 3)
    wait_until(lambda: at(right, 3), "shared landmark")
    here = js(right, "scrollY")
    js(left, (MOVE % 1) + ";scrollBy(0,180)")
    wait_until(lambda: d.session.paused, "hold in a large gap")
    assert abs(js(right, "scrollY") - here) < 2
    d.pause.click()
    wait_until(lambda: not d.session.paused and abs(js(right, "scrollY") - here) > 40, "opt out of pausing")
    assert sleeping.page().lifecycleState() == STATE.Frozen
    sleeping.page().setLifecycleState(STATE.Discarded)
    wait_until(lambda: sleeping.page().lifecycleState() == STATE.Discarded, "discard inactive tab")
    left.setZoomFactor(1.25)
    settled(d.session)
    js(left, MOVE % 5)
    wait_until(lambda: at(right, 5), "zoomed leading pane")
    assert browser.find_bar.text() == "Harbour"
    d.reveal(0, 4)
    d.see.click()
    assert d.side == 1 and d.selection[1] == 4
    d.only.click()
    assert not d.session.linked and not d.session.matches.pairs
    for row in (2, 10):
        d.reveal(0, row)
        d.tie.click()
        d.reveal(1, row)
        d.tie.click()
    assert d.session.matches.pairs == ((2, 2), (10, 10))
    d.sync.click()
    js(left, MOVE % 1)
    wait_until(lambda: at(right, 1), "manual tie for a repeated heading")
    d.undo.click()
    assert not d.session.linked
    assert js(right, "document.querySelector('input').value") == FIELD
    assert js(left, "document.querySelector('input').value") == FIELD
    browser.close_tab(browser.tabs.indexOf(right))
    cleared(d)
    assert js(left, FLAG) == "undefined"
    assert sleeping.page().lifecycleState() == STATE.Discarded
    assert browser.find_bar.text() == "Harbour"
    browser.toggle_find_bar()
    d.read_tab.click()
    ready(d)
    d.close()
    cleared(d)
    assert js(left, FLAG) == "undefined"


def run(browser):
    requests = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(requests)

    with patch.object(browser, "_wire_browser", side_effect=isolate):
        private = tab(browser, "personal", f"<p>{PRIVATE}</p>", private=True)
        sleeping = controls(browser, private)
        pair_lifecycle(browser, sleeping)
        assert not requests.external
        assert not browser.notes and not browser.saved_pages.snapshot()
        assert browser.save_settings()
        assert not any(x in browser.store.path.read_text(encoding="utf-8")
                       for x in (PRIVATE, SENSITIVE, HIDDEN, FIELD, QUERY))
        assert not any(browser.library_index.search(x) for x in (PRIVATE, SENSITIVE, HIDDEN, FIELD, QUERY))


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    faulthandler.dump_traceback_later(165, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-boundary-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            run(browser)
    faulthandler.cancel_dump_traceback_later()
    print("Sensitive routes, private tabs, controls, mutation, navigation, sleeping and close boundaries passed.")
    print("Find retained, zoom and manual ties, gap pause, no external requests or persisted research text.")


if __name__ == "__main__":
    main()
