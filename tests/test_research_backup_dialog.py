"""Native research restore preview, cancellation, conflicts and guarded undo."""

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMainWindow

from main import BrowserSettings
from octobrowse.boards import Board, ResearchBoards
from octobrowse.research import MAX_RESEARCH_NOTES
from octobrowse.research_archive import ResearchLibrary, plan_research
from octobrowse_ui.backups import BackupPasswordDialog
from octobrowse_ui.research_backup import ResearchBackupDialog
from tests.test_research_archive import SECRET, example


class ResearchBackupDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["research-backup-test"])

    def setUp(self):
        self.window = QMainWindow()
        self.window.notes = []
        self.window.settings = BrowserSettings()
        self.window.archive_workers = []
        self.window.board_panel = Mock()
        self.window.save_settings = Mock(return_value=True)
        self.window.refresh_notes_sidebar = Mock()
        self.window.rebuild_library_index = Mock()
        self.window.refresh_current_dashboard = Mock()
        self.incoming = example()
        self.dialog = ResearchBackupDialog(self.window)
        self.dialog.show()
        self.app.processEvents()

    def wait(self):
        until = time.monotonic() + 30
        while self.dialog.job and time.monotonic() < until:
            QTest.qWait(15)
        self.assertIsNone(self.dialog.job)
        self.assertFalse(self.window.archive_workers)
        self.assertFalse(self.dialog.progress.isVisible())

    def tearDown(self):
        self.wait()
        self.dialog.close()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_writes_and_reads_with_workers_across_a_reset_then_deduplicates(self):
        w, d = self.window, self.dialog
        d.save.click()
        self.assertIn("Save a note", d.status.text())
        w.notes = list(self.incoming.notes)
        w.settings.boards = self.incoming.boards
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "spring.octoresearch"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")), \
                    patch.object(BackupPasswordDialog, "ask", side_effect=[None, SECRET]):
                d.save.click()
                self.assertFalse(d.job)
                d.save.click()
                job = d.job
                self.assertEqual(w.archive_workers, [job])
                self.assertFalse(d.choose.isEnabled())
                self.wait()
                self.assertIsNone(job.operation)
                self.assertIn("verified 3 notes", d.status.text())
            w.notes = []
            w.settings.boards = ResearchBoards()
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), \
                    patch.object(BackupPasswordDialog, "ask", side_effect=[None, SECRET + "!", SECRET, SECRET]):
                d.choose.click()
                self.assertIsNone(d.job)
                d.choose.click()
                self.wait()
                self.assertIn("password", d.status.text())
                self.assertIsNone(d.plan)
                d.choose.click()
                self.wait()
                self.assertEqual(d.selection(), {0, 1, 2})
                self.assertIn("3 notes and 2 boards", d.total.text())
                self.assertEqual(d.groups.count(), 3)
                d.groups.setCurrentRow(2)
                self.assertIn("Only in Notes", d.text.toPlainText())
                self.assertFalse(d.compare.isVisible())
                self.assertFalse(w.notes)
                d.restore.click()
                self.assertEqual(d.snapshot(), self.incoming)
                w.board_panel.visible_marks.setChecked.assert_called_once_with(False)
                self.assertTrue(d.undo.isVisible())
                d.choose.click()
                self.wait()
                self.assertFalse(d.restore.isEnabled())
                self.assertIn("already here", d.total.text())
                d.undo.click()
                self.assertEqual(d.snapshot(), ResearchLibrary())
                self.assertIn("undone", d.empty.text())
                self.assertFalse(d.undo.isVisible())

    def test_cancel_keeps_the_window_alive_until_workers_release_passwords(self):
        d = self.dialog
        ready = threading.Event()
        finish = threading.Event()

        def work(check):
            ready.set()
            finish.wait(5)
            check()

        d.run("Reading", work)
        self.assertTrue(ready.wait(5))
        job = d.job
        d.close_button.click()
        self.assertTrue(d.isVisible())
        self.assertTrue(job.isInterruptionRequested())
        finish.set()
        self.wait()
        self.assertIn("Cancelled", d.status.text())
        self.assertIsNone(job.operation)
        self.assertEqual(d.snapshot(), ResearchLibrary())
        with patch.object(QFileDialog, "getOpenFileName", return_value=("", "")):
            d.choose.click()
        self.window.notes = list(self.incoming.notes)
        with patch.object(QFileDialog, "getSaveFileName", return_value=("", "")):
            d.save.click()
        self.assertIsNone(d.job)

    def test_local_edit_and_backup_both_visible_after_renaming_a_collision(self):
        d, w = self.dialog, self.window
        w.notes = [dict(self.incoming.notes[0], body="Local revision")]
        w.settings.boards = ResearchBoards((Board("Shorebirds"),))
        before = d.snapshot()
        d.show_plan(plan_research(before, self.incoming))
        self.assertIn("Shorebirds (2)", d.destination.text())
        self.assertIn("Question", d.notes.currentText())
        d.notes.setCurrentIndex(1)
        self.assertTrue(d.compare.isVisible())
        self.assertIn("My journal", d.text.toPlainText())
        d.compare.click()
        self.assertIn("Local revision", d.text.toPlainText())
        d.groups.setCurrentRow(1)
        self.assertFalse(d.compare.isChecked())
        self.assertIn("My journal", d.text.toPlainText())
        for i in range(3):
            d.groups.item(i).setCheckState(Qt.CheckState.Unchecked)
        self.assertFalse(d.restore.isEnabled())
        self.assertIn("Select groups", d.total.text())
        d.groups.item(1).setCheckState(Qt.CheckState.Checked)
        self.assertIn("1 note and 1 board", d.total.text())
        d.restore.click()
        self.assertEqual([n["body"] for n in w.notes], ["Local revision", "My journal"])
        self.assertEqual(w.settings.boards.current, before.boards.current)
        self.assertEqual(len(w.settings.boards.boards), 2)
        self.assertEqual(w.settings.boards.boards[-1].cards[0].note_id, w.notes[1]["id"])
        w.board_panel.visible_marks.setChecked.assert_not_called()
        d.undo.click()
        self.assertEqual(d.snapshot(), before)

    def test_restore_and_undo_require_fresh_snapshots_and_a_successful_save(self):
        w, d = self.window, self.dialog
        d.apply()
        d.show_plan(plan_research(d.snapshot(), self.incoming))
        w.notes.append(self.incoming.notes[0])
        d.restore.click()
        self.assertIn("changed", d.status.text())
        self.assertIsNone(d.receipt)
        w.save_settings.assert_not_called()
        w.notes.clear()
        w.save_settings.return_value = False
        d.restore.click()
        self.assertTrue(d.snapshot().empty)
        self.assertIsNone(d.receipt)
        w.refresh_current_dashboard.assert_called_once()
        w.refresh_notes_sidebar.assert_not_called()
        w.save_settings.return_value = True
        d.restore.click()
        w.save_settings.return_value = False
        d.undo.click()
        self.assertEqual(d.snapshot(), self.incoming)
        w.save_settings.return_value = True
        w.notes[0]["body"] = "Newer!"
        d.undo.click()
        self.assertIn("changed", d.status.text())
        self.assertEqual(w.notes[0]["body"], "Newer!")
        self.assertEqual(w.rebuild_library_index.call_count, 1)

    def test_empty_boards_and_over_limit_preview(self):
        w, d = self.window, self.dialog
        w.notes = [dict(self.incoming.notes[0], id=str(i)) for i in range(MAX_RESEARCH_NOTES)]
        d.show_plan(plan_research(d.snapshot(), self.incoming))
        self.assertIn("limit", d.total.text())
        self.assertFalse(d.restore.isEnabled())
        d.show_plan(plan_research(d.snapshot(), ResearchLibrary((), ResearchBoards((Board("Reading"),)))))
        self.assertFalse(d.notes.isEnabled())
        self.assertEqual(d.action.text(), "Empty board")
        self.assertEqual(d.text.toPlainText(), "")
        d.restore.click()
        self.assertEqual(w.settings.boards.current.name, "Reading")
        self.assertEqual(len(w.notes), MAX_RESEARCH_NOTES)
