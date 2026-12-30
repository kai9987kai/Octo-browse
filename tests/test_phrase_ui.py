"""Exercise the live Qt controllers with isolated repositories and synthetic text."""

from __future__ import annotations

from threading import Event
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from main import OctoBrowse
from octobrowse.phrase_timeline import scan_file
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages
from octobrowse.trail_lesson import NIGHT
from octobrowse_ui.phrase_export import ReportDialog
from octobrowse_ui.phrase_timeline import TimelineDialog, show_timeline
from octobrowse_ui.saved import SavedPagesDialog
from tests.test_trail_view import Frame, wait


def ready(dialog: TimelineDialog):
    wait(lambda: not dialog.job and not dialog._reading and not dialog._delay.isActive()
         and dialog.results.right.page is not None)


def choose(combo, value):
    index = combo.findData(value)
    if index < 0:
        raise AssertionError(value)
    combo.setCurrentIndex(index)


class TimelineTools(Frame):
    def launch(self, *args):
        d = TimelineDialog(self.w, *args)
        d.show()
        return d

    def test_demo_does_not_touch_store_and_switches_per_version(self):
        d = self.launch()
        with patch.object(self.w.saved_pages, "usage", side_effect=AssertionError):
            d.search.try_example.click()
            ready(d)
        result = d.results
        self.assertIn("Fictional", d.status.text())
        self.assertEqual(result.right.editions.currentIndex(), 1)
        self.assertEqual(result.strip.rowCount(), 2)
        self.assertEqual(result.strip.columnCount(), 4)
        self.assertIn("23:40", result.left.excerpt.toPlainText())
        self.assertIn("23:15", result.right.excerpt.toPlainText())
        self.assertFalse(result.left.note.isVisible() or result.right.read.isVisible())
        self.assertTrue(result.left.copy.isEnabled())
        with patch("octobrowse_ui.phrase_timeline.QApplication") as app:
            result.left.copy.click()
            self.assertIn("Fictional example\n23:40", app.clipboard().setText.call_args.args[0])
        result.strip.setFocus()
        QTest.keyClick(result.strip, Qt.Key.Key_Right)
        ready(d)
        self.assertEqual(result.right.version.copy_id, 4)
        result.left.editions.setCurrentIndex(0)
        ready(d)
        self.assertEqual(result.left.version.copy_id, 1)
        choose(result.filter, "switch")
        ready(d)
        self.assertIn("1 → 0", result.event.text())
        choose(result.filter, "returned")
        self.assertFalse(d.report.isEnabled())
        self.assertTrue(result.details.isHidden())
        self.assertIn("No source", result.summary.text())
        self.assertFalse((self.root / "library.sqlite").exists())

    def test_enter_on_either_field_case_change_and_empty_library(self):
        d = self.launch()
        d.search.search.click()
        self.assertIn("Enter", d.status.text())
        d.search.first.setText("train")
        QTest.keyClick(d.search.first, Qt.Key.Key_Return)
        wait(lambda: not d.job)
        self.assertIn("No saved", d.status.text())
        self.fill()
        d.search.second.setText("TRAM")
        QTest.keyClick(d.search.second, Qt.Key.Key_Return)
        ready(d)
        self.assertEqual(d.results.data.copies, 6)
        d.search.case.click()
        self.assertFalse(d.results.isVisible() or d.report.isEnabled())
        d.search.search.click()
        wait(lambda: not d.job)
        self.assertIn("No source", d.results.summary.text())
        choose(d.results.filter, "all")
        ready(d)
        self.assertEqual(d.results.source.count(), 2)
        self.assertFalse(d.results.right.copy.isEnabled())
        self.assertTrue(d.results.right.read.isEnabled())
        self.assertFalse(d.results.right.note.isEnabled())

    def test_source_restriction_occurrences_citation_and_note(self):
        self.fill()
        self.w.open_research_capture_dialog = Mock()
        d = self.launch(self.w.saved_pages.get(3), "footbridge")
        ready(d)
        self.assertEqual(d.results.data.copies, 2)
        side = d.results.right
        self.assertEqual(side.number.maximum(), 2)
        self.assertFalse(side.back.isEnabled())
        first = side.span
        side.forward.click()
        ready(d)
        self.assertTrue(side.span.start > first.start)
        self.assertFalse(side.forward.isEnabled())
        side.note.click()
        args = self.w.open_research_capture_dialog.call_args.kwargs
        self.assertEqual(args["quote"], "Footbridge")
        self.assertEqual(args["saved_copy"].id, 5)
        self.assertEqual(args["anchors"][0]["offset_hint"], side.span.start)
        side.read.click()
        self.assertEqual(d.route.id, 5)

    def test_timeline_opens_only_reviewed_version_in_offline_reader(self):
        self.fill()
        self.w.show_reader_tab = Mock()
        page = self.w.saved_pages.get(2)

        def open_copy(dialog):
            dialog.route = page
            return 1

        with patch.object(TimelineDialog, "exec", open_copy):
            self.assertTrue(show_timeline(self.w))
            self.assertEqual(self.w.show_reader_tab.call_args.args[0], self.pages[1].page)
            self.assertFalse(self.w.show_reader_tab.call_args.kwargs["private"])
            self.w.saved_pages.delete(2)
            self.assertFalse(show_timeline(self.w))
            self.w.show_reader_tab.assert_called_once()

    def test_navigation_by_counts_return_and_version_combos(self):
        self.fill()
        d = self.launch(None, "Day tickets")
        ready(d)
        results = d.results
        self.assertEqual(results.targets, (1, 3))
        results.previous.click()
        ready(d)
        self.assertEqual(results.right.version.copy_id, 6)
        results.next.click()
        ready(d)
        self.assertEqual(results.right.version.copy_id, 2)
        results.right.editions.setCurrentIndex(0)
        ready(d)
        self.assertIn("Comparing", results.event.text())
        results.left.editions.setCurrentIndex(0)
        ready(d)
        self.assertIn("Same version", results.event.text())
        choose(results.filter, "returned")
        ready(d)
        self.assertEqual(results.right.version.copy_id, 6)
        d.resize(495, 560)
        QTest.qWait(20)
        self.assertTrue(results.left.isVisible() and results.right.isVisible())

    def test_stale_after_different_window_commit_cannot_copy(self):
        self.fill()
        d = self.launch(None, "23:40")
        ready(d)
        with SavedPages(self.w.saved_pages.path) as second:
            second.delete(1)
        with patch("octobrowse_ui.phrase_timeline.QApplication") as app:
            d.results.left.copy.click()
            app.clipboard.assert_not_called()
        self.assertIn("changed", d.status.text())
        self.assertFalse(d.results.isVisible())
        self.assertFalse(d.results.source.count())
        self.assertFalse(d.results.strip.columnCount())
        self.assertFalse(d.results.left.editions.count())
        self.assertFalse(d.results.left.stamp.toolTip())

    def test_note_offsets_preserve_the_selected_duplicate_after_note_trimming(self):
        text = "A word in a sentence. The same word occurs again."
        self.w.saved_pages.save(ReadablePage(text, "Example", NIGHT), private=False)
        self.w.open_research_capture_dialog = Mock()
        d = self.launch(None, " word ")
        ready(d)
        d.results.right.forward.click()
        ready(d)
        d.results.right.note.click()
        args = self.w.open_research_capture_dialog.call_args.kwargs
        self.assertEqual(args["quote"], "word")
        self.assertEqual(args["anchors"][0]["offset_hint"], text.rindex("word"))

    def test_library_change_dismisses_open_review_and_disables_export(self):
        self.fill()
        d = self.launch(None, "23:40")
        ready(d)

        def inspect(review):
            review.show()
            self.w.saved_pages.delete(1)
            self.assertFalse(d.fresh())
            self.assertFalse(review.isVisible())

        with patch.object(ReportDialog, "exec", inspect):
            d.export()
        self.assertIsNone(d._review)
        self.assertFalse(d.report.isEnabled())

    def test_private_switch_cancels_queued_scan_and_no_auto_reopen(self):
        started, release = Event(), Event()

        def delayed(*args, **kwargs):
            started.set()
            release.wait(3)
            return scan_file(*args, **kwargs)

        self.fill()
        with patch("octobrowse_ui.phrase_timeline.scan_file", delayed):
            d = self.launch(None, "23:40")
            wait(started.is_set)
            self.w.tabs.setCurrentIndex(1)
            release.set()
            wait(lambda: not self.w.archive_workers)
            self.assertTrue(d.isHidden())
        self.assertIsNone(d.results.data)
        with patch("octobrowse_ui.phrase_timeline.TimelineDialog") as create:
            OctoBrowse.open_phrase_timeline(self.w)
            create.assert_not_called()
        self.assertIn("standard", self.w.set_status.call_args.args[0])

    def test_cancel_late_result_and_retry(self):
        self.fill()
        d = self.launch()
        d.search.first.setText("23:40")
        d.run()
        d.reject()
        wait(lambda: not d.job)
        self.assertIsNone(d.results.data)
        self.assertIn("Cancel", d.status.text())
        d.run()
        ready(d)
        self.assertIn(NIGHT, d.results.address.text())

    def test_repeated_edits_leave_only_newest_occurrence(self):
        self.fill()
        d = self.launch(None, "Footbridge")
        ready(d)
        side = d.results.right
        for _ in range(20):
            side.number.setValue(2)
            side.number.setValue(1)
        side.number.setValue(2)
        ready(d)
        self.assertEqual(side.span.start, side.page.page.text.rindex("Footbridge"))
        self.assertFalse(self.w.archive_workers)

    def test_single_version_and_in_memory_store(self):
        self.w.saved_pages.close()
        self.w.saved_pages = SavedPages()
        self.w.saved_pages.save(self.pages[0].page, private=False)
        d = self.launch(None, "23:40")
        ready(d)
        self.assertTrue(d.results.left.isHidden())
        self.assertIn("one version", d.results.event.text())
        self.assertFalse(d.results.next.isEnabled())
        self.assertEqual(d.results.right.version.copy_id, 1)
        self.assertEqual(d.results.strip.rowCount(), 1)

    def test_saved_view_routes_scope_and_selected_text(self):
        self.fill()
        source = self.w.saved_pages.get(1)
        d = SavedPagesDialog(self.w, 1)
        cursor = d.text.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(6, cursor.MoveMode.KeepAnchor)
        d.text.setTextCursor(cursor)
        with patch("octobrowse_ui.phrase_timeline.show_timeline", return_value=True) as show:
            d.timeline.click()
            show.assert_called_once_with(self.w, source, "Friday")
            self.assertEqual(d.result(), d.DialogCode.Accepted)
        self.w.tabs.setCurrentIndex(1)
        private = SavedPagesDialog(self.w, 1)
        self.assertTrue(private.timeline.isHidden())
        with patch("octobrowse_ui.phrase_timeline.show_timeline") as show:
            private.open_timeline()
            show.assert_not_called()

    def test_report_controls_atomic_export_and_stale_guard(self):
        self.fill()
        d = self.launch(None, "23:40")
        ready(d)
        with patch.object(ReportDialog, "exec", autospec=True) as execute:
            d.report.click()
            execute.assert_called_once()
        report = ReportDialog(d, d.results.history, d.results.data.query, False, d.fresh)
        report.show()
        self.assertNotIn(NIGHT, report.preview.toPlainText())
        report.identify.click()
        self.assertIn(NIGHT, report.preview.toPlainText())
        with patch("octobrowse_ui.phrase_export.QApplication") as app:
            report.copy()
            app.clipboard.return_value.setText.assert_called_once_with(report.report.text())
        output = self.root / "report.html"
        with patch("octobrowse_ui.phrase_export.QFileDialog.getSaveFileName", return_value=(str(output), "")):
            report.save()
        self.assertEqual(output.read_text(encoding="utf8"), report.report.html())
        with patch("octobrowse_ui.phrase_export.QFileDialog.getSaveFileName", return_value=("bad.exe", "")):
            report.save()
            self.assertIn(".html", report.status.text())
        self.w.saved_pages.delete(1)
        with patch("octobrowse_ui.phrase_export.QFileDialog.getSaveFileName") as save:
            report.save()
            save.assert_not_called()
