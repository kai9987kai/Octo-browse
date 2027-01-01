"""Automatic correspondences and inverse scrolling in CSS pixels."""

from __future__ import annotations

import itertools
import math
import unittest

from octobrowse.landmarks import MAX_BLOCKS, MAX_MANUAL, Block, Layout, Outline, Path, align, coordinate, fit


def headings(*words: str, partial: bool = False) -> Outline:
    return Outline(tuple(Block(text, 2) for text in words), partial)


class ReadingPoints(unittest.TestCase):
    def test_early_cutoff_keeps_all_text_decisions(self):
        with self.assertRaises(ValueError):
            Block("1" * 16, 2)
        for n, level, suffix in itertools.product(range(19), (0, 3), ("", "A", "0", "舟", "²", "17." * 90)):
            for prefix in ("1,", "e\u0301", "日", "⁷", "-", "A "):
                text = f"…{prefix * n}{suffix}."
                expected = (sum(c.isalnum() for c in text) >= (4 if level else 12)
                            and any(c.isalpha() for c in text))
                self.assertEqual(Block(text, level).distinctive(), expected)

    def test_unicode_and_literal_distinctions(self):
        left = headings("Café square", "Birch    road", "Rose Café", "BEFORE", "Laté!", "June 9", "Pier")
        right = headings("Cafe\u0301 square", "Birch road", "Rose Cafe", "Before", "Laté", "June 8", "Pier")
        self.assertEqual(align(left, right).pairs, ((0, 0), (1, 1), (6, 6)))
        self.assertEqual(left.find(" Café "), (0, 2))
        self.assertEqual(right.find("cAfÉ  square"), (0,))
        self.assertEqual(left.find("road bir"), (1,))
        self.assertEqual(right.find("late!"), ())
        self.assertEqual(left.blocks[1].text, "Birch    road")

    def test_repeated_brief_numeric_and_role_changes_are_not_auto_matches(self):
        left = headings("A", "2026", "Name", "Name", "Welcome", "Open at the garden")
        right = Outline((*headings("A", "2026", "Name", "Welcome").blocks, Block("Open at the garden")))
        pairs = align(left, right)
        self.assertEqual((pairs.pairs, pairs.repeated), (((4, 3),), 1))
        self.assertEqual(pairs.other(1, 3), 4)
        self.assertIsNone(pairs.other(0, 2))
        self.assertEqual(right.find("", headings=True), (0, 1, 2, 3))
        self.assertEqual(align(right, right).pairs, ((2, 2), (3, 3), (4, 4)))
        self.assertFalse(Block("Today's fee").distinctive())

    def test_bad_blocks_and_bounds_rejected(self):
        for args in ((" ",), ("no\x00",), ("x" * 4097,), ("Text", False), ("X", -1), ("X", 7),
                     ("Password: one",), ("Text\ud800",)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                Block(*args)
        for blocks in ((), ("ab",), (Block("a"),) * (MAX_BLOCKS + 1), (Block("x" * 4096),) * 32):
            with self.assertRaises(ValueError):
                Outline(blocks)

    def test_truncated_outlines_require_manual_correspondence(self):
        a = headings("Top step", "Crossing", partial=True)
        b = headings("Top step", "Exit", "Crossing")
        self.assertEqual(align(a, b).pairs, ())
        self.assertEqual(align(a, b, ((1, 2), (0, 0))).pairs, ((0, 0), (1, 2)))

    def test_manual_constraints_start_new_intervals(self):
        a = headings("First", "West", "North", "Green", "South", "Lower", "Last")
        b = headings("First", "West", "East", "Green", "Below", "Lower", "Last")
        result = align(a, b, ((4, 4), (2, 1)))
        self.assertEqual(result.pairs, ((0, 0), (2, 1), (3, 3), (4, 4), (5, 5), (6, 6)))
        self.assertEqual(result.manual, ((2, 1), (4, 4)))
        self.assertEqual(result.excluded, ((1, 1),))
        for ties in (((1, 2), (0, 3)), ((2, 1), (3, 1)), ((1, 1), (1, 2)),
                     ((1, 1, 1),), ((1, 2),) * (MAX_MANUAL + 1), ((False, 1),), ((7, 1),), ((1, -1),)):
            with self.subTest(ties=ties), self.assertRaises(ValueError):
                align(a, b, ties)

    def test_maximal_with_every_reordering_of_six_headings(self):
        # Independent subset search avoids fixing one arbitrary longest sequence.
        labels = tuple(f"Stop {i}" for i in range(6))
        a = headings(*labels)
        for right in itertools.permutations(labels):
            positions = [right.index(n) for n in labels]
            length = max(len(c) for n in range(7) for c in itertools.combinations(positions, n)
                         if tuple(sorted(c)) == c)
            result = align(a, headings(*right))
            self.assertEqual(len(result.pairs), length)
            self.assertEqual(len(result.excluded), 6 - length)
            self.assertEqual([labels[i] for i, j in result.pairs], [right[j] for i, j in result.pairs])
            a_indices, b_indices = zip(*result.pairs, strict=True)
            self.assertEqual(a_indices, tuple(sorted(a_indices)))
            self.assertEqual(b_indices, tuple(sorted(b_indices)))

    def test_pixels_and_inverse_including_extremes(self):
        a = Layout(100, 1000, (8, 268, 768, 1100))
        b = Layout(200, 2000, (3, 536, 1036, 2100))
        path = fit(a, b, ((i, i) for i in range(4)))
        self.assertEqual(path.anchors, ((1, 1), (2, 2)))
        self.assertEqual((path.project(-1), path.project(1050)), (0, 2000))
        self.assertEqual((path.project(250), path.project(500), path.project(750)), (500, 750, 1000))
        self.assertEqual(path.project(875), 1500)
        for y in range(1001):
            self.assertAlmostEqual(path.project(path.project(y), reverse=True), y)
        self.assertEqual((a.current(0), a.current(250), a.current(749)), (0, 1, 2))
        self.assertEqual(b.current(-50), 0)

    def test_missing_or_unreachable_is_explicit(self):
        a = Layout(100, 1700, (300, 400, 600))
        for b in (Layout(100, 0, a.tops), Layout(100, 330, a.tops), Layout(100, 1700, (80, 390, 390)),
                  Layout(100, 1700, (350, 910, 450))):
            self.assertIsNone(fit(a, b, [(0, 0), (1, 1), (2, 2)]))
        with self.assertRaises(ValueError):
            fit(a, a, [(-1, -1)])
        with self.assertRaises(ValueError):
            fit(a, a, [(3, 1)])

    def test_unsafe_geometry_cannot_reach_script_inputs(self):
        for value in (True, None, "0", math.nan, math.inf, -(10**10), 10**600):
            with self.assertRaises(ValueError):
                coordinate(value)
        for shape in ((0, 0, (1,)), (1, -1, (2,)), (1, 1, ()), (1, 2, (math.nan,))):
            with self.assertRaises(ValueError):
                Layout(*shape)
        for seq in ((0, 10, 30), (0, 2, 1, 3), (1, 2, 3, 4), (0, 1, 2, math.inf)):
            with self.assertRaises(ValueError):
                Path((0, 1, 2, 3), seq, ((1, 1), (2, 2)))

    def test_pause_with_reversals_asymmetric_gaps_and_edges(self):
        pairs = ((1, 1), (2, 2), (4, 4), (5, 7), (6, 8))
        p = Path((0, 100, 200, 300, 400, 500, 600), (0, 220, 300, 400, 500, 706, 900), pairs)
        for i in range(7):
            self.assertFalse(p.uncertain(p.left[i], ()))
            self.assertFalse(p.uncertain(p.right[i], (), reverse=True))
        for x, expected in [(25, True), (98, False), (160, False), (250, False), (350, True),
                            (450, True), (550, True), (599, False)]:
            with self.subTest(x=x):
                self.assertEqual(p.uncertain(x, ()), expected)
                self.assertEqual(p.uncertain(p.project(x), (), reverse=True), expected if x != 98 else True)
        self.assertTrue(p.uncertain(250, ((6, 3),)))
        self.assertTrue(p.uncertain(350, ((3, 7),), reverse=True))
        self.assertFalse(p.uncertain(250, ((7, 7),)))
