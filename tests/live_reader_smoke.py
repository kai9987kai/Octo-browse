"""Live Reader controls, saved versions, document lifetime and private isolation."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QCheckBox, QLineEdit, QPlainTextEdit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.readability import ReadablePage
from octobrowse.reader import ReaderStyle
from octobrowse_ui.reader import session
from tests.live_39_smoke import tab
from tests.live_40_smoke import selected, snap
from tests.live_workflow_smoke import click, inspect_modal, js, load, wait_until

SECRET = "PRIVATE_READER_CANARY"
PAPER = "document.documentElement.dataset.paper"
GUIDE = "document.querySelector('article > p.current')?.textContent"
PARAGRAPHS = (
    "We reached the inlet just before sunrise. The footbridge stood above a thin ribbon of water, "
    "and the first birds had already gathered near the bend.",
    "The team counted 86 sandpipers beside the sandbar. The flock moved in short bursts along the edge of the water.",
    "Most birds arrived in the hour before low tide. A second observer counted from the footbridge. "
    "Both observers waited for the last group to settle before comparing their totals.",
    "We marked the waterline every fifteen minutes. Those marks will help us repeat the survey at the same "
    "water level next spring.",
    "An hour later a cloud of small birds wheeled over the grass, turned east, and vanished behind the dunes.",
    "The second team walked to the west lagoon, where a narrower channel drains through the reed beds. "
    "A count from both banks revealed how many birds the rushes had hidden from view.",
    "At midday, the wind freshened. The last of the sandpipers took shelter under the low wooden jetty.",
    "We left our final marker at the edge of the salt marsh and packed the notebooks away, safe from the rising tide.",
)


def visual_checks(browser: OctoBrowse) -> None:
    bar = browser.reader_bar
    browser.resize(1180, 840)
    article = (Path(__file__).resolve().parents[1] / "examples" / "estuary.html").read_text(encoding="utf-8")
    source = tab(browser, "estuary", article)
    assert bar.isHidden() and not session(source)
    reads = [a for a in browser.findChildren(QAction) if a.shortcut().toString() == "F9"]
    assert len(reads) == 1 and reads[0].text() == "Reader View"
    reads[0].trigger()
    wait_until(lambda: browser.current_browser() is not source and bar.isVisible(), "F9 reader")
    live = browser.current_browser()
    assert any("86 sandpipers" in p for p in session(live).passages)
    assert js(live, "document.querySelectorAll('img,script,iframe,a').length") == 0
    assert not live.property("internal_page") and not live.property("private")
    browser.toggle_find_bar()
    browser.find_bar.setText("sandpipers")
    wait_until(lambda: " / " in browser.find_count_label.text(), "Reader find")
    browser.toggle_find_bar()
    page = ReadablePage("\n\n".join(PARAGRAPHS), "A morning at North Inlet",
                        "https://field.example.test/north-inlet", "Estuary survey", language="en")
    first, _ = browser.saved_pages.save(page, private=False, now=1800000000)
    browser.saved_pages.save(ReadablePage("New version.", page.title, page.url), private=False)

    def saved(dialog):
        assert dialog.current.id == first.id and dialog.versions.count() == 2
        dialog.reader_button.click()

    inspect_modal(lambda: browser.open_saved_pages(copy_id=first.id), "Saved Pages", saved)
    view = browser.current_browser()
    wait_until(lambda: bar.isVisible() and view is not live and bool(bar.percent.text()), "offline reader")
    assert session(view).passages == PARAGRAPHS
    assert live.page().title() != view.page().title() and page.title in view.page().title()
    assert first.timestamp in js(view, "document.body.innerText")
    assert js(view, "performance.getEntriesByType('resource').length") == 0
    assert js(view, "document.documentElement.lang") == "en" and js(view, PAPER) == "light"
    assert js(view, "document.documentElement.scrollWidth <= innerWidth")
    assert bar.percent.text() == "0%" and not bar.guide.isChecked()
    bar.guide.trigger()
    wait_until(lambda: js(view, GUIDE) == PARAGRAPHS[0], "first passage")
    bar.following.trigger()
    wait_until(lambda: js(view, GUIDE) == PARAGRAPHS[1], "next passage")
    bar.previous.trigger()
    wait_until(lambda: js(view, GUIDE) == PARAGRAPHS[0], "previous passage")
    js(view, "document.querySelectorAll('p')[2].click()")
    wait_until(lambda: js(view, GUIDE) == PARAGRAPHS[2], "click guide")

    def after_click(dialog):
        assert dialog.results.currentIndex().row() == 2
        dialog.search.setText("LAGOON")
        assert dialog.excerpt.textCursor().selectedText() == "lagoon"
        dialog.jump.click()

    inspect_modal(bar.passages.trigger, "Jump to Passage", after_click)
    wait_until(lambda: js(view, "getSelection().toString()") == "lagoon", "jump to the search term")
    assert js(view, GUIDE) == PARAGRAPHS[5]
    assert js(view, "getSelection().getRangeAt(0).getBoundingClientRect().top < innerHeight")
    js(view, "getSelection().removeAllRanges()")
    bar.move_by(0, 2)
    wait_until(lambda: js(view, GUIDE) == PARAGRAPHS[2], "guide returns after search")
    bar.larger.trigger()
    wait_until(lambda: js(view, "getComputedStyle(document.querySelector('p')).fontSize") == "20px", "text size")
    assert session(live).style.size == 19

    def appearance(dialog):
        dialog.fields["paper"].setCurrentIndex(dialog.fields["paper"].findData("sepia"))
        dialog.fields["width"].setCurrentIndex(dialog.fields["width"].findData("narrow"))
        dialog.size_px.setValue(22)
        wait_until(lambda: js(view, PAPER) == "sepia", "appearance preview")
        snap(dialog, "reader-appearance")
        dialog.remember.setChecked(True)
        click(dialog, "Apply")

    inspect_modal(bar.appearance.trigger, "Reader Appearance", appearance)
    expected = ReaderStyle("sepia", width="narrow", size=22)
    assert browser.settings.reader_style == browser.store.load()[0].reader_style == expected
    assert session(view).style == expected and js(view, GUIDE) == PARAGRAPHS[2]

    def choose(dialog):
        dialog.search.setText("LAGOON")
        assert dialog.proxy.rowCount() == 1
        dialog.search.setText("86 sandpipers")
        assert dialog.proxy.rowCount() == 1
        snap(dialog, "reader-passages")
        dialog.search.setText("none here")
        assert not dialog.jump.isEnabled()
        dialog.search.setText("#2")
        QTest.keyClick(dialog.search, Qt.Key.Key_Return)

    inspect_modal(bar.passages.trigger, "Jump to Passage", choose)
    wait_until(lambda: js(view, GUIDE) == PARAGRAPHS[1] and 0 < bar.meter.value() < 100, "jump to passage")
    QTest.qWait(450)
    snap(browser, "reader")
    js(view, "scrollTo(0,document.body.scrollHeight)")
    wait_until(lambda: bar.meter.value() == 100 and js(view, GUIDE) == PARAGRAPHS[-1], "scroll to end")
    bar.smaller.trigger()
    wait_until(lambda: js(view, GUIDE) == PARAGRAPHS[-1] and bar.size_px.text() == "21 px", "reflow")
    browser.set_theme("dark", persist=False)
    assert js(view, PAPER) == "sepia" and js(live, PAPER) == "night"
    assert js(view, "getComputedStyle(document.body).backgroundColor") == "rgb(250, 240, 216)"
    browser.tabs.setCurrentWidget(live)
    assert not bar.guide.isChecked() and bar.size_px.text() == "19 px"
    browser.tabs.setCurrentWidget(view)
    assert bar.guide.isChecked() and bar.size_px.text() == "21 px"
    browser.resize(840, 660)
    js(view, "scrollTo(0,0)")
    wait_until(lambda: bar.meter.value() == 0 and js(view, GUIDE) == PARAGRAPHS[0], "scroll to start")
    assert js(view, "document.documentElement.scrollWidth <= innerWidth")
    assert all(bar.widgetForAction(a).isVisible() for a in [bar.guide, bar.passages, bar.appearance])
    print("F9, Saved Pages revision, passage chooser, guide, reflow, progress, Find and separate tabs passed.")
    assert selected(view, "article > p:nth-of-type(2)") == PARAGRAPHS[1]

    def capture(dialog):
        assert [f.text() for f in dialog.findChildren(QLineEdit) if f.isReadOnly()] == [page.url]
        fields = dialog.findChildren(QPlainTextEdit)
        assert any(f.toPlainText() == PARAGRAPHS[1] for f in fields)
        assert any(first.timestamp in f.toPlainText() for f in fields)
        dialog.findChild(QCheckBox).setChecked(True)
        click(dialog, "Save Note")

    inspect_modal(browser.capture_selection_as_note, "Capture Research Note", capture)
    note = browser.notes[-1]
    assert note["url"] == page.url and note["title"] == page.title
    assert note["anchors"][0]["exact"] == PARAGRAPHS[1]
    assert browser.board_panel.board.cards[0].note_id == note["id"]
    browser.toggle_boards()
    print("A selected passage retained its original source, timestamp and quote anchor on a research board.")
    private = tab(browser, "private", f"<article><p>{SECRET} private reading.</p></article>", private=True)
    assert bar.isHidden()
    browser.open_reader_view()
    wait_until(lambda: browser.current_browser() is not private and bar.isVisible(), "private Reader")
    hidden = browser.current_browser()
    assert hidden.page().profile().isOffTheRecord() and hidden.property("private")
    assert not bar.note.isEnabled()
    browser.capture_selection_as_note()
    assert len(browser.notes) == 1 and "standard web source" in browser.status_state.text()
    assert SECRET in js(hidden, "document.body.innerText") and js(hidden, PAPER) == "sepia"

    def change(dialog):
        assert dialog.remember.isHidden()
        click(dialog, "Reset")
        wait_until(lambda: js(hidden, PAPER) == "night", "private Reader appearance")
        dialog.remember.setChecked(True)
        click(dialog, "Apply")

    inspect_modal(bar.appearance.trigger, "Reader Appearance", change)
    assert session(hidden).style == ReaderStyle()
    assert browser.settings.reader_style == browser.store.load()[0].reader_style == expected
    QTest.qWait(330)
    load(hidden, "<p>Ordinary page</p>", "https://private.example.test/after")
    assert bar.isHidden() and hidden.property("reader") is None
    assert js(hidden, "typeof globalThis.__octoReader") == "undefined"
    assert not session(hidden) and not hidden.property("generated_page")
    browser.tabs.setCurrentWidget(source)
    assert bar.isHidden() and session(view).guide
    print("Private settings stayed temporary. Reader controls detached when navigating to a website.")


def main() -> None:
    faulthandler.dump_traceback_later(100, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setApplicationName("OctoBrowse Reader test")
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-reader-", ignore_cleanup_errors=True) as name:
        store = IsolatedSettingsStore(Path(name))
        browser = OctoBrowse(settings_store=store)
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        browser.show()
        try:
            visual_checks(browser)
        finally:
            browser.close()
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            faulthandler.cancel_dump_traceback_later()
        assert SECRET not in store.path.read_text(encoding="utf-8")
        assert store.load()[0].reader_style.paper == "sepia"


if __name__ == "__main__":
    main()
