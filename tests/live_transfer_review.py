"""Round-trip a copy budget through the real export, restore preview, apply and undo dialogs."""

from __future__ import annotations

import faulthandler
import secrets
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.trail_lesson import DEPARTURE
from octobrowse.trail_transfer import NOTES, PAGES, read_pair
from tests.live_timeline_smoke import shot
from tests.live_trails_smoke import command, provide, ready, window
from tests.live_workflow_smoke import inspect_modal, wait_until


def send(browser, root, password):
    receipts = []

    def compare(dialog):
        wait_until(lambda: not dialog.job and dialog.pairs, "one omitted pair")
        assert len(dialog.events.pairs) == 1
        assert not dialog.left.show_version.isVisible() and not dialog.right.show_version.isVisible()
        assert dialog.left.excerpt.toPlainText() and dialog.right.excerpt.toPlainText()

    def gaps(d):
        assert not d.additions and not d.apply.isEnabled()
        assert d.original.total_changes == d.original.missing_changes == 6
        inspect_modal(d.read.click, "Review quotation changes", compare)
        d.slider.setValue(2)
        assert d.limit.value() == 2 and "4 of 6" in d.status.text() and not d.additions
        d.suggest.click()
        assert len(d.additions) == 2 and "4 of 6" in d.tally.text()
        assert d.text.toPlainText()
        d.resize(1030, 765)
        shot(d, "gaps")
        d.resize(505, 555)
        QTest.qWait(35)
        assert d.split.orientation() == Qt.Orientation.Vertical
        shot(d, "gaps-narrow")
        d.all_pairs.click()
        assert "6 of 6" in d.tally.text()
        d.reset.click()
        assert not d.apply.isEnabled() and "0 of 6" in d.tally.text()
        d.suggest.click()
        d.apply.click()

    def transfer(d):
        selection = d.selection
        initial = selection.pair()
        assert len(initial.pages) == 2 and "0 of 6" in selection.gaps.text()
        inspect_modal(selection.review.click, "Review transfer gaps", gaps, timeout=18)
        assert selection.undo_additions.isVisible() and selection.undo_additions.isEnabled()
        assert "4 of 6" in selection.gaps.text()
        chosen = selection.pair()
        assert len(chosen.pages) == 4 and all(p in chosen.pages for p in initial.pages)
        selection.undo_additions.click()
        assert selection.pair() == initial
        assert selection.undo_additions.isHidden()

        def confirm(dialog):
            dialog.limit.setValue(2)
            dialog.suggest.click()
            dialog.apply.click()

        inspect_modal(selection.review.click, "Review transfer gaps", confirm)
        assert selection.pair() == chosen
        d.resize(1070, 765)
        shot(d, "transfer")
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(root)):
            inspect_modal(d.transfer.click, "Protect this backup", provide(password, confirm=True))
        wait_until(lambda: not d.job, "encrypted transfer", 30)
        assert d.saved, d.status.text()
        receipts.append((d.saved, chosen))

    def trails(d):
        ready(d)
        d.board.setCurrentIndex(d.board.count() - 1)
        ready(d)
        assert d.example
        inspect_modal(d.transfer.click, "Guided Transfer", transfer, timeout=55)

    inspect_modal(command(browser, "Evidence Trails"), "Evidence Trails", trails, timeout=60)
    (path, chosen), = receipts
    assert {p.name for p in path.iterdir()} == {NOTES, PAGES}
    assert all(DEPARTURE.encode() not in p.read_bytes() for p in path.iterdir())
    actual = read_pair(path / NOTES, path / PAGES, password)
    assert len(actual.library.notes) == 6 and len(actual.pages) == 4
    assert [p.page for p in actual.pages] == [p.page for p in chosen.pages]
    assert not browser.saved_pages.snapshot() and not browser.notes
    print("Compared missing copies. Added, undid and re-applied two. Encrypted export contained the exact four copies.")
    return path, actual


def receive(browser, path, pair, password):
    from octobrowse_ui.trail_exchange import ExchangeDialog

    def choose(d):
        files = [(str(path / NOTES), ""), (str(path / PAGES), "")]
        with patch.object(QFileDialog, "getOpenFileName", side_effect=files):
            d.choose(d.notes)
            d.choose(d.copies)
        inspect_modal(d.inspect.click, "Unlock backup", provide(password))
        wait_until(lambda: not d.job, "two-file preview", 30)
        assert d.incoming

    def verify(d):
        def step(button):
            button.click()
            wait_until(lambda: not d.job, "restore transaction")

        assert d.state.additions == 4 and d.state.new_notes == 6
        step(d.apply)
        assert len(browser.saved_pages.snapshot()) == 4 and not browser.notes
        step(d.apply)
        assert len(browser.notes) == 6
        assert [p.page for p in browser.saved_pages.snapshot()] == [p.page for p in pair.pages]
        step(d.undo)
        assert len(browser.saved_pages.snapshot()) == 4 and not browser.notes
        step(d.undo)
        assert not browser.saved_pages.snapshot() and not browser.notes

    def gaps(d):
        assert len(d.scan.pages) == 4
        assert all(p.page in [copy.page for copy in pair.pages] for p in d.scan.pages)
        assert not browser.saved_pages.snapshot() and not browser.notes
        d.slider.setValue(d.slider.maximum())
        d.suggest.click()
        d.close_button.click()

    def review(d):
        wait_until(lambda: d.selection.data and not d.job, "incoming versions")
        d.selection.latest.click()
        before = d.selection.pair()
        assert 0 < len(before.pages) < 4
        inspect_modal(d.selection.review.click, "Review transfer gaps", gaps)
        assert before == d.selection.pair()
        d.selection.all_copies.click()
        inspect_modal(d.transfer.click, "Review guided transfer", verify, timeout=25)

    real = ExchangeDialog.exec

    def enter(d):
        outcome = []
        inspect_modal(lambda: outcome.append(real(d)), "Guided Transfer", review, timeout=40)
        return outcome[0]

    with patch.object(ExchangeDialog, "exec", enter):
        inspect_modal(command(browser, "Guided Transfer"), "Guided Transfer", choose, timeout=70)
    assert not browser.notes and not browser.saved_pages.snapshot()
    print("Incoming review stayed inside the supplied backup. Cancellation, two restore steps and both undos passed.")


def main():
    faulthandler.dump_traceback_later(180, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    password = secrets.token_hex(22)
    with tempfile.TemporaryDirectory(prefix="octo-gaps-", ignore_cleanup_errors=True) as temp:
        root = Path(temp)
        with window(root / "source") as browser:
            path, pair = send(browser, root, password)
        with window(root / "destination") as browser:
            receive(browser, path, pair, password)
        with window(root / "destination") as browser:
            assert not browser.notes and not browser.saved_pages.snapshot()
            assert password not in browser.store.path.read_text(encoding="utf-8")
    faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
