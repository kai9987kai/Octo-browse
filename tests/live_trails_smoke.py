"""Offline end-to-end checks for Lab capture, quotation history and profile-to-profile transfer."""

from __future__ import annotations

import faulthandler
import os
import secrets
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.readability import ReadablePage
from octobrowse.trail_lesson import DEPARTURE, TITLE
from octobrowse.trail_transfer import NOTES, PAGES, read_pair
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import ARTICLE, FIELD, PRIVATE, URL, Offline, wait_result
from tests.live_workflow_smoke import inspect_modal, js, wait_until

QUERY = "How many nests did the harbor survey record in May?"
SECRET = "TRAILS_STAY_IN_THE_FIRST_PROFILE"


@contextmanager
def window(folder: Path):
    folder.mkdir(exist_ok=True)
    browser = OctoBrowse(settings_store=IsolatedSettingsStore(folder))
    browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    browser.move(-4000, -4000)
    browser.resize(1320, 875)
    browser.show()
    try:
        wait_until(lambda: not browser.current_browser().property("loading"), "first tab", 25)
        yield browser
    finally:
        browser.close()
        wait_until(lambda: not browser.isVisible(), "safe browser shutdown")
        assert not any(t.isRunning() for t in browser.archive_workers)
        browser.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def snap(widget, name: str):
    if path := os.environ.get("OCTO_TRAIL_SHOTS"):
        folder = Path(path)
        folder.mkdir(exist_ok=True, parents=True)
        QTest.qWait(120)
        assert widget.grab().save(str(folder / (name + ".png")))


def ready(d):
    wait_until(lambda: d.data and not d.job and not d._reading and not d.delay.isActive(), "timeline", 15)


def actions(browser):
    return sorted(key.toString() for a in browser.findChildren(QAction) for key in a.shortcuts())


def command(browser, title):
    entry, = [c for c in browser.available_commands() if c.label == title]
    return entry.handler


def lab_to_board(browser, view) -> None:
    command(browser, "Cortex Research Lab")()
    lab = browser._cortex_dock
    lab.enable_button.click()
    lab.explore.add_live.click()
    wait_until(lambda: not lab.captures.pending, "article capture")
    assert len(lab.selection.documents) == 1, lab.status.text()
    article = lab.selection.documents[0]
    assert FIELD not in article.text
    lab.explore.query.setText(QUERY)
    lab.explore.run.click()
    wait_result(lab)
    part = lab.current().part
    assert "42 nests" in part.quote and lab.explore.clip.isEnabled()
    assert not browser.notes

    def capture(d):
        assert d.quote.toPlainText() == part.quote and d.url.text() == URL
        d.nearby.click()
        assert d.context.isVisibleTo(d) and d.context.window() is d
        d.comment.setPlainText("Check the count against the second bulletin.")
        assert FIELD not in d.context.toPlainText() and QUERY not in d.context.toPlainText()
        snap(d, "clip")
        d.save.click()
        wait_until(lambda: not d.isVisible(), "bound live confirmation")

    inspect_modal(lab.explore.clip.click, "Save quote to board", capture)
    note, = browser.notes
    assert note["quote"] == part.quote and note["anchors"][0]["offset_hint"] == part.start
    assert QUERY not in str(note) and FIELD not in str(note)
    assert browser.settings.boards.current.cards[0].note_id == note["id"]
    assert not browser.saved_pages.snapshot()
    old, _ = browser.saved_pages.save(ReadablePage(article.text, article.title, URL), private=False)
    changed = article.text.replace("42 nests", "51 nests")
    browser.saved_pages.save(ReadablePage(changed, "Updated survey", URL), private=False)

    def trails(d):
        ready(d)
        assert not d.example and d.data.scan.tracks[0].category == "earlier"
        assert "51 nests" in d.excerpt.toPlainText()
        d.last_match.click()
        ready(d)
        assert d.data.scan.pages[d.versions.position()].id == old.id
        assert "42 nests" in d.excerpt.toPlainText()
        d.show_card.click()

    inspect_modal(command(browser, "Evidence Trails"), "Evidence Trails", trails)
    assert browser.board_panel.selected_id == note["id"]
    browser.board_panel.hide()
    assert js(view, "document.querySelector('#draft').value") == FIELD

    def invalidate(d):
        js(view, "document.querySelector('main p').textContent = 'Updated field tally.'")
        if d.isVisible():
            d.save.click()
        wait_until(lambda: not d.isVisible(), "changed article declined")

    inspect_modal(lab.explore.clip.click, "Save quote to board", invalidate)
    assert len(browser.notes) == 1
    lab.close()
    assert browser.save_research_note(url="https://unrelated.example.test/report", title="Standalone", body=SECRET)
    print("Live quotation and context, exact old version, board reveal, form isolation and late DOM change passed.")


def provide(password, *, confirm=False):
    def enter(d):
        d.password.setText(password)
        if confirm:
            d.confirm.setText(password)
        d.proceed.click()

    return enter


def export_lesson(browser, folder, password):
    result = []

    def export(d):
        assert d.example and len(d.selection.pair().pages) == 2
        d.selection.latest.click()
        assert "2 of 6 quotes" in d.selection.total.text()
        d.selection.keep_changes.click()
        wait_until(lambda: not d.job, "change selection")
        assert len(d.selection.pair().pages) == 6 and "6 quote status" in d.status.text()
        d.selection.match.click()
        wait_until(lambda: not d.job, "minimum copy selection")
        assert "5 of 6 quotes" in d.selection.total.text()
        snap(d, "transfer")
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(folder)):
            inspect_modal(d.transfer.click, "Protect this backup", provide(password, confirm=True))
        wait_until(lambda: not d.job, "verified export", 30)
        assert d.saved, d.status.text()
        result.append(d.saved)

    def compare(d):
        wait_until(lambda: not d.job and d.pairs and d.left.show_version.isEnabled(), "two sides")
        assert DEPARTURE in d.left.excerpt.toPlainText() and "23:15" in d.right.excerpt.toPlainText()
        assert "Possible edit" in d.right.observation.text()
        snap(d, "changes")
        d.resize(568, 540)
        QTest.qWait(90)
        assert d.panes.orientation() == Qt.Orientation.Vertical and not d.scroll.horizontalScrollBar().maximum()
        d.left.show_version.click()

    def inspect(d):
        ready(d)
        d.board.setCurrentIndex(d.board.count() - 1)
        ready(d)
        assert "23:15" in d.excerpt.toPlainText() and DEPARTURE in d.quote.toPlainText()
        snap(d, "trails")
        inspect_modal(d.compare.click, "Review quotation changes", compare)
        ready(d)
        assert d.versions.position() == 0 and DEPARTURE in d.excerpt.toPlainText()
        d.newest.click()
        ready(d)
        d.resize(565, 545)
        QTest.qWait(80)
        assert d.scroll.horizontalScrollBar().maximum() == 0
        assert d.panes.orientation() == Qt.Orientation.Vertical
        d.resize(1100, 760)
        QTest.keyClick(d.search, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        d.search.setText("Late tickets")
        ready(d)
        assert d.cards.rows.rowCount() == 1
        d.search.clear()
        ready(d)
        inspect_modal(d.transfer.click, "Guided Transfer", export, timeout=45)

    inspect_modal(browser.open_evidence_trails, "Evidence Trails", inspect, timeout=56)
    path, = result
    assert {f.name for f in path.iterdir()} == {NOTES, PAGES}
    bundle = read_pair(path / NOTES, path / PAGES, password)
    assert len(bundle.library.notes) == 6 and len(bundle.pages) == 2
    assert all(s not in str(bundle) for s in (SECRET, FIELD, PRIVATE, QUERY, password))
    print("Minimum selection, keyboard search, narrow layout and two encrypted files verified.")
    return path


def receive(browser, path, password, *, trigger=None):
    def load_files(d):
        choices = [(str(path / NOTES), ""), (str(path / PAGES), "")]
        with patch.object(QFileDialog, "getOpenFileName", side_effect=choices):
            d.choose(d.notes)
            d.choose(d.copies)
        inspect_modal(d.inspect.click, "Unlock backup", provide(password))
        wait_until(lambda: not d.job, "read both backups", 30)
        assert d.incoming and d.result() == 1, d.status.text()

    def confirm(d):
        assert not browser.notes and not browser.saved_pages.snapshot()
        assert d.state.new_notes == 6 and d.state.additions == 2
        snap(d, "review")

        def step(control):
            control.click()
            wait_until(lambda: not d.job, "transfer step")

        step(d.apply)
        assert not browser.notes and len(browser.saved_pages.snapshot()) == 2
        step(d.apply)
        assert browser.settings.boards.current.name == TITLE and len(browser.notes) == 6
        step(d.undo)
        assert not browser.notes and len(browser.saved_pages.snapshot()) == 2
        step(d.undo)
        assert not browser.notes and not browser.saved_pages.snapshot()
        step(d.apply)
        step(d.apply)
        assert d.applied and d.receipt

    def select(d):
        wait_until(lambda: d.selection.data and not d.job, "selection")
        assert len(d.selection.pair().pages) == 2
        inspect_modal(d.transfer.click, "Review guided transfer", confirm, timeout=20)

    if trigger is None:
        trigger = command(browser, "Guided Transfer")
    # The second modal is launched as soon as the first returns, in the same command.
    from octobrowse_ui.trail_exchange import ExchangeDialog

    real = ExchangeDialog.exec

    def chain(d):
        outcome = []
        inspect_modal(lambda: outcome.append(real(d)), "Guided Transfer", select, timeout=25)
        return outcome[0]

    with patch.object(ExchangeDialog, "exec", chain):
        inspect_modal(trigger, "Guided Transfer", load_files, timeout=60)
    assert len(browser.notes) == 6 and len(browser.saved_pages.snapshot()) == 2
    print("Reviewed transfer to a clean profile, separate commits, reverse undo and repeat apply passed.")


def main():
    faulthandler.dump_traceback_later(180, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    password = secrets.token_hex(20)
    with tempfile.TemporaryDirectory(prefix="octo-trails-", ignore_cleanup_errors=True) as temp:
        root = Path(temp)
        with window(root / "sender") as browser:
            assert not any("trail_" in name for name in sys.modules if name.startswith("octobrowse_ui."))
            before = actions(browser)
            view = tab(browser, "estuary", ARTICLE)
            guard = Offline(view.page())
            view.page().setUrlRequestInterceptor(guard)
            lab_to_board(browser, view)
            private = tab(browser, "private", "<p>" + PRIVATE + "</p>", private=True)
            assert browser.current_browser() is private
            command(browser, "Guided Transfer")()
            command(browser, "Evidence Trails")()
            assert QApplication.activeModalWidget() is None
            browser.tabs.setCurrentWidget(view)
            path = export_lesson(browser, root, password)
            assert actions(browser) == before
            assert guard.external == 0 and js(view, "document.querySelector('#draft').value") == FIELD
            assert all(key not in browser.store.path.read_text(encoding="utf-8")
                       for key in (FIELD, PRIVATE, QUERY, password))
        with window(root / "receiver") as browser:
            receive(browser, path, password)
        with window(root / "receiver") as browser:
            assert browser.settings.boards.current.name == TITLE and len(browser.notes) == 6
            assert len(browser.saved_pages.snapshot()) == 2
            assert all(key not in browser.store.path.read_text(encoding="utf-8")
                       for key in (SECRET, FIELD, PRIVATE, QUERY, password))
            assert "_cortex_dock" not in vars(browser)

            def check(d):
                ready(d)
                assert not d.example and "5 of 6 quotes" in d.summary.text()
                assert d.quote.toPlainText() == DEPARTURE and "23:40" in d.excerpt.toPlainText()

            inspect_modal(browser.open_evidence_trails, "Evidence Trails", check)
    faulthandler.cancel_dump_traceback_later()
    print("Reopened profile, legacy shortcuts and zero external page requests passed.")


if __name__ == "__main__":
    main()
