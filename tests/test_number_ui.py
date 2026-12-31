"""Desktop regression tests for scoped traces, manual evidence and private window transitions."""

import threading
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

from octobrowse.ferry_lesson import FERRY, FIELD, PIER, SHUTTLE, notices
from octobrowse.number_trails import scan
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.chrome import stylesheet
from octobrowse_ui.number_demo import DemoProbe, start
from octobrowse_ui.number_report import NumberReport
from octobrowse_ui.number_trails import NumberDialog, show_numbers
from tests.test_trail_view import Frame, wait


def finish(dialog):
    wait(lambda: dialog.job is None)
    QTest.qWait(10)


class Numbers(Frame):
    def library(self):
        for page in notices():
            self.w.saved_pages.save(page.page, private=False, now=page.saved_at)

    def dialog(self, **kwargs):
        d = NumberDialog(self.w, **kwargs)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        if kwargs.get("example"):
            wait(lambda: d.results.data is not None)
        finish(d)
        return d

    def trace(self, d, field=FIELD, limit="75 min"):
        d.search.field.setEditText(field)
        d.search.limit.setText(limit)
        d.search.trace.click()
        finish(d)
        return d.results

    def test_demo_requires_a_clean_disposable_profile(self):
        self.w.workspaces = []
        with self.assertRaisesRegex(ValueError, "temporary profile"):
            start(self.w)
        self.w.store.isolated = True
        self.w.workspaces.append({"name": "Kept"})
        with self.assertRaises(ValueError):
            start(self.w)
        self.w.workspaces.clear()
        self.w.notes.append({"quote": "Kept"})
        with self.assertRaises(ValueError):
            start(self.w)
        self.w.notes.clear()
        self.library()
        with self.assertRaises(ValueError):
            start(self.w)
        self.assertEqual(self.w.saved_pages.usage().copies, 9)
        self.assertFalse(hasattr(self.w, "_number_demo"))

    def test_demo_probe_uses_the_real_tools_without_saving_or_copying(self):
        self.w.workspaces = []
        self.w.store.isolated = True
        self.w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        with patch.object(QApplication, "clipboard") as clipboard:
            start(self.w)
            probe = DemoProbe(self.w)
            wait(lambda: not probe.timer.isActive())
            self.assertTrue(probe.passed, probe.stage)
            clipboard.assert_not_called()
        self.assertFalse(self.w._number_demo.isVisible())
        self.assertFalse(self.w.archive_workers)
        self.assertFalse(self.w.saved_pages.usage().copies)
        self.w.save_settings.assert_not_called()

    def test_example_is_ephemeral_and_keyboard_navigable(self):
        d = self.dialog(example=True)
        r = d.results
        self.assertIsNone(self.w.saved_pages.revision_token())
        self.assertFalse(Path(self.w.saved_pages.path).exists())
        self.assertEqual((r.table.rowCount(), r.table.currentRow()), (7, 6))
        self.assertEqual(r.table.item(1, 2).text(), "Equivalent value")
        self.assertEqual(r.indices("crossing"), (2,))
        r.next_change.click()
        self.assertEqual(r.chart.index, 2)
        r.next_gap.click()
        self.assertFalse(r.detail.cite.isEnabled())
        self.assertIn("missing", r.detail.comparison.text())
        QTest.keyClick(r.chart, Qt.Key.Key_Right)
        self.assertEqual(r.table.currentRow(), 4)
        self.assertEqual(r.detail.sample.count(), 2)
        self.assertTrue(r.detail.read.isHidden())
        self.assertTrue(r.detail.note.isHidden())
        d.act("note")
        d.act("read")
        self.assertIsNone(d.route)
        QTest.keyClick(r.chart, Qt.Key.Key_End)
        QTest.keyClick(r.chart, Qt.Key.Key_Left)
        self.assertEqual(r.chart.index, 5)
        QTest.keyClick(r.chart, Qt.Key.Key_Home)
        self.assertEqual(r.chart.index, 0)
        point = QPoint(round(r.chart.bounds().right()), 20)
        QTest.mouseMove(r.chart, point)
        QTest.mouseClick(r.chart, Qt.MouseButton.LeftButton, pos=point)
        self.assertEqual(r.chart.index, 6)
        self.assertIn("55 min", r.chart.accessibleDescription())
        r.next_crossing.click()
        self.assertEqual(r.table.currentRow(), 2)
        self.assertIn("Crossing time: 75 min", r.detail.excerpt.toPlainText())
        r.source.setCurrentIndex(2)
        self.assertTrue(r.series.latest)
        self.assertTrue(r.next_crossing.isHidden())
        self.assertEqual(r.table.rowCount(), 2)
        self.assertEqual(r.table.item(1, 2).text(), "+10 min")

    def test_manual_occurrences_never_fill_gaps(self):
        d = self.dialog(example=True)
        r = d.results
        r.select(4)
        panel = r.detail
        panel.mark.click()
        self.assertIsNotNone(panel.pin)
        self.assertEqual(panel.pin.field.raw, "65 min")
        panel.sample.setCurrentIndex(1)
        self.assertIn("+15 min", panel.comparison.text())
        self.assertIn("field 2", panel.comparison.text())
        self.assertEqual(r.indices("gap"), (3, 4))
        self.assertIsNone(r.chart.plot.values[4])
        with patch.object(QApplication, "clipboard") as clipboard:
            panel.pair.click()
            text = clipboard().setText.call_args.args[0]
            self.assertTrue(text.startswith("Fictional example\nManual comparison"))
            self.assertIn("Crossing time: 65 min", text)
            self.assertIn("Crossing time: 80 min", text)
            self.assertEqual(text.count("SHA-256"), 2)
            r.source.setCurrentIndex(1)
            self.assertIn("−5 min", panel.comparison.text())
            panel.pair.click()
            text = clipboard().setText.call_args.args[0]
            self.assertIn(FERRY, text)
            self.assertIn(SHUTTLE, text)
        panel.unpin.click()
        self.assertIsNone(panel.pin)
        panel.mark.click()
        d.search.limit.clear()
        self.assertIsNone(panel.pin)
        self.assertIsNone(r.series)
        self.assertFalse(d.report.isEnabled())

    def test_follow_a_latest_result_by_keyboard_and_return_to_the_same_source(self):
        d = self.dialog(example=True)
        r = d.results
        r.detail.mark.click()
        pin = r.detail.pin
        r.switch.click()
        self.assertEqual(r.table.currentRow(), 0)
        self.assertIn(pin.reading.edition.title, r.table.item(0, 0).text())
        self.assertIn(SHUTTLE, r.table.item(1, 0).toolTip())
        r.select(1)
        QTest.keyClick(r.table, Qt.Key.Key_Return)
        self.assertEqual(r.source.currentIndex(), 1)
        self.assertEqual(r.detail.page.page.url, SHUTTLE)
        self.assertEqual(r.detail.pin, pin)
        r.switch.click()
        self.assertTrue(r.series.latest)
        self.assertEqual(r.table.currentRow(), 1)
        r.switch.click()
        self.assertFalse(r.series.latest)
        self.assertEqual(r.detail.page.page.url, SHUTTLE)

    def test_reuse_only_the_latest_trace_and_index_in_the_same_revision_and_scope(self):
        self.library()
        d = self.dialog(source=self.w.saved_pages.get(1))
        first = self.trace(d).data
        d.search.find.click()
        finish(d)
        index = d.index.data
        with patch.object(SavedPages, "read_sources", side_effect=AssertionError("reread the library")):
            result = self.trace(d, limit="57 min")
            self.assertIs(result.data, first)
            self.assertEqual(result.indices("crossing"), (6,))
            d.search.find.click()
            self.assertIs(d.index.data, index)
        d.search.scope.setCurrentIndex(1)
        self.assertIsNone(d._catalog)
        self.assertIsNone(d._trace)
        combined = self.trace(d).data
        self.assertEqual(combined.copies, 9)
        d.search.limit.clear()
        with SavedPages(self.w.saved_pages.path) as peer:
            peer.delete(1)
        self.assertEqual(self.trace(d).data.copies, 8)
        d.reject()
        self.assertIsNone(d._trace)
        self.assertIsNone(d._revision)

    def test_refresh_after_an_edit_cannot_reuse_dropped_field_names(self):
        self.library()
        d = self.dialog()
        d.search.find.click()
        finish(d)
        self.assertEqual(d.search.field.count(), 4)
        d.search.field.setEditText(FIELD)
        with SavedPages(self.w.saved_pages.path) as peer:
            peer.clear()
        self.trace(d)
        self.assertIsNone(d.results.data)
        self.assertEqual(d.search.field.count(), 0)
        self.assertEqual(d.search.field.currentText(), FIELD)

    def test_discover_valid_invalid_and_empty_data(self):
        d = self.dialog(initial=FIELD)
        self.assertEqual(d.search.field.currentText(), FIELD)
        self.assertIsNone(self.w.saved_pages.revision_token())
        d.search.find.click()
        finish(d)
        self.assertIn("No recognized", d.status.text())
        self.trace(d)
        self.assertIn("No saved editions", d.status.text())
        self.library()
        d.search.find.click()
        finish(d)
        self.assertEqual(d.search.field.count(), 4)
        self.assertIn("9 copies", d.status.text())
        self.trace(d, "Adult fare", "GBP 5")
        self.assertEqual(d.results.series.limit.kind, "GBP")
        self.assertIsNotNone(d.results.chart.plot.limit)
        self.trace(d, "Last departure", "48:00")
        self.assertIn("limit", d.status.text())
        self.trace(d, "Last departure", "3 W")
        self.assertIn("Same-day", d.results.hint.text())
        self.assertIn("No reading", d.results.hint.text())
        self.trace(d, "Missing", "")
        self.assertIn("No matching", d.status.text())
        self.assertTrue(d.results.chart.isHidden())
        self.assertTrue(d.results.table.isColumnHidden(3))
        self.trace(d, "", "")
        self.assertIn("name", d.status.text())
        d.search.demo.click()
        finish(d)
        self.assertEqual(d.search.scope.currentData(), "example")
        self.assertEqual(d.results.data.label, FIELD)
        d.search.scope.setCurrentIndex(0)
        self.assertEqual(d.search.field.currentText(), "")
        self.assertIsNone(d.results.data)

    def test_selected_source_in_memory_no_scope_widening(self):
        self.w.saved_pages.close()
        self.w.saved_pages = SavedPages()
        self.library()
        d = self.dialog(source=self.w.saved_pages.get(1))
        self.assertEqual(d.search.selection(), (FERRY,))
        r = self.trace(d)
        self.assertEqual(r.data.copies, 7)
        d.search.scope.setCurrentIndex(1)
        self.assertEqual(self.trace(d).data.copies, 9)
        d.reject()
        for urls, count in [((), 0), ((PIER,), 0), ((SHUTTLE, SHUTTLE), 2), ((FERRY, SHUTTLE), 9)]:
            d = self.dialog(urls=urls)
            self.assertEqual(d.search.scope.count(), 1)
            self.assertTrue(d.search.demo.isHidden())
            self.assertEqual(d.search.selection(), urls)
            d.search.example()
            self.assertIsNone(d.job)
            r = self.trace(d)
            self.assertEqual(r.data.copies if r.data else 0, count)
            d.reject()

    def test_only_selected_file_sources_and_guarded_example(self):
        self.library()
        d = self.dialog(urls=(SHUTTLE + "#arrivals",))
        r = self.trace(d)
        self.assertEqual(r.data.copies, 2)
        self.assertEqual(r.data.sources[0].latest.url, SHUTTLE)
        d.reject()
        self.w.saved_pages.clear()
        d = self.dialog(urls=(FERRY, PIER), example=True)
        self.assertEqual(d.results.data.copies, 7)
        self.assertIn("Fictional", d.status.text())
        self.assertEqual(d.search.scope.count(), 1)

    def test_exact_anchor_clipboard_and_offline_reader(self):
        self.library()
        self.w.open_research_capture_dialog = Mock()
        d = self.dialog()
        r = self.trace(d)
        r.select(4)
        r.detail.sample.setCurrentIndex(1)
        r.detail.note.click()
        call = self.w.open_research_capture_dialog.call_args.kwargs
        self.assertEqual(call["saved_copy"].id, 6)
        self.assertEqual(call["quote"], "Crossing time: 80 min")
        self.assertTrue(call["anchors"])
        with patch.object(QApplication, "clipboard") as clipboard:
            r.detail.cite.click()
            text = clipboard().setText.call_args.args[0]
            self.assertTrue(text.startswith(call["quote"] + "\n\n"))
            self.assertIn(FERRY, text)
            self.assertIn("SHA-256", text)
        r.detail.read.click()
        self.assertEqual(d.route, call["saved_copy"])
        self.assertEqual(d.result(), d.DialogCode.Accepted.value)
        self.w.show_reader_tab = Mock()

        def route(owner):
            owner.route = self.w.saved_pages.get(6)
            return 1

        with patch.object(NumberDialog, "exec", route):
            self.assertTrue(show_numbers(self.w))
        self.assertFalse(self.w.show_reader_tab.call_args.kwargs["private"])

    def test_other_writer_invalidates_inspector_and_report(self):
        self.library()
        d = self.dialog()
        r = self.trace(d)
        r.detail.mark.click()
        with SavedPages(self.w.saved_pages.path) as peer:
            peer.delete(1)
        with patch.object(QApplication, "clipboard") as clipboard:
            d.act("copy")
            clipboard.assert_not_called()
        self.assertIsNone(r.data)
        self.assertIsNone(r.detail.pin)
        self.assertIn("changed", d.status.text())
        self.trace(d)
        with patch.object(self.w.saved_pages, "get", return_value=None):
            r.select(0)
        self.assertIsNone(r.data)
        self.assertFalse(d.report.isEnabled())

    def test_private_at_entry_and_private_during_review(self):
        self.w.tabs.setCurrentIndex(1)
        self.assertFalse(show_numbers(self.w))
        self.w.tabs.setCurrentIndex(0)
        d = self.dialog(example=True)
        QTimer.singleShot(0, lambda: self.w.tabs.setCurrentIndex(1))
        d.export()
        self.assertFalse(d.isVisible())
        self.assertIsNone(d._review)
        with patch.object(QApplication, "clipboard") as clipboard:
            d.act("pair")
            clipboard.assert_not_called()

    def test_superseded_cancelled_and_private_worker(self):
        self.library()
        for action in ("edited", "cancel", "private"):
            d = self.dialog()
            entered = threading.Event()
            release = threading.Event()

            def slow(copies, field, check, entered=entered, release=release):
                entered.set()
                release.wait(3)
                return scan(copies, field, check=check)

            with patch("octobrowse_ui.number_trails.scan", slow):
                d.search.field.setEditText(FIELD)
                d.run()
                wait(entered.is_set)
                if action == "edited":
                    d.search.field.setEditText("Seat")
                elif action == "cancel":
                    d.reject()
                else:
                    self.w.tabs.setCurrentIndex(1)
                release.set()
                finish(d)
                self.assertIsNone(d.results.data)
                self.assertFalse(d.report.isEnabled())
                self.assertFalse(self.w.archive_workers)
                d.reject()

    def test_report_review_compare_save_and_guard(self):
        d = self.dialog(example=True)
        can = Mock(return_value=True)
        report = NumberReport(d, d.results.series, True, can)
        self.assertNotIn(FERRY, report.preview.toPlainText())
        report.identify.setChecked(True)
        self.assertIn(FERRY, report.preview.toPlainText())
        with patch.object(QApplication, "clipboard") as clipboard:
            report.copy()
            clipboard().setText.assert_called_once_with(report.report.text())
        output = self.root / "observed.html"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "")):
            report.save()
        self.assertTrue(report.report.matches(output))
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(output), "")):
            report.compare()
            self.assertIn("Exact", report.status.text())
            output.write_bytes(b"<script>document.body.innerText='unsafe'</script>")
            report.compare()
            self.assertIn("Different", report.status.text())
            output.unlink()
            report.compare()
            self.assertIn("Could not", report.status.text())
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output.with_suffix(".txt")), "")):
            report.save()
            self.assertIn("Could not", report.status.text())
        can.return_value = False
        with patch.object(QApplication, "clipboard") as clipboard:
            report.copy()
            clipboard.assert_not_called()
        self.assertEqual(report.result(), 0)

    def test_narrow_and_wide_layouts(self):
        self.w.setStyleSheet(stylesheet(self.w.colors, "assets/close.svg"))
        d = self.dialog(example=True)
        r = d.results
        r.select(4)
        r.detail.mark.click()
        for width in (480, 780, 940, 1150):
            d.resize(width, 640)
            QTest.qWait(32)
            self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0, width)
            self.assertTrue(r.detail.sample.isVisible())
            self.assertGreater(r.chart.width(), 300)

    def test_field_discovery_overview_and_drill_down(self):
        d = self.dialog(example=True)
        d.search.find.click()
        finish(d)
        self.assertEqual(d.index.table.rowCount(), 4)
        self.assertEqual(d.search.field.currentText(), FIELD)
        self.assertEqual(d.index.table.item(0, 0).text(), "Seats available")
        self.assertIn("4 comparable pairs", d.index.detail.text())
        self.assertIn("3 changes", d.index.detail.text())
        d.resize(480, 550)
        QTest.qWait(40)
        self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0)
        d.index.changed.click()
        d.index.table.setCurrentCell(1, 0)
        self.assertEqual(d.search.field.currentText(), "Last departure")
        d.index.trace.click()
        finish(d)
        self.assertFalse(d.index.isVisible())
        self.assertEqual(d.results.data.label, "Last departure")
        self.assertEqual(d.results.chart.plot.low.kind, "Clock")

    def test_filter_and_sort_the_field_list_and_trace_with_return(self):
        d = self.dialog(example=True)
        d.search.find.click()
        finish(d)
        panel = d.index
        panel.order.setCurrentIndex(1)
        self.assertEqual(panel.rows[0].equivalent, 1)
        panel.order.setCurrentIndex(2)
        self.assertEqual(panel.rows[0].clear, 9)
        panel.order.setCurrentIndex(3)
        self.assertEqual(panel.rows[0].name, "Adult fare")
        panel.filter.setText("missing")
        self.assertFalse(panel.trace.isEnabled())
        self.assertIn("0 of 4", panel.tally.text())
        QTest.keyClick(panel.filter, Qt.Key.Key_Return)
        self.assertFalse(d.job)
        self.assertTrue(panel.isVisible())
        panel.filter.setText("CROSSING   T")
        self.assertEqual(panel.table.rowCount(), 1)
        QTest.keyClick(panel.filter, Qt.Key.Key_Return)
        finish(d)
        self.assertEqual(d.results.data.label, FIELD)
        self.assertEqual(panel.filter.text(), "")

    def test_empty_change_filter_and_writing_from_another_window(self):
        item = notices()[0]
        self.w.saved_pages.save(item.page, private=False, now=item.saved_at)
        d = self.dialog()
        d.search.find.click()
        finish(d)
        d.index.changed.click()
        self.assertFalse(d.index.trace.isEnabled())
        self.assertIn("No changes", d.index.detail.text())
        d.index.changed.click()
        self.assertTrue(d.index.trace.isEnabled())
        with SavedPages(self.w.saved_pages.path) as another:
            another.clear()
        wait(lambda: not d.index.isVisible())
        self.assertIn("changed", d.status.text())
        self.assertFalse(d.search.field.count())
