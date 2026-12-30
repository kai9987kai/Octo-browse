"""Open missing tabs against a private loopback fixture with a real active split and Find state."""

from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, QUrl
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.workspaces import make_workspace
from tests.live_trails_smoke import actions, command, window
from tests.live_workflow_smoke import inspect_modal, js, load, wait_until

PRIVATE = "planner-private-form"
SECRET = "unsent-planner-draft"
ARTICLE = """<!doctype html><title>Night tram timetable</title>
<p>City library opens a new exhibition on tram travel. Check the timetable.</p>
<label>Draft <input></label><div style="height:6000px">Extra space</div>"""


@contextmanager
def loopback():
    requests = []

    class Fixture(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            data = ARTICLE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            thread.join()


class LocalOnly(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent, port):
        super().__init__(parent)
        self.port = port
        self.denied = 0

    def interceptRequest(self, info):
        url = info.requestUrl()
        if url.scheme() in ("data", "about"):
            return
        if url.scheme() == "http" and url.host() == "127.0.0.1" and url.port() == self.port:
            return
        self.denied += 1
        info.block(True)


def review_copy(browser, sleeping):
    sites = ["https://city.example/news/night-tram", "https://museum.example/early",
             "https://trams.example/schedule", "https://city.example/news/night-tram#weekends",
             "https://trams.example/map", sleeping.url().toString(), "https://station.example/live"]
    titles = ["Night tram returns to the old town", "Museum after hours", "Service timetable",
              "Weekend service", "Plan your connection", "Track repairs in January", "Live departures"]
    rows = [dict(url=url, title=title, pinned=i in (0, 2))
            for i, (url, title) in enumerate(zip(sites, titles, strict=True))]
    rows[0]["split"] = dict(partner=1, layout="rows", share=400)
    rows[2]["split"] = dict(partner=4, layout="columns", share=600)
    browser.workspaces = [make_workspace("Night tram research", rows)]

    def check(d):
        assert d.before.plan.present == 2 and d.before.plan.places[5].present.sleeping
        assert d.requested.indices == (1, 2, 3, 4, 6)
        if path := os.environ.get("OCTO_43_SHOTS"):
            d.resize(925, 640)
            QTest.qWait(80)
            assert d.grab().save(str(Path(path) / "workspace.png"))
        d.table.setCurrentCell(4, 1)
        d.site.click()
        assert d.requested.indices == (2, 4)
        d.table.setCurrentCell(0, 0)
        d.pair.click()
        assert d.requested.indices == (1,)
        d.all.click()
        d.partners.click()
        assert d.requested.extra == (0,) and d.requested.pairs == 2

    inspect_modal(command(browser, "Open Missing Tabs"), "Open Missing Tabs", check)


def exercise(browser, host, requests, guard):
    actions_before = actions(browser)
    tabs = browser.tabs

    def article(address, private=False):
        view = browser.add_tab(QUrl("about:blank"), "Fixture", private=private)
        wait_until(lambda: view.property("document_generation") and not view.property("loading"), "new tab")
        load(view, ARTICLE, address)
        return view

    first = article("https://city.example/news/night-tram")
    second = article("https://archive.example/report")
    sleeping = article("https://library.example/notices")
    private = article(host + "/first", private=True)
    js(private, f"document.querySelector('input').value='{PRIVATE}'")
    command(browser, "Open Missing Tabs")()
    assert QApplication.activeModalWidget() is None
    assert tabs.split(first, second)
    pair = tabs.active_pair
    first.setProperty("pinned", True)
    sleeping.page().setLifecycleState(QWebEnginePage.LifecycleState.Frozen)
    wait_until(lambda: sleeping.page().lifecycleState() == QWebEnginePage.LifecycleState.Frozen, "frozen tab")
    review_copy(browser, sleeping)
    assert not requests and not guard.denied
    entries = [
        {"url": host + "/first", "title": "Line 7", "pinned": True},
        {"url": host + "/second?q=night#sunday", "title": "Schedule", "split": {
            "layout": "rows", "partner": 0, "share": 642}},
        {"url": first.url().toString(), "title": "First"},
        {"url": sleeping.url().toString(), "title": "Reading"},
        {"url": second.url().toString(), "title": "Second"},
    ]
    browser.workspaces = [make_workspace("Loopback schedule", entries)]
    assert browser.current_browser() is first
    # The match count can arrive before Chromium has scrolled to the result.
    # Start with the match outside the viewport so the reveal is observable.
    js(first, "scrollTo(0,3000)")
    wait_until(lambda: first.page().scrollPosition().y() > 2900 and js(
        first, "document.querySelector('p').getBoundingClientRect().bottom < 0"
    ), "Find target outside the viewport")
    browser.toggle_find_bar()
    browser.find_bar.setText("timetable")
    wait_until(lambda: browser.find_toolbar.count.text() == "1 / 1" and first.page().scrollPosition().y() < 100
               and js(first, """(() => {
                 const match = document.querySelector('p').getBoundingClientRect();
                 return match.top >= 0 && match.bottom <= innerHeight;
               })()"""), "Find match revealed in the first pane")
    state = browser.find_toolbar.count.text()
    js(first, f"document.querySelector('input').value='{SECRET}'")
    js(second, "document.querySelector('input').value='second draft'")
    js(first, "scrollTo(0,1300)")
    wait_until(lambda: abs(first.page().scrollPosition().y() - 1300) < 3
               and abs(js(first, "scrollY") - 1300) < 3, "first scroll")
    pair.link_button.click()
    wait_until(lambda: abs(js(second, "scrollY") - 1300) < 4, "linked panes")
    original = tuple(tabs.widget(i) for i in range(tabs.count()))
    generations = tuple(v.property("document_generation") for v in original)
    changed = QSignalSpy(tabs.currentChanged)

    def stale(d):
        assert d.before.plan.present == 3
        browser.workspaces[0]["name"] = "Updated schedule"
        d.go.click()
        assert "Refresh" in d.summary.text() and not d.go.isEnabled()
        assert tabs.count() == len(original) and not requests

    inspect_modal(browser.open_missing_tabs, "Open Missing Tabs", stale)

    def open_pair(d):
        assert d.requested.indices == (0, 1) and d.requested.pairs == 1
        d.none.click()
        assert not d.go.isEnabled() and not requests
        d.all.click()
        assert not requests and not guard.denied
        d.go.click()
        assert d.opened == 2, d.summary.text()

    def manager(d):
        inspect_modal(d.open_missing.click, "Open Missing Tabs", open_pair)

    inspect_modal(command(browser, "Research workspaces"), "Research Workspaces", manager)
    assert tabs.count() == len(original) + 2
    new = [tabs.widget(len(original) + i) for i in range(2)]
    wait_until(lambda: all(v.property("document_generation") and not v.property("loading") for v in new),
               "both background loads")
    assert [v.url().toString() for v in new] == [t["url"] for t in entries[:2]]
    assert all(v.property("load_ok") and v.page().profile() is browser.profile for v in new)
    assert Counter(requests) == Counter(["/first", "/second?q=night"]), requests
    assert tabs.partner(new[0]) is new[1] and new[0].property("pinned")
    assert not len(changed) and tabs.currentWidget() is first and tabs.active_pair is pair
    assert pair.link_button.isChecked() and tabs.partner(first) is second and first.property("pinned")
    assert tuple(tabs.widget(i) for i in range(len(original))) == original
    assert tuple(v.property("document_generation") for v in original) == generations
    assert browser.find_bar.isVisible() and browser.find_bar.text() == "timetable"
    assert browser.find_toolbar.count.text() == state
    for view, expected in ((first, SECRET), (second, "second draft"), (private, PRIVATE)):
        assert js(view, "document.querySelector('input').value") == expected
    assert abs(js(first, "scrollY") - 1300) < 4 and abs(js(second, "scrollY") - 1300) < 4
    assert sleeping.page().lifecycleState() == QWebEnginePage.LifecycleState.Frozen
    snapshot = browser.get_session_snapshot()
    assert snapshot["tabs"][-1]["split"] == {"layout": "rows", "partner": len(snapshot["tabs"]) - 2, "share": 642}
    assert sum(item["url"] == host + "/first" for item in snapshot["tabs"]) == 1
    assert snapshot["tabs"][snapshot["active_index"]]["url"] == first.url().toString()
    assert browser.save_settings()
    assert all(value not in browser.store.path.read_text(encoding="utf-8") for value in (PRIVATE, SECRET))

    def complete(d):
        assert d.before.plan.present == len(entries) and not d.go.isEnabled()

    inspect_modal(browser.open_missing_tabs, "Open Missing Tabs", complete)
    assert len(requests) == 2 and not guard.denied
    assert actions(browser) == actions_before
    tabs.setCurrentWidget(new[1])
    assert tabs.active_pair is not pair and tabs.active_pair.share == 642
    assert tabs.active_pair.panes[0].view is new[1] and not tabs.active_pair.link_button.isChecked()
    print("Only 2 chosen loopback loads. Existing split, scroll, forms, Find, sleeping and private tabs preserved.")


def main():
    faulthandler.dump_traceback_later(120, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-plan-", ignore_cleanup_errors=True) as temp, loopback() as fixture:
        with window(Path(temp)) as browser:
            host, requests = fixture
            guard = LocalOnly(browser, QUrl(host).port())
            wire = browser._wire_browser

            def isolate(view):
                wire(view)
                view.page().setUrlRequestInterceptor(guard)
                view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)

            with patch.object(browser, "_wire_browser", side_effect=isolate):
                exercise(browser, host, requests, guard)
    faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
