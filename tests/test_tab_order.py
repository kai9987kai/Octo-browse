"""Exhaustive small arrangements, independent minimum bound, and large-window controls."""

from __future__ import annotations

import random
import unittest
from dataclasses import replace
from itertools import combinations, permutations

from octobrowse.tab_order import LIMIT, Order, Tab, arrange, moves

A = Tab("zebra", "https://one.test", 3.0)
B = Tab("anchor", "https://two.test", 2.0, card=3)
C = Tab("Zulu", "https://one.test", 2.0, card=1)
D = Tab("Árbol", "https://three.test", 4.0)


def lower_bound(order, locked):
    """Enumerate everything that could possibly remain undragged."""
    selectable = set(order) - locked
    for count in range(len(selectable), -1, -1):
        for subset in combinations(selectable, count):
            keep = locked | set(subset)
            if [i for i in order if i in keep] == sorted(keep):
                return len(order) - len(keep)
    raise AssertionError("No solution")


def replay(initial, actions, held):
    state = list(initial)
    for start, stop in actions:
        if state[start] in held or start == stop or not (0 <= start < len(state) and 0 <= stop < len(state)):
            raise AssertionError("Not a legal drag")
        state.insert(stop, state.pop(start))
    return tuple(state)


class TabOrder(unittest.TestCase):
    def test_shortest_permutation_with_every_subset_of_fixed_points_through_seven(self):
        for size in range(8):
            before = tuple(range(size))
            for order in permutations(before):
                same = {i for i in before if order[i] == i}
                for k in range(len(same) + 1):
                    for choice in combinations(same, k):
                        locked = set(choice)
                        sequence = moves(order, locked)
                        self.assertEqual(replay(before, sequence, locked), order)
                        self.assertEqual(len(sequence), lower_bound(order, locked))

    def test_duplicate_sites_grouped_by_first_appearance_without_merging_views(self):
        result = arrange((A, None, B, C, D, A, B), {0, 2, 3, 4, 5, 6}, Order.SITE)
        self.assertEqual(result.order, (0, 1, 3, 5, 2, 6, 4))
        self.assertEqual(result.changed, 5)
        self.assertEqual(replay(result.order, result.undo, {1}), tuple(range(7)))

    def test_unchecked_positions_fixed_and_ties_stable(self):
        slots = (A, C, B, D, A)
        selected = {1, 2, 3, 4}
        self.assertEqual(arrange(slots, selected, Order.RECENT).order, (0, 3, 4, 1, 2))
        self.assertEqual(arrange(slots, selected, Order.BOARD).order, (0, 1, 2, 3, 4))
        self.assertEqual(arrange(slots, selected, Order.TITLE).order, (0, 2, 4, 1, 3))
        self.assertFalse(arrange(slots, set(), Order.TITLE).moves)
        self.assertFalse(arrange((), set(), Order.BOARD).changed)

    def test_large_random_windows_recover_every_object_and_keep_session_membership(self):
        rng = random.Random(420815)
        for mode in Order:
            for size in (8, 49, 50, 51, 136, LIMIT):
                all_indices = tuple(range(size))
                slots = tuple(replace(rng.choice([A, B, C, D]), overflow=i >= 50)
                              if rng.random() > .13 else None for i in all_indices)
                checked = {i for i in all_indices if slots[i] and rng.random() < .8}
                held = set(all_indices) - checked
                result = arrange(slots, checked, mode)
                self.assertTrue(all(result.order[i] == i for i in held))
                self.assertEqual(set(result.order[:50]), set(all_indices[:50]))
                self.assertEqual(replay(all_indices, result.moves, held), result.order)
                self.assertEqual(replay(result.order, result.undo, held), all_indices)
                self.assertFalse(arrange(tuple(slots[i] for i in result.order), checked, mode).moves)

    def test_invalid_plans_are_rejected_before_touching_the_strip(self):
        for order, fixed in (((0, 0), set()), ((0, 2), set()), ((1, 0), {1}),
                             ((True, 0), set()), ((0,), {False}), ((0,), {1})):
            with self.assertRaises(ValueError):
                moves(order, fixed)
        for chosen in ({True}, {-1}, {1}, {2}):
            with self.assertRaises(ValueError):
                arrange((A, None), chosen, Order.SITE)
        with self.assertRaises(ValueError):
            arrange((A,), {0}, "site")
        with self.assertRaises(ValueError):
            arrange((A,) * (LIMIT + 1), set(), Order.BOARD)
