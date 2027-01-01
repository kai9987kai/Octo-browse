"""Minimum visits in save order. The input data never becomes a navigation or deletion request."""

import unittest
from dataclasses import replace

from octobrowse.readability import ReadablePage
from octobrowse.reading_plan import plan
from octobrowse.revision_map import scan
from octobrowse.ridge_lesson import GLASS, RIDGE, TITLE, TURN, VAULT, guides
from octobrowse.saved_pages import SavedPage


def readings(*items):
    return scan(SavedPage(i, 1_700_000_000 - i, ReadablePage("Fixed\n\n" + "\n\n".join(places), TITLE, RIDGE))
                for i, places in enumerate(items, 1))


class ReadingPlanTests(unittest.TestCase):
    def test_only_the_missing_run_requires_an_extra_visit(self):
        chart = scan(guides())
        plan_a = plan(chart, chart.select("returned", GLASS))
        self.assertEqual(plan_a.stops, (0, 3, 5))
        self.assertEqual(plan_a.reasons[0].count, 0)
        self.assertIn("absent from v3 to v4", plan_a.text())
        self.assertEqual(plan_a.options(1), range(2, 4))
        alternate = plan_a.choose(1, 2)
        self.assertEqual(alternate.stops, (0, 2, 5))
        self.assertEqual(alternate.reset(), plan_a)
        self.assertEqual(plan_a.stops, plan_a.suggested)
        self.assertFalse(any(token in alternate.text() for token in (GLASS, RIDGE, TITLE, "2025-06")))

    def test_plan_for_a_filtered_reversal_needs_both_sides_even_if_counts_are_constant(self):
        chart = scan(guides())
        take = plan(chart, chart.select("order", TURN))
        self.assertEqual(take.stops, (0, 3, 4, 5))
        self.assertEqual(take.reasons[0].turn, take.reasons[1].turn)
        self.assertEqual(chart.tracks[take.reasons[0].turn.witness].text, VAULT)
        self.assertIn("switch order from v4 to v5", take.text())
        for i, v in enumerate(take.stops):
            self.assertEqual(tuple(take.options(i)), (v,))
        self.assertEqual(plan(chart, chart.select("changed")).stops, (0, 2, 3, 4, 5))

    def test_recomputing_after_an_exchange_does_not_allow_a_joint_gap(self):
        # A, B and C occupy overlapping windows [1,2], [2,3], [3,4].
        chart = readings("", "A", "AB", "BC", "C", "")
        picks = plan(chart, chart.select("between"))
        self.assertEqual(picks.stops, (0, 2, 4, 5))
        self.assertEqual(tuple(picks.options(1)), (2,))
        with self.assertRaises(ValueError):
            picks.choose(1, 1)
        middle = picks.choose(2, 3)
        self.assertEqual(tuple(middle.options(1)), (1, 2))
        left = middle.choose(1, 1)
        self.assertEqual(left.stops, (0, 1, 3, 5))
        self.assertEqual(tuple(left.options(2)), (3,))
        with self.assertRaises(ValueError):
            left.choose(2, 4)

    def test_counts_can_change_every_time_and_endpoints_alone_can_suffice(self):
        chart = readings("A", "AA", "A", "AAA", "AA")
        plan_a = plan(chart, chart.select("repeats"))
        self.assertEqual(plan_a.stops, tuple(range(5)))
        self.assertEqual([r.count for r in plan_a.reasons], [2, 1, 3])
        self.assertIn("appears 1 time in v3", plan_a.text())
        few = plan(chart, chart.select("throughout"))
        self.assertEqual(few.stops, (0, 4))
        self.assertFalse(few.reasons)
        pair = readings("AB", "BA")
        self.assertEqual(plan(pair, pair.select("all")).stops, (0, 1))

    def test_full_interval_with_many_distinct_singletons_and_cancellation(self):
        many = readings(*("A" for _ in range(250)))
        self.assertEqual(plan(many, (0,)).stops, (0, 249))
        many = readings(*(tuple(f"Item {v}-{j}" for j in range(79)) for v in range(250)))
        ids = many.select("all")
        self.assertEqual(len(ids), 19_751)
        result = plan(many, ids)
        self.assertEqual(result.stops, tuple(range(250)))
        self.assertEqual(len(result.rules), 248)
        calls = []

        def interrupt():
            calls.append(None)
            if len(calls) == 8:
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            plan(many, ids, check=interrupt)
        self.assertEqual(plan(many, ids[::-1]), result)

    def test_invalid_indices_cannot_alias_the_end_or_choose_a_different_row(self):
        chart = readings("A", "", "A")
        for rows in (None, [], (), (True,), (-1,), (0, 0), (3,), (0, "1")):
            with self.assertRaises(ValueError):
                plan(chart, rows)
        for bits in (-1, 1, 1 << 3, True):
            with self.assertRaises(ValueError):
                plan(replace(chart, tracks=(replace(chart.tracks[0], variations=bits),)), (0,))
        result = plan(chart, (1,))
        for i in (-1, 3, True, "1", 0.0):
            with self.assertRaises(ValueError):
                result.options(i)
        for target in (-1, 2, 3, True, None, "0"):
            with self.assertRaises(ValueError):
                result.choose(0, target)
