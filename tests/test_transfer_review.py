"""Additive proposal selection, tie-breaks and absence of false coverage."""

import hashlib
import unittest
from dataclasses import replace

from examples.check_transfer_budget import exercise
from octobrowse.trail_lesson import lesson
from octobrowse.trail_pack import plan
from octobrowse.trails import trace
from octobrowse.transfer_review import omissions, review
from tests.test_trails import scan


class BudgetedSelection(unittest.TestCase):
    def setUp(self):
        lib, pages = lesson()
        self.data = trace(lib.boards.current, lib.notes, pages)
        self.fixed = plan(self.data).selected

    def test_match_quotes_can_hide_all_observed_changes(self):
        book = review(self.data, self.fixed)
        gaps = omissions(self.data, book.events, self.fixed)
        self.assertEqual((gaps.included, gaps.missing_changes, len(gaps.missing)), (0, 6, 4))
        self.assertEqual(gaps.latest, (4, 5))
        self.assertEqual([p.retained for p in book.options], [0, 2, 4, 5, 6])
        self.assertEqual(book.for_limit(2).added, (1, 4))
        self.assertEqual(book.for_limit(4).latest, 2)
        self.assertEqual(book.fixed, frozenset(self.fixed))

    def test_every_subset_and_limit_against_independent_oracle(self):
        stats = exercise(self.data, hashlib.sha256())
        self.assertEqual(stats["decisions"], 256)
        self.assertEqual(stats["greedy_loss"] + stats["latest_loss"], 0)

    def test_never_bridge_skipped_editions(self):
        t = scan(["A", "B", "A", "B"], ["A"])
        book = review(t, (0, 3))
        self.assertEqual(book.for_limit(0).retained, 0)
        self.assertEqual(book.for_limit(1).retained, 1)
        self.assertEqual(book.for_limit(1).added, (2,))
        self.assertEqual(book.for_limit(2).retained, 3)

    def test_smaller_text_before_later_position_and_skip_redundant_additions(self):
        t = scan(["A", "B", "A is a much longer text", "A"], ["A"])
        best = review(t, [1, 3])
        self.assertEqual(best.for_limit(1).added, (0,))
        t = scan(["A", "A", "A", "A"], ["A"])
        best = review(t, [3])
        self.assertEqual(best.for_limit(3).added, ())
        self.assertEqual(review(t, []).for_limit(4).added, (3,))

    def test_partial_means_unknown_and_never_recover_an_unchecked_pair(self):
        t = scan(["A", "B", "A"], ["A"], check_limit=1)
        result = review(t, ())
        gaps = omissions(t, result.events, ())
        self.assertIn("Partial", gaps.description)
        self.assertEqual(gaps.total_changes, 0)
        self.assertEqual(result.options[-1].added, (2,))
        self.assertEqual(result.options[-1].retained, 0)

    def test_distinct_sources_and_local_unsaved_notes(self):
        for group in self.data.sources:
            t = replace(self.data, tracks=tuple(r for r in self.data.tracks if r.positions == group),
                        sources=(group,))
            for option in review(t, []).options:
                self.assertTrue(set(option.added) <= set(group))
        empty = replace(self.data, sources=(), tracks=())
        self.assertEqual(review(empty, []).options[0].added, ())

    def test_invalid_choices_shapes_limits_and_interruptions(self):
        for bad in ((-1,), (6,), (False,)):
            with self.assertRaises(ValueError):
                review(self.data, bad)
        for sources in (((0, 0),), ((),), ((0, 7),)):
            with self.assertRaises(ValueError):
                review(replace(self.data, sources=sources), ())
        book = review(self.data, self.fixed)
        for bad in (True, -1, len(book.options), 2.5):
            with self.assertRaises(ValueError):
                book.for_limit(bad)

        def stop():
            raise InterruptedError

        with self.assertRaises(InterruptedError):
            review(self.data, [], check=stop)

    def test_maximum_chain_all_limits_and_monotonic_retention(self):
        t = scan(["A" if i % 2 else "B" for i in range(250)], ["A"])
        book = review(t, [])
        self.assertEqual(len(book.options), 251)
        for n, candidate in enumerate(book.options):
            self.assertEqual(candidate.retained, max(0, n - 1))
            if n:
                self.assertEqual(candidate.added, tuple(range(250 - n, 250)))
