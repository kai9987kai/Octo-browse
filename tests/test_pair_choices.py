"""Small independent checks of ambiguous, forced, shorter and incompatible pair explanations."""

import unittest
from collections import Counter
from dataclasses import replace
from itertools import permutations

from examples.check_choices import page, reference
from octobrowse.landmarks import Block, Outline, align
from octobrowse.pair_choices import different_headings, headings, review


class OrderTests(unittest.TestCase):
    def test_all_unconstrained_orders_through_five_items(self):
        for n in range(1, 6):
            a = page(range(n))
            for order in permutations(range(n)):
                pairs = tuple((i, order.index(i)) for i in range(n))
                roles, best = reference(pairs, ())
                actual = review(a, page(order))
                self.assertEqual({c.pair: (c.role, c.loss) for c in actual.items}, roles)
                self.assertEqual(actual.orders, len(best))
                self.assertEqual(set(actual.without_ties().pairs), frozenset.intersection(*best))
                self.assertEqual(actual.selected, align(a, page(order)))

    def test_counts_are_exact_past_native_word_size_in_each_direction(self):
        a = page(range(800))
        b = page(i ^ 1 for i in range(800))
        for left, right in ((a, b), (b, a)):
            result = review(left, right)
            self.assertEqual(result.orders, 2**400)
            self.assertEqual(len(result.selected.pairs), 400)
            self.assertEqual(len(result.without_ties().excluded), 800)
            self.assertFalse(result.without_ties().pairs)
            chosen = review(left, right, ((601, 600), (0, 1), (105, 104)))
            self.assertEqual(chosen.orders, 2**397)
            self.assertEqual(chosen.without_ties().pairs, ((0, 1), (105, 104), (601, 600)))

    def test_shorter_pair_cost_and_crossing_constraints(self):
        a = page(range(6))
        b = page((5, 0, 1, 2, 3, 4))
        example = review(a, b)
        self.assertEqual((example.items[-1].role, example.items[-1].loss), ("shorter", 4))
        fixed = review(a, b, ((5, 0),))
        self.assertEqual(Counter(c.role for c in fixed.items), {"fixed": 1, "blocked": 5})
        self.assertEqual(len(example.selected.pairs) - len(fixed.selected.pairs), 4)
        with self.assertRaises(ValueError):
            review(a, b, ((5, 0), (1, 2)))

    def test_manual_pair_between_different_text_blocks_both_candidates(self):
        a = page(range(8))
        result = review(a, a, ((3, 4),))
        self.assertEqual([c.pair for c in result.items if c.role == "blocked"], [(3, 3), (4, 4)])
        self.assertEqual(result.orders, 1)
        self.assertEqual(result.without_ties(), result.selected)
        self.assertEqual(result.items[4].role, "fixed")

    def test_partial_and_duplicate_outlines_do_not_regain_implicit_pairs(self):
        a = page([1, 2, 1, 3, 4])
        result = review(a, a)
        self.assertEqual((result.selected.repeated, len(result.items)), (1, 3))
        cropped = review(replace(a, limited=True), a, ((2, 0),))
        self.assertEqual((cropped.orders, cropped.without_ties().pairs), (1, ((2, 0),)))
        self.assertEqual([c.role for c in cropped.items], ["fixed"])
        unrelated = review(a, page((5, 6)))
        self.assertEqual((unrelated.orders, unrelated.items), (1, ()))

    def test_different_headings_are_context_only_and_do_not_classify_headers(self):
        first = Block("Same opening line by the river.")
        shared = Block("The island is on the left.")
        repeat = Block("A bridge appears on the left.")
        a = Outline((first, Block("Cafe\u0301", 2), repeat, Block("East bank", 2), shared, Block("Café", 2)))
        b = Outline((first, Block("Café", 2), repeat, Block("West bank", 2), shared, Block("Café", 2)))
        self.assertEqual(headings(a), (None, None, 1, 1, 3, 3))
        result = review(a, b, ((3, 3),))
        self.assertEqual(different_headings((a, b), result.items), {(4, 4)})
        self.assertIn((4, 4), result.without_ties().pairs)
        self.assertEqual(result.selected.repeated, 1)
