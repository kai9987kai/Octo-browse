"""A report has to describe exactly one history without importing page markup."""

import hashlib
import unittest
from dataclasses import replace
from html.parser import HTMLParser

from octobrowse.phrase_match import Phrases, Span
from octobrowse.phrase_report import Report, citation
from octobrowse.phrase_timeline import scan
from octobrowse.trail_lesson import NIGHT, lesson


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.content = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, data):
        self.content.append(data)


class Reports(unittest.TestCase):
    def setUp(self):
        self.page = lesson()[1][0]
        self.title = '<img src="https://noise.test/" onerror="alert()">'
        self.query = Phrases("23:40", "</style><script>unsafe</script>")
        first = replace(self.page, page=replace(self.page.page, title=self.title))
        self.history = scan((first, *lesson()[1][1:]), self.query).filtered("any")[0]

    def test_minimal_never_includes_metadata_or_passages(self):
        report = Report.create(self.history, self.query, identify=False)
        self.assertEqual(len(report.rows), 4)
        for content in (report.text(), report.html()):
            for hidden in (NIGHT, self.title, "Weekend schedule", "Alder Square", self.history.latest.text_sha256):
                self.assertNotIn(hidden, content)

    def test_identified_html_has_no_executable_tags_and_exact_review_data(self):
        report = Report.create(self.history, self.query, identify=True, example=True)
        parser = Elements()
        parser.feed(report.html())
        self.assertIn("default-src 'none'", report.html())
        self.assertTrue(set(parser.tags).isdisjoint(("script", "a", "object", "img", "iframe", "form", "link")))
        self.assertEqual(parser.tags.count("style"), 1)
        self.assertEqual(parser.tags.count("tr"), 5)
        for line in (*report.description, *report.headings, *(val for row in report.rows for val in row)):
            self.assertIn(line, parser.content)
            self.assertIn(line, report.text())
        self.assertIn("Fictional", report.text())
        self.assertIn(self.title, parser.content)
        self.assertIn(NIGHT, parser.content)
        self.assertNotIn("Station", report.text())

    def test_single_term_uses_one_column(self):
        query = Phrases("X", match_case=True, flexible_space=True)
        report = Report.create(scan((self.page,), query).sources[0], query, identify=False)
        self.assertNotIn("B", report.headings)
        self.assertIn("Flexible spacing", report.text())

    def test_citation_binds_exact_offsets_title_version_and_digest(self):
        query = Phrases("23:40")
        entry = scan((self.page,), query).sources[0].latest
        span = entry.locate(self.page, query, 0)
        output = citation(entry, self.page, span)
        self.assertTrue(output.startswith(query.first + "\n"))
        for expected in (NIGHT, entry.stamp, entry.title, f"[{span.start}, {span.end})",
                         hashlib.sha256(self.page.page.text.encode()).hexdigest()):
            self.assertIn(expected, output)
        with self.assertRaises(ValueError):
            citation(entry, self.page, Span(-1, 0))
        with self.assertRaises(ValueError):
            citation(entry, replace(self.page, id=4), span)
