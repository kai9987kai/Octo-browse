from __future__ import annotations

import unittest
from dataclasses import replace

from octobrowse.page_changes import Change, compare_pages, quote_changes, source_quotes
from octobrowse.quote_anchor import QuoteAnchor
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse.research import make_research_note

URL = "https://example.test/news"
OLD = ReadablePage("Old count.\n\nStable context.\n\nUnchanged.", "Survey", URL, byline="A")
NEW = replace(OLD, text="New count.\n\nStable context.\n\nUnchanged.\n\nMore detail.", title="Report", byline="B")


class PageChangesTests(unittest.TestCase):
    def test_title_byline_and_full_paragraph_changes(self) -> None:
        self.assertFalse(compare_pages(OLD, OLD))
        changes = compare_pages(OLD, NEW)
        self.assertEqual([change.label for change in changes], ["Title", "Byline", "Paragraph 1", "Paragraph 4"])
        self.assertEqual(changes[2].before, "Old count.")
        self.assertEqual(changes[2].after, "New count.")
        self.assertEqual(changes[3].before, "")
        self.assertEqual(compare_pages(NEW, OLD)[-1].before, "More detail.")

    def test_bounds_and_mismatched_source(self) -> None:
        with self.assertRaises(ValueError):
            compare_pages(OLD, replace(OLD, text="a" * (MAX_READABLE_CHARS + 1)))
        other = replace(NEW, url=URL + "?other")
        with self.assertRaises(ValueError):
            compare_pages(OLD, other)
        with self.assertRaises(ValueError):
            quote_changes(OLD, other, [])

    def test_highlights_preserve_words_spacing_and_punctuation(self) -> None:
        change = Change("Count", "We counted 42 birds. 🌊", "We counted 51 birds! 🌊")
        before, after = change.highlights()
        self.assertEqual("".join(text for text, _ in before), change.before)
        self.assertEqual("".join(text for text, _ in after), change.after)
        self.assertEqual([text for text, focus in before if focus], ["42", "."])
        self.assertEqual([text for text, focus in after if focus], ["51", "!"])
        for replacement in (
            Change("Long", "abc " * 10000, "abc " * 10001),
            Change("Tokens", "x " * 400, "b " * 400),
            Change("New", "", "content"), Change("Entire", "old", "new"),
        ):
            self.assertEqual(replacement.highlights(), (((replacement.before, False),), ((replacement.after, False),)))

    def test_multiple_adjacent_edits_keep_their_paragraph_numbers(self) -> None:
        updated = replace(OLD, text="New count.\n\nChanged context.\n\nUnchanged.")
        changes = compare_pages(OLD, updated)
        self.assertEqual([change.label for change in changes], ["Paragraph 1", "Paragraph 2"])
        single = replace(OLD, text="Unchanged.")
        self.assertEqual(compare_pages(OLD, single)[0].label, "Former paragraphs 1–2")
        self.assertEqual(compare_pages(single, OLD)[0].label, "Paragraphs 1–2")

    def test_thousands_of_repeated_paragraphs_retain_the_tail(self) -> None:
        repeated = ("Same.\n\n" * 12000)
        changes = compare_pages(replace(OLD, text=repeated + "old tail"), replace(OLD, text=repeated + "new tail"))
        self.assertEqual(len(changes), 1)
        self.assertTrue(changes[0].before.endswith("old tail"))
        self.assertTrue(changes[0].after.endswith("new tail"))

    def test_matching_note_versions_and_normalized_anchors(self) -> None:
        notes = [
            make_research_note(URL + "#section", "First", "Old count.", "", note_id="n"),
            make_research_note(URL, "Unchanged", "Stable context.", "", note_id="s",
                               anchors=[QuoteAnchor("Stable   context.").to_dict()]),
            make_research_note(URL, "Later", "", "More detail.", anchors=[QuoteAnchor("More detail.").to_dict()]),
            make_research_note(URL + "?other", "Unrelated", "Other text.", ""),
        ]
        items = source_quotes(notes, URL)
        self.assertEqual(len(items), 3)
        self.assertEqual(source_quotes(notes, URL, "s")[0][2].exact, "Stable   context.")
        report = quote_changes(OLD, NEW, items)
        self.assertIn("EXACT → MISSING", report)
        self.assertIn("MISSING → EXACT", report)
        self.assertNotIn("Unrelated", report)
        self.assertNotIn("Unchanged", report)
        self.assertIn("2 changed status", report)
        self.assertFalse(quote_changes(OLD, NEW, []))

    def test_quote_status_limit_and_ambiguous_transition(self) -> None:
        items = [("One", "Old count.", None)] * 104
        report = quote_changes(OLD, replace(OLD, text="Old count. Old count."), items)
        self.assertIn("First 100 of 104", report)
        self.assertEqual(report.count("EXACT → AMBIGUOUS"), 100)

    def test_long_quote_report_limits_only_its_display(self) -> None:
        quote = "a" * 300 + "end"
        report = quote_changes(
            replace(OLD, text=quote), replace(NEW, text=quote[:-1]), [("Long", quote, None)],
        )
        self.assertIn("1 saved quote checked", report)
        self.assertIn("EXACT → MISSING", report)
        self.assertNotIn("a" * 200, report)
