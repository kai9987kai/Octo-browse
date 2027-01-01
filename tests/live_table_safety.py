"""Read synthetic Chromium documents with the same session and isolation as Table Lens."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.post_lesson import EXAMPLES, cargo, page, render
from octobrowse_ui.table_session import CHANGED, TableSession
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import js, load, wait_until

CANARY = "NONPUBLIC_58801"
ADDRESS = "https://post.example.test/read"


def fixture() -> str:
    omit = f"<table><tr><td>{CANARY}</td></tr></table>"
    return f"""<!doctype html><title>Tables</title>
    <style>td,th{{padding:12px}}body{{padding-bottom:1200px}}</style>
    <input value="{CANARY}">
    <div style="height:1300px"></div>
    {render(cargo()[0])}
    <table><tr><th>one</th><th>two</th></tr>
    <tr><th scope="row" rowspan="0">Blue</th><td>4</td></tr>
    <tr><td>5</td></tr><tfoot><tr><td>Total</td><td>9</td></tr></tfoot></table>
    <table><tr><td><input value="{CANARY}"></td></tr></table>
    <form>{omit}</form><div role="none SEARCHBOX">{omit}</div>
    <section contenteditable>{omit}</section>
    <div hidden>{omit}</div><div data-sensitive>{omit}</div>
    <table><tr><td>{omit}</td></tr></table>
    <table><tr><td>Access token</td><td>{CANARY}</td></tr></table>
    <table><tr><td style="opacity:0">{CANARY}</td></tr></table>"""


def exercise(browser) -> None:
    requests = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(requests)

    with patch.object(browser, "_wire_browser", side_effect=isolate):
        session = TableSession(browser, browser)
        failures, jumps = [], []
        session.cleared.connect(failures.append)
        session.located.connect(jumps.append)

        def read(both=False):
            session.read(both)
            wait_until(lambda: not session.busy, "table read")
            return session.scans

        private = tab(browser, "private", f"<table><tr><td>{CANARY}</td></tr></table>", private=True)
        assert not read() and session.sent == 0
        assert not js(private, "!!globalThis.__octoTables")
        left = tab(browser, "public", fixture())
        assert not read(True)
        session.read()
        session.clear()
        QTest.qWait(100)
        assert not session.scans and not js(left, "!!globalThis.__octoTables")
        scan, = read()
        assert len(scan.items) == 2 and scan.skipped == 10 and not scan.limited, scan
        assert all(CANARY not in str(item.table.payload()) for item in scan.items)
        item, other = scan.items
        assert item.table == cargo()[0]
        assert other.table.rows == (("Blue", "4"), ("Blue", "5")) and other.footers == 1
        assert not js(left, "scrollY")
        history = left.history().count()
        session.show_cell(0, item, 1, 0)
        wait_until(lambda: jumps, "jump to original merged cell")
        assert 0 < js(left, "document.querySelector('tbody td').getBoundingClientRect().top")
        assert js(left, "scrollY") > 200
        assert js(left, "document.querySelector('input').value") == CANARY
        assert left.history().count() == history

        for target, signal in (("document", "freeze"), ("window", "pagehide")):
            item = read()[0].items[0]
            js(left, f"{target}.dispatchEvent(new Event('{signal}'))")
            assert not js(left, "!!globalThis.__octoTables")
            session.show_cell(0, item, 2, 2)
            wait_until(lambda: not session.busy, "disposed table must not scroll")
            assert failures[-1] == CHANGED and not session.docs and jumps == [0]

        for change in (
            "document.querySelector('tbody td').textContent = 'Edited'",
            "let n = document.querySelector('tbody td'); n.replaceWith(n.cloneNode(true))",
            "document.querySelector('input').type = 'password'",
            "document.querySelector('table').hidden = true",
        ):
            load(left, fixture(), ADDRESS)
            assert not session.docs
            item = read()[0].items[0]
            js(left, "{" + change + "}")
            session.show_cell(0, item, 2, 2)
            wait_until(lambda: not session.busy, "reject stale table")
            assert failures[-1] == CHANGED and not session.docs and jumps == [0]
            assert not js(left, "scrollY") and not js(left, "!!globalThis.__octoTables")

        for markup, address in ((fixture() + "<input type=password>", ADDRESS),
                                (fixture(), ADDRESS + "/checkout"),
                                (fixture(), ADDRESS + "?token=sample"),
                                ("<title>Sign in</title>" + render(cargo()[1]), ADDRESS)):
            load(left, markup, address)
            assert not read() and not js(left, "!!globalThis.__octoTables")
        load(left, "<title>Large</title>" + "<table><tr><td>OK</td></tr></table>" * 16, ADDRESS)
        scan, = read()
        assert scan.limited and len(scan.items) == 12
        session.read()
        browser.tabs.setCurrentWidget(private)
        QTest.qWait(100)
        assert not session.docs and not session.scans
        browser.tabs.setCurrentWidget(left)
        load(left, page(0), ADDRESS)
        session.read()
        load(left, page(1), ADDRESS)
        assert not session.docs and not session.scans
        right = tab(browser, "may", page(1))
        load(left, page(0), ADDRESS)
        tabs = browser.tabs
        tabs.setCurrentWidget(left)
        assert tabs.split(left, right)
        tabs.setCurrentWidget(left)
        wait_until(lambda: left.isVisible() and right.isVisible(), "both documents")
        scans = read(True)
        assert len(scans) == 2, failures
        for i, scan in enumerate(scans):
            assert tuple(item.table for item in scan.items) == tuple(f()[i] for f in EXAMPLES)
        session.show_cell(1, scans[0].items[0], 0, 0)
        assert not session.docs and failures[-1] == CHANGED
        assert len(read(True)) == 2
        load(right, page(0), ADDRESS)
        assert not session.docs and not js(left, "!!globalThis.__octoTables")
        assert not requests.external and browser.save_settings()
        assert CANARY not in browser.store.path.read_text(encoding="utf-8")


def main():
    if not __debug__:
        raise ValueError("Run without optimization.")
    faulthandler.dump_traceback_later(100, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-table-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            exercise(browser)
    faulthandler.cancel_dump_traceback_later()
    print("Table Lens read, exact cell, privacy, stale data and split lifecycle passed. Zero external requests.")


if __name__ == "__main__":
    main()
