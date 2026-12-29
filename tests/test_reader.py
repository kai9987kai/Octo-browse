"""Bounded, literal Reader pages and optional style preferences."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import patch

from main import IsolatedSettingsStore
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse.reader import MAX_READER_HTML_ENCODED_BYTES, ReaderStyle, keywords, render_reader

PAGE = ReadablePage("By the inlet.\n\nThe inlet at dawn.", "Survey", "https://example.test/day", "Lan", language="fr")


class ReaderTests(unittest.TestCase):
    def test_literal_text_source_and_word_metadata_without_active_content(self):
        injection = '<img src="//example.test/x" onerror="alert(1)">'
        page = replace(PAGE, title="</title><script>oops</script>", language='" onload="oops',
                       url="https://user:password@host.test/day?query=fish&season=may", site_name=injection)
        content = PAGE.text + "\n\n" + injection
        doc = render_reader(page, content, ReaderStyle(), dark=True, saved="<script>bad</script>")
        self.assertEqual(doc.passages, tuple(content.split("\n\n")))
        self.assertEqual(doc.words, len(content.split()))
        self.assertFalse(doc.shortened)
        for value in ("<script>", "<img ", '" onload=', "password", "user:", "display safely shortened"):
            self.assertNotIn(value, doc.html)
        for value in ("&lt;img", "query=fish&amp;season=may", 'lang=""', 'data-paper="night"',
                      f"{doc.words} words", "about 1 min", "default-src 'none'", "Lan"):
            self.assertIn(value, doc.html)

    def test_malformed_preferences_are_never_interpolated(self):
        for value in (None, "", [], 9, {"paper": [], "spacing": '"onclick=', "size": True, "width": {}, "font": 25}):
            self.assertEqual(ReaderStyle.load(value), ReaderStyle())
        hostile = ReaderStyle(font='"></html><iframe src="bad', size=200)
        doc = render_reader(PAGE, PAGE.text, hostile, dark=False)
        self.assertNotIn("<iframe", doc.html)
        self.assertIn('lang="fr"', doc.html)
        self.assertIn('data-paper="light"', doc.html)
        self.assertIn("--size:19px", doc.html)
        self.assertEqual(ReaderStyle.load({"paper": "black", "size": -10}), ReaderStyle("black"))
        self.assertEqual(ReaderStyle("sepia").resolved(True)["paper"], "sepia")

    def test_settings_key_is_absent_until_needed(self):
        with tempfile.TemporaryDirectory() as path:
            store = IsolatedSettingsStore(Path(path))
            settings, _, *collections = store.load()
            store.save(settings, *collections)
            self.assertNotIn("reader_style", store.path.read_text(encoding="utf-8"))
            choice = ReaderStyle("night", "sans", "wide", "loose", 30)
            settings.reader_style = choice
            store.save(settings, *collections)
            self.assertEqual(store.load()[0].reader_style, choice)
            self.assertEqual(asdict(choice), choice.resolved(False))
            settings.reader_style = ReaderStyle()
            store.save(settings, *collections)
            self.assertNotIn("reader_style", store.path.read_text(encoding="utf-8"))

    def test_encoded_budget_and_honest_display_count(self):
        text = "🐦" + "'" * (MAX_READABLE_CHARS - 1)
        doc = render_reader(PAGE, text, ReaderStyle(), dark=True)
        self.assertTrue(doc.shortened)
        self.assertIn("display safely shortened", doc.html)
        self.assertTrue(text.startswith(doc.passages[0]))
        self.assertLessEqual(len(doc.html.encode()) * 3, MAX_READER_HTML_ENCODED_BYTES)
        self.assertEqual(doc.words, 1)
        with patch("octobrowse.reader.MAX_READER_HTML_ENCODED_BYTES", 20):
            with self.assertRaisesRegex(ValueError, "metadata"):
                render_reader(PAGE, PAGE.text, ReaderStyle(), dark=False)

    def test_multilingual_and_many_paragraphs(self):
        for text in ("🐦鷗" * 60_000, "a\n\n" * 40_000):
            doc = render_reader(PAGE, text, ReaderStyle(), dark=True)
            self.assertFalse(doc.shortened)
            self.assertEqual("\n\n".join(doc.passages), text.strip())
            self.assertLessEqual(len(doc.html.encode()) * 3, MAX_READER_HTML_ENCODED_BYTES)

    def test_keywords_keep_page_insights_behavior(self):
        self.assertEqual(keywords("Another bird. About bird! That 'inlet' " + "x" * 65), ["bird", "another", "inlet"])
        self.assertEqual(keywords(PAGE.text, 1), ["inlet"])
