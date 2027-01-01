"""Context boundaries, repeated text, moves, guard conditions and routes back to Saved Pages."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

from octobrowse.revision_map import scan
from octobrowse.ridge_lesson import CAR, GALLERY, GLASS, GLASS_NOTICE, guides
from octobrowse.section_history import NO_BOUNDS, reference, section
from tests.test_revision_map import copy


def history(*pages):
    return scan([copy(1000 - i, page) for i, page in enumerate(pages)])


def rows(chart):
    return {t.text: i for i, t in enumerate(chart.tracks)}


class ContextTests(unittest.TestCase):
    def test_nearest_reference_and_actual_occurrence(self):
        chart = scan(guides())
        ids = rows(chart)
        part = section(chart, ids[GLASS], 2, 0)
        self.assertEqual((part.above, part.below), (ids[CAR], ids[GALLERY]))
        self.assertEqual(part.reference.place.version, 1)
        self.assertEqual(part.patterns, (1, 1, 2, 2, 3, 3))
        self.assertEqual(part.editions[2][0].row, ids[GLASS_NOTICE])
        self.assertEqual(part.target(2), 2)
        self.assertEqual(part.target(1), 2)
        self.assertEqual(part.different(5, -1), 3)
        self.assertEqual(part.different(5, 1), None)
        self.assertEqual(part.different(1, -1), None)
        self.assertEqual(part.different(0, 1), 2)
        self.assertEqual(section(chart, ids[GLASS], 3, 0).reference.place.version, 4)
        self.assertEqual(section(chart, ids[GLASS], 5, 1).target(5), 3)

    def test_empty_group_reversion_and_occurrence_outside(self):
        chart = history("XAXB", "XXAB", "XAXXB", "XAXB")
        part = section(chart, 0, 0, 2)
        self.assertEqual(part.patterns, (1, 2, 3, 1))
        self.assertEqual(part.editions[1], ())
        self.assertEqual([item.occurrence for item in part.editions[2]], [2, 3])
        self.assertEqual(part.reference, part.editions[0][0])
        self.assertEqual(reference(chart, 0, 2, 3).place.paragraph, 4)
        with self.assertRaisesRegex(ValueError, "No common paragraph"):
            section(chart, 0, 0, 1)

    def test_order_reversal_disqualifies_a_locally_unique_boundary(self):
        chart = history("ABXCD", "BAYCD", "ABXCD")
        with self.assertRaisesRegex(ValueError, "No common"):
            section(chart, rows(chart)["X"], 0)
        aligned = history("QABXCD", "QBAYCD", "QABXCD")
        index = rows(aligned)
        part = section(aligned, index["X"], 0)
        self.assertEqual(part.above, index["Q"])
        self.assertEqual(part.patterns, (1, 2, 1))

    def test_uniqueness_must_hold_in_intermediate_versions(self):
        chart = history("AXZ", "AAXZ", "AXZ")
        with self.assertRaises(ValueError) as cm:
            section(chart, 1, 2)
        self.assertEqual(str(cm.exception), NO_BOUNDS)
        chart = history("AXZ", "AXZ", "AXZ")
        self.assertEqual(section(chart, 1, 0).target(0), 2)
        self.assertEqual(section(chart, 1, 1).target(1), 0)

    def test_validation_and_cancellation(self):
        chart = history("AXZ", "AYZ")
        for bad in ((1, -1, 1), (1, 2, 1), (True, 0, 1), (2, 0, False), (1, 0, 0), (1, 1, 1), (4, 0, 1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                section(chart, *bad)
        for args in ((1, 0), (0, 2), (2, 1)):
            with self.assertRaises(ValueError):
                section(chart, 1, 0).different(*args)
        for delay in range(4):
            stop = Mock(side_effect=[None] * delay + [InterruptedError()])
            with self.assertRaises(InterruptedError):
                section(chart, 1, 0, check=stop)
        damaged = replace(chart, tracks=chart.tracks[:-1])
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            section(damaged, 1, 0)

    def test_whole_budget_with_repetition_and_unicode(self):
        editions = (("Résumé", *("舟⛵" for _ in range(318)), "End") for _ in range(250))
        chart = history(*editions)
        self.assertEqual(chart.occurrences, 80_000)
        part = section(chart, 1, 0, 318)
        self.assertEqual(part.patterns, (1,) * 250)
        self.assertEqual(part.editions[-1][-1].occurrence, 318)
        self.assertEqual(part.editions[-1][0].place.version, 249)
        stop = Mock(side_effect=[None] * 4 + [InterruptedError()])
        with self.assertRaises(InterruptedError):
            section(chart, 1, 0, check=stop)

    def test_reject_reversed_or_incomplete_indexes(self):
        chart = history("AXZ", "AYZ")
        end = chart.tracks[2]
        false_end = replace(end, places=(end.places[0], replace(end.places[1], paragraph=1)))
        with self.assertRaisesRegex(ValueError, "No common"):
            section(replace(chart, tracks=(*chart.tracks[:2], false_end, chart.tracks[3])), 1, 0)
