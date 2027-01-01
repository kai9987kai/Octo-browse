"""Real coordinated choices, keyboard access, staging, cancellation and source lifetime."""

from unittest.mock import patch

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from octobrowse.readability import ReadablePage
from octobrowse.reading_plan import plan
from octobrowse.ridge_lesson import GLASS, RIDGE, TURN, guides
from octobrowse_ui.reading_plan import ReadingDialog
from octobrowse_ui.reading_routes import RoutesDialog
from octobrowse_ui.revision_map import RevisionDialog
from tests.test_revision_ui import ready
from tests.test_trail_view import Frame


def show(dialog):
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    return dialog


class ReadingRoutesUiTests(Frame):
    def load_plan(self, versions=None):
        if versions is not None:
            for i, words in enumerate(versions):
                self.w.saved_pages.save(ReadablePage("Fixed\n\n" + "\n\n".join(words), "Title", RIDGE),
                                        private=False, now=1_700_000_000 + i)
        d = show(RevisionDialog(self.w))
        d.scope.run.click()
        ready(d)
        group = plan(d.data, d.index.model.ids)
        single = plan(d.data, (d.detail.row,))
        q = d._plan = show(ReadingDialog(d, group, single))
        return d, q

    def apply_choices(self, q, visits, *, cancel=False):
        def edit(dialog):
            show(dialog)
            for v in visits:
                dialog.list.setCurrentRow(v)
                dialog.toggle.click()
            (dialog.close_button if cancel else dialog.apply).click()
            return dialog.result()

        with patch.object(RoutesDialog, "exec", edit):
            q.include.click()

    def test_space_pointer_undo_and_independent_preview(self):
        d, q = self.load_plan(("", "A", "AB", "BC", "C", ""))
        start = q.plan
        r = show(RoutesDialog(q, 2))
        self.assertEqual(r.choices.total, 3)
        self.assertFalse(r.apply.isEnabled() or r.clear.isEnabled() or r.undo.isEnabled())
        self.assertIn("Some shortest", r.list.item(1).data(Qt.ItemDataRole.AccessibleTextRole))
        x = round(r.chart.position(1))
        QTest.mouseClick(r.chart, Qt.MouseButton.LeftButton, pos=QPoint(x, 67))
        self.assertEqual(r.list.currentRow(), 1)
        self.assertEqual(r.choices.preview, start)
        QTest.keyClick(r.list, Qt.Key.Key_Space)
        self.assertEqual(r.choices.preview.stops, (0, 1, 3, 5))
        self.assertIn("v2, v4", r.preview.toPlainText())
        self.assertIn("v3, v5", r.chart.accessibleDescription())
        r.list.setCurrentRow(4)
        self.assertIn("one visit", r.hint.text())
        r.list.itemActivated.emit(r.list.item(4))
        self.assertEqual(len(r.choices.preview.stops), 5)
        self.assertEqual(r.choices.total, 2)
        self.assertTrue(r.undo.isEnabled() and r.apply.isEnabled() and r.clear.isEnabled())
        r.clear.click()
        self.assertEqual(r.choices.preview, start)
        r.undo.click()
        self.assertEqual(r.choices.preview.included, (1, 4))
        r.undo.click()
        self.assertEqual(r.choices.preview.included, (1,))
        self.assertEqual(r.list.currentRow(), 4)
        self.assertFalse(r.chart.grab().isNull())
        r.close_button.click()
        self.assertIs(q.plan, start)
        self.assertIsNone(d.walk.itinerary)

    def test_included_save_keeps_its_position_and_original_row(self):
        d, q = self.load_plan(("", "A", "AB", "BC", "C", ""))
        original = q.plan
        self.apply_choices(q, (1,), cancel=True)
        self.assertIs(q.plan, original)
        self.apply_choices(q, (1,))
        self.assertEqual(q.plan.stops, (0, 1, 3, 5))
        self.assertEqual(q.list.currentRow(), 1)
        self.assertTrue(q.restore.isEnabled())
        self.assertFalse(q.choice.isEnabled())
        self.assertIn("Requested", q.list.currentItem().text())
        self.assertIn("You included", q.reason.text())
        self.assertEqual(q.selection().target(1), (q.row, 1, None))
        selected = q.selection()
        d.walk.begin(selected, 1)
        self.assertIn("included", d.walk.stop.currentText())
        q.only.click()
        self.assertFalse(q.plan.included)
        q.only.click()
        self.assertEqual(q.selection(), selected)
        q.restore.click()
        self.assertEqual(q.plan, original)
        self.assertFalse(q.restore.isEnabled())
        q.resume(selected, 1)
        self.assertEqual(q.plan.included, (1,))
        with patch.object(QApplication, "clipboard") as cb:
            q.copy.click()
            copied = cb.return_value.setText.call_args.args[0]
        self.assertEqual(copied, q.plan.text())
        self.assertNotIn(RIDGE, copied)

    def test_same_stops_can_have_different_requests_and_a_preserved_reversal(self):
        d, q = self.load_plan()
        self.assertIn(GLASS, d.detail.quote.toPlainText())
        original = q.plan
        self.apply_choices(q, (4,))
        self.assertEqual(original.stops, q.plan.stops)
        self.assertEqual(q.plan.included, (4,))
        self.assertTrue(q.restore.isEnabled())
        self.assertIn(TURN, q.quote.toPlainText())
        self.assertEqual(q.selection().target(q.list.currentRow())[1:], (4, 3))
        q.restore.click()
        self.assertFalse(q.plan.included)

    def test_focus_endpoints_and_bounded_local_undo(self):
        d, q = self.load_plan()
        r = show(RoutesDialog(q, 0))
        self.assertFalse(r.toggle.isEnabled())
        QTest.keyClick(r.list, Qt.Key.Key_Space)
        self.assertFalse(r.choices.preview.included or r.undo_stack)
        r.list.setCurrentRow(2)
        for _ in range(13):
            r.toggle.click()
        self.assertEqual(len(r.undo_stack), len(guides()))
        self.assertEqual(r.choices.preview.included, (2,))
        self.assertEqual(q.plan.included, ())
        r.list.setCurrentRow(5)
        self.assertFalse(r.toggle.isEnabled())
        r.reject()

    def test_invalidation_on_change_and_on_private_switch(self):
        d, q = self.load_plan(("", "A", "AB", "BC", "C", ""))
        r = show(RoutesDialog(q, 1))
        q.finished.connect(r.reject)
        r.toggle.click()
        self.w.saved_pages.save(ReadablePage("Later", "Title", RIDGE), private=False)
        r.apply.click()
        self.assertFalse(d.data or r.isVisible() or q.isVisible() or q.plan.included)
        self.assertIn("changed", d.status.text())
        d.scope.reload.click()
        d.scope.run.click()
        ready(d)
        q = d._plan = show(ReadingDialog(d, plan(d.data, d.index.model.ids), plan(d.data, (d.detail.row,))))
        r = show(RoutesDialog(q, 1))
        r.toggle.click()
        self.w.tabs.setCurrentIndex(1)
        r.confirm()
        self.assertFalse(d.isVisible() or q.isVisible() or r.isVisible() or q.plan.included)

    def test_two_saves_need_no_extra_choice(self):
        _, q = self.load_plan(("A", "B"))
        self.assertEqual(q.plan.stops, (0, 1))
        self.assertFalse(q.include.isEnabled())
