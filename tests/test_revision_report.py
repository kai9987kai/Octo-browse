"""Reviewable count-only and identified reports over exact paragraph evidence."""

import tempfile
import unittest
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from octobrowse.revision_map import Reversal, scan
from octobrowse.revision_report import Report
from octobrowse.ridge_lesson import FOLD, GLASS, RIDGE, TEMPORARY, TURN, VAULT, chapters, guides
from tests.test_revision_map import copy


class Audit(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


class RevisionReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = scan(guides())
        cls.rows = {t.text: i for i, t in enumerate(cls.chart.tracks)}

    def test_fictional_guide_can_be_scanned_offline(self):
        for n in (0, False, 7, -1, 1.5):
            with self.assertRaises(ValueError):
                chapters(n)
        self.assertEqual(len(guides()), 6)
        self.assertEqual(self.chart.tracks[self.rows[GLASS]].counts(6), (1, 1, 0, 0, 1, 1))
        self.assertEqual(self.chart.tracks[self.rows[TEMPORARY]].counts(6), (0, 1, 1, 1, 0, 0))
        self.assertEqual(self.chart.tracks[self.rows[FOLD]].counts(6), (1, 2, 2, 1, 1, 2))
        self.assertEqual(self.chart.select("order"), (self.rows[TURN], self.rows[VAULT]))

    def test_default_counts_only_no_identity_or_text(self):
        key = self.rows[GLASS]
        report = Report(self.chart, key, example=True)
        self.assertEqual(report.columns(0), ("v1", "1"))
        self.assertEqual(report.columns(3), ("v4", "0"))
        for contents in (report.text(), report.html()):
            self.assertIn("Fictional Ridge Line example", contents)
            self.assertIn("Returned", contents)
            for v in self.chart.versions:
                for text in (RIDGE, GLASS, v.edition.title, v.edition.stamp, v.edition.text_sha256):
                    self.assertNotIn(text, contents)
        self.assertEqual(report.details(3), ())
        self.assertNotIn("B count", report.html())
        self.assertIn("A × 0", report.text())

    def test_all_offsets_and_selected_reversal_are_present_and_nothing_unselected(self):
        report = Report(self.chart, self.rows[FOLD], identify=True)
        for value in (report.text(), report.html()):
            for p in self.chart.tracks[self.rows[FOLD]].places:
                self.assertIn(f"¶{p.paragraph} [{p.start}, {p.end})", value)
            for version in self.chart.versions:
                self.assertIn(version.edition.text_sha256, value)
            self.assertIn(FOLD, value)
            self.assertNotIn(GLASS, value)
        row = self.rows[TURN]
        turn = self.chart.tracks[row].endpoints
        paired = Report(self.chart, row, turn, identify=True)
        self.assertIn("A and B switched order between v1 and v6", paired.text())
        self.assertIn(TURN, paired.text())
        self.assertIn(VAULT, paired.text())
        self.assertIn("B count", paired.html())
        self.assertEqual(paired.html().count('class="turn"'), 2)
        self.assertEqual(paired.columns(2), ("v3", "1", "1"))
        self.assertNotIn(VAULT, replace(paired, identify=False).text())

    def test_inert_markup_only(self):
        hostile = '<script>run()</script></p><img src=x onerror="evil()">'
        records = [copy(1, [hostile]), copy(2, ["🪼", hostile])]
        records[0] = replace(records[0], page=replace(records[0].page, title='<a href="https://x.test">'))
        report = Report(scan(records), 0, identify=True)
        parsed = Audit()
        parsed.feed(report.html())
        self.assertIn(hostile, parsed.text)
        self.assertIn("default-src 'none'", report.html())
        for tag, attrs in parsed.tags:
            self.assertNotIn(tag, ("img", "a", "link", "form", "script", "input", "iframe"))
            self.assertFalse({"src", "href", "onerror", "onclick"} & attrs.keys())
        with patch("octobrowse.revision_report.MAX_REPORT_BYTES", 10), self.assertRaises(ValueError):
            report.html()

    def test_recheck_never_executes_or_trusts_a_filename(self):
        report = Report(self.chart, self.rows[TURN])
        with tempfile.TemporaryDirectory() as d:
            target = Path(d, "review.html")
            payload = report.html().encode()
            target.write_bytes(payload)
            self.assertTrue(report.matches(target))
            self.assertFalse(replace(report, identify=True).matches(target))
            for wrong in (payload + b".", payload.replace(b"<p>", b"<x>"), b"<script>", payload[:-1]):
                target.write_bytes(wrong)
                self.assertFalse(report.matches(target))
                self.assertEqual(target.read_bytes(), wrong)
            for invalid in (target.with_suffix(".txt"), Path(d), target.with_name("not-here.htm")):
                with self.assertRaises(ValueError):
                    report.matches(invalid)
        for key in ({"row": -1}, {"row": False}, {"row": 30000}, {"identify": 1}, {"example": None},
                    {"turn": Reversal(1, 2, 3)}):
            with self.assertRaises(ValueError):
                replace(report, **key)
