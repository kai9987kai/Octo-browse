"""Desktop path must agree with the archived ranking implementation."""

from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import patch

from octobrowse import ai_context, cortex_serving
from octobrowse.cortex import features, ranking
from octobrowse.cortex.budget import MAX_SCAN, Cancelled
from octobrowse.cortex.feedback import Adjustment, Cue, Preferences, Rule, Vote
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex.sources import collect
from octobrowse.cortex.tutorial import QUESTION, tutorial
from octobrowse_ui.cortex import tasks
from research.cortex import serving
from research.cortex.serving_checks import tokenizer_check


class DesktopRankTests(unittest.TestCase):
    def setUp(self):
        self.selection = tutorial("desktop")
        self.request = Request(1, self.selection, QUESTION)

    def test_generated_body_matches_the_locked_implementation(self):
        serving.check()
        self.assertIs(tasks.analyze, cortex_serving.analyze)
        self.assertIsNot(tasks.analyze, ranking.analyze)
        self.assertIs(ranking.prepare, features.prepare)
        self.assertIs(features.lexical_relevance_score, ai_context.lexical_relevance_score)

    def test_token_boundaries_across_ascii_pairs_and_unicode_blocks(self):
        self.assertEqual(tokenizer_check(), 22674)

    def test_apostrophes_phrases_and_unicode_offsets(self):
        doc = self.selection.documents[0]
        title = "Málaga 海岸 ＴＥＡＭ"
        phrase = "L’équipe’s entry"
        passage = "🌊 " + phrase + " includes 37.5% of the tide."
        source = replace(doc, text="Section one\n\n" + passage, title=title)
        selection = replace(self.selection, documents=(source,))
        request = Request(2, selection, '"L’équipe’s entry" 海岸', Order.SIMPLE)
        result = tasks.analyze(request)
        self.assertEqual(result, ranking.analyze(request))
        best = result.ranked[0].part
        self.assertEqual(best.quote, passage)
        self.assertEqual(source.text[best.start:best.end], passage)
        self.assertTrue(selection.resolves(best))

    def test_equal_score_scan_limit_preserves_stable_input_order(self):
        doc = replace(self.selection.documents[0], text="shoreline count\n" * (MAX_SCAN + 1))
        selection = replace(self.selection, documents=(doc,))
        request = Request(3, selection, "shoreline")
        result = tasks.analyze(request)
        self.assertEqual(result, ranking.analyze(request))
        self.assertEqual(result.scanned, MAX_SCAN)
        self.assertTrue(result.clipped)
        self.assertEqual([r.part.start for r in result.ranked], list(range(0, 16 * 64, 16)))

    def test_abstention_never_calls_the_model(self):
        with patch("octobrowse.cortex.inference.predict", side_effect=AssertionError):
            request = replace(self.request, order=Order.PICO, query="precipitation imputation")
            result = tasks.analyze(request)
            self.assertTrue(result.insufficient)
            self.assertEqual(result, ranking.analyze(request))
            self.assertIn("abstained", result.backend)

    def test_adapter_failure_retains_cortex_and_all_quotes(self):
        with patch("octobrowse.cortex.inference._adapter", side_effect=OSError):
            request = replace(self.request, order=Order.PICO)
            result = tasks.analyze(request)
            self.assertIn("unavailable", result.backend)
            self.assertEqual(result, ranking.analyze(request))
            self.assertEqual(result.ranked, tasks.analyze(replace(request, order=Order.SIMPLE)).ranked)
            self.assertTrue(all(self.selection.resolves(r.part) for r in result.ranked))

    def test_labels_explanations_and_personalization_are_unchanged(self):
        state = Preferences().update(Cue.NUMBER, Vote.HELPFUL, 4).update(Cue.BRIEF, Vote.UNHELPFUL, 0)
        for order in Order:
            for rule in Rule:
                with self.subTest(order=order, rule=rule):
                    request = replace(self.request, order=order, adjustment=Adjustment(state, rule))
                    current, reference = tasks.analyze(request), ranking.analyze(request)
                    self.assertEqual(current, reference)
                    for row in current.ranked:
                        self.assertEqual(current.explanation(row), reference.explanation(row))

    def test_invalid_session_and_duplicate_input_rejected(self):
        pool = collect(self.selection, QUESTION)[0]
        other = collect(tutorial("elsewhere"), QUESTION)[0]
        for invalid in ((), (pool[0], pool[0]), (pool[0], other[1]), pool * (1 + MAX_SCAN // len(pool))):
            with self.assertRaises(ValueError):
                cortex_serving.prepare(QUESTION, invalid)
        for vague in ("?", "how many", "the a an"):
            with self.assertRaises(ValueError):
                cortex_serving.prepare(vague, pool)

    def test_timelines_and_sources_do_not_cross_request_owners(self):
        result = tasks.analyze(self.request)
        other = tutorial("other")
        changed = replace(self.request, selection=other)
        later = tasks.analyze(changed)
        self.assertEqual([r.simple for r in result.original], [r.simple for r in later.original])
        self.assertFalse(result.current(1, other))
        self.assertFalse(any(other.resolves(r.part) for r in result.ranked))
        self.assertEqual(later.graph.timeline, ranking.analyze(changed).graph.timeline)

    def test_cancellation_stops_before_the_next_row(self):
        pool = collect(self.selection, QUESTION)[0]
        for limit in (1, len(pool), len(pool) + 2):
            calls = 0

            def interrupt(stop=limit):
                nonlocal calls
                calls += 1
                if calls == stop:
                    raise Cancelled

            with self.assertRaises(Cancelled):
                cortex_serving.prepare(QUESTION, pool, interrupt)
            self.assertEqual(calls, limit)

    def test_job_runs_the_checked_worker_and_honours_cancellation(self):
        active = tasks.Job(None, self.request)
        active.run()
        self.assertEqual(active.result, ranking.analyze(self.request))
        self.assertFalse(active.message)
        stopped = tasks.Job(None, self.request)
        stopped.budget.stop.set()
        stopped.run()
        self.assertIsNone(stopped.result)
        self.assertNotIn(QUESTION, stopped.message)
        self.assertIn("stopped", stopped.message)


if __name__ == "__main__":
    unittest.main()
