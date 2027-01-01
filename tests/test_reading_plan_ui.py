"""Real reading plan controls, dialog routing, cancellation and invalidation."""

import threading
from unittest.mock import patch

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from octobrowse.readability import ReadablePage
from octobrowse.reading_plan import plan
from octobrowse.ridge_lesson import GLASS, RIDGE, TURN, VAULT, guides
from octobrowse_ui.reading_plan import ReadingDialog
from octobrowse_ui.revision_map import RevisionDialog
from tests.test_revision_ui import choose, ready
from tests.test_trail_view import Frame


class Planning(Frame):
    def launch(self, actual=False):
        if actual:
            for page in guides():
                self.w.saved_pages.save(page.page, private=False, now=page.saved_at)
        d = RevisionDialog(self.w)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        self.assertFalse(d.planner.isEnabled())
        d.scope.run.click()
        ready(d)
        self.assertTrue(d.planner.isEnabled())
        return d

    def open_plan(self, d):
        dialog = ReadingDialog(d, plan(d.data, d.index.model.ids), plan(d.data, (d.detail.row,)))
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        return dialog

    def test_replacements_stay_in_scope_and_adjust_after_switching(self):
        d = self.launch()
        q = self.open_plan(d)
        self.assertIn("5 of 6", q.title.text())
        self.assertIn("9 paragraphs", q.scope.text())
        self.assertEqual(q.plan.stops, (0, 2, 3, 4, 5))
        q.choice.setCurrentIndex(0)
        self.assertEqual(q.plan.stops, (0, 1, 3, 4, 5))
        q.only.click()
        self.assertTrue(q.list.currentItem().data(Qt.ItemDataRole.AccessibleTextRole))
        self.assertIn("3 of 6", q.title.text())
        self.assertIn("Absent", q.quote.toPlainText())
        self.assertIn(GLASS, q.quote.toPlainText())
        self.assertEqual(q.choice.count(), 2)
        self.assertFalse(q.strip.grab().isNull())
        QTest.mouseClick(q.strip, Qt.MouseButton.LeftButton, pos=QPoint(round(q.strip.stop_x(2)), 38))
        self.assertEqual(q.plan.stops, (0, 2, 5))
        q.only.click()
        self.assertEqual(q.plan.stops, (0, 1, 3, 4, 5))
        q.only.click()
        self.assertEqual(q.plan.stops, (0, 2, 5))
        self.assertTrue(q.restore.isEnabled())
        q.restore.click()
        self.assertEqual(q.plan.stops, (0, 3, 5))
        for key, i in ((Qt.Key.Key_Home, 0), (Qt.Key.Key_Right, 1), (Qt.Key.Key_End, 2), (Qt.Key.Key_Left, 1)):
            QTest.keyClick(q.strip, key)
            self.assertEqual(q.list.currentRow(), i)
        QTest.mouseClick(q.strip, Qt.MouseButton.LeftButton, pos=QPoint(round(q.strip.stop_x(5)), 38))
        self.assertFalse(q.choice.isEnabled())
        self.assertIn("Last save", q.list.currentItem().text())
        self.assertFalse(self.w.saved_pages.snapshot())

    def test_counts_only_clipboard_and_reversal_route(self):
        d = self.launch()
        choose(d, "order")
        q = self.open_plan(d)
        self.assertEqual(q.plan.stops, (0, 3, 4, 5))
        self.assertIn(TURN, q.quote.toPlainText())
        self.assertIn(VAULT, q.quote.toPlainText())
        q.list.setCurrentRow(2)
        with patch.object(QApplication, "clipboard") as clipboard:
            q.copy.click()
            data = clipboard.return_value.setText.call_args.args[0]
        self.assertIn("v4 to v5", data)
        self.assertFalse(any(s in data for s in (TURN, VAULT, RIDGE)))
        q.trace.click()
        self.assertEqual(q.route, (d.detail.row, 4, 3))

    def test_pending_query_is_flushed_before_capturing_a_plan(self):
        d = self.launch()
        d.index.search.setText("blue star")
        self.assertTrue(d.index.timer.isActive())

        def pick(dialog):
            dialog.choice.setCurrentIndex(0)
            dialog.trace.click()
            return dialog.result()

        with patch.object(ReadingDialog, "exec", pick):
            d.planner.click()
            ready(d)
        self.assertEqual(d.detail.strip.counts, (1, 1, 0, 0, 1, 1))
        self.assertEqual(d.detail.page.id, 3)
        self.assertIsNone(d.detail.place)
        self.assertEqual(d.index.search.text(), "blue star")
        d.index.search.setText("no results")
        d.planner.click()
        self.assertFalse(d.planner.isEnabled() or d.job)

    def test_route_selects_the_adjacent_reversal_and_keeps_the_filter(self):
        d = self.launch()
        choose(d, "order")

        def pick(dialog):
            dialog.list.setCurrentRow(2)
            dialog.show_stop()
            return dialog.result()

        with patch.object(ReadingDialog, "exec", pick):
            d.planner.click()
            ready(d)
        self.assertEqual(d.index.mode.currentData(), "order")
        self.assertEqual(d.detail.page.id, 5)
        self.assertEqual((d.detail.turn().before, d.detail.turn().after), (3, 4))
        self.assertFalse(d._plan)

    def follow(self, d, *, one=False):
        def show(q):
            q.choice.setCurrentIndex(0)
            if one:
                q.only.click()
                q.choice.setCurrentIndex(0)
            q.trace.click()
            return q.result()

        with patch.object(ReadingDialog, "exec", show):
            d.planner.click()
            ready(d)
        self.assertTrue(d.walk.isVisible())

    def test_walk_resumes_each_scope_and_keeps_the_original_row_on_endpoints(self):
        d = self.launch()
        start = d.detail.row
        self.follow(d)
        self.assertNotEqual(d.detail.row, start)
        self.assertEqual(d.detail.page.id, 2)
        d.walk.ahead.click()
        self.assertEqual((d.walk.stop.currentIndex(), d.detail.page.id), (2, 4))
        self.assertEqual(d.detail.turn().before, 3)
        d.walk.ahead.click()
        self.assertEqual((d.detail.turn().before, d.detail.page.id), (3, 5))
        d.walk.ahead.click()
        self.assertFalse(d.walk.ahead.isEnabled())
        self.assertEqual((d.detail.row, d.detail.page.id), (start, 6))
        d.detail.version.setCurrentIndex(1)
        d.walk.show_here.click()
        self.assertEqual(d.detail.page.id, 6)
        d.walk.back.click()

        def revisit(q):
            self.assertEqual((q.list.currentRow(), q.plan.stops), (3, (0, 1, 3, 4, 5)))
            self.assertEqual(q.row, start)
            q.only.click()
            q.choice.setCurrentIndex(0)
            q.trace.click()
            return q.result()

        with patch.object(ReadingDialog, "exec", revisit):
            d.planner.click()
        self.assertEqual(d.walk.itinerary.active.stops, (0, 2, 5))
        self.assertEqual(d.walk.itinerary.group.stops, (0, 1, 3, 4, 5))
        self.assertEqual((d.detail.row, d.detail.page.id), (start, 3))
        self.assertIsNone(d.detail.place)
        d.walk.back.click()
        self.assertFalse(d.walk.back.isEnabled())
        self.assertEqual((d.detail.row, d.detail.page.id), (start, 1))
        d.walk.end.click()
        self.assertFalse(d.walk.isVisible() or d.walk.itinerary)
        self.assertEqual((d.detail.row, d.detail.page.id), (start, 1))

    def test_walk_clears_on_filter_edits_remapping_and_private_switch(self):
        d = self.launch()
        self.follow(d, one=True)
        d.index.search.setText("glass")
        self.assertIsNone(d.walk.itinerary)
        d.index.search.clear()
        self.follow(d)
        choose(d, "order")
        self.assertIsNone(d.walk.itinerary)
        choose(d, "changed")
        self.follow(d)
        d.scope.last.setCurrentIndex(3)
        self.assertFalse(d.walk.itinerary or d.walk.stop.count() or d.data)
        d.scope.demo.click()
        ready(d)
        self.follow(d)
        self.w.tabs.setCurrentIndex(1)
        self.assertFalse(d.walk.itinerary or d.isVisible())

    def test_changed_library_invalidates_active_walk_before_any_jump(self):
        d = self.launch(actual=True)
        self.follow(d)
        self.w.saved_pages.save(ReadablePage("A later edition", "New", RIDGE), private=False)
        d.walk.ahead.click()
        self.assertFalse(d.walk.itinerary or d.data or d.detail.page)
        self.assertIn("changed", d.status.text())

    def test_stale_or_private_preview_cannot_copy_or_reopen(self):
        d = self.launch(actual=True)
        q = d._plan = self.open_plan(d)
        self.w.saved_pages.save(ReadablePage("Another version", "New", RIDGE), private=False)
        with patch.object(QApplication, "clipboard") as clipboard:
            q.copy_plan()
            q.show_stop()
            self.assertFalse(d.data or q.isVisible() or q.route)
            d._plan = None
            d.scope.reload.click()
            d.scope.run.click()
            ready(d)
            p = d._plan = self.open_plan(d)
            self.w.tabs.setCurrentIndex(1)
            p.copy_plan()
            p.show_stop()
            self.assertFalse(d.isVisible() or p.isVisible() or p.route)
            clipboard.assert_not_called()

    def test_cancel_during_planning_never_opens_a_late_dialog(self):
        d = self.launch()
        entered = threading.Event()
        proceed = threading.Event()

        def held(*args, **kwargs):
            entered.set()
            proceed.wait(5)
            return plan(*args, **kwargs)

        with patch("octobrowse_ui.revision_map.plan", held), patch.object(ReadingDialog, "exec") as prompt:
            d.planner.click()
            self.assertTrue(entered.wait(5))
            d.close_button.click()
            proceed.set()
            ready(d)
            prompt.assert_not_called()
        self.assertFalse(self.w.archive_workers or d._plan)
        self.assertTrue(d.planner.isEnabled() and d.isVisible())
