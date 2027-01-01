import unittest
from fractions import Fraction
from itertools import combinations

from octobrowse.measurements import SCALE, parse
from octobrowse.mix_check import Count, compare_rates, percent
from octobrowse.post_lesson import cargo, crossing, rates
from octobrowse.table_match import align
from octobrowse.table_values import profile, reconcile, select
from octobrowse.tables import Cell, Table


class Exploration(unittest.TestCase):
    def setUp(self):
        self.t = Table.flat([["Name", "Size"], ["Alpha", "1 kg"], ["Alpha", "21 g"],
                             ["島", "2000 g"], ["Straße", "1000 g"], ["", ""]])

    def test_total_and_range_for_selection(self):
        p = profile(self.t, 1, select(self.t, 1, "", "Readable amounts"))
        self.assertEqual((p.rows, p.low, p.high, p.total), (4, 1, 2, parse("4021 g")))
        self.assertEqual(p.families, (("Mass", 4),))

    def test_blanks_do_not_count_as_duplicates_or_zero(self):
        p = profile(self.t, 0, select(self.t, 0))
        self.assertEqual((p.blanks, p.repeated, p.different), (1, 2, 3))
        self.assertIsNone(profile(self.t, 1, select(self.t, 1)).total)
        self.assertEqual(select(self.t, 0, mode="Unique"), (2, 3))
        self.assertEqual(select(self.t, 0, mode="Repeated"), (0, 1))
        self.assertEqual(select(self.t, 1, mode="Blank"), (4,))

    def test_filter_column_or_any(self):
        self.assertEqual(select(self.t, 1, "STRASSE"), (3,))
        self.assertEqual(select(self.t, 1, "STRASSE", "Contains"), ())
        self.assertEqual(select(self.t, 1, "K", "Contains"), (0,))
        self.assertEqual(select(self.t, 1, "島"), (2,))

    def test_numeric_comparisons(self):
        for query, rows in (("Above", (2,)), ("At least", (0, 2, 3)), ("Below", (1,)),
                            ("At most", (0, 1, 3)), ("Same amount as", (0, 3))):
            self.assertEqual(select(self.t, 1, "1000 g", query), rows)

    def test_amount_sort_stable_blank_last(self):
        self.assertEqual(select(self.t, 1, order="Ascending"), (1, 0, 3, 2, 4))
        self.assertEqual(select(self.t, 1, order="Descending"), (2, 0, 3, 1, 4))
        self.assertEqual(select(self.t, 0, order="Ascending"), (0, 1, 3, 2, 4))

    def test_mixed_families_and_merges_no_sum(self):
        t = Table.flat([["2 min"], ["1 h"], ["12 g"]], headers=0)
        self.assertEqual(select(t, 0, order="Ascending"), (1, 2, 0))
        p = profile(t, 0, (0, 1, 2))
        self.assertIsNone(p.total)
        self.assertIsNone(p.high)
        span = Table("", 0, ((Cell("4", 2),), ()))
        self.assertEqual(profile(span, 0, (0, 1)).spanned, 2)
        self.assertIsNone(profile(span, 0, (0,)).total)
        self.assertIsNone(profile(Table.flat([["2%"]], 0), 0, (0,)).total)

    def test_bad_filter_and_repeated_selection(self):
        for args in ((-1,), (2,), (0, "x" * 257), (0, "", "Above"), (1, "10 min", "Above"), (0, "", ">")):
            with self.assertRaises(ValueError):
                select(self.t, *args)
        for rows in ((1, 1), (5,), (-1,)):
            with self.assertRaises(ValueError):
                profile(self.t, 1, rows)


class Totals(unittest.TestCase):
    def setUp(self):
        self.join = align(*cargo(), ((0, 0), (1, 1)))

    def test_sum_conserves_units_and_signs(self):
        b = reconcile(self.join, (2, 2))
        self.assertEqual(b.kind, "Mass")
        self.assertEqual(b.before, 4200 * SCALE)
        self.assertEqual(b.after, 4400 * SCALE)
        self.assertEqual(b.display(b.paired), "+100 g")
        self.assertEqual(b.display(b.removed), "−400 g")
        self.assertEqual(b.display(b.added), "+500 g")
        self.assertEqual(b.before + b.paired + b.removed + b.added, b.after)

    def test_every_scenario_including_no_changes(self):
        b = reconcile(self.join, (2, 2))
        for size in range(6):
            for indices in combinations(range(5), size):
                expected = sum((new if i in indices else old)
                               for i, (old, new) in enumerate(((2000, 1700), (800, 800), (1000, 1400),
                                                               (400, 0), (0, 500))))
                self.assertEqual(b.scenario(frozenset(indices)), expected * SCALE)
        for bad in (-1, 5, True):
            with self.assertRaises(ValueError):
                b.scenario(frozenset({bad}))

    def test_negative_row_removal_increases_sum(self):
        j = align(Table.flat([["x", "-3"], ["z", "2"]], 0), Table.flat([["z", "-2"]], 0), ((0, 0),))
        b = reconcile(j, (1, 1))
        self.assertEqual((b.before, b.after, b.removed), (-SCALE, -2 * SCALE, 3 * SCALE))

    def test_reject_empty_duplicate_and_nonadditive(self):
        for key, reading in (("", "2"), ("b", "2"), ("a", ""), ("a", "12?"), ("a", "3 kg"),
                             ("a", "6%"), ("a", "06:45"), ("a", "25 °C"), ("a", "13 °F")):
            t = Table.flat([[key, reading], ["b", "2"]], 0)
            with self.assertRaises(ValueError):
                reconcile(align(t, t, ((0, 0),)), (1, 1))
        with self.assertRaises(ValueError):
            reconcile(self.join, (0, 0))

    def test_no_merged_measure(self):
        t = Table("", 0, ((Cell("A"), Cell("1", 2)), (Cell("B"),)))
        with self.assertRaises(ValueError):
            reconcile(align(t, t, ((0, 0),)), (1, 1))


class Rates(unittest.TestCase):
    def test_reversal_despite_both_groups_improving(self):
        j = align(*rates(), ((0, 0),))
        m = compare_rates(j, (1, 3), (2, 1))
        self.assertEqual(m.a, Count(83, 100))
        self.assertEqual(m.b, Count(37, 100))
        self.assertTrue(m.reversal)
        self.assertEqual([g.change for g in m.groups], [Fraction(1, 10)] * 2)
        self.assertEqual(m.within, Fraction(1, 10))
        self.assertEqual(m.mix, Fraction(-56, 100))
        self.assertEqual(m.within + m.mix, m.b.rate - m.a.rate)
        self.assertEqual(m.standardize(Fraction(1, 2)), (Fraction(55, 100), Fraction(65, 100)))
        self.assertIsNone(m.tie)

    def test_crossing_and_symmetry(self):
        a, b = crossing()
        m = compare_rates(align(a, b, ((0, 0),)), (1, 1), (2, 2))
        swap = compare_rates(align(b, a, ((0, 0),)), (1, 1), (2, 2))
        self.assertFalse(m.reversal)
        self.assertEqual(m.tie, Fraction(1, 2))
        self.assertEqual(m.standardize(m.tie), (Fraction(3, 5),) * 2)
        self.assertEqual((m.within, m.mix), (-swap.within, -swap.mix))
        for i in range(101):
            t = Fraction(i, 100)
            self.assertEqual(m.standardize(t), swap.standardize(1 - t)[::-1])

    def test_one_endpoint_unique_tie_or_tied_throughout(self):
        a, _ = crossing()
        b = Table.flat([["Town", "8", "10"], ["Island", "0", "30"]], 0)
        m = compare_rates(align(a, b, ((0, 0),)), (1, 1), (2, 2))
        self.assertEqual(m.tie, Fraction(0))
        m = compare_rates(align(a, a, ((0, 0),)), (1, 1), (2, 2))
        self.assertIsNone(m.tie)
        self.assertFalse(m.reversal)
        self.assertFalse(m.within or m.mix)
        for choice in (0.8, Fraction(-1, 3), Fraction(6, 5)):
            with self.assertRaises(ValueError):
                m.standardize(choice)

    def test_invalid_counts(self):
        for h, n in ((0, 0), (2, 1), (-1, 1), (2, -3), (True, 1), (3.0, 5)):
            with self.assertRaises(ValueError):
                Count(h, n)
        for field in ("", "8/10", "2.5", "+1", "3%", "12 units", "1,000", "３", "−10"):
            t = Table.flat([["x", "1", "3"], ["y", field, "5"]], 0)
            with self.assertRaises(ValueError):
                compare_rates(align(t, t, ((0, 0),)), (1, 1), (2, 2))

    def test_group_absence_and_column_aliases_rejected(self):
        a, b = crossing()
        for t in (Table.flat([["Town", "1", "1"]], 0),
                  Table.flat([["Town", "1", "1"], ["Town", "1", "1"]], 0),
                  Table.flat([["", "0", "1"], ["Island", "1", "1"]], 0)):
            for other in (t, a):
                with self.assertRaises(ValueError):
                    compare_rates(align(t, other, ((0, 0),)), (1, 1), (2, 2))
        for pair in ((1, 1), (1, 2), (2, 1), (0, 0)):
            with self.assertRaises(ValueError):
                compare_rates(align(a, b, ((0, 0),)), pair, (1, 1))

    def test_round_only_for_display(self):
        self.assertEqual(percent(Fraction(1, 3)), "33.33%")
        self.assertEqual(percent(Fraction(1, 7), points=True), "+14.29 pp")
        self.assertEqual(percent(Fraction(-1, 10), points=True), "−10 pp")
        self.assertEqual(percent(Fraction(1, 10**17)), "<0.01%")
        self.assertEqual(percent(Fraction(0), points=True), "0 pp")
