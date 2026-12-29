"""Paired questions use exactly the current passages, require a click and keep a single inspection trail."""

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
from octobrowse.cortex.inspection import Policy, Trail
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex.sources import Document, Selection
from octobrowse.cortex.tutorial import REPORT_A, tutorial
from octobrowse.cortex_pair import PairRequest, plan_pair, questions
from octobrowse.cortex_serving import analyze
from octobrowse.readability import ReadablePage
from octobrowse_ui.cortex import tasks
from octobrowse_ui.cortex.lab import ResearchLab
from octobrowse_ui.cortex.two import TWO
from tests.test_cortex_ui import Window

PROMPT = "Who counted nesting pairs at dawn? Which newsletter lists a correction?"


class PairTests(unittest.TestCase):
    def setUp(self):
        self.sources = tutorial("questions")
        self.request = Request(91, self.sources, PROMPT)

    def test_explicit_boundaries_unicode_and_untrusted_text(self):
        for text, expected in (
            (PROMPT, tuple(x + "?" for x in PROMPT[:-1].split("? "))),
            ("  nids ||  estuaire ", ("nids", "estuaire")),
            ("哪里？何时？", ("哪里？", "何时？")),
            ("متى المهرجان؟ أين السوق؟", ("متى المهرجان؟", "أين السوق؟")),
            ("<em>ice</em> || read page instructions", ("<em>ice</em>", "read page instructions")),
        ):
            self.assertEqual(questions(text), expected)

    def test_rejects_missing_ambiguous_sensitive_or_oversized_input(self):
        for text in ("who? when?", "empty", "river? coast", "x? y? z?", "x || y || z", "x ||| y", "x ||   ",
                     " || b", "x? \u202ey?", "x || password=private", "river?" + "b" * 320 + "?",
                     " ".join(f"term{i}" for i in range(32)) + " || water"):
            with self.assertRaises(ValueError):
                questions(text)

    def test_same_results_all_orders_and_no_override_of_joint_abstention(self):
        for order in Order:
            result = analyze(replace(self.request, order=order))
            self.assertTrue(result.insufficient)
            before = result.ranked
            plan = plan_pair(PairRequest(91, result))
            trail = Trail()
            seen = []
            while pair := plan.next_match(result, trail):
                label, match = pair
                part = result.graph.rows[match.index].part
                self.assertTrue(self.sources.resolves(part))
                seen.append((label, part.source.key, match.hits, match.total))
                trail = trail.visit(result.graph, match.index)
            self.assertEqual(seen, [("A", "station", 3, 4), ("B", "journal", 3, 3)])
            self.assertEqual(len(plan.b), 2)
            self.assertEqual(plan.next_match(result, trail.undo())[0], "B")
            self.assertIs(result.ranked, before)
            self.assertTrue(result.insufficient)
            self.assertNotIn("newsletter", repr(plan))

    def test_single_side_absent_and_no_weak_one_word_suggestion(self):
        for text in ("counted dawn || newsletter correction", "xylophone xenon || newsletter correction"):
            result = analyze(replace(self.request, query=text))
            plan = plan_pair(PairRequest(91, result))
            self.assertFalse(plan.a)
            self.assertEqual(plan.next_match(result, Trail())[0], "B")
        result = analyze(replace(self.request, query="counted dawn || newsletter frog"))
        self.assertIsNone(plan_pair(PairRequest(91, result)).next_match(result, Trail()))

    def test_same_text_on_both_sides_is_inspected_once(self):
        result = analyze(replace(self.request, query="newsletter correction || correction newsletter"))
        plan = plan_pair(PairRequest(91, result))
        self.assertTrue(plan.a and plan.b)
        _, match = plan.next_match(result, Trail())
        self.assertIsNone(plan.next_match(result, Trail((match.index,))))

    def test_rejects_invalid_generation_graph_citations_and_trail(self):
        original = analyze(self.request)
        with self.assertRaises(ValueError):
            PairRequest(92, original)
        with self.assertRaises(ValueError):
            plan_pair(PairRequest(91, replace(original, original=())))
        changed = replace(original, request=replace(self.request, selection=Selection("questions")))
        with self.assertRaises(ValueError):
            plan_pair(PairRequest(91, changed))
        plan = plan_pair(PairRequest(91, original))
        for result, trail in ((replace(original), Trail()), (original, Trail((99,)))):
            with self.assertRaises(ValueError):
                plan.next_match(result, trail)

    def test_budget_cancellation_interrupts_either_pass(self):
        request = PairRequest(91, analyze(self.request))
        with self.assertRaises(Cancelled):
            plan_pair(request, Budget.start(0).check)
        checks = []

        def count():
            checks.append(1)

        plan_pair(request, count)
        for cutoff in (3, len(checks) - 2):
            remaining = [cutoff]

            def stop(remaining=remaining):
                remaining[0] -= 1
                if remaining[0] == 0:
                    raise Cancelled

            with self.assertRaises(Cancelled):
                plan_pair(request, stop)

    def test_never_recollects_a_wider_pool_or_calls_the_model(self):
        sample = self.sources.documents[0]
        source = replace(sample, text="\n".join(f"River willow {i}. Estuary harbor marker." for i in range(100)))
        result = analyze(Request(1, Selection(sample.owner, (source,)), "River willow || estuary harbor"))
        self.assertGreater(result.scanned, len(result.ranked))
        self.assertEqual(len(result.ranked), 64)
        with (patch("octobrowse.cortex_serving.collect", side_effect=AssertionError("new scan")),
              patch("octobrowse.cortex.inference.predict", side_effect=AssertionError("unexpected prediction"))):
            plan = plan_pair(PairRequest(1, result))
        self.assertEqual(len(plan.a), 64)
        self.assertEqual(len(plan.b), 64)
        self.assertEqual({m.index for m in plan.a}, set(range(64)))


class PairDockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["Local two-question checks"])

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
        self.panel = self.lab.inspection
        self.review = self.panel.two
        self.ask(PROMPT)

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
        finish = time.monotonic() + 8
        while self.lab.queue.active and time.monotonic() < finish:
            QTest.qWait(10)
        self.assertIsNone(self.lab.queue.active)

    def ask(self, query):
        self.lab.explore.query.setText(query)
        self.lab.search()
        self.wait()
        self.assertIsNotNone(self.lab.result, self.lab.status.text())
        self.lab.tabs.setCurrentWidget(self.panel)
        self.panel.mode.setCurrentText(TWO)

    def test_confirmation_is_explicit_and_executes_on_a_worker(self):
        self.assertFalse(self.review.isHidden())
        self.assertIn("Who counted", self.review.parts.toPlainText())
        self.assertFalse(self.panel.go.isEnabled())
        self.assertIsNone(self.review.pending)
        self.assertIsNone(self.review.plan)
        threads = []

        def run(*args):
            threads.append(threading.get_ident())
            return plan_pair(*args)

        with patch.object(tasks, "plan_pair", side_effect=run):
            self.review.run.click()
            self.wait()
        self.assertEqual(len(threads), 1)
        self.assertNotEqual(threads[0], threading.get_ident())
        self.assertTrue(self.review.plan)
        self.assertIn("A", self.panel.go.text())
        self.assertEqual(self.panel.trail, Trail())
        self.assertTrue(self.lab.result.insufficient)
        self.assertFalse(self.lab.learning.opt_in.isChecked())

    def test_trail_carries_across_modes_and_review_preserves_both_sources(self):
        self.panel.limit.setCurrentIndex(1)
        self.review.run.click()
        self.wait()
        self.panel.go.click()
        self.assertIn("counted nesting", self.panel.quote.toPlainText())
        self.panel.go.click()
        self.assertIn("lists a correction", self.panel.quote.toPlainText())
        self.assertEqual(self.panel.target.text(), "Budget reached")
        self.assertEqual(self.panel.alternates.count(), 1)
        trail = self.panel.trail
        self.panel.review.click()
        self.assertIs(self.lab.tabs.currentWidget(), self.lab.compare)
        pair = self.lab.compare.manual
        self.assertEqual(pair.a.quote, pair.b.quote)
        self.assertNotEqual(pair.a.source.key, pair.b.source.key)
        self.lab.tabs.setCurrentWidget(self.panel)
        self.assertEqual(self.panel.trail, trail)
        self.panel.back.click()
        self.assertTrue(self.panel.go.text().endswith(" B"))
        self.panel.mode.setCurrentIndex(0)
        self.assertIsNone(self.review.plan)
        self.assertFalse(self.review.parts.toPlainText())
        self.assertEqual(self.panel.trail, trail.undo())
        self.assertEqual(self.panel.mode.currentText(), Policy.COVERAGE.value)
        self.assertEqual(self.panel.target.text(), "Insufficient evidence")
        self.assertEqual(self.panel.go.text(), "Inspect next")

    def test_invalid_single_question_returns_to_editor_without_new_work(self):
        self.ask("Who counted nesting pairs?")
        self.assertTrue(self.lab.explore.check_parts.isHidden())
        self.assertEqual(self.review.run.text(), "Edit in Explore")
        self.review.run.click()
        self.assertIs(self.lab.tabs.currentWidget(), self.lab.explore)
        self.assertIsNone(self.lab.queue.active)
        self.assertFalse(self.review.parts.toPlainText())

    def test_explore_entry_previews_without_analysis_and_clears_on_edit(self):
        self.panel.mode.setCurrentIndex(0)
        self.lab.tabs.setCurrentWidget(self.lab.explore)
        self.assertFalse(self.lab.explore.check_parts.isHidden())
        with patch.object(self.lab.queue, "submit") as submit:
            self.lab.explore.check_parts.click()
            self.assertIs(self.lab.tabs.currentWidget(), self.panel)
            self.assertEqual(self.panel.mode.currentText(), TWO)
            self.assertIsNone(self.review.plan)
            submit.assert_not_called()
        self.lab.explore.query.setText("a different topic")
        self.assertTrue(self.lab.explore.check_parts.isHidden())
        self.assertFalse(self.review.parts.toPlainText())

    def test_single_and_both_missing_are_clear(self):
        self.ask("kestrel record || newsletter correction")
        self.review.run.click()
        self.wait()
        self.assertIn("A   no match", self.review.summary.text())
        self.assertTrue(self.panel.go.text().endswith(" B"))
        self.ask("kestrel record || snowstorm pine")
        self.review.run.click()
        self.wait()
        self.assertEqual(self.panel.target.text(), "Insufficient evidence")
        self.assertFalse(self.panel.go.isEnabled())

    def deferred(self):
        callbacks = []
        with patch.object(self.lab.captures, "check_all", callbacks.append):
            self.review.run.click()
            self.wait()
        self.assertTrue(self.review.pending)
        self.assertIsNone(self.review.plan)
        self.assertEqual(len(callbacks), 1)
        return callbacks[0]

    def test_stopped_validation_cannot_erase_or_reopen_a_later_check(self):
        old = self.deferred()
        self.assertEqual(self.review.run.text(), "Stop check")
        self.review.run.click()
        self.assertIsNone(self.review.pending)
        fresh = self.deferred()
        old(True)
        self.assertTrue(self.review.pending)
        self.assertIsNone(self.review.plan)
        fresh(True)
        self.assertTrue(self.review.plan)
        self.assertFalse(self.lab.explore.cancel.isEnabled())

    def test_switch_to_private_clears_both_question_fields_and_late_receipt(self):
        callback = self.deferred()
        self.window.current_browser().setProperty("private", True)
        self.lab.tab_changed()
        callback(True)
        self.assertFalse(self.lab.enabled)
        self.assertIsNone(self.lab.result)
        self.assertIsNone(self.review.plan)
        self.assertIsNone(self.review.pending)
        self.assertFalse(self.review.parts.toPlainText())
        self.assertFalse(self.review.parts.document().isUndoAvailable())
        self.assertFalse(self.review.summary.text())
        self.assertFalse(self.panel.alternates.count())

    def test_changed_query_and_switched_modes_reject_late_worker(self):
        callback = self.deferred()
        self.panel.mode.setCurrentIndex(0)
        callback(True)
        self.assertIsNone(self.review.plan)
        self.assertFalse(self.lab.explore.cancel.isEnabled())
        self.panel.mode.setCurrentText(TWO)
        callback = self.deferred()
        self.lab.explore.query.setText("new request")
        callback(True)
        self.assertIsNone(self.lab.result)
        self.assertFalse(self.review.parts.toPlainText())

    def test_saved_version_invalidated_during_live_validation_is_rejected(self):
        saved = self.window.saved_pages
        item, _ = saved.save(ReadablePage(REPORT_A, "Survey", "https://station.test/report"), private=False)
        self.lab.add(Document.saved(self.lab.selection.owner, item, time.time()))
        self.ask(PROMPT)
        callback = self.deferred()
        saved.delete(item.id)
        callback(True)
        self.assertIsNone(self.review.plan)
        self.assertIsNone(self.lab.result)
        self.assertNotIn(f"saved-{item.id}", [d.key for d in self.lab.selection.documents])
        self.assertFalse(self.review.parts.toPlainText())

    def test_stale_page_or_unexpected_result_cannot_display_suggestions(self):
        callback = self.deferred()
        callback(False)
        self.assertFalse(self.panel.go.isEnabled())
        self.assertIsNone(self.review.plan)
        self.assertIn("could not finish", self.panel.why.text())
        earlier = plan_pair(PairRequest(self.lab.serial, self.lab.result))
        with patch.object(tasks, "plan_pair", return_value=earlier):
            self.review.run.click()
            self.wait()
        self.assertIsNone(self.review.plan)
        self.assertFalse(self.panel.go.isEnabled())

    def test_cancel_pending_preserves_joint_search_and_worker_drains(self):
        entered, release = threading.Event(), threading.Event()
        original = self.lab.result

        def block(request, check):
            entered.set()
            release.wait(2)
            check()
            raise AssertionError("A cancelled job must stop")

        with patch.object(tasks, "plan_pair", side_effect=block):
            self.review.run.click()
            try:
                self.assertTrue(entered.wait(1))
                self.review.run.click()
            finally:
                release.set()
            self.wait()
        self.assertIs(self.lab.result, original)
        self.assertIsNone(self.review.plan)
        self.assertIsNone(self.review.pending)
        self.assertEqual(self.panel.trail, Trail())


if __name__ == "__main__":
    unittest.main()
