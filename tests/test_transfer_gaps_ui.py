"""Gap review can only add to a current, guarded selection after explicit confirmation."""

from unittest.mock import patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from octobrowse.trail_pack import plan
from octobrowse.transfer_review import review
from octobrowse_ui.trail_exchange import ExchangeDialog
from octobrowse_ui.trail_review import ChangeDialog
from octobrowse_ui.transfer_gaps import GapDialog
from tests.test_trail_view import Frame, wait
from tests.test_trails import scan


class GapViews(Frame):
    def review(self, *, copies=None, incoming=False):
        scan = self.data.scan
        plan_data = review(scan, plan(scan).selected if copies is None else copies)
        d = GapDialog(self.w, scan, plan_data, incoming=incoming)
        d.show()
        return d

    def exchange(self):
        dialog = ExchangeDialog(self.w, example=True)
        dialog.display(self.data, plan(self.data.scan))
        dialog.show()
        return dialog

    def test_budget_range_live_counts_full_text_and_manual_additions(self):
        d = self.review()
        self.assertFalse(d.apply.isEnabled())
        self.assertEqual(d.pairs.count(), 4)
        self.assertEqual(d.copies.count(), 4)
        self.assertIn("23:15", d.text.toPlainText())
        self.assertEqual(d.limit.value(), 2)
        d.suggest.click()
        self.assertEqual(d.additions, {1, 4})
        self.assertIn("4 of 6", d.tally.text())
        self.assertIn("Both included", d.detail.text())
        self.assertFalse(d.pair.isEnabled())
        d.slider.setValue(1)
        self.assertEqual(d.limit.value(), 1)
        self.assertIn("2 of 6", d.status.text())
        self.assertEqual(d.additions, {1, 4})
        d.suggest.click()
        self.assertEqual(d.additions, {4})
        d.pair.click()
        self.assertEqual(d.additions, {1, 4})
        d.latest.click()
        self.assertEqual(d.additions, {1, 4, 5})
        d.all_pairs.click()
        self.assertEqual(d.additions, {1, 3, 4, 5})
        self.assertIn("6 of 6", d.tally.text())
        d.reset.click()
        self.assertFalse(d.additions)
        d.copies.item(0).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(d.additions, {1})
        d.apply.click()
        self.assertEqual(d.result(), d.DialogCode.Accepted)

    def test_count_chart_and_keyboard_explore_limits_without_checking_copies(self):
        d = self.review()
        chart = d.curve
        self.assertEqual(chart.columnCount(), 5)
        self.assertEqual(chart.rowCount(), 2)
        self.assertEqual(chart.currentColumn(), 2)
        self.assertAlmostEqual(chart.item(0, 2).data(Qt.ItemDataRole.UserRole), 4 / 6)
        self.assertIn("Changes", chart.item(0, 2).data(Qt.ItemDataRole.AccessibleTextRole))
        chart.setFocus()
        QTest.keyClick(chart, Qt.Key.Key_Right)
        self.assertEqual(d.limit.value(), 3)
        self.assertEqual(d.slider.value(), 3)
        self.assertFalse(d.additions)
        d.limit.setValue(1)
        self.assertEqual(chart.currentColumn(), 1)
        d.suggest.click()
        self.assertEqual(d.additions, {4})
        chart.horizontalHeader().sectionClicked.emit(4)
        self.assertEqual(d.limit.value(), 4)
        self.assertEqual(d.additions, {4})
        d.close()

    def test_chart_full_library_can_reach_the_last_budget_on_narrow_screen(self):
        history = scan(["A" if i % 2 else "B" for i in range(250)], ["A"])
        d = GapDialog(self.w, history, review(history, []), incoming=False)
        d.resize(510, 525)
        d.show()
        QTest.qWait(40)
        d.limit.setValue(250)
        self.assertEqual(d.curve.currentColumn(), 250)
        self.assertEqual(d.curve.item(0, 250).text(), "249")
        self.assertTrue(d.curve.viewport().rect().contains(d.curve.visualItemRect(d.curve.currentItem()).center()))
        self.assertFalse(d.additions)
        d.suggest.click()
        self.assertEqual(len(d.additions), 250)
        self.assertIn("249 of 249", d.tally.text())
        d.close()

    def test_chart_zero_changes_need_no_denominator(self):
        history = scan(["An early quote", "An edited quote"], ["quote"])
        d = GapDialog(self.w, history, review(history, []), incoming=False)
        self.assertEqual(d.curve.item(0, 1).text(), "0")
        self.assertIsNone(d.curve.item(0, 1).data(Qt.ItemDataRole.UserRole))
        self.assertEqual(d.curve.item(1, 1).text(), "1")
        d.close()

    def test_incoming_and_previously_complete_selections(self):
        d = self.review(copies=self.data.scan.related, incoming=True)
        self.assertFalse(d.read.isVisible() or d.suggest.isEnabled() or d.apply.isEnabled())
        self.assertFalse(d.additions)
        self.assertFalse(d.current_pair())
        d.resize(490, 490)
        QTest.qWait(25)
        self.assertEqual(d.split.orientation(), Qt.Orientation.Vertical)
        d.commit()
        self.assertFalse(d.result())
        d.reject()

    def test_compare_uses_actual_omitted_editions_without_exposing_other_sources(self):
        d = self.review()
        observed = []

        def inspect(dialog):
            observed.extend(dialog.events.pairs)
            dialog.reject()
            return 0

        with patch.object(ChangeDialog, "exec", inspect):
            d.pairs.setCurrentIndex(2)
            d.read.click()
        self.assertEqual(observed, [d.original.missing[2]])
        self.assertFalse(d.additions)
        d.close()

    def test_accept_then_undo_restores_original_selection(self):
        d = self.exchange()
        panel = d.selection
        before = panel.pair()
        self.assertIn("0 of 6", panel.gaps.text())

        def preview(dialog):
            dialog.suggest.click()
            dialog.apply.click()
            return dialog.result()

        with patch.object(GapDialog, "exec", preview):
            panel.review.click()
            wait(lambda: not d.job)
        self.assertEqual(len(panel.pair().pages), 4)
        self.assertEqual(before.library, panel.pair().library)
        self.assertTrue(panel.undo_additions.isVisible())
        panel.undo_additions.click()
        self.assertEqual(before, panel.pair())
        self.assertTrue(panel.undo_additions.isHidden())
        self.assertFalse(d.saved)
        self.assertFalse(self.w.save_settings.called)
        d.reject()

    def test_cancel_or_changed_parent_selection_never_accepts_an_old_proposal(self):
        d = self.exchange()
        panel = d.selection
        original = panel.pair()

        def cancel(dialog):
            dialog.suggest.click()
            dialog.reject()
            return 0

        with patch.object(GapDialog, "exec", cancel):
            panel.review.click()
            wait(lambda: not d.job)
        self.assertEqual(panel.pair(), original)

        def changed(dialog):
            dialog.suggest.click()
            panel.choose_latest()
            return 1

        with patch.object(GapDialog, "exec", changed):
            panel.review.click()
            wait(lambda: not d.job)
        self.assertIn("selection changed", d.status.text())
        self.assertEqual(panel.intent()[2], set(self.data.scan.latest))
        self.assertFalse(panel.undo_additions.isVisible())
        d.close()

    def test_manual_edit_clears_undo_and_card_filter_limits_proposals(self):
        d = self.exchange()
        panel = d.selection
        with self.assertRaises(ValueError):
            panel.include(frozenset({2}))
        panel.include(frozenset({1}))
        panel.pages.item(1).setCheckState(Qt.CheckState.Unchecked)
        self.assertTrue(panel.undo_additions.isHidden())
        panel.select_cards(False)
        self.assertFalse(panel.review.isEnabled())
        panel.notes.item(0).setCheckState(Qt.CheckState.Checked)
        self.assertIn("0 of 1", panel.gaps.text())
        self.assertTrue(panel.review.isEnabled())
        with self.assertRaises(ValueError):
            panel.include(frozenset({4}))
        panel.include(frozenset({0, 1}))
        self.assertIn("1 of 1", panel.gaps.text())
        d.close()

    def test_switch_to_private_disallows_completion(self):
        d = self.review()
        d.suggest.click()
        self.w.tabs.setCurrentIndex(1)
        d.commit()
        self.assertFalse(d.result())
        self.assertFalse(d.isVisible())
