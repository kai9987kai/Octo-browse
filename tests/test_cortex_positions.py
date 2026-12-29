"""Independent title, rank, citation and lifecycle checks for the read-only comparison."""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from octobrowse.cortex.budget import Budget, Cancelled
from octobrowse.cortex.feedback import Adjustment, Cue, Preferences, Rule, Vote
from octobrowse.cortex.inference import Prediction
from octobrowse.cortex.model import ModelError
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex.sources import Document, Selection
from octobrowse.cortex.tutorial import QUESTION, REPORT_A, tutorial
from octobrowse.cortex_positions import Comparison, PolicyStatus, Positions, compare
from octobrowse.cortex_serving import analyze
from octobrowse.readability import ReadablePage
from octobrowse_ui.cortex import tasks
from octobrowse_ui.cortex.lab import ResearchLab
from tests.test_cortex_ui import URL, Window

QUERY = "Harbor nesting pairs"
PREDICT = "octobrowse.cortex.inference.predict"


def prediction(rows, check):
    check()
    return Prediction(tuple((0.2, 0.5, 0.3, n / 10) for n in range(len(rows))), 0)


class PositionsTests(unittest.TestCase):
    def setUp(self):
        self.sources = tutorial("places")
        self.request = Request(21, self.sources, QUERY)
        self.result = analyze(self.request)

    def test_original_shown_and_simple_have_exact_positions_without_inference(self):
        task = Comparison(self.result)
        with patch(PREDICT) as policy:
            data = compare(task)
        policy.assert_not_called()
        self.assertEqual(task.serial, 21)
        self.assertEqual(data.shown, tuple(range(1, 10)))
        self.assertEqual(data.cortex, (1, 2, 7, 3, 4, 5, 6, 8, 9))
        self.assertEqual(data.pico, ())
        self.assertEqual(data.status, PolicyStatus.OPTIONAL)
        self.assertNotIn(QUERY, repr(task) + repr(data))
        self.assertNotIn("https", repr(task) + repr(data))

    def test_every_order_matches_a_full_analysis_with_and_without_adjustments(self):
        pref = Preferences().update(Cue.DATE, Vote.HELPFUL, 0)
        with patch(PREDICT, side_effect=prediction):
            static = {o: analyze(replace(self.request, order=o)).ranked for o in Order}
            for method in Order:
                for rule in Rule:
                    response = analyze(replace(self.request, order=method, adjustment=Adjustment(pref, rule)))
                    data = compare(Comparison(response, True))
                    self.assertEqual(data.status, PolicyStatus.READY)
                    for i, row in enumerate(response.original):
                        self.assertIs(response.ranked[data.shown[i] - 1], row)
                        self.assertEqual(static[Order.SIMPLE][data.cortex[i] - 1], row)
                        self.assertEqual(static[Order.PICO][data.pico[i] - 1], row)

    def test_existing_policy_scores_are_reused_and_no_passages_recollected(self):
        with patch(PREDICT, side_effect=prediction):
            result = analyze(replace(self.request, order=Order.PICO))
        with (patch(PREDICT) as policy, patch("octobrowse.cortex_serving.prepare") as prepare,
              patch("octobrowse.cortex_serving.collect") as collect):
            for allowed in (False, True):
                data = compare(Comparison(result, allowed))
                self.assertEqual(data.pico, data.shown)
        for fn in (policy, prepare, collect):
            fn.assert_not_called()

    def test_declined_request_never_runs_the_model_even_with_consent(self):
        response = analyze(replace(self.request, query="xylophone stardust observatory"))
        self.assertTrue(response.insufficient)
        with patch(PREDICT) as policy:
            data = compare(Comparison(response, True))
        policy.assert_not_called()
        self.assertEqual(data.status, PolicyStatus.DECLINED)
        self.assertFalse(data.pico)

    def test_unavailable_or_invalid_policy_never_shows_fallback_as_model_ranks(self):
        for error in (OSError, ImportError, ModelError):
            with patch(PREDICT, side_effect=error):
                data = compare(Comparison(self.result, True))
                self.assertFalse(data.pico)
                self.assertEqual(data.status, PolicyStatus.UNAVAILABLE)
                result = analyze(replace(self.request, order=Order.PICO))
                self.assertEqual(compare(Comparison(result)).status, PolicyStatus.UNAVAILABLE)
                self.assertEqual(compare(Comparison(result)).shown, data.cortex)

    def test_rejects_foreign_passages_malformed_permutations_and_changed_selection(self):
        result = self.result
        rows = result.original
        empty = replace(self.request, selection=Selection(self.sources.owner))
        for invalid in (replace(result, request=empty), replace(result, original=rows[::-1]),
                        replace(result, ranked=rows[:-1]), replace(result, ranked=rows[1:] + rows[-1:]),
                        replace(result, ranked=(replace(rows[0]),) + rows[1:]),
                        replace(result, scores=(1.0,)), replace(result, insufficient=True)):
            with self.assertRaises(ValueError):
                compare(Comparison(invalid))
        with self.assertRaises(ValueError):
            Comparison(result, 1)

    def test_rank_vectors_are_bounded_permutations_and_backend_status_is_consistent(self):
        for invalid in ((), (0,), (True,), (1, 1), (1, 3), (1, 2, 3), [1, 2]):
            with self.assertRaises(ValueError):
                Positions((2, 1), invalid, (), PolicyStatus.OPTIONAL)
        for args in (((1,), (1,), (), PolicyStatus.READY), ((1,), (1,), (1,), PolicyStatus.DECLINED),
                     ((1,), (1,), [], PolicyStatus.DECLINED), ((), (), (), PolicyStatus.OPTIONAL)):
            with self.assertRaises(ValueError):
                Positions(*args)
        large = tuple(range(1, 66))
        with self.assertRaises(ValueError):
            Positions(large, large, (), PolicyStatus.OPTIONAL)

    def test_duplicate_wording_uses_original_observation_and_stable_tie_order(self):
        original = self.result.original
        self.assertEqual(original[3].part.quote, original[4].part.quote)
        self.assertNotEqual(original[3].part.identifier, original[4].part.identifier)
        data = compare(Comparison(self.result))
        self.assertEqual(data.cortex[3:5], (3, 4))

    def test_cancellation_at_dispatch_validation_and_completion(self):
        with self.assertRaises(Cancelled):
            compare(Comparison(self.result), Budget.start(0).check)
        for limit in (3, len(self.result.original) + 2):
            calls = []

            def check(calls=calls, limit=limit):
                calls.append(None)
                if len(calls) >= limit:
                    raise Cancelled

            with self.assertRaises(Cancelled):
                compare(Comparison(self.result), check)
            self.assertEqual(len(calls), limit)



class CompareRankingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["Local position checks"])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.window = Window(Path(folder.name))
        self.lab = ResearchLab(self.window)
        self.window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.lab)
        self.addCleanup(self.close)
        self.lab.present()
        self.lab.enable()
        self.lab.selection = tutorial(self.lab.selection.owner)
        self.lab.explore.sync()
        self.tab = self.window.current_browser()
        self.ask()

    def close(self):
        self.window.shutting_down = True
        self.lab.shutdown()
        if self.lab.queue.active:
            self.assertTrue(self.lab.queue.active.wait(5000))
        self.window.saved_pages.close()
        self.window.close()
        self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def wait(self):
        deadline = time.monotonic() + 8
        while self.lab.queue.active and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertIsNone(self.lab.queue.active)

    def ask(self, question=QUERY):
        self.lab.explore.query.setText(question)
        self.lab.search()
        self.wait()

    def open(self):
        self.lab.explore.rankings.click()
        view = self.lab.rankings
        self.assertIsNotNone(view)
        self.wait()
        return view

    def live(self):
        lab = self.lab
        lab.selection = Selection(lab.selection.owner)
        lab.capture()
        binding = lab.captures.pending
        self.tab.resolve({"tag": binding.tag, "text": REPORT_A, "clipped": False})
        self.ask(QUESTION)
        self.tab.resolve(True)
        self.assertIsNotNone(lab.result)

    def test_async_explicit_policy_and_keyboard_return_keep_the_same_citation(self):
        workers = []
        original = self.lab.result

        def run(*args):
            workers.append(threading.get_ident())
            return compare(*args)

        with patch.object(tasks, "compare", side_effect=run), patch(PREDICT, side_effect=prediction) as model:
            view = self.open()
            self.assertEqual(view.positions.status, PolicyStatus.OPTIONAL)
            self.assertFalse(model.called)
            self.assertIsNone(self.lab.learning.receipt)
            self.lab.compare_rankings()
            self.assertIs(self.lab.rankings, view)
            view.table.setCurrentCell(6, 0)
            index = view.selected()
            self.assertEqual(index, 2)
            QTest.keyClick(view.policy, Qt.Key.Key_Space)
            self.wait()
            model.assert_called_once()
            self.assertEqual(view.positions.status, PolicyStatus.READY)
            self.assertEqual(view.method.currentText(), "PICO")
            self.assertEqual(view.selected(), index)
            self.assertEqual(view.quote.toPlainText(), original.original[index].part.quote)
            QTest.keyClick(view.show_row, Qt.Key.Key_Space)
        self.assertEqual(len(workers), 2)
        self.assertNotIn(threading.get_ident(), workers)
        self.assertIsNone(self.lab.rankings)
        self.assertIs(self.lab.result, original)
        self.assertIs(self.lab.current(), original.original[index])
        self.assertTrue(self.lab.explore.rankings.isEnabled())

    def test_selected_position_survives_sort_and_only_moves_filter(self):
        view = self.open()
        view.table.setCurrentCell(6, 0)
        view.moved.click()
        self.assertEqual(view.indices, (3, 4, 5, 6, 2))
        self.assertIn("4 up", view.summary.text())
        self.assertIn("Cortex #7", view.detail.text())
        self.assertEqual(view.selected(), 2)
        view.method.setCurrentText("Shown")
        self.assertFalse(view.indices)
        self.assertFalse(view.show_row.isEnabled())
        self.assertFalse(view.quote.toPlainText())
        self.assertIn("No passages moved", view.detail.text())
        view.moved.click()
        self.assertEqual(view.indices, tuple(range(9)))
        self.assertTrue(view.show_row.isEnabled())

    def test_unavailable_comparison_retains_the_static_table_and_shown_order(self):
        result = self.lab.result
        view = self.open()
        with patch(PREDICT, side_effect=OSError("private text")):
            view.policy.click()
            self.wait()
        self.assertEqual(view.positions.status, PolicyStatus.UNAVAILABLE)
        self.assertEqual(view.method.count(), 2)
        self.assertFalse(view.policy.isVisible())
        self.assertNotIn("private text", view.status.text())
        self.assertIn("fallback", view.status.text())
        self.assertIs(self.lab.result, result)
        self.assertEqual(view.table.item(0, 3).text(), "—")

    def test_insufficient_match_does_not_offer_inference(self):
        self.ask("supernova iceberg")
        view = self.open()
        self.assertEqual(view.positions.status, PolicyStatus.DECLINED)
        self.assertTrue(view.policy.isHidden())
        self.assertIn("Insufficient evidence", view.status.text())

    def test_escape_discards_position_data_without_changing_original_selection_or_votes(self):
        lab = self.lab
        lab.learning.opt_in.click()
        lab.explore.hits.setCurrentRow(4)
        view = self.open()
        view.table.setCurrentCell(7, 0)
        QTest.keyClick(view, Qt.Key.Key_Escape)
        self.assertIsNone(lab.rankings)
        self.assertFalse(view.positions)
        self.assertFalse(view.indices)
        self.assertFalse(view.question.text())
        self.assertFalse(view.quote.toPlainText())
        self.assertEqual(view.table.rowCount(), 0)
        self.assertEqual(lab.explore.hits.currentRow(), 4)
        self.assertFalse(lab.learning.ledger.entries)
        self.assertFalse(lab.learning.receipt)

    def test_question_change_expires_open_comparison(self):
        view = self.open()
        self.lab.explore.query.setText("a new question")
        self.assertIsNone(self.lab.rankings)
        self.assertIsNone(self.lab.result)
        self.assertFalse(self.lab.explore.rankings.isEnabled())
        self.assertFalse(view.indices)
        self.assertFalse(view.caption.text())

    def test_private_switch_cancels_inflight_check_and_ignores_its_late_result(self):
        lab = self.lab
        hold, entered = threading.Event(), threading.Event()

        def delayed(request, check):
            entered.set()
            self.assertTrue(hold.wait(4))
            return compare(request, check)

        with patch.object(tasks, "compare", side_effect=delayed):
            try:
                lab.compare_rankings()
                view = lab.rankings
                self.assertTrue(entered.wait(2))
                old = view.pending
                self.tab.setProperty("private", True)
                lab.tab_changed()
                self.assertIsNone(lab.rankings)
                self.assertIsNone(view.pending)
                self.assertFalse(lab.enabled)
                self.assertFalse(lab.selection.documents)
                lab.received(old, compare(old), "")
                self.assertIsNone(lab.result)
            finally:
                hold.set()
                self.wait()

    def test_previous_window_callback_cannot_replace_new_dialog(self):
        lab = self.lab
        self.live()
        first = self.open()
        self.assertIsNotNone(first.pending)
        first.reject()
        second = self.open()
        self.tab.resolve(True)
        self.assertFalse(second.positions)
        self.assertTrue(second.pending)
        self.tab.resolve(True)
        self.assertIsNotNone(second.positions)
        self.assertIs(lab.rankings, second)

    def test_changed_live_article_is_checked_before_display_and_before_reveal(self):
        self.live()
        view = self.open()
        self.assertFalse(view.positions)
        self.tab.resolve(True)
        self.assertTrue(view.positions)
        view.show_row.click()
        self.tab.resolve(False)
        self.assertIsNone(self.lab.rankings)
        self.assertIsNone(self.lab.result)
        self.assertFalse(self.lab.selection.documents)

    def test_saved_source_deleted_during_live_check_cannot_be_shown(self):
        self.live()
        lab = self.lab
        item, _ = self.window.saved_pages.save(ReadablePage(REPORT_A, "Report", URL), private=False, now=1)
        lab.add(Document.saved(lab.selection.owner, item, 10))
        self.ask(QUESTION)
        self.tab.resolve(True)
        view = self.open()
        self.assertTrue(view.pending)
        self.window.saved_pages.delete(item.id)
        self.tab.resolve(True)
        self.assertFalse(view.positions)
        self.assertIsNone(lab.rankings)
        self.assertIsNone(lab.result)
        self.assertEqual(len(lab.selection.documents), 1)

    def test_worker_failure_is_controlled_and_allows_another_comparison(self):
        current = self.lab.result
        with patch.object(tasks, "compare", side_effect=RuntimeError("do not display this")):
            self.open()
        self.assertIsNone(self.lab.rankings)
        self.assertIs(self.lab.result, current)
        self.assertIn("stopped", self.lab.status.text())
        self.assertNotIn("do not display", self.lab.status.text())
        self.assertTrue(self.open().positions)
