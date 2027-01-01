"""Back and Forward with real Chromium history, two loopback origins and no external requests."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from PyQt6.QtCore import QPoint, QStandardPaths, Qt, QUrl
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.live_39_smoke import tab
from tests.live_map_smoke import shot
from tests.live_trails_smoke import actions, command, window
from tests.live_workflow_smoke import inspect_modal, js, wait_until
from tests.live_workspace_plan import ARTICLE, loopback

PRIVATE = "PRIVATE_407283"
QUERY = "FIND_404987"
FORM = "DO_NOT_SEND_2221"
TITLE = "Tab Journey"


@contextmanager
def with_redirect(first):
    seen = []

    class Site(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            if self.path == "/detour":
                self.send_response(302)
                self.send_header("Location", first + "/redirected")
                data = b""
            else:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                data = ARTICLE.encode()
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", seen
        finally:
            server.shutdown()
            thread.join()


class TwoSites(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent, sites):
        super().__init__(parent)
        self.sites = {QUrl(site).port() for site in sites}
        self.denied = self.posts = 0

    def interceptRequest(self, info):
        url = info.requestUrl()
        if url.scheme() in {"about", "data"}:
            return
        if url.scheme() == "http" and url.host() == "127.0.0.1" and url.port() in self.sites:
            if bytes(info.requestMethod()) == b"GET":
                return
            self.posts += 1
        info.block(True)
        self.denied += 1


def arrived(view, url):
    wait_until(lambda: not view.property("loading") and view.property("load_ok") and view.url() == QUrl(url),
               "native navigation", 18)


def exercise(b, first, second, network):
    assert "octobrowse_ui.journey" not in sys.modules
    shortcuts = actions(b)
    permitted = TwoSites(b, (first, second))
    wire = b._wire_browser

    def attach(view):
        wire(view)
        view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
        view.page().setUrlRequestInterceptor(permitted)

    with patch.object(b, "_wire_browser", side_effect=attach):
        private = tab(b, "hidden", f"<p>{PRIVATE}</p>", private=True)
        launch = command(b, TITLE)
        launch()
        assert not QApplication.activeModalWidget() and b.current_browser() is private
        assert js(private, "document.body.innerText") == PRIVATE
        other = tab(b, "comparison", "<p>Journey control</p><input>")
        js(other, f"document.querySelector('input').value='{FORM}'")
        view = b.add_tab(QUrl("about:blank"), "Walk", private=False)
        wait_until(lambda: view.property("document_generation") and not view.property("loading"), "new tab")
        view.setUrl(QUrl(second + "/detour"))
        arrived(view, first + "/redirected")
        assert view.history().currentItem().originalUrl() == QUrl(second + "/detour")
        launch()
        assert not QApplication.activeModalWidget() and b.current_browser() is view
        route = (first + "/pier", first + "/gallery", second + "/exhibition", second + "/signin?token=example",
                 first + "/pier", first + "/station", second + "/clock", second + "/harbour")
        for url in route:
            generation = view.property("document_generation")
            view.setUrl(QUrl(url))
            wait_until(lambda generation=generation: view.property("document_generation") > generation, "start visit")
            arrived(view, url)
        assert b.tabs.split(view, other)
        b.tabs.setCurrentWidget(view)
        js(view, f"document.querySelector('input').value='{FORM}'")
        wait_until(lambda: view.title() == "Night tram timetable", "history titles")
        from octobrowse_ui.journey import capture

        _, route_map = capture(b)
        assert len(route_map.stops) == 7 and all("token" not in s.address for s in route_map.stops), route_map
        start = route_map.current
        assert [s.index - start for s in route_map.stops] == [-7, -6, -5, -3, -2, -1, 0]
        prior = network()
        original = view.history().count()

        def browse(d):
            assert d.bar.index == start and not d.go.isEnabled()
            d.before.click()
            assert d.bar.index == start - 2 and d.go.text() == "Go Back 2"
            shot(d, "journey")
            d.mode.setCurrentIndex(d.mode.findData("repeats"))
            assert d.list.count() == 2 and d.bar.index == start - 3
            assert "Visit 2 of 2" in d.info.text()
            QTest.keyClick(d.bar, Qt.Key.Key_Home)
            assert d.bar.index == start - 7 and "Visit 1 of 2" in d.info.text()
            QTest.keyClick(d.bar, Qt.Key.Key_Right)
            assert d.bar.index == start - 3
            d.here.click()
            d.search.setText(QUERY)
            assert d.list.count() == 0 and not d.go.isEnabled()
            d.search.setText("PIER")
            assert d.list.count() == 2 and not d.detail.toPlainText().endswith("/gallery")
            d.resize(516, 508)
            QTest.qWait(80)
            shot(d, "past")
            d.reject()

        inspect_modal(launch, TITLE, browse)
        assert prior == network() and js(view, "document.querySelector('input').value") == FORM

        def choose(d):
            d.search.setText("pier")
            QTest.keyClick(d.search, Qt.Key.Key_Return)
            assert d.isVisible() and d.go.text() == "Go Back 3"
            d.go.click()

        inspect_modal(launch, TITLE, choose)
        arrived(view, route[4])
        assert view.history().currentItemIndex() == start - 3 and view.history().count() == original
        b.set_theme("dark", persist=False)

        def ahead(d):
            d.mode.setCurrentIndex(d.mode.findData("forward"))
            assert d.list.count() == 3
            QTest.mouseClick(d.bar, Qt.MouseButton.LeftButton, pos=QPoint(round(d.bar.position(start)), 30))
            assert d.go.text() == "Go Forward 3"
            shot(d, "future")
            d.go.click()

        inspect_modal(launch, TITLE, ahead)
        arrived(view, route[-1])
        assert view.history().count() == original
        b.navigate_back()
        arrived(view, route[-2])
        b.navigate_forward()
        arrived(view, route[-1])
        assert js(other, "document.querySelector('input').value") == FORM
        assert b.tabs.active_pair and b.current_browser() is view

        def stale(d):
            d.before.click()
            js(view, "history.pushState(null, '', '#a-route-change')")
            wait_until(lambda: not d.isVisible(), "close after same-document history changed")
            d.confirm()
            assert d.target is None

        inspect_modal(launch, TITLE, stale)
        assert view.url().fragment() == "a-route-change"

        def change(d):
            b.tabs.setCurrentWidget(private)
            wait_until(lambda: not d.isVisible(), "private isolation")

        inspect_modal(launch, TITLE, change)
        assert b.current_browser() is private and actions(b) == shortcuts
        assert not permitted.denied and not permitted.posts
        assert b.save_settings()
        assert not any(x in b.store.path.read_text(encoding="utf-8") for x in (QUERY, FORM, PRIVATE))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python without optimization.")
    faulthandler.dump_traceback_later(170, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-journey-", ignore_cleanup_errors=True) as root:
        with loopback() as (a, left), with_redirect(a) as (c, right), window(Path(root) / "profile") as browser:
            exercise(browser, a, c, lambda: (len(left), len(right)))
    faulthandler.cancel_dump_traceback_later()
    print("Native history, repeats, redirects guard, split, Back, Forward, origin hops and private isolation passed.")
    print("No request on preview. No requests outside the two local fixtures. No form submission.")
