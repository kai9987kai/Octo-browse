"""Keyboard, layout, source handoff and file review for the Table Lens views."""

from __future__ import annotations

import tempfile
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

from octobrowse.post_lesson import cargo, rates
from octobrowse.table_files import read
from octobrowse.table_match import align
from octobrowse.tables import Table
from octobrowse_ui.chrome import colors, stylesheet
from octobrowse_ui.table_compare import Match
from octobrowse_ui.table_exchange import FAILED, ExportTable, ImportTable
from octobrowse_ui.table_lens import Source
from tests.test_table_session import Frame


class Exploration(Frame):
    def test_sizing_both_themes_preserves_active_selection(self):
        lens = self.lens
        for dark in (True, False):
            self.browser.setStyleSheet(stylesheet(colors(dark), "assets/tab-close.svg"))
            lens.example(1)
            lens.totals.buttons[1].click()
            for width in (1050, 480, 840, 630, 480):
                lens.resize(width, 560)
                for i in range(lens.tabs.count()):
                    lens.tabs.setCurrentIndex(i)
                    QTest.qWait(15)
                    self.assertEqual(lens.width(), width)
                    self.assertEqual(lens.scroll.horizontalScrollBar().maximum(), 0, (width, i, dark))
                    self.assertEqual(lens.totals.grid.sheet.selected, {0, 1, 2})
                    self.assertLessEqual(lens.close_button.geometry().right(), width)
                    self.assertLessEqual(lens.clear.geometry().right(), width)
            lens.clear.click()
            QTest.qWait(30)
            self.assertEqual(lens.scroll.horizontalScrollBar().maximum(), 0)

    def test_header_click_keyboard_and_chart_keep_source_indices(self):
        self.lens.example(1)
        self.lens.choose[0].click()
        e = self.lens.explore
        e.grid.horizontalHeader().sectionClicked.emit(3)
        self.assertEqual(e.indices, (3, 1, 2, 0))
        e.grid.horizontalHeader().sectionClicked.emit(3)
        self.assertEqual(e.indices, (0, 2, 1, 3))
        QTest.mouseClick(e.chart, Qt.MouseButton.LeftButton, pos=QPoint(e.chart.width() - 1, 23))
        self.assertEqual(e.position(), (3, 2))
        e.grid.horizontalHeader().sectionClicked.emit(0)
        self.assertEqual(e.indices, (0, 1, 2, 3))
        QTest.keyClick(e.grid, Qt.Key.Key_Down)
        self.assertEqual(e.position(), (1, 2))
        e.grid.focus_cell(1, 0)
        self.assertEqual(e.position(), (1, 2))
        self.assertIn("row 4, cell 2", e.note())
        self.assertIn("400 g", e.report().render(True))

    def test_table_subset_drilldown_does_not_reset_explore(self):
        lens = self.lens
        lens.example(1)
        lens.choose[0].click()
        e, g = lens.explore, lens.groups
        e.fields.setCurrentIndex(2)
        e.order.setCurrentIndex(2)
        e.mode.setCurrentText("Above")
        e.query.setText("500 g")
        lens.tabs.setCurrentWidget(g)
        g.amount.setCurrentIndex(2)
        self.assertEqual(g.indices, (0, 2, 1))
        self.assertEqual(g.selected, (0, 1))
        self.assertIn("3800 g", g.summary.text())
        self.assertIn("2800 g", g.report().render(True))
        self.assertNotIn("North", g.report().render())
        self.assertIn("3, 4", g.report().render(True))
        g.entries.focus_cell(1, 0)
        g.inspect.click()
        self.assertEqual(e.position(), (1, 2))
        self.assertEqual(e.indices, (0, 2, 1))
        lens.tabs.setCurrentWidget(g)
        lens.choose[1].click()
        self.assertEqual(g.table, cargo()[1])
        g.by.setCurrentIndex(1)
        self.assertIsNone(g.data)
        with self.assertRaises(ValueError):
            g.report()

    def test_unreadable_filter_or_empty_report(self):
        lens = self.lens
        lens.example(0)
        lens.choose[0].click()
        e = lens.explore
        e.mode.setCurrentText("At most")
        self.assertIn("Enter one amount", e.info.text())
        self.assertFalse(lens.copy.isEnabled())
        lens.report.click()
        self.assertIn("filter", lens.status.text())
        with self.assertRaises(ValueError):
            e.position()
        e.mode.setCurrentText("Blank")
        self.assertFalse(e.query.isEnabled())
        e.reset.click()
        self.assertEqual(len(e.indices), 2)
        e.query.setText("No such route")
        self.assertFalse(e.indices)
        self.assertIn("No rows", e.info.text())

    def test_mixed_units_gap_and_explicit_clipboard(self):
        t = Table.flat([["Distance"], ["0 m"], ["unknown"], ["1 cm"]])
        lens = self.lens
        lens._assign(0, (Source(t),))
        lens._present(0)
        e = lens.explore
        self.assertEqual(e.chart.values, (0.0, None, 1.0))
        e.grid.focus_cell(1, 1)
        with patch.object(QApplication, "clipboard") as clipboard:
            lens.copy.click()
            self.assertIn("unknown", clipboard.return_value.setText.call_args.args[0])
        self.assertEqual(e.report().rows[1][1], "row 3, cell 1")
        lens.tabs.setCurrentWidget(lens.columns)
        self.assertIn("0 m", lens.columns.report().render(True))
        lens.columns.low.click()
        self.assertEqual(e.position(), (0, 0))

    def test_bad_tooltip_or_html_is_always_literal(self):
        t = Table.flat([["<b>Title</b>"], ["<img src='x'>"]])
        self.lens._assign(0, (Source(t),))
        self.lens._present(0)
        e = self.lens.explore
        m = e.grid.sheet
        self.assertIn("&lt;img", m.data(m.index(0, 1), Qt.ItemDataRole.ToolTipRole))
        self.assertIn("&lt;b&gt;", m.headerData(1, Qt.Orientation.Horizontal, Qt.ItemDataRole.ToolTipRole))
        self.assertIn("<img", e.detail.toPlainText())
        self.assertFalse(m.setData(m.index(0, 1), "bad"))
        self.assertFalse(m.rowCount(m.index(0, 0)))
        self.assertIsNone(m.data(m.index(-1, -1)))


class PairViews(Frame):
    def test_all_shared_fields_and_return_to_one_change(self):
        lens = self.lens
        lens.example(1)
        lens.compare.show_only.setCurrentText("Only B")
        lens.tabs.setCurrentWidget(lens.changes)
        d = lens.changes.data
        self.assertEqual((d.matches, d.differences, d.affected), (3, 4, 2))
        self.assertEqual(d.fields[0].equivalent, 1)
        self.assertIn("Mail / Bags", lens.changes.report().render(True))
        self.assertNotIn("Bags", lens.changes.report().render())
        lens.changes.grid.focus_cell(1, 0)
        lens.changes.detail.focus_cell(1, 1)
        lens.changes.inspect.click()
        self.assertIs(lens.tabs.currentWidget(), lens.compare)
        self.assertEqual(lens.compare.pair, (3, 3))
        self.assertEqual(lens.compare.grid.currentIndex().row(), 2)

    def test_unpaired_fields_have_no_invented_totals(self):
        changes = self.lens.changes
        a = Table.flat([["Key", "Unit", "Cost", "Cost"], ["Town", "2 kg", "1", "2"]])
        b = Table.flat([["Code", "Unit", "Cost", "Other"], ["Town", "2 m", "3", "4"]])
        changes.setup(align(a, b, ((0, 0),)))
        changes.refresh()
        self.assertEqual(len(changes.data.fields), 5)
        self.assertEqual(changes.data.reviewed, 1)
        self.assertEqual(changes.data.fields[0].compared, 1)
        changes.grid.focus_cell(1, 0)
        self.assertFalse(changes.inspect.isEnabled())
        self.assertIn("No unique", changes.hint.text())
        single = Table.flat([["a"]], 0)
        changes.setup(align(single, single, ((0, 0),)))
        changes.refresh()
        with self.assertRaises(ValueError):
            changes.report()

    def test_suggestions_and_duplicate_resolution(self):
        a, b = cargo()
        match = Match(self.lens, a, b)
        self.addCleanup(match.deleteLater)
        self.assertEqual(match.match.keys, ((0, 0), (1, 1)))
        match.choose.activated.emit(0)
        self.assertFalse(match.use.isEnabled())
        for combo in match.controls[0]:
            combo.setCurrentIndex(1)
        self.assertEqual(match.match.counts["Repeated key"], 4)
        self.assertIn("repeated key", match.info.text())
        for combo in match.controls[1]:
            combo.setCurrentIndex(1)
        self.assertIsNone(match.match)
        self.assertFalse(match.use.isEnabled())
        match.choose.activated.emit(1)
        self.assertEqual(match.match.counts["Paired"], 3)

    def test_custom_rename_no_match_on_position(self):
        a = Table.flat([["a", "b", "c"], ["Town", "East", "3"]])
        b = Table.flat([["a", "d", "extra"], ["Town", "West", "4"]])
        c = self.lens.compare
        c.setup(align(a, b, ((0, 0),)))
        self.assertFalse(c.indices)
        c.value.a.setCurrentIndex(1)
        self.assertFalse(c.value.b.currentIndex())
        c.value.b.setCurrentIndex(1)
        self.assertEqual(c.changes[0].state, "Changed")
        c.value.a.setCurrentIndex(2)
        self.assertEqual(c.value.b.currentIndex(), 0)

    def test_field_filter_and_origin_navigation(self):
        lens = self.lens
        lens.example(1)
        c = lens.compare
        lens.tabs.setCurrentWidget(c)
        c.show_only.setCurrentText("Differences")
        self.assertEqual(len(c.indices), 4)
        c.show_only.setCurrentText("Unpaired")
        self.assertEqual(len(c.indices), 2)
        c.grid.focus_cell(0, 0)
        self.assertTrue(c.first.isEnabled() and not c.second.isEnabled())
        self.assertIn("Only B", c.report().render())
        self.assertNotIn("South", c.report().render())
        c.show_only.setCurrentText("Check units")
        self.assertFalse(c.indices)
        with self.assertRaises(ValueError):
            c.report()
        c.show_only.setCurrentText("Same amount")
        c.second.click()
        self.assertEqual(lens.explore.position(), (1, 2))
        self.assertEqual(lens.side, 1)

    def test_trial_all_none_and_space(self):
        lens = self.lens
        lens.example(1)
        t = lens.totals
        for i, amount in enumerate((4200, 4300, 4700, 3800, 4400)):
            t.buttons[i].click()
            self.assertIn(f"{amount} g", t.result.text())
        QTest.mouseClick(t.chart, Qt.MouseButton.LeftButton, pos=QPoint(2, 16))
        self.assertFalse(t.grid.sheet.selected)
        QTest.keyClick(t.grid, Qt.Key.Key_Space)
        self.assertIn("3900 g", t.result.text())
        self.assertIn("3900 g", t.report().render(True))
        self.assertNotIn("3900", t.report().render(False))
        lens._set_join(align(*cargo(), ((0, 0),)))
        self.assertIsNone(t.bridge)
        with self.assertRaises(ValueError):
            t.report()

    def test_mix_mouse_keyboard_denominator_and_labels(self):
        lens = self.lens
        lens.example(2)
        m = lens.mix
        QTest.mouseClick(m.plot, Qt.MouseButton.LeftButton, pos=QPoint(m.plot.width() - 2, 12))
        self.assertEqual(m.plot.share, 1)
        QTest.keyClick(m.plot, Qt.Key.Key_Left)
        self.assertEqual(m.plot.share, Fraction(99, 100))
        m.tie.click()
        self.assertIn("Exact tie", m.dynamic.text())
        self.assertIn("Total A", m.report().render(True))
        self.assertNotIn("Island", m.report().render(False))
        m.totals.a.setCurrentIndex(1)
        self.assertFalse(m.breakdown or m.tie.isEnabled())
        with self.assertRaises(ValueError):
            m.report()
        m.totals.a.setCurrentIndex(2)
        self.assertTrue(m.breakdown)

    def test_explicit_group_switch_drops_old_pairing(self):
        lens = self.lens
        lens.example(0)
        self.assertTrue(lens.join)
        lens.pickers[0].setCurrentIndex(0)
        self.assertFalse(lens.join or lens.keys.isEnabled())
        self.assertFalse(any(lens.tabs.isTabEnabled(lens.tabs.indexOf(p)) for p in lens.linked))
        self.assertFalse(lens.mix.breakdown or lens.totals.bridge or lens.compare.changes)
        lens.pickers[0].setCurrentIndex(1)
        self.assertTrue(lens.keys.isEnabled())
        self.assertIsNone(lens.join)


class FileReview(Frame):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.root = Path(folder.name).resolve()
        self.addCleanup(folder.cleanup)

    def test_preview_before_and_after_header_selection(self):
        file = self.root / "data.csv"
        file.write_bytes(b"Town,38\nIsland,5\n")
        d = ImportTable(self.lens, 0, file)
        self.assertEqual(d.table.rows, (("Island", "5"),))
        d.header.click()
        self.assertEqual(d.table.rows, (("Town", "38"), ("Island", "5")))
        file.write_bytes(b"\xff")
        d.header.click()
        self.assertIsNone(d.table)
        self.assertFalse(d.use.isEnabled())
        with patch("octobrowse.table_files.read", side_effect=OSError):
            d.header.click()
            self.assertEqual(d.status.text(), FAILED)

    def test_open_cancellation_and_error_retain_prior_table(self):
        self.lens.example(1)
        with patch.object(QFileDialog, "getOpenFileName", return_value=("", "")):
            self.lens.from_file(1)
        self.assertEqual(self.lens.source(1).table, cargo()[1])
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.root / "lost.csv"), "")), \
                patch.object(self.lens, "_review", return_value=True):
            self.lens.from_file(1)
        self.assertEqual(self.lens.source(1).table, cargo()[1])

    def test_atomic_snapshot_and_exact_check(self):
        path = self.root / "saved.octotable"
        dialog = ExportTable(self.lens, rates()[0], self.lens.eligible)
        dialog.show()
        pick = str(path), ""
        with patch.object(QFileDialog, "getSaveFileName", return_value=pick), \
                patch.object(QFileDialog, "getOpenFileName", return_value=pick):
            dialog.save.click()
            self.assertEqual(read(path), rates()[0])
            dialog.check.click()
            self.assertIn("Exact match", dialog.status.text())
            path.write_bytes(b"broken")
            dialog.check.click()
            self.assertIn("invalid", dialog.status.text())
        dialog.reject()

    def test_counts_only_reveal_and_write_error(self):
        lens = self.lens
        lens.example(0)
        dialog = ExportTable(lens, lens.mix.report(), lens.eligible)
        dialog.show()
        path = self.root / "results.html"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")), \
                patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            dialog.save.click()
            self.assertNotIn(b"Island", path.read_bytes())
            dialog.details.click()
            dialog.check.click()
            self.assertIn("differs", dialog.status.text())
            dialog.save.click()
            self.assertIn(b"Island", path.read_bytes())
            with patch("octobrowse_ui.table_exchange.write_document", side_effect=OSError):
                dialog.save.click()
            self.assertEqual(dialog.status.text(), FAILED)
        dialog.reject()

    def test_lost_permission_while_file_chooser_open(self):
        self.lens.example(1)
        dialog = ExportTable(self.lens, cargo()[0], self.lens.eligible)
        dialog.show()
        path = self.root / "outside.octotable"

        def invalidate(*args):
            self.left.setProperty("private", True)
            return str(path), ""

        with patch.object(QFileDialog, "getSaveFileName", side_effect=invalidate):
            dialog.save.click()
        self.assertFalse(path.exists())
        dialog.reject()
