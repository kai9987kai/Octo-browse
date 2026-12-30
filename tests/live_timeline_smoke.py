"""Exercise Phrase Timeline through the browser, a report, a saved note and the offline reader."""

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

from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.reader import session
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_trails_smoke import actions, command, window
from tests.live_workflow_smoke import click, inspect_modal, js, wait_until

TITLE = "Phrase Timeline"
URL = "https://tickets.example/night"
OLD = "23:40 was the earlier departure. Friday visitors used the 23:40 service."
NEW = "23:15 is the revised departure on Friday."
PRIVATE = "unsubmitted-private-query-value"


def shot(dialog, name):
    if path := os.environ.get("OCTO_43_SHOTS"):
        QTest.qWait(100)
        assert dialog.grab().save(str(Path(path) / (name + ".png")))


def ready(dialog):
    wait_until(lambda: not dialog.job and not dialog._reading and not dialog._delay.isActive()
               and dialog.results.right.page, "review both editions", 15)


def example(d):
    d.search.first.setText("unmatched")
    QTest.keyClick(d.search.first, Qt.Key.Key_Return)
    wait_until(lambda: not d.job, "empty search")
    assert "No saved copies" in d.status.text()
    d.search.try_example.click()
    ready(d)
    assert d.results.data.copies == 6
    assert "23:40" in d.results.left.excerpt.toPlainText() and "23:15" in d.results.right.excerpt.toPlainText()
    assert not d.results.left.note.isVisible() and not d.results.right.read.isVisible()
    d.resize(1070, 760)
    shot(d, "phrases")
    d.results.strip.setFocus()
    QTest.keyClick(d.results.strip, Qt.Key.Key_Right)
    ready(d)
    assert d.results.right.editions.currentIndex() == 2
    d.resize(500, 550)
    shot(d, "phrases-narrow")
    assert d.results.left.isVisible() and d.results.right.isVisible()


def exercise(browser, root):
    assert "octobrowse_ui.phrase_timeline" not in sys.modules
    before = actions(browser)
    assert any(a.text().startswith(TITLE) for a in browser.findChildren(QAction))
    measure = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(measure)

    with patch.object(browser, "_wire_browser", side_effect=isolate):
        private = tab(browser, "hidden", "<input value='" + PRIVATE + "'>", private=True)
        command(browser, TITLE)()
        assert QApplication.activeModalWidget() is None
        regular = tab(browser, "review", "<input value='not searched'>")
        inspect_modal(command(browser, TITLE), TITLE, example)
        assert not browser.saved_pages.snapshot() and not browser.notes
        old, _ = browser.saved_pages.save(ReadablePage(OLD, "Announcement", URL), private=False)
        new, _ = browser.saved_pages.save(ReadablePage(NEW, "Correction", URL), private=False)
        unrelated, _ = browser.saved_pages.save(ReadablePage("23:40", "Other", URL + "?local"), private=False)
        output = root / "timeline.html"

        def report(d):
            assert URL not in d.preview.toPlainText()
            d.identify.click()
            assert URL in d.preview.toPlainText()
            d.identify.click()
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "")):
                d.save()
            text = output.read_text(encoding="utf-8")
            assert URL not in text and OLD not in text and NEW not in text
            assert "23:40" in text and "23:15" in text and "<script" not in text

        def check_stale(d):
            with SavedPages(browser.saved_pages.path) as second:
                second.delete(unrelated.id)
            wait_until(lambda: not d.isVisible(), "report invalidation after another window writes")

        def check(d):
            d.search.first.setText("23:40")
            d.search.second.setText("23:15")
            d.search.search.click()
            ready(d)
            d.results.filter.setCurrentIndex(d.results.filter.findData("switch"))
            ready(d)
            assert d.results.data.copies == 3 and d.results.left.version.copy_id == old.id
            assert d.results.right.version.copy_id == new.id
            inspect_modal(d.report.click, "Timeline report", report)
            inspect_modal(d.report.click, "Timeline report", check_stale)
            assert not d.results.isVisible() and not d.report.isEnabled()
            assert "changed" in d.status.text()
            d.search.search.click()
            ready(d)
            browser.tabs.setCurrentWidget(private)
            wait_until(lambda: not d.isVisible(), "privacy boundary")

        inspect_modal(browser.open_phrase_timeline, TITLE, check, timeout=25)
        assert browser.current_browser() is private and js(private, "document.querySelector('input').value") == PRIVATE
        browser.tabs.setCurrentWidget(regular)

        def note(d):
            quote, body = d.findChildren(QPlainTextEdit)
            assert quote.isReadOnly() and quote.toPlainText() == "23:40"
            body.setPlainText("Recheck the earlier announcement.")
            click(d, "Save Note")

        def trace(d):
            ready(d)
            assert d.search.scope.currentData() == URL and d.search.first.text() == "23:40"
            assert d.results.data.copies == 2
            left = d.results.left
            assert left.version.copy_id == old.id and left.number.maximum() == 2
            left.forward.click()
            ready(d)
            assert left.span.start == OLD.rindex("23:40")
            inspect_modal(left.note.click, "Capture Research Note", note)
            assert len(browser.notes) == 1
            assert browser.notes[0]["anchors"][0]["offset_hint"] == OLD.rindex("23:40")
            left.read.click()

        def saved(d):
            cursor = d.text.textCursor()
            cursor.setPosition(0)
            cursor.setPosition(5, cursor.MoveMode.KeepAnchor)
            d.text.setTextCursor(cursor)
            inspect_modal(d.timeline.click, TITLE, trace, timeout=20)

        inspect_modal(lambda: browser.open_saved_pages(copy_id=old.id), "Saved Pages", saved, timeout=30)
        reader = browser.current_browser()
        wait_until(lambda: session(reader) and not reader.property("loading"), "offline reader")
        assert session(reader).url == URL and f"#{old.id}" in session(reader).saved
        assert "23:40" in js(reader, "document.body.innerText") and "23:15" not in js(reader, "document.body.innerText")
        assert js(regular, "document.querySelector('input').value") == "not searched"
        assert not measure.external and not browser.archive_workers
        assert browser.saved_pages.usage().copies == 2 and actions(browser) == before
        assert browser.save_settings()
        assert PRIVATE not in browser.store.path.read_text(encoding="utf-8")
        assert PRIVATE not in output.read_text(encoding="utf-8")
    print("Phrase review, stale dismissal, exact note, reader, private boundary and zero external requests passed.")


def main():
    faulthandler.dump_traceback_later(120, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-phrases-", ignore_cleanup_errors=True) as temp:
        root = Path(temp)
        with window(root / "profile") as browser:
            exercise(browser, root)
        with window(root / "profile") as browser:
            assert len(browser.notes) == 1 and browser.saved_pages.usage().copies == 2
            assert browser.notes[0]["anchors"][0]["offset_hint"] == OLD.rindex("23:40")
            assert PRIVATE not in browser.store.path.read_text(encoding="utf-8")
            assert "_cortex_dock" not in vars(browser)
    faulthandler.cancel_dump_traceback_later()
    print("Offline copies and the selected duplicate's exact anchor survived restart.")


if __name__ == "__main__":
    main()
