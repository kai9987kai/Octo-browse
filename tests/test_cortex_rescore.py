"""The separate-check desktop path has exactly the frozen matches, identities and abstentions."""

from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import patch

from octobrowse.cortex.budget import Budget, Cancelled
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex.sources import Selection
from octobrowse.cortex.tutorial import tutorial
from octobrowse.cortex_pair import PairRequest, plan_pair as full
from octobrowse.cortex_rescore import plan_pair
from octobrowse.cortex_serving import analyze
from research.cortex.review_cost import CASES, QUERY, lesson


class SharedScanTests(unittest.TestCase):
    def setUp(self):
        self.docs = tutorial("scan")

    def check(self, text: str, docs=None):
        result = analyze(Request(8, docs or self.docs, text, Order.SIMPLE))
        request = PairRequest(8, result)
        expected = full(request)
        observed = plan_pair(request)
        self.assertEqual(observed, expected)
        self.assertIs(observed.request, request)
        return observed

    def test_date_number_quoted_terms_and_exact_support(self):
        for question in (
            'How many nests? When was the survey?',
            'combien nests || “May 2026” 42 count',
            'date of the year || "37 nests" coast ocean archipelago station reef',
            'Who counted nesting pairs? Which newsletter lists a correction?',
            '"in the" newsletter || "the" site',
            'How many nests in May 2026? Where did volunteers count nesting pairs?',
        ):
            self.check(question)

    def test_title_and_ordinal_ties_keep_both_observations_and_original_ranks(self):
        docs = tuple(replace(doc, title="Pine" if j == 0 else "Quarry log",
                             text="Quarry pine degree.\nQuarry pine degree.")
                     for j, doc in enumerate(self.docs.documents))
        plan = self.check("quarry || pine", replace(self.docs, documents=docs))
        self.assertEqual(len(plan.a), 6)
        self.assertEqual([m.rank for m in plan.b], list(range(1, 7)))
        # Collection rotates between documents. Within each title tie the
        # earlier original position must win, including second paragraphs.
        self.assertEqual([m.index for m in plan.a], [1, 2, 4, 5, 0, 3])
        self.assertEqual([m.index for m in plan.b], [0, 3, 1, 2, 4, 5])
        for side in (plan.a, plan.b):
            self.assertEqual(len({m.index for m in side}), 6)

    def test_unoffered_matches_still_take_their_rank_slots(self):
        doc = replace(self.docs.documents[0], text=(
            "shore shore shore shore shore shore shore shore\n"
            "shore " + "water " * 240 + "jetty\n" + "jetty land\n" * 6
        ))
        plan = self.check("shore jetty || land", Selection(doc.owner, (doc,)))
        self.assertEqual(len(plan.a), 1)
        self.assertEqual(plan.a[0].rank, 2)

    def test_cjk_contractions_case_expansion_and_mixed_script_spellings(self):
        doc = replace(self.docs.documents[0], text="海岸の鳥 Ａ１\r\nÉté e\u0301tude\nStraße O’Brien.\nغابة شتاء")
        for query in ("海岸？Ａ１？", "Été étude || strasse O'Brien", "冬天 || غابة شتاء"):
            self.check(query, Selection(doc.owner, (doc,)))

    def test_shared_scan_uses_no_broader_pool_graph_or_inference(self):
        task = PairRequest(91, lesson("mixed"))
        expected = full(task)
        with (patch("octobrowse.cortex_serving.prepare") as prepare,
              patch("octobrowse.cortex.inference.predict") as pico,
              patch("octobrowse.cortex_serving.build_graph") as graph,
              patch("octobrowse.cortex_serving.collect") as get):
            self.assertEqual(plan_pair(task), expected)
        for call in (pico, prepare, graph, get):
            call.assert_not_called()

    def test_rejects_duplicate_rows_mismatched_generation_and_different_observations(self):
        result = analyze(Request(4, self.docs, QUERY))
        docs = replace(self.docs, documents=tuple(replace(d, generation=d.generation + 1) for d in self.docs.documents))
        with self.assertRaises(ValueError):
            plan_pair(PairRequest(4, replace(result, request=replace(result.request, selection=docs))))
        with self.assertRaises(ValueError):
            plan_pair(PairRequest(4, replace(result, original=result.original[:-1])))
        rows = (result.original[0],) * len(result.original)
        with self.assertRaises(ValueError):
            plan_pair(PairRequest(4, replace(result, original=rows, graph=replace(result.graph, rows=rows))))

    def test_bounded_full_shortlists_even_when_all_simple_scores_tie(self):
        for name in CASES:
            task = PairRequest(91, lesson(name))
            self.assertEqual(len(task.result.original), 64)
            self.assertEqual(plan_pair(task), full(task))

    def test_cancellation_during_token_scan_and_each_order_including_ties(self):
        task = PairRequest(91, lesson("tied"))
        with self.assertRaises(Cancelled):
            plan_pair(task, Budget.start(0).check)
        calls = []
        plan_pair(task, lambda: calls.append(0))
        self.assertGreaterEqual(len(calls), 4 * 64)
        for target in (3, 64, 99, 150, 230, len(calls) - 1, len(calls)):
            remaining = [target]

            def stop(ticks=remaining):
                ticks[0] -= 1
                if ticks[0] == 0:
                    raise Cancelled

            with self.assertRaises(Cancelled):
                plan_pair(task, stop)
            self.assertEqual(remaining[0], 0)
