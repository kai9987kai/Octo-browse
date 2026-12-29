"""A grouped inspection never removes a citation or mutates its source."""

from __future__ import annotations

import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from octobrowse.cortex.inspection import Policy, Trail
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex.tutorial import QUESTION, tutorial
from octobrowse.cortex_distinct import DistinctPlan, distinct_rank
from octobrowse.cortex_serving import analyze
from octobrowse_ui.cortex.advisor import TRIAL
from octobrowse_ui.cortex.compare import MANUAL
from octobrowse_ui.cortex.lab import ResearchLab
from octobrowse_ui.cortex.next_evidence import DISTINCT
from octobrowse_ui.cortex.two import TWO
from research.cortex.reprints import select
from tests.test_cortex_ui import Window


class DistinctTests(unittest.TestCase):
    def setUp(self):
        self.sources = tutorial("grouped")
        self.request = Request(1, self.sources, QUESTION)

    def test_matches_the_study_comparator_and_preserves_order(self):
        for order in Order:
            result = analyze(replace(self.request, order=order))
            trail = Trail()
            ordering = result.ranked
            for _ in range(4):
                plan = distinct_rank(result, trail)
                if plan.offer is None:
                    break
                self.assertEqual(result.ranked[plan.rank - 1], result.graph.rows[plan.offer.index])
                trail = trail.visit(result.graph, plan.offer.index)
            self.assertEqual(trail.visited, select(result, "distinct", True)[0])
            self.assertIs(ordering, result.ranked)
            self.assertEqual(len(ordering), 9)
            self.assertTrue(all(self.sources.resolves(r.part) for r in ordering))

    def test_no_suggestions_on_unsupported_or_invalid_analyses(self):
        result = analyze(replace(self.request, query="interplanetary rocksalt"))
        self.assertEqual(distinct_rank(result, Trail()), DistinctPlan())
        with self.assertRaises(ValueError):
            distinct_rank(analyze(self.request), Trail((999,)))

    def test_undo_returns_the_previous_suggestion_and_removed_group(self):
        result = analyze(self.request)
        two = Trail((0, 1), 2)
        group = distinct_rank(result, two)
        self.assertIsNone(group.offer)
        self.assertEqual([(m.inspected, m.other, m.rank) for m in group.grouped], [(1, 2, 3)])
        previous = distinct_rank(result, two.undo())
        self.assertEqual(previous.offer.index, 1)
        self.assertFalse(previous.grouped)

    def test_unmatched_passages_never_enter_group_picker(self):
        result = analyze(self.request)
        seen = Trail((0, 1, 3, 7), limit=10)
        plan = distinct_rank(result, seen)
        self.assertIsNone(plan.offer)
        self.assertEqual([p.other for p in plan.grouped], [2, 4])
        self.assertNotIn(8, [p.other for p in plan.grouped])

    def test_switching_policy_keeps_the_first_inspected_provenance(self):
        sources = self.sources
        extra = replace(sources.documents[1], key="second-copy")
        selection = replace(sources, documents=(*sources.documents, extra))
        result = analyze(replace(self.request, selection=selection))
        plan = distinct_rank(result, Trail((2, 1)))
        self.assertEqual(len(plan.grouped), 1)
        self.assertEqual(plan.grouped[0].inspected, 2)
        self.assertEqual(result.graph.rows[plan.grouped[0].other].part.source.key, extra.key)


class DistinctDockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["Distinct rank"])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.window = Window(Path(folder.name))
        self.lab = ResearchLab(self.window)
        self.window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.lab)
        self.lab.present()
        self.lab.lesson()
        self.addCleanup(self.close)
        self.wait()
        self.panel = self.lab.inspection
        self.lab.tabs.setCurrentWidget(self.panel)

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
        self.assertIsNotNone(self.lab.result, self.lab.status.text())

    def grouped(self):
        panel = self.panel
        panel.mode.setCurrentText(DISTINCT)
        panel.go.click()
        panel.go.click()
        self.assertEqual(panel.alternates.count(), 1)
        self.assertFalse(panel.group_bar.isHidden())

    def test_existing_modes_and_default_indices_stay_intact(self):
        panel = self.panel
        expected = [p.value for p in Policy] + [TRIAL, DISTINCT, TWO]
        self.assertEqual([panel.mode.itemText(i) for i in range(panel.mode.count())], expected)
        self.assertEqual(panel.mode.currentText(), Policy.COVERAGE.value)
        self.assertTrue(panel.group_bar.isHidden())
        self.grouped()
        self.assertEqual(panel.offer.index, 3)
        self.assertIn("#4", panel.why.text())
        panel.mode.setCurrentText(Policy.GREEDY.value)
        self.assertEqual(panel.offer.index, 2)
        self.assertTrue(panel.group_bar.isHidden())
        self.assertFalse(panel.alternates.count())

    def test_review_opens_both_sources_without_spending_a_step(self):
        self.grouped()
        panel, pair = self.panel, self.lab.compare
        trail = panel.trail
        QTest.keyClick(panel.review, Qt.Key.Key_Space)
        self.assertIs(self.lab.tabs.currentWidget(), pair)
        self.assertEqual(pair.kind.currentIndex(), MANUAL)
        self.assertEqual(pair.a.part.quote, pair.b.part.quote)
        self.assertNotEqual(pair.a.part.source.url, pair.b.part.source.url)
        self.assertEqual(trail, panel.trail)
        self.assertEqual(len(self.lab.result.ranked), 9)
        self.assertFalse(self.window.compare_panes.called)
        self.assertFalse(self.window.open_saved_pages.called)

    def test_review_stays_available_at_limit_and_undo_resets(self):
        self.panel.limit.setCurrentIndex(1)
        self.grouped()
        self.assertFalse(self.panel.go.isEnabled())
        self.assertTrue(self.panel.review.isEnabled())
        self.panel.back.click()
        self.assertFalse(self.panel.alternates.count())
        self.assertTrue(self.panel.group_bar.isHidden())
        self.assertTrue(self.panel.go.isEnabled())

    def test_review_never_overwrites_an_unfinished_annotation(self):
        self.grouped()
        panel, pair = self.panel, self.lab.compare
        panel.review.click()
        pair.manual.exchange()
        pair.entry.setText("do not lose this")
        before = pair.key()
        self.lab.tabs.setCurrentWidget(panel)
        panel.review.click()
        self.assertEqual(pair.key(), before)
        self.assertEqual(pair.entry.text(), "do not lose this")
        self.assertIn("comment", self.lab.status.text())
        pair.annotate()
        self.lab.tabs.setCurrentWidget(panel)
        panel.review.click()
        self.assertEqual(pair.notes[before], "do not lose this")
        self.assertNotEqual(pair.key(), before)

    def test_delayed_review_cannot_follow_a_new_choice(self):
        self.grouped()
        pending = []
        with patch.object(self.lab.captures, "check_all", pending.append):
            self.panel.review.click()
            self.panel.back.click()
            pending.pop()(True)
        self.assertIs(self.lab.tabs.currentWidget(), self.panel)
        self.assertIsNone(self.lab.compare.manual.a)

    def test_stale_selection_and_failed_renderer_check_are_rejected(self):
        self.grouped()
        pending = []
        with patch.object(self.lab.captures, "check_all", pending.append):
            self.panel.review.click()
            pending.pop()(False)
            self.panel.review.click()
            self.lab.changed()
            pending.pop()(True)
        self.assertIs(self.lab.tabs.currentWidget(), self.panel)
        self.assertFalse(self.panel.alternates.count())
        self.assertEqual(self.panel.distinct, DistinctPlan())

    def test_private_switch_drops_titles_and_pending_review(self):
        self.grouped()
        pending = []
        with patch.object(self.lab.captures, "check_all", pending.append):
            self.panel.review.click()
            self.window.current_browser().setProperty("private", True)
            self.lab.tab_changed()
            pending.pop()(True)
        self.assertFalse(self.lab.enabled)
        self.assertIsNone(self.lab.result)
        self.assertFalse(self.panel.alternates.count())
        self.assertIsNone(self.lab.compare.manual.a)
        self.assertIsNone(self.lab.compare.manual.b)
        self.assertEqual(self.panel.mode.currentIndex(), 0)


if __name__ == "__main__":
    unittest.main()
