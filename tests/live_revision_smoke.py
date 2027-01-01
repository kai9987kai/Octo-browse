"""Saved Pages, command palette, revision controls and explicit export in a disposable profile."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QPlainTextEdit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.readability import ReadablePage
from octobrowse.ridge_lesson import FOLD, GLASS, GLASS_NOTICE, RIDGE, TEMPORARY, TURN, VAULT, guides
from octobrowse_ui.reader import session
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_map_smoke import shot
from tests.live_trails_smoke import actions, command, window
from tests.live_workflow_smoke import click, inspect_modal, js, wait_until

TITLE = "Revision Map"
PRIVATE = "hidden-edition-7710"
FIELD = "do-not-read-0361"


def ready(d):
    wait_until(lambda: not d.job, "read versions", 20)
    assert d.data and d.detail.page, d.status.text()


def select(d, mode: str):
    d.index.search.clear()
    d.index.mode.setCurrentIndex(d.index.mode.findData(mode))
    d.index.filter()


def example(d):
    assert d.scope.fictional and not d.data
    d.scope.demo.click()
    ready(d)
    assert len(d.data.versions) == 6
    select(d, "returned")
    assert d.detail.page.id == 1 and d.detail.place and GLASS in d.detail.quote.toPlainText()
    assert not d.detail.note.isVisible() and not d.detail.read.isVisible()
    d.detail.next.click()
    assert d.detail.page.id == 3 and not d.detail.place and not d.detail.copy.isEnabled()

    def compare(dialog):
        assert dialog.part.patterns == (1, 1, 2, 2, 3, 3)
        assert dialog.first.text.toPlainText() == GLASS and dialog.second.text.toPlainText() == GLASS_NOTICE
        shot(dialog, "section")
        dialog.next.click()
        assert dialog.edition.currentIndex() == 4
        for col in (dialog.first, dialog.second):
            QTest.keyClick(col.list, Qt.Key.Key_Down)
        assert dialog.first.text.toPlainText() == "Journey time: 18 min"
        assert dialog.second.text.toPlainText() == "Journey time: 15 min"
        shot(dialog, "section-time")
        dialog.resize(515, 490)
        QTest.qWait(120)
        assert not dialog.scroll.horizontalScrollBar().maximum()
        dialog.previous.click()
        QTest.keyClick(dialog.second.list, Qt.Key.Key_Home)
        dialog.second.visit.click()

    inspect_modal(d.compare.click, "Compare section", compare)
    assert d.detail.page.id == 4 and GLASS_NOTICE in d.detail.quote.toPlainText()
    select(d, "returned")
    d.detail.next.click()
    d.detail.previous.click()
    assert d.detail.page.id == 2
    QTest.keyClick(d.detail.strip, Qt.Key.Key_End)
    assert d.detail.page.id == 6
    select(d, "between")
    assert TEMPORARY in [d.data.tracks[k].text for k in d.index.model.ids]
    d.index.search.setText("lanterns")
    QTest.keyClick(d.index.search, Qt.Key.Key_Return)
    assert len(d.index.model.ids) == 1 and d.detail.page.id == 2
    select(d, "changed")
    d.index.list.setCurrentIndex(d.index.model.index(0))
    shot(d, "history")
    select(d, "order")
    assert len(d.index.model.ids) == 2
    assert TURN in d.detail.summary.text() and VAULT in d.detail.proof.text()
    d.detail.after.click()
    assert d.detail.page.id == 6
    assert d.detail.comparison.count() == 2
    d.detail.comparison.setCurrentIndex(1)
    d.detail.before.click()
    assert d.detail.page.id == 4
    shot(d, "reversal")
    d.resize(592, 520)
    QTest.qWait(120)
    shot(d, "compact")
    d.scope.last.setCurrentIndex(1)
    assert not d.data and not d.report.isEnabled()
    d.scope.first.setCurrentIndex(2)
    assert not d.scope.run.isEnabled()
    d.scope.last.setCurrentIndex(4)
    d.scope.run.click()
    ready(d)
    assert [v.edition.copy_id for v in d.data.versions] == [3, 4, 5]
    d.index.search.setText("nonmatching")
    d.index.filter()
    assert not d.report.isEnabled() and d.detail.page is None
    assert d.empty.isVisible()


def exercise(browser, root):
    assert "octobrowse_ui.revision_map" not in sys.modules
    assert any(a.text().startswith(TITLE) for a in browser.findChildren(QAction))
    shortcuts = actions(browser)
    requests = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(requests)

    with patch.object(browser, "_wire_browser", side_effect=isolate):
        private = tab(browser, "private-version", f"<p>{PRIVATE}</p>", private=True)
        command(browser, TITLE)()
        assert not QApplication.activeModalWidget()
        live = tab(browser, "ordinary-article", f"<input value='{FIELD}'>")
        inspect_modal(command(browser, TITLE), TITLE, example, timeout=30)
        assert not browser.saved_pages.snapshot() and not browser.notes
        for copy in guides():
            browser.saved_pages.save(copy.page, private=False, now=copy.saved_at)
        other = "https://another.example.test/path"
        browser.saved_pages.save(ReadablePage("Unrelated", "Irrelevant", other), private=False)

        def report(d):
            path = root / "inspection.html"
            assert RIDGE not in d.preview.toPlainText() and GLASS not in d.preview.toPlainText()
            d.identify.click()
            contents = d.preview.toPlainText()
            assert GLASS in contents and RIDGE in contents
            assert other not in contents and PRIVATE not in contents and FIELD not in contents
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                d.save()
            shot(d, "report")
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
                d.compare()
                assert d.status.text().startswith("Exact document match")
                path.write_bytes(path.read_bytes().replace(b"glass", b"brass"))
                d.compare()
                assert d.status.text().startswith("Different file.")

        def stale(d):
            body = f"More · {browser.saved_pages.usage().copies}"
            _, changed = browser.saved_pages.save(ReadablePage(body, "Irrelevant again", other), private=False)
            assert changed
            wait_until(lambda: not d.isVisible(), "dismiss a stale preview")

        def access(d):
            assert not d.scope.fictional
            d.scope.run.click()
            ready(d)
            select(d, "returned")
            inspect_modal(d.report.click, "Revision Map report", report)
            inspect_modal(d.report.click, "Revision Map report", stale)
            assert not d.data and not d.report.isEnabled() and "changed" in d.status.text()
            d.scope.reload.click()
            d.scope.run.click()
            ready(d)
            select(d, "returned")
            inspect_modal(d.compare.click, "Compare section", stale)
            assert not d.data and not d.compare.isEnabled() and "changed" in d.status.text()
            d.scope.reload.click()
            d.scope.run.click()
            ready(d)
            browser.tabs.setCurrentWidget(private)
            wait_until(lambda: not d.isVisible(), "private boundary")

        inspect_modal(command(browser, TITLE), TITLE, access, timeout=35)
        assert browser.current_browser() is private and js(private, "document.body.innerText") == PRIVATE
        browser.tabs.setCurrentWidget(live)

        def note(d):
            quote, body = d.findChildren(QPlainTextEdit)
            assert quote.toPlainText() == FOLD
            body.setPlainText("Look for the later ticket reference.")
            click(d, "Save Note")

        def trace(d):
            assert d.scope.url.text() == RIDGE
            d.scope.run.click()
            ready(d)
            assert d.index.search.text() == "folded paper"
            assert len(d.index.model.ids) == 1
            d.detail.version.setCurrentIndex(5)
            d.detail.occurrence.setValue(2)
            assert d.detail.place.start == guides()[5].page.text.rindex(FOLD)
            inspect_modal(d.detail.note.click, "Capture Research Note", note)
            assert browser.notes[0]["anchors"][0]["offset_hint"] == d.detail.place.start
            d.detail.read.click()

        def saved(d):
            start = d.text.toPlainText().index("folded paper")
            cursor = d.text.textCursor()
            cursor.setPosition(start)
            cursor.setPosition(start + len("folded paper"), cursor.MoveMode.KeepAnchor)
            d.text.setTextCursor(cursor)
            inspect_modal(d.revisions.click, TITLE, trace, timeout=24)

        inspect_modal(lambda: browser.open_saved_pages(copy_id=1), "Saved Pages", saved, timeout=36)
        reader = browser.current_browser()
        wait_until(lambda: session(reader) and not reader.property("loading"), "exact offline copy")
        assert session(reader).url == RIDGE and "#6" in session(reader).saved
        assert js(reader, "document.body.innerText").count(FOLD) == 2
        assert js(live, "document.querySelector('input').value") == FIELD
        assert not requests.external and not browser.archive_workers and actions(browser) == shortcuts
        # Six guides, one control and two independent stale-dialog mutations.
        assert browser.save_settings() and browser.saved_pages.usage().copies == 9
        assert not any(token in browser.store.path.read_text(encoding="utf-8") for token in (PRIVATE, FIELD))


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    faulthandler.dump_traceback_later(160, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-revision-", ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        with window(root / "profile") as browser:
            exercise(browser, root)
        with window(root / "profile") as browser:
            assert len(browser.notes) == 1 and browser.saved_pages.usage().copies == 9
            assert browser.notes[0]["anchors"][0]["offset_hint"] == guides()[5].page.text.rindex(FOLD)
    faulthandler.cancel_dump_traceback_later()
    print("Intervals, repeated quote, reordering, counts, report tamper, private, stale and restart passed.")
    print("Zero external requests. No real profile.")


if __name__ == "__main__":
    main()
