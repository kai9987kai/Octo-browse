"""Qt boundaries for board timelines, encrypted pairs, additive merge and guarded undo."""

from __future__ import annotations

import secrets
import tempfile
import time
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMainWindow, QTabWidget, QWidget

from main import OctoBrowse
from octobrowse.boards import Board, ResearchBoards
from octobrowse.saved_pages import SavedPages
from octobrowse.trail_lesson import DEPARTURE, NIGHT, TICKETS, lesson
from octobrowse.trail_pack import plan
from octobrowse.trail_transfer import NOTES, PAGES, Pair, prepare, preview
from octobrowse_ui.backups import BackupPasswordDialog
from octobrowse_ui.chrome import colors
from octobrowse_ui.trail_demo import start
from octobrowse_ui.trail_exchange import ExchangeDialog, OpenDialog, receive_board, send_board
from octobrowse_ui.trail_restore import ReviewDialog
from octobrowse_ui.trail_select import note_text
from octobrowse_ui.trail_tools import TrailWindow, snapshot, standard
from octobrowse_ui.trail_view import TrailDialog, show_trails
from tests.test_trail_transfer import copies, selected


def wait(condition):
    limit = time.monotonic() + 10
    while not condition():
        if time.monotonic() > limit:
            raise AssertionError("The Qt operation did not finish")
        QTest.qWait(9)


def ready(dialog):
    wait(lambda: dialog.data and not dialog.job and not dialog._reading and not dialog.delay.isActive())


class Window(QMainWindow):
    open_guided_transfer = OctoBrowse.open_guided_transfer
    open_evidence_trails = OctoBrowse.open_evidence_trails
    research_note_by_id = OctoBrowse.research_note_by_id

    def __init__(self, root: Path):
        super().__init__()
        self.tabs = QTabWidget()
        for private in (False, True):
            tab = QWidget()
            tab.setProperty("private", private)
            tab.page = Mock()
            self.tabs.addTab(tab, str(private))
        self.setCentralWidget(self.tabs)
        self.profile = Mock()
        self.profile.isOffTheRecord.return_value = False
        self.profile_for_tab = Mock(return_value=self.profile)
        self.tabs.widget(0).page.return_value.profile.return_value = self.profile
        self.current_browser = self.tabs.currentWidget
        self.settings = SimpleNamespace(boards=ResearchBoards())
        self.store = SimpleNamespace(isolated=False, directory=root)
        self.notes = []
        self.saved_pages = SavedPages(root / "library.sqlite")
        self.shutting_down = False
        self.colors = colors(False)
        self.archive_workers = []
        self.board_panel = Mock()
        self.set_status = Mock()
        self.save_settings = Mock(return_value=True)
        self.refresh_current_dashboard = Mock()
        self.rebuild_library_index = Mock()
        self.refresh_notes_sidebar = Mock()
        self.open_saved_pages = Mock()


class Frame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test-trails"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.w = Window(self.root)
        self.lib, self.pages = lesson()
        self.data = prepare(self.lib.boards.current, self.lib, self.pages)
        self.pair = selected()

    def tearDown(self):
        wait(lambda: not self.w.archive_workers)
        self.w.saved_pages.close()
        self.w.close()
        self.w.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def fill(self):
        self.w.notes = list(deepcopy(self.lib.notes))
        self.w.settings.boards = self.lib.boards
        copies(self.w.saved_pages, self.pages)

    def dialog(self, **kwargs):
        dialog = TrailDialog(self.w, **kwargs)
        dialog.show()
        ready(dialog)
        return dialog


class Views(Frame):
    def test_example_compare_keyboard_and_filters(self):
        d = self.dialog()
        self.assertTrue(d.example)
        self.assertIn("5 of 6", d.summary.text())
        self.assertEqual(d.quote.toPlainText(), DEPARTURE)
        self.assertIn("Numbers differ", d.observation.text())
        self.assertIn("23:15", d.excerpt.toPlainText())
        self.assertIn(NIGHT, d.address.text())
        self.assertFalse(d.jump.isEnabled() or d.show_card.isEnabled())
        self.assertTrue(d.transfer.isEnabled())
        self.assertIn("Last departure", d.cards.currentIndex().data(Qt.ItemDataRole.AccessibleTextRole))
        self.assertIn("Version 4", d.versions.currentIndex().data(Qt.ItemDataRole.AccessibleDescriptionRole))
        d.last_match.click()
        ready(d)
        self.assertEqual(d.versions.position(), 0)
        self.assertIn(DEPARTURE, d.excerpt.toPlainText())
        d.newest.click()
        ready(d)
        self.assertIn("Possible edit", d.observation.text())
        d.filter.setCurrentIndex(d.filter.findData("returned"))
        ready(d)
        self.assertEqual(d.cards.rows.rowCount(), 1)
        self.assertIn(TICKETS, d.excerpt.toPlainText())
        d.search.setText("absent")
        self.assertEqual(d.heading.text(), "No matching cards")
        self.assertFalse(d.excerpt.toPlainText() or d.address.text())
        d.search.clear()
        d.filter.setCurrentIndex(d.filter.findData("review"))
        ready(d)
        self.assertEqual(d.cards.rows.rowCount(), 4)
        d.cards.select(3)
        self.assertFalse(d.last_match.isEnabled())
        self.assertIn("No saved copy", d.observation.text())
        d.resize(540, 570)
        QTest.qWait(35)
        self.assertEqual(d.panes.orientation(), Qt.Orientation.Vertical)
        self.assertFalse(d.grab().isNull())
        d.board.setCurrentIndex(0)
        ready(d)
        self.assertEqual(d.heading.text(), "No cards on this board")
        self.assertFalse(d.transfer.isEnabled())
        d.close()

    def test_real_board_focus_repeated_version_and_missing_copy(self):
        self.fill()
        d = self.dialog(note_id="night-4")
        self.assertEqual(d.cards.position(), 4)
        self.assertFalse(d.example)
        self.assertIn("Showing the start", d.observation.text())
        d.last_match.click()
        ready(d)
        self.assertIn("Footbridge", d.excerpt.toPlainText())
        copy_id = d.data.scan.pages[d.versions.position()].id
        self.w.saved_pages.delete(copy_id)
        d.jump.click()
        self.assertIn("changed", d.status.text())
        self.assertTrue(d.isVisible())
        d.refresh.click()
        ready(d)
        self.assertEqual(len(d.data.scan.pages), 5)
        d.jump.click()
        self.assertFalse(d.isVisible())
        self.assertEqual(d.route.page.url, NIGHT)

    def test_stale_worker_is_discarded_and_newest_request_wins(self):
        entered, resume = Event(), Event()

        def slow(*_, check):
            entered.set()
            resume.wait(timeout=4)
            check()

        with patch("octobrowse_ui.trail_view.possible_edit", slow):
            d = TrailDialog(self.w)
            d.show()
            wait(entered.is_set)
            d.cards.select(2)
            d.cards.select(1)
            wait(lambda: d._waiting)
            resume.set()
            ready(d)
            self.assertEqual(d.quote.toPlainText(), TICKETS)
            self.assertIn(TICKETS, d.excerpt.toPlainText())
            self.assertNotIn("Possible edit", d.observation.text())
            d.close()

    def test_closing_during_detail_defers_until_worker_finishes(self):
        entered, resume = Event(), Event()

        def slow(*_, check):
            entered.set()
            resume.wait(timeout=4)
            check()

        with patch("octobrowse_ui.trail_view.possible_edit", slow):
            d = TrailDialog(self.w)
            d.show()
            wait(entered.is_set)
            d.reject()
            self.assertTrue(d._reading.isInterruptionRequested())
            resume.set()
            wait(lambda: not self.w.archive_workers)
            self.assertFalse(d.isVisible())

    def test_private_switch_interrupts_snapshot_and_suppresses_callback(self):
        d = TrailWindow(self.w, "Test")
        d.show()
        entered, resume = Event(), Event()
        callback = Mock()

        def slow(_check):
            entered.set()
            resume.wait(timeout=4)
            return "discard"

        d.work("working", slow, callback)
        wait(entered.is_set)
        job = d.job
        d.work("second", Mock(), callback)
        self.assertIs(d.job, job)
        self.w.tabs.setCurrentIndex(1)
        self.assertTrue(job.isInterruptionRequested())
        self.assertFalse(d.body.isVisible())
        resume.set()
        wait(lambda: not d.job)
        callback.assert_not_called()
        self.assertFalse(d.isVisible())
        self.assertFalse(self.w.archive_workers)
        self.assertIsNone(job.result)
        self.assertIsNone(job.operation)

    def test_private_wrong_profile_shutdown_and_no_real_profile_demo(self):
        self.assertTrue(standard(self.w))
        with self.assertRaises(ValueError):
            start(self.w)
        self.w.profile.isOffTheRecord.return_value = True
        self.assertFalse(standard(self.w))
        self.w.profile.isOffTheRecord.return_value = False
        self.w.tabs.setCurrentIndex(1)
        with patch.object(TrailWindow, "exec") as opened:
            self.w.open_evidence_trails()
            self.w.open_guided_transfer()
            receive_board(self.w)
            send_board(self.w, self.data)
            opened.assert_not_called()
        self.assertEqual(self.w.set_status.call_count, 2)
        self.w.tabs.setCurrentIndex(0)
        self.w.shutting_down = True
        self.assertFalse(standard(self.w))

    def test_cancel_leaves_no_partial_result_and_dialog_can_retry(self):
        d = TrailWindow(self.w, "Test")
        d.show()
        entered, resume = Event(), Event()
        callback = Mock()

        def slow(check):
            entered.set()
            resume.wait(timeout=4)
            check()

        d.work("working", slow, callback)
        wait(entered.is_set)
        d.close_button.click()
        resume.set()
        wait(lambda: not d.job)
        self.assertIn("Cancelled", d.status.text())
        callback.assert_not_called()
        self.assertTrue(d.isVisible())
        d.work("working", lambda _check: 42, callback)
        wait(lambda: not d.job)
        callback.assert_called_once_with(42)
        d.close()

    def test_routes_recheck_board_and_skip_edited_notes(self):
        self.fill()
        self.w.settings.boards = ResearchBoards((Board("Other"), self.lib.boards.current), 0)

        def card(d):
            d.show()
            ready(d)
            d.board.setCurrentIndex(1)
            ready(d)
            d.show_card.click()
            return d.result()

        with patch.object(TrailDialog, "exec", card):
            self.w.open_evidence_trails(note_id="night-1")
        panel = self.w.board_panel
        panel.change.assert_called_once()
        panel.reveal.assert_called_once_with("night-1")

        def stale(d):
            result = card(d)
            self.w.notes[0]["body"] = "changed during review"
            return result

        with patch.object(TrailDialog, "exec", stale):
            show_trails(self.w)
        self.assertIn("changed", self.w.set_status.call_args.args[0])
        self.assertEqual(panel.reveal.call_count, 1)

    def test_jump_opens_exact_version_and_no_external_source(self):
        self.fill()

        def jump(d):
            d.show()
            ready(d)
            d.last_match.click()
            ready(d)
            d.jump.click()
            return d.result()

        with patch.object(TrailDialog, "exec", jump):
            show_trails(self.w)
        self.w.open_saved_pages.assert_called_once_with(copy_id=1)


class Transfer(Frame):
    def test_selection_keeps_only_related_files_and_complete_metadata(self):
        d = ExchangeDialog(self.w, example=True)
        d.display(self.data, plan(self.data.scan))
        d.show()
        panel = d.selection
        self.assertEqual(panel.pair(), self.pair)
        panel.latest.click()
        self.assertIn("2 of 6 quotes", panel.total.text())
        panel.all_copies.click()
        self.assertEqual(panel.pair().pages, self.pages)
        panel.match.click()
        wait(lambda: not d.job)
        self.assertEqual(panel.pair(), self.pair)
        panel.notes.setCurrentRow(1)
        self.assertIn(TICKETS, panel.record.toPlainText())
        panel.metadata.click()
        self.assertIn("night-1", panel.record.toPlainText())
        panel.pages.setCurrentRow(0)
        self.assertIn(DEPARTURE, panel.record.toPlainText())
        self.assertIn("Saved metadata", panel.record.toPlainText())
        panel.metadata.click()
        self.assertNotIn("Saved metadata", panel.record.toPlainText())
        panel.none.click()
        self.assertFalse(d.transfer.isEnabled())
        self.assertEqual(panel.pages.count(), 0)
        panel.notes.item(0).setCheckState(Qt.CheckState.Checked)
        panel.all_copies.click()
        self.assertEqual(panel.pages.count(), 4)
        self.assertEqual(len(panel.pair().library.notes), 1)
        self.assertTrue(all(p.page.url == NIGHT for p in panel.pair().pages))
        panel.all_cards.click()
        self.assertEqual(len(panel.pair().pages), 4)
        panel.latest.click()
        self.assertEqual(len(panel.pair().pages), 2)
        d.resize(510, 440)
        QTest.qWait(40)
        self.assertEqual(panel.panes.orientation(), Qt.Orientation.Vertical)
        d.close()

    def test_full_context_rendering_and_windows_upper_date(self):
        note = dict(self.lib.notes[0], updated_at=253402300799,
                    anchors=[dict(prefix="Earlier", exact=DEPARTURE, suffix="Later", offset_hint=9)])
        self.assertIn("Earlier〔" + DEPARTURE + "〕Later", note_text(note))
        self.assertIn("9999", note_text(note))
        self.assertIn('"offset_hint": 9', note_text(note, raw=True))

    def test_write_rechecks_cards_and_versions(self):
        self.fill()
        d = ExchangeDialog(self.w)
        d.display(self.data)
        d.show()
        self.w.notes[0]["body"] = "changed"
        d.save(self.pair, self.root, "not stored")
        self.assertIn("board changed", d.status.text())
        self.w.notes[0] = self.lib.notes[0]
        self.w.saved_pages.delete(1)
        d.save(self.pair, self.root, "not stored")
        wait(lambda: not d.job)
        self.assertIn("copy changed", d.status.text())
        self.assertFalse(list(self.root.glob("OctoBrowse Transfer *")))
        d.close()

    def test_protected_pair_through_both_real_dialog_jobs(self):
        self.fill()
        secret = secrets.token_hex(20)
        d = ExchangeDialog(self.w)
        d.display(self.data, plan(self.data.scan))
        d.show()
        with (patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.root)),
              patch.object(BackupPasswordDialog, "ask", return_value=secret)):
            d.transfer.click()
            wait(lambda: not d.job)
        self.assertTrue(d.saved, d.status.text())
        self.assertTrue(d.destination.isVisible())
        notes, pages = d.saved / NOTES, d.saved / PAGES
        self.assertFalse(any(secret in s for s in (str(d.saved), d.status.text())))
        d.selection.latest.click()
        self.assertFalse(d.destination.isVisible())
        d.close()
        op = OpenDialog(self.w)
        op.show()
        self.assertFalse(op.inspect.isEnabled())
        with patch.object(QFileDialog, "getOpenFileName", side_effect=[(str(notes), ""), (str(pages), "")]):
            op.choose(op.notes)
            op.choose(op.copies)
        op.separate.click()
        with patch.object(BackupPasswordDialog, "ask", side_effect=[secret, None]):
            op.inspect.click()
            self.assertIsNone(op.job)
        with patch.object(BackupPasswordDialog, "ask", side_effect=[secret, secret]):
            op.inspect.click()
            wait(lambda: not op.job)
        self.assertTrue(op.incoming, op.status.text())
        self.assertEqual(op.incoming.library, self.lib)
        self.assertEqual([p.page for p in op.incoming.pages], [p.page for p in self.pair.pages])
        self.assertEqual(op.result(), 1)

    def test_plain_input_notice_and_nonmatching_files(self):
        op = OpenDialog(self.w)
        op.copies.setText("one.octopages")
        self.assertIn("unencrypted", op.status.text())
        self.assertFalse(op.separate.isEnabled())
        op.close()
        d = ExchangeDialog(self.w, incoming=Pair(self.lib, ()))
        d.show()
        wait(lambda: d.selection.data)
        self.assertIn("No saved copies", d.status.text())
        self.assertFalse(d.transfer.isEnabled())
        d.close()

    def test_existing_edit_is_inspectable_and_board_name_resolved(self):
        self.fill()
        self.w.notes[1]["body"] = "local change"
        state = preview(snapshot(self.w), self.w.saved_pages.snapshot(), self.pair)
        d = ReviewDialog(self.w, state)
        d.show()
        self.assertIn("Renamed", d.report.toPlainText())
        d.changes.click()
        self.assertIn("local change", d.report.toPlainText())
        self.assertIn(self.lib.notes[1]["body"], d.report.toPlainText())
        d.changes.click()
        self.assertIn("Both edits retained", d.report.toPlainText())
        d.apply.click()
        wait(lambda: not d.job)
        self.assertEqual(len(self.w.notes), 7)
        self.assertEqual(self.w.notes[1]["body"], "local change")
        d.undo.click()
        self.assertEqual(snapshot(self.w), state.research.local)
        d.close()

    def test_commit_retry_and_reverse_order_guard(self):
        state = preview(snapshot(self.w), (), self.pair)
        d = ReviewDialog(self.w, state)
        d.show()
        d.apply.click()
        wait(lambda: not d.job)
        self.assertEqual(self.w.notes, [])
        self.assertEqual(self.w.saved_pages.snapshot(), d.receipt.after)
        self.w.save_settings.return_value = False
        d.apply.click()
        wait(lambda: not d.job)
        self.assertFalse(d.applied)
        self.assertEqual(snapshot(self.w), state.research.local)
        self.assertIn("remain saved", d.status.text())
        self.w.save_settings.return_value = True
        d.apply.click()
        wait(lambda: not d.job)
        self.assertTrue(d.applied)
        self.assertEqual(snapshot(self.w), self.lib)
        self.w.notes[0]["body"] = "later edit"
        d.undo.click()
        self.assertTrue(d.applied)
        self.assertIn("changed", d.status.text())
        self.w.notes[0]["body"] = self.lib.notes[0]["body"]
        d.undo.click()
        self.assertFalse(d.applied)
        self.assertEqual(snapshot(self.w), state.research.local)
        d.undo.click()
        wait(lambda: not d.job)
        self.assertEqual(self.w.saved_pages.snapshot(), ())
        self.assertIn("Undid", d.status.text())
        d.close()

    def test_stale_either_store_refuses_changes(self):
        state = preview(snapshot(self.w), (), self.pair)
        d = ReviewDialog(self.w, state)
        d.show()
        self.w.notes = [self.lib.notes[0]]
        d.apply.click()
        self.assertIn("changed", d.status.text())
        self.w.notes.clear()
        d.apply.click()
        wait(lambda: not d.job)
        self.w.saved_pages.save(self.pages[1].page, private=False)
        d.apply.click()
        wait(lambda: not d.job)
        self.assertIn("changed", d.status.text())
        self.assertFalse(d.applied)
        d.undo.click()
        wait(lambda: not d.job)
        self.assertEqual(len(self.w.saved_pages.snapshot()), 3)
        self.assertTrue(d.receipt)
        d.close()

    def test_repeated_restore_and_sources_only(self):
        self.w.notes = list(self.lib.notes)
        self.w.settings.boards = self.lib.boards
        d = ReviewDialog(self.w, preview(snapshot(self.w), (), self.pair))
        d.show()
        self.assertIn("already here", d.status.text())
        d.apply.click()
        wait(lambda: not d.job)
        self.assertFalse(d.apply.isVisible())
        self.w.save_settings.assert_not_called()
        again = ReviewDialog(self.w, preview(snapshot(self.w), self.w.saved_pages.snapshot(), self.pair))
        again.show()
        self.assertIn("Already", again.heading.text())
        self.assertFalse(again.apply.isVisible() or again.undo.isVisible())
        again.close()
        d.close()

    def test_select_ingress_board_and_inspect_with_real_worker(self):
        second = Board("Independent").add(["night-1"])
        incoming = Pair(replace(self.lib, boards=ResearchBoards((self.lib.boards.current, second))), self.pages)
        d = ExchangeDialog(self.w, incoming=incoming)
        d.show()
        wait(lambda: d.selection.data)
        d.board.setCurrentIndex(1)
        wait(lambda: not d.job)
        self.assertEqual(d.selection.data.board, second)
        with patch.object(ReviewDialog, "exec", return_value=0) as opened:
            d.transfer.click()
            wait(lambda: not d.job)
            opened.assert_called_once()
        self.assertIn("No additions", d.status.text())
        self.assertFalse(self.w.notes)
        self.assertFalse(self.w.saved_pages.snapshot())
        d.close()
