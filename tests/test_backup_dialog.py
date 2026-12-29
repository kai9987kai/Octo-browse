"""The native preview runs real file and SQLite work in background threads."""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMainWindow, QPushButton

from octobrowse.page_archive import plan_restore, read_backup, write_backup
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.backups import BackupDialog, BackupPasswordDialog
from octobrowse_ui.saved import SavedPagesDialog

PAGE = ReadablePage("An old count of birds.", "Survey", "https://north.test/")
RECENT = replace(PAGE, text="Updated count.")
SOUTH = replace(PAGE, url="https://south.test/", title="South", text="<img> No web requests.")


class BackupDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["backup-test"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "copies.octopages"
        self.window = QMainWindow()
        self.window.current_browser = lambda: None
        self.window.archive_workers = []
        self.window.dark_mode = False
        self.window.notes = []
        self.store = self.window.saved_pages = SavedPages(Path(temp.name) / "pages.sqlite")
        self.store.save(PAGE, private=False, now=5)
        self.store.save(RECENT, private=False, now=10)
        self.store.save(SOUTH, private=False, now=20)
        self.dialog = BackupDialog(self.window)
        self.dialog.show()
        self.app.processEvents()

    def wait(self):
        until = time.monotonic() + 12
        while self.dialog.job and time.monotonic() < until:
            QTest.qWait(10)
        self.assertIsNone(self.dialog.job)
        self.assertFalse(self.window.archive_workers)
        self.assertFalse(self.dialog.progress.isVisible())

    def tearDown(self):
        self.wait()
        self.dialog.close()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.store.close()

    def choose(self):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
            self.dialog.choose.click()
        self.wait()

    def test_export_and_import_review_every_state_and_undo(self):
        d = self.dialog
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.file), "")):
            d.save.click()
            self.assertFalse(d.save.isEnabled())
            self.assertEqual(self.window.archive_workers, [d.job])
        self.wait()
        self.assertIn("verified 3", d.status.text())
        self.assertEqual(len(read_backup(self.file)), 3)
        self.choose()
        self.assertIn("3 already here", d.summary.text())
        self.assertFalse(d.restore.isEnabled())
        self.store.delete(1)
        self.store.delete(3)
        baseline = self.store.snapshot()
        self.choose()
        self.assertEqual(d.stack.currentWidget(), d.preview)
        self.assertEqual(d.sources.count(), 2)
        self.assertEqual(d.versions.count(), 3)
        self.assertEqual(d.versions.itemText(0).split()[0], "Already")
        self.assertIn("Updated", d.text.toPlainText())
        d.versions.setCurrentIndex(1)
        self.assertIn("old count", d.text.toPlainText())
        self.assertEqual(d.address.text(), PAGE.url)
        d.compare.click()
        self.assertTrue(d.legend.isVisible())
        self.assertIn("Updated count", d.text.toPlainText())
        self.assertIn("old count", d.text.toPlainText())
        d.compare.click()
        self.assertFalse(d.legend.isVisible())
        self.assertNotIn("Updated", d.text.toPlainText())
        self.assertEqual(d.sources.item(0).checkState(), Qt.CheckState.Unchecked)
        self.assertEqual(d.sources.item(1).checkState(), Qt.CheckState.Checked)
        d.sources.setCurrentRow(1)
        self.assertIn("<img>", d.text.toPlainText())
        next(b for b in d.findChildren(QPushButton) if b.text() == "None").click()
        self.assertFalse(d.restore.isEnabled())
        d.select("all")
        self.assertTrue(d.keep.isChecked())
        self.assertIn("before", d.status.text())
        d.keep.click()
        self.assertIn("become current", d.status.text())
        d.keep.click()
        d.restore.click()
        self.assertFalse(d.close_button.isEnabled())
        d.reject()
        self.assertTrue(d.isVisible())
        self.wait()
        self.assertTrue(d.changed)
        self.assertEqual(self.store.usage().copies, 3)
        self.assertIn("Restored 2", d.start.text())
        self.assertEqual(self.store.latest(PAGE.url), baseline[0])
        self.assertEqual(self.store.latest(SOUTH.url).page, SOUTH)
        self.assertEqual(len(self.store.search("old")), 1)
        self.assertTrue(d.undo.isVisible())
        d.undo.click()
        self.wait()
        self.assertEqual(self.store.snapshot(), baseline)
        self.assertFalse(d.undo.isVisible())
        self.assertIn("undone", d.start.text())

    def test_password_is_masked_confirmed_and_cleared_on_close(self):
        dialog = BackupPasswordDialog(self.dialog, True)
        dialog.password.setText("too short")
        self.assertFalse(dialog.proceed.isEnabled())
        dialog.password.setText("water lilies in spring")
        self.assertIn("match", dialog.message.text())
        dialog.confirm.setText(dialog.password.text())
        self.assertTrue(dialog.proceed.isEnabled())
        self.assertNotIn("lilies", dialog.password.displayText())
        self.assertNotIn("lilies", dialog.confirm.displayText())
        dialog.deleteLater()
        prompts = []

        def fill():
            active = self.app.activeModalWidget()
            prompts.append(active)
            active.password.setText("water lilies in spring")
            active.confirm.setText(active.password.text())
            active.proceed.click()

        QTimer.singleShot(0, fill)
        self.assertEqual(BackupPasswordDialog.ask(self.dialog, creating=True), "water lilies in spring")
        dialog = prompts[0]
        self.assertFalse(dialog.password.text())
        self.assertFalse(dialog.confirm.text())

    def test_password_protected_export_cancel_wrong_password_and_undo(self):
        d = self.dialog
        self.file = self.file.with_suffix(".octopagesx")
        d.protect.click()
        self.assertIn(".octopagesx", d.format_hint.text())
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.file), "")), \
                patch.object(BackupPasswordDialog, "ask", side_effect=[None, "water lilies in spring"]):
            d.save.click()
            self.assertIsNone(d.job)
            self.assertFalse(self.file.exists())
            d.save.click()
            self.assertFalse(d.protect.isEnabled())
            job = d.job
            self.wait()
            self.assertIsNone(job.operation)
            self.assertIn("Password-protected", d.status.text())
        self.store.clear()
        d.protect.click()  # Open is determined by the file, independent of save options.
        with patch.object(BackupPasswordDialog, "ask", side_effect=[None, "wrong password", "water lilies in spring"]):
            self.choose()
            self.assertIsNone(d.plan)
            self.choose()
            self.assertIn("password", d.status.text())
            self.assertFalse(d.restore.isVisible())
            self.assertFalse(self.store.snapshot())
            self.choose()
        self.assertEqual(len(d.plan.incoming), 3)
        d.restore.click()
        self.wait()
        self.assertEqual(self.store.usage().copies, 3)
        d.undo.click()
        self.wait()
        self.assertFalse(self.store.snapshot())
        self.assertIn("undone", d.start.text())

    def test_capacity_stale_preview_and_failed_undo_do_not_lose_data(self):
        d = self.dialog
        write_backup(self.store, self.file)
        self.store.clear()
        self.choose()
        with patch("octobrowse_ui.backups.MAX_COPIES", 1):
            d.select("all")
            self.assertFalse(d.restore.isEnabled())
            self.assertIn("fewer", d.status.text())
        d.select("new")
        self.store.save(PAGE, private=False, now=5)
        d.restore.click()
        self.wait()
        self.assertIn("changed", d.status.text())
        self.assertFalse(d.changed)
        self.assertEqual(self.store.usage().copies, 1)
        self.choose()
        d.select("all")
        d.restore.click()
        self.wait()
        self.store.save(replace(PAGE, text="extra"), private=False)
        d.undo.click()
        self.wait()
        self.assertIn("No copies were removed", d.status.text())
        self.assertEqual(self.store.usage().copies, 4)

    def test_cancel_while_worker_running_and_damaged_file(self):
        d = self.dialog
        event = threading.Event()
        release = threading.Event()

        def worker(store, check):
            event.set()
            release.wait(4)
            check()
            return 0

        d._run("Test", worker, cancellable=True)
        self.assertTrue(event.wait(3))
        d.close_button.click()
        release.set()
        self.wait()
        self.assertIn("Cancelled", d.status.text())
        self.assertTrue(d.isVisible())
        self.file.write_bytes(b"incomplete")
        self.choose()
        self.assertIsNone(d.plan)
        self.assertFalse(d.restore.isVisible())
        self.assertTrue(d.choose.isEnabled())
        self.assertIn("incomplete", d.status.text())
        self.assertEqual(self.store.usage().copies, 3)

    def test_cancel_file_selection_and_entry_from_saved_pages(self):
        d = self.dialog
        plan = plan_restore((), self.store.snapshot())
        d.show_plan(plan)
        with patch.object(QFileDialog, "getOpenFileName", return_value=("", "")):
            d.choose_file()
        self.assertIs(d.plan, plan)
        self.assertIsNone(d.job)
        self.window.open_page_backups = Mock(return_value=True)
        viewer = SavedPagesDialog(self.window)
        self.store.clear()
        viewer.open_backups()
        self.assertTrue(viewer.changed)
        self.assertEqual(viewer.results.count(), 0)
        viewer.deleteLater()

    def test_filter_shows_hidden_count_and_can_select_only_visible_sources(self):
        d = self.dialog
        d.show_plan(plan_restore((), self.store.snapshot()))
        d.search.setText("South test")
        self.assertEqual(d.sources.currentRow(), 1)
        self.assertIn("2 hidden", d.selection.text())
        self.assertEqual(d.select_all.text(), "Only shown")
        d.select_all.click()
        self.assertEqual([s.versions[0].page.url for s in d._selected()], [SOUTH.url])
        d.search.setText("No results expected")
        self.assertEqual(d.sources.currentRow(), -1)
        self.assertIn("No matching", d.text.toPlainText())
        self.assertFalse(d.address.text())
        d.search.clear()
        self.assertEqual(d.select_all.text(), "Select all")
        self.assertNotIn("hidden", d.selection.text())

    def test_filtered_restore_commits_only_the_checked_source_and_undo_survives_a_preview(self):
        d = self.dialog
        write_backup(self.store, self.file)
        self.store.clear()
        self.choose()
        d.search.setText("South")
        d.select_new.click()
        self.assertIn("1 copy selected", d.selection.text())
        d.restore.click()
        self.wait()
        self.assertIn("Restored 1 copy", d.start.text())
        self.assertEqual(self.store.usage().copies, 1)
        self.assertEqual(self.store.snapshot()[0].page, SOUTH)
        self.choose()
        self.assertTrue(d.undo.isEnabled())
        self.assertEqual(len(d.plan.sources), 2)
        d.undo.click()
        self.wait()
        self.assertEqual(self.store.snapshot(), ())
        self.assertFalse(d.plan)
