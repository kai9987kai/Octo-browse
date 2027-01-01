"""Revision Map paths on disposable saved data, stub browser windows and actual Qt controls."""

import threading
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

from octobrowse.readability import ReadablePage
from octobrowse.revision_map import scan
from octobrowse.revision_report import Report
from octobrowse.ridge_lesson import FOLD, GLASS, RIDGE, TURN, VAULT, guides
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.chrome import colors, stylesheet
from octobrowse_ui.revision_map import RevisionDialog, show_revisions
from octobrowse_ui.revision_report import Review
from tests.test_trail_view import Frame, wait


def ready(d):
    wait(lambda: d.job is None)
    QTest.qWait(12)


def choose(d, mode):
    d.index.mode.setCurrentIndex(d.index.mode.findData(mode))


class Revisions(Frame):
    def launch(self, *args):
        dialog = RevisionDialog(self.w, *args)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        QTest.qWait(10)
        return dialog

    def library(self):
        for copy in guides():
            self.w.saved_pages.save(copy.page, private=False, now=copy.saved_at)

    def test_empty_library_demo_original_counts_and_keyboard(self):
        d = self.launch()
        self.assertIsNone(self.w.saved_pages.revision_token())
        self.assertTrue(d.scope.fictional)
        d.scope.demo.click()
        ready(d)
        self.assertEqual((len(d.data.tracks), d.index.model.rowCount()), (21, 9))
        self.assertIn("3 varied", d.summary.text())
        i = d.index.model.index(0)
        self.assertIn("Returned", d.index.model.data(i))
        self.assertEqual(d.index.model.rowCount(i), 0)
        self.assertIsNone(d.index.model.data(i, Qt.ItemDataRole.ToolTipRole))
        detail = d.detail
        self.assertFalse(detail.note.isVisible() or detail.read.isVisible())
        self.assertEqual(detail.strip.counts, (1, 1, 0, 0, 1, 1))
        detail.next.click()
        self.assertEqual((detail.version.currentIndex(), detail.page.id), (2, 3))
        self.assertIn("absent", detail.quote.toPlainText())
        self.assertFalse(detail.copy.isEnabled())
        detail.previous.click()
        self.assertEqual(detail.page.id, 2)
        QTest.keyClick(detail.strip, Qt.Key.Key_End)
        self.assertEqual(detail.page.id, 6)
        QTest.keyClick(detail.strip, Qt.Key.Key_Left)
        self.assertEqual(detail.page.id, 5)
        QTest.keyClick(detail.strip, Qt.Key.Key_Right)
        QTest.keyClick(detail.strip, Qt.Key.Key_Home)
        self.assertEqual(detail.page.id, 1)
        QTest.mouseClick(detail.strip, Qt.MouseButton.LeftButton, pos=QPoint(detail.strip.width() - 3, 18))
        self.assertEqual(detail.page.id, 6)
        with patch.object(QApplication, "clipboard") as clipboard:
            detail.copy.click()
            text = clipboard.return_value.setText.call_args.args[0]
            self.assertIn(GLASS, text)
            self.assertTrue(text.startswith("Fictional example"))
        self.assertFalse(self.w.saved_pages.snapshot())
        self.assertFalse(Path(self.w.saved_pages.path).exists())
        self.w.save_settings.assert_not_called()

    def test_reversal_detail_and_filters_have_text_equivalents(self):
        d = self.launch()
        d.scope.run.click()
        ready(d)
        choose(d, "order")
        self.assertEqual(len(d.index.model.ids), 2)
        self.assertIn(TURN, d.detail.summary.text())
        self.assertIn(VAULT, d.detail.proof.text())
        self.assertEqual(d.detail.comparison.count(), 2)
        d.detail.after.click()
        self.assertEqual(d.detail.page.id, 6)
        d.detail.comparison.setCurrentIndex(1)
        d.detail.before.click()
        self.assertEqual(d.detail.page.id, 4)
        d.detail.after.click()
        self.assertEqual(d.detail.page.id, 5)
        d.index.search.setText("minute")
        QTest.keyClick(d.index.search, Qt.Key.Key_Return)
        self.assertEqual(len(d.index.model.ids), 1)
        self.assertIn(TURN, d.detail.proof.text())
        d.index.search.setText("not in guide")
        wait(lambda: d.empty.isVisible())
        self.assertFalse(d.detail.page or d.report.isEnabled())
        d.act("read")
        self.assertFalse(d.route)
        d.scope.first.setCurrentIndex(5)
        self.assertFalse(d.scope.run.isEnabled() or d.data)
        with self.assertRaises(ValueError):
            d.scope.selection()
        d.scope.first.setCurrentIndex(4)
        d.scope.run.click()
        ready(d)
        self.assertEqual(len(d.data.versions), 2)
        self.assertFalse(d.data.select("order"))
        choose(d, "all")
        self.assertEqual(d.index.model.rowCount(), len(d.data.tracks))

    def test_real_library_source_selection_multiple_occurrences_and_reopen(self):
        self.library()
        self.w.saved_pages.save(ReadablePage("Unrelated", "Other", RIDGE + "?elsewhere"), private=False)
        self.w.open_research_capture_dialog = Mock()
        d = self.launch(guides()[0], "folded paper")
        self.assertEqual(d.scope.url.text(), RIDGE)
        d.scope.run.click()
        ready(d)
        self.assertEqual(len(d.index.model.ids), 1)
        self.assertEqual(d.data.versions[0].edition.copy_id, 1)
        d.detail.version.setCurrentIndex(5)
        self.assertTrue(d.detail.occurrence.isVisible())
        d.detail.occurrence.setValue(2)
        text = guides()[5].page.text
        self.assertEqual(d.detail.place.start, text.rindex(FOLD))
        d.detail.note.click()
        info = self.w.open_research_capture_dialog.call_args.kwargs
        self.assertEqual((info["quote"], info["anchors"][0]["offset_hint"]), (FOLD, text.rindex(FOLD)))
        self.assertEqual(info["saved_copy"].id, 6)
        d.detail.read.click()
        self.assertEqual(d.route.page.text, text)

    def test_memory_store_clipped_context_and_note_boundary(self):
        self.w.saved_pages.close()
        self.w.saved_pages = SavedPages(enable_fts=False)
        text = "x" * 9000
        for n in (text, "gone"):
            self.w.saved_pages.save(ReadablePage(n, "Article", RIDGE), private=False)
        d = self.launch()
        d.scope.run.click()
        ready(d)
        self.assertFalse(d.detail.note.isEnabled())
        self.assertTrue(d.detail.copy.isEnabled())
        self.assertIn("shortened", d.detail.quote.toPlainText())
        d.act("note")
        self.assertIn("too long", d.status.text())
        d.detail.version.setCurrentIndex(1)
        d.act("copy")
        d.detail.read.click()
        self.assertEqual(d.route.id, 2)

    def test_cancel_late_private_and_explicit_too_large_error(self):
        self.library()
        d = self.launch()
        for private in (False, True):
            started, complete = threading.Event(), threading.Event()

            def blocked(*args, started=started, complete=complete, **kwargs):
                started.set()
                complete.wait(5)
                return scan(guides())

            with patch("octobrowse_ui.revision_map.scan_file", side_effect=blocked):
                d.scope.run.click()
                wait(started.is_set)
                if private:
                    self.w.tabs.setCurrentIndex(1)
                else:
                    d.reject()
                complete.set()
                ready(d)
                self.assertFalse(d.data or self.w.archive_workers)
                self.assertEqual(d.isVisible(), not private)
        self.assertFalse(show_revisions(self.w))
        self.w.tabs.setCurrentIndex(0)
        other = self.launch()
        with patch("octobrowse.revision_map.MAX_PASSAGES", 1):
            other.scope.run.click()
            ready(other)
        self.assertFalse(other.data)
        self.assertIn("shorter interval", other.status.text())

    def test_second_connection_stale_rejection_and_mutated_version(self):
        self.library()
        d = self.launch()
        d.scope.run.click()
        ready(d)
        other = SavedPages(self.w.saved_pages.path)
        self.addCleanup(other.close)
        other.save(ReadablePage("Switched", "Other", RIDGE), private=False)
        wait(lambda: d.data is None)
        self.assertFalse(d.detail.page or d.index.model.ids)
        self.assertIn("changed", d.status.text())
        d.scope.reload.click()
        d.scope.run.click()
        ready(d)
        self.assertEqual(len(d.data.versions), 7)
        with patch.object(self.w.saved_pages, "get", return_value=replace(guides()[0], id=88)):
            d.act("copy")
        self.assertFalse(d.data)

    def test_modal_reader_freshness_and_failure(self):
        self.library()
        self.w.show_reader_tab = Mock()
        self.assertFalse(self.w.archive_workers)

        def open_copy(d):
            d.route = self.w.saved_pages.get(2)
            return 1

        with patch.object(RevisionDialog, "exec", open_copy):
            self.assertTrue(show_revisions(self.w))
            self.assertIn("#2", self.w.show_reader_tab.call_args.kwargs["saved"])
        self.w.shutting_down = True
        self.assertFalse(show_revisions(self.w))
        self.w.shutting_down = False
        with patch.object(self.w.saved_pages, "search", side_effect=OSError()):
            d = self.launch()
        self.assertIn("Could not", d.status.text())
        self.assertTrue(d.scope.fictional)

    def test_both_themes_compact_reflow_and_markup_as_text(self):
        source = '<img src="https://tracker.example.test/icon.png"> hello'
        for i in ("One", "Two"):
            self.w.saved_pages.save(ReadablePage(i + " " + source, "<b>Title</b>", RIDGE), private=False)
        for dark in (False, True):
            self.w.colors = colors(dark)
            self.w.setStyleSheet(stylesheet(self.w.colors, "close.svg"))
            d = self.launch()
            d.scope.run.click()
            ready(d)
            self.assertIn(source, d.detail.quote.toPlainText())
            self.assertEqual(d.detail.summary.textFormat(), Qt.TextFormat.PlainText)
            for width in (1140, 530, 1020):
                d.resize(width, 640)
                QTest.qWait(45)
                sizes = [w.minimumSizeHint().width() for w in (d.body, d.scope, d.index, d.detail)]
                sizes.extend(box.minimumSize().width() for box in (d.detail.moves, d.detail.actions, d.detail.pairs))
                self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0, (width, sizes))
                self.assertFalse(d.grab().isNull())
            d.reject()


class RevisionReview(Frame):
    def test_explicit_identity_clipboard_write_and_verify(self):
        chart = scan(guides())
        report = Report(chart, chart.select("returned")[0], example=True)
        d = Review(self.w, report, lambda: True)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        d.resize(580, 500)
        self.assertNotIn(RIDGE, d.preview.toPlainText())
        d.identify.click()
        self.assertIn(RIDGE, d.preview.toPlainText())
        path = self.root / "Guide.html"
        with patch.object(QApplication, "clipboard") as clipboard:
            d.copy()
            self.assertEqual(clipboard.return_value.setText.call_args.args[0], d.preview.toPlainText())
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            d.save()
        self.assertTrue(path.exists())
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            d.compare()
            self.assertIn("Exact", d.status.text())
            path.write_text("different")
            d.compare()
            self.assertIn("Different", d.status.text())
        bad = path.with_suffix(".txt")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(bad), "")):
            d.save()
        self.assertFalse(bad.exists())
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(bad), "")):
            d.compare()
        self.assertIn("Could not", d.status.text())
        d.available = lambda: False
        d.copy()
        self.assertFalse(d.isVisible())
