"""Exact group membership, deterministic disclosures and alternative key-picker controls."""

from __future__ import annotations

import random
import tempfile
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from examples.check_table_keys import reference
from octobrowse.measurements import parse
from octobrowse.post_lesson import cargo, page
from octobrowse.table_groups import group
from octobrowse.table_match import suggestions
from octobrowse.table_report import Report
from octobrowse.tables import Cell, Table
from octobrowse_ui import table_script as script


class Subtotals(unittest.TestCase):
    def setUp(self):
        self.t = cargo()[0]

    def test_disjoint_members_and_exact_shares(self):
        g = group(self.t, 0, 2, (3, 1, 2, 0), "Largest sum")
        self.assertEqual([v.label for v in g.groups], ["North", "West", "South"])
        self.assertEqual(g.groups[0].summary.total, parse("2.8 kg"))
        self.assertEqual(g.groups[0].weight, Fraction(2, 3))
        self.assertEqual(sum(v.weight for v in g.groups), 1)
        self.assertEqual(g.groups[0].members, (1, 0))
        self.assertCountEqual([i for v in g.groups for i in v.members], range(4))

    def test_group_uses_filter_and_display_order(self):
        g = group(self.t, 0, 2, (2, 1, 0))
        self.assertEqual(g.groups[0].label, "West")
        self.assertEqual(g.summary.total, parse("3800 g"))
        self.assertEqual(group(self.t, 0, 2, (2, 1, 0), "Most rows").groups[0].label, "North")
        self.assertEqual(group(self.t, 0, 2, (2, 1, 0), "Label order").groups[0].label, "North")

    def test_blank_label_and_partial_amounts(self):
        t = Table.flat([["", "1 g"], ["x", ""], ["X", "4 kg"]], 0)
        r = group(t, 0, 1, (0, 1, 2), "Label order")
        self.assertEqual([b.label for b in r.groups], ["x", "X", ""])
        self.assertEqual((r.nonempty, r.summary.blanks), (2, 1))
        self.assertIsNone(r.summary.total)
        self.assertTrue(all(b.weight is None for b in r.groups))
        self.assertIsNone(r.groups[0].summary.total)
        with self.assertRaises(ValueError):
            group(t, 0, 1, (0, 1, 2), "Largest sum")

    def test_no_shares_for_negative_zero_or_merged(self):
        for a, b in (("-1", "3"), ("0", "0"), ("2%", "4%")):
            t = Table.flat([["a", a], ["b", b]], 0)
            result = group(t, 0, 1, (0, 1))
            self.assertTrue(all(item.weight is None for item in result.groups))
        t = Table("", 0, ((Cell("a"), Cell("5", 2)), (Cell("b"),)))
        self.assertTrue(all(b.summary.total is None for b in group(t, 0, 1, (0, 1)).groups))

    def test_bad_selection_and_dimensions(self):
        for args in ((0, 0, (0,)), (-1, 1, (0,)), (0, 4, (0,)), (1, 2, (0, 0)), (0, 1, (), "bad")):
            with self.assertRaises(ValueError):
                group(self.t, *args)
        self.assertEqual(group(self.t, 0, 1, ()).groups, ())


class SuggestionParity(unittest.TestCase):
    def test_ordered_parity_under_missing_repeated_and_unicode_keys(self):
        rng = random.Random(604)
        for _ in range(120):
            cols = rng.randrange(1, 16)
            headings = [str(i) for i in range(cols)]
            if cols >= 3:
                headings[-1] = "2"
            first = [tuple(rng.choice(("a", "b", "", "𝛼", "東京", str(i))) for _ in headings)
                     for i in range(15)]
            second = rng.choices(first, k=rng.randrange(1, 24))
            a = Table.flat([headings, *first])
            b = Table.flat([row[::-1] for row in (headings, *second)])
            self.assertEqual(suggestions(a, b), reference(a, b))

    def test_no_shared_header_no_positional_suggestion(self):
        for t in (Table.flat([["1", "2"]], 0), Table.flat([["a"], ["1"]])):
            self.assertFalse(suggestions(t, t))


class Reports(unittest.TestCase):
    def setUp(self):
        self.t = Table.flat([["<img src=x>"], ["https://example.test/a"]], 1, "Private draft 99")
        self.report = Report("Explore", (("Rows", 1),), (self.t,), ('<script>alert("a")</script>',),
                             self.t.headings, self.t.rows)

    def test_minimal_default(self):
        data = self.report.render()
        for source in ("example.test", self.t.fingerprint, self.t.caption, "alert", "src=x"):
            self.assertNotIn(source, data)
        self.assertIn("Counts only", data)
        self.assertIn("Rows", data)
        self.assertIn("default-src 'none'", data)

    def test_inert_full_markup(self):
        data = self.report.render(True)
        self.assertNotIn("<script", data)
        self.assertNotIn("<img", data)
        self.assertNotIn("href=", data)
        self.assertIn("&lt;script&gt;", data)
        self.assertIn("https://example.test/a", data)
        self.assertIn(self.t.fingerprint, data)

    def test_excess_size_including_notes_and_invalid_dimensions(self):
        with patch("octobrowse.table_report.MAX_REPORT_BYTES", 10):
            with self.assertRaises(ValueError):
                self.report.render(True)
            with self.assertRaises(ValueError):
                replace(self.report, rows=()).render(True)
        for report in (replace(self.report, counts=(("Rows", True),)),
                       replace(self.report, counts=(("Rows", -1),)), replace(self.report, rows=((),))):
            with self.assertRaises(ValueError):
                report.render(True)
        with self.assertRaises(ValueError):
            self.report.render(1)

    def test_check_only_identical_local_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder).resolve() / "result.htm"
            data = self.report.render().encode()
            file.write_bytes(data)
            self.assertTrue(self.report.matches(file))
            self.assertFalse(self.report.matches(file, True))
            for text in (data[:-1] + b"*", data + b"more"):
                file.write_bytes(text)
                self.assertFalse(self.report.matches(file))
            with self.assertRaises(ValueError):
                self.report.matches(file.with_suffix(".exe"))


class Script(unittest.TestCase):
    key = "ab" * 16

    def test_no_user_literals_in_renderer_program(self):
        code = script.capture(self.key)
        self.assertIn(self.key, code)
        for word in ("CAPTIONLIMIT", ".click(", "fetch(", "localStorage", "setAttribute(", "outerHTML", "eval("):
            self.assertNotIn(word, code)
        self.assertIn("scrollIntoView", code)
        self.assertIn(self.key, script.dispose(self.key))
        self.assertIn(".jump(0,1,2)", script.jump(self.key, 0, 1, 2))
        self.assertNotIn("https://", page(0))

    def test_integer_positions_and_hex_capability(self):
        for key in (None, "", "z" * 32, "1" * 33, "0" * 31 + '"'):
            with self.assertRaises(ValueError):
                script.capture(key)
        for args in ((-1, 0, 0), (0, 512, 0), (0, 0, 32), (True, 0, 0), (12, 0, 0), (1, 1.5, 1)):
            with self.assertRaises(ValueError):
                script.jump(self.key, *args)

    def test_response_validation_and_refused_items(self):
        t = cargo()[0]
        r = [0, t.payload(), 1]
        content = [self.key, [r], 2, False]
        scan = script.parse(self.key, content)
        self.assertEqual(scan.items, (script.Item(0, t, 1),))
        self.assertEqual(script.parse(self.key, [self.key, [[0, {}, 0]], 2, True]).skipped, 3)
        for value in (None, {}, [], ["fake", [], 0, False], [self.key, [], 0, 1], [self.key, [r], 12, False],
                      [self.key, [r, r], 0, False], [self.key, [[0, {}, -1]], 0, True],
                      [self.key, [[True, {}, 0]], 0, True], [self.key, [r[:1]], 0, True]):
            with self.assertRaises(ValueError):
                script.parse(self.key, value)
