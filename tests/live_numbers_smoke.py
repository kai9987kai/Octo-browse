"""Exercise Number Trails from the palette, Link Basket and Saved Pages in an isolated WebEngine window."""

from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QPlainTextEdit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.ferry_lesson import FERRY, FIELD, SHUTTLE, notices
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.reader import session
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_trails_smoke import actions, command, window
from tests.live_workflow_smoke import click, inspect_modal, js, wait_until

TITLE = "Number Trails"
PRIVATE = "private-number-untouched-7943"
INPUT = "unsubmitted-test-8827"


def shot(dialog, name):
    if path := os.environ.get("OCTO_44_SHOTS"):
        QTest.qWait(110)
        assert dialog.grab().save(str(Path(path) / (name + ".png")))


def ready(dialog):
    wait_until(lambda: not dialog.job, "complete a saved text scan", 15)
    assert dialog.results.data and dialog.results.detail.page, dialog.status.text()


def exercise(browser, root):
    assert "octobrowse_ui.number_trails" not in sys.modules and "octobrowse_ui.link_basket" not in sys.modules
    shortcuts = actions(browser)
    for title in (TITLE, "Link Basket"):
        assert any(a.text().startswith(title) for a in browser.findChildren(QAction))
    requests = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(requests)

    with patch.object(browser, "_wire_browser", side_effect=isolate):
        private = tab(browser, "hidden-numbers", f"<input value='{PRIVATE}'>", private=True)
        for title in (TITLE, "Link Basket"):
            command(browser, title)()
            assert QApplication.activeModalWidget() is None
        regular = tab(browser, "ordinary-numbers", f"<input value='{INPUT}'>")

        def example(d):
            d.search.find.click()
            wait_until(lambda: not d.job, "empty library")
            assert not d.search.field.count()
            d.search.demo.click()
            ready(d)
            r = d.results
            assert r.indices("change") == (2, 6) and r.indices("gap") == (3, 4)
            r.next_crossing.click()
            assert r.chart.index == 2
            r.detail.mark.click()
            QTest.keyClick(r.chart, Qt.Key.Key_End)
            assert "−20 min" in r.detail.comparison.text()
            shot(d, "crossing")
            r.select(4)
            r.detail.sample.setCurrentIndex(1)
            assert "80 min" in r.detail.comparison.text()
            assert r.detail.note.isHidden() and r.detail.read.isHidden()
            r.switch.click()
            r.select(1)
            QTest.keyClick(r.table, Qt.Key.Key_Return)
            assert r.source.currentIndex() == 1 and r.detail.page.page.url == SHUTTLE
            d.search.find.click()
            wait_until(lambda: not d.job, "fictional field index")
            assert d.index.table.rowCount() == 4 and d.search.field.currentText() == FIELD
            shot(d, "ferry-fields")
            d.index.trace.click()
            ready(d)
            assert r.data.label == FIELD and r.indices("crossing") == (2,)
            assert not browser.workspaces and not browser.notes

        inspect_modal(command(browser, TITLE), TITLE, example)
        assert not browser.saved_pages.snapshot()
        for p in notices():
            browser.saved_pages.save(p.page, private=False, now=p.saved_at)
        other, _ = browser.saved_pages.save(ReadablePage("Crossing time: 10 min", "Other",
                                                        "https://unselected.example.test/"), private=False)
        output = root / "review.html"

        def save_report(d):
            assert FERRY not in d.preview.toPlainText() and "75 min" in d.preview.toPlainText()
            d.identify.click()
            assert FERRY in d.preview.toPlainText() and SHUTTLE not in d.preview.toPlainText()
            shot(d, "report")
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "")):
                d.save()
            contents = output.read_text(encoding="utf-8")
            assert FERRY in contents and "<script" not in contents and "unselected" not in contents
            assert PRIVATE not in contents and INPUT not in contents
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(output), "")):
                d.compare()
                assert "Exact" in d.status.text()
                output.write_bytes(output.read_bytes().replace(b"75 min", b"65 min"))
                d.compare()
                assert "Different" in d.status.text()

        def changed(d):
            with SavedPages(browser.saved_pages.path) as another:
                another.delete(other.id)
            wait_until(lambda: not d.isVisible(), "dismiss stale number report")

        def from_basket(d):
            assert d.search.selection() == (FERRY,)
            d.search.find.click()
            wait_until(lambda: not d.job, "field discovery")
            assert d.search.field.count() == 4
            d.search.field.setEditText(FIELD)
            d.search.limit.setText("75 min")
            QTest.keyClick(d.search.limit, Qt.Key.Key_Return)
            ready(d)
            assert d.results.data.copies == 7 and len(d.results.data.sources) == 1
            inspect_modal(d.report.click, "Number Trails report", save_report)
            inspect_modal(d.report.click, "Number Trails report", changed)
            assert d.results.data is None and not d.report.isEnabled() and "changed" in d.status.text()
            browser.tabs.setCurrentWidget(private)
            wait_until(lambda: not d.isVisible(), "close at private boundary")

        def selected(d):
            d.archive.click()
            index = d.basket.urls.index(FERRY)
            d.list.update_list(d.basket.select([index]))
            inspect_modal(d.numbers.click, TITLE, from_basket, timeout=22)
            assert not d.isVisible()

        inspect_modal(browser.open_link_basket, "Link Basket", selected, timeout=30)
        assert browser.current_browser() is private
        assert js(private, "document.querySelector('input').value") == PRIVATE
        browser.tabs.setCurrentWidget(regular)

        def note(d):
            quote, body = d.findChildren(QPlainTextEdit)
            assert quote.isReadOnly() and quote.toPlainText() == "Crossing time: 80 min"
            body.setPlainText("Check the evening sailing.")
            click(d, "Save Note")

        def trace(d):
            assert d.search.selection() == (FERRY,) and d.search.field.currentText() == FIELD
            d.search.trace.click()
            ready(d)
            r = d.results
            assert r.data.copies == 7
            r.select(4)
            r.detail.sample.setCurrentIndex(1)
            inspect_modal(r.detail.note.click, "Capture Research Note", note)
            assert len(browser.notes) == 1
            assert browser.notes[0]["anchors"][0]["offset_hint"] == notices()[5].page.text.rindex(FIELD)
            r.detail.read.click()

        def saved(d):
            text = d.text.toPlainText()
            start = text.index(FIELD)
            cursor = d.text.textCursor()
            cursor.setPosition(start)
            cursor.setPosition(start + len("Crossing time: 90 min"), cursor.MoveMode.KeepAnchor)
            d.text.setTextCursor(cursor)
            inspect_modal(d.numbers.click, TITLE, trace, timeout=22)

        inspect_modal(lambda: browser.open_saved_pages(copy_id=2), "Saved Pages", saved, timeout=30)
        reader = browser.current_browser()
        wait_until(lambda: session(reader) and not reader.property("loading"), "read offline")
        assert session(reader).url == FERRY and "#6" in session(reader).saved
        assert "Crossing time: 80 min" in js(reader, "document.body.innerText")
        assert js(regular, "document.querySelector('input').value") == INPUT
        assert not requests.external and not browser.archive_workers and actions(browser) == shortcuts
        assert browser.save_settings()
        assert not any(token in browser.store.path.read_text(encoding="utf-8") for token in (PRIVATE, INPUT))
        assert browser.saved_pages.usage().copies == 9


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    faulthandler.dump_traceback_later(135, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-numbers-", ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        with window(root / "profile") as browser:
            exercise(browser, root)
        with window(root / "profile") as browser:
            assert len(browser.notes) == 1 and browser.saved_pages.usage().copies == 9
            assert browser.notes[0]["anchors"][0]["offset_hint"] == notices()[5].page.text.rindex(FIELD)
            assert "_cortex_dock" not in vars(browser)
            assert not any(token in browser.store.path.read_text(encoding="utf-8") for token in (PRIVATE, INPUT))
    faulthandler.cancel_dump_traceback_later()
    print("Nine editions, scoped trace, crossing, tamper check, stale/private dismissal, note and restart passed.")
    print("Zero external requests. No draft field values in settings or the exported report.")


if __name__ == "__main__":
    main()
