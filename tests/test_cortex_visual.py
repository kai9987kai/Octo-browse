"""Closed presentation vocabulary, copy integrity and undo bounds."""

from __future__ import annotations

import unittest
from dataclasses import asdict, replace

from octobrowse.cortex.sources import Document, Kind, Selection, paragraphs
from octobrowse.cortex.visual import CHAPTER, HISTORY, Contrast, Presentation, Preview, Typeface


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.doc = Document("session", "tab", Kind.LIVE, 3, "Preview", "https://page.test/story",
                            "🐚 First\r\nA quoted line, in full.\n字形", 20)
        self.selection = Selection("session", (self.doc,))
        self.anchor = tuple(paragraphs(self.doc))[1]

    def test_default_source_and_utf16_offsets(self):
        original = Preview.create(self.selection, self.doc, self.anchor)
        self.assertEqual(original.text, self.doc.text)
        self.assertEqual(original.start, 0)
        self.assertEqual(original.end, len(self.doc.text))
        shown = original.text.replace("\r\n", "\n").encode("utf-16-le")
        a, b = original.focus_range
        self.assertEqual(shown[2 * a:2 * b].decode("utf-16-le"), self.anchor.quote)
        self.assertEqual(original.undo(), original)
        self.assertEqual(original.reset(), original)
        self.assertIsNone(Preview.create(self.selection, self.doc).focus_range)
        self.assertIsNone(original.change(Presentation(focus=False)).focus_range)

    def test_rejects_untrusted_style_properties_and_non_allowlisted_values(self):
        for args in (
            dict(size=17.0), dict(size=-1), dict(size=True), dict(margin=90), dict(spacing=1000),
            dict(face="url(https://observer.invalid/x)"), dict(contrast="Night"), dict(focus=1),
        ):
            with self.assertRaises(ValueError):
                Presentation(**args)
        with self.assertRaises(TypeError):
            Presentation(**{"onclick": "arbitrary"})
        self.assertEqual(set(asdict(Presentation())), {"face", "size", "spacing", "margin", "contrast", "focus"})
        for choice in Contrast:
            for color in Presentation(contrast=choice).colors:
                self.assertRegex(color, r"^#[0-9a-f]{6}$")

    def test_no_copy_binding_after_change_profile_or_navigation(self):
        original = Preview.create(self.selection, self.doc, self.anchor)
        self.assertNotIn("quoted", repr(original))
        for doc in (replace(self.doc, owner="other"), replace(self.doc, generation=4),
                    replace(self.doc, url="https://other.test"), replace(self.doc, key="second"),
                    replace(self.doc, text="changed")):
            with self.assertRaises(ValueError):
                Preview.create(self.selection, doc)
            with self.assertRaises(ValueError):
                Preview(doc, self.anchor)
        with self.assertRaises(ValueError):
            replace(original, undo_stack=(Presentation(),) * (HISTORY + 1))

    def test_undo_reset_and_history_never_rewrite_content(self):
        preview = Preview.create(self.selection, self.doc, self.anchor)
        previous = preview.change(Presentation(contrast=Contrast.NIGHT, face=Typeface.SANS, margin=36))
        self.assertIs(previous.change(previous.style), previous)
        self.assertEqual(previous.undo(), preview)
        self.assertEqual(previous.reset().undo(), previous)
        current = previous
        for i in range(HISTORY + 10):
            current = current.change(Presentation(size=17 if i % 2 else 25))
        self.assertEqual(len(current.undo_stack), HISTORY)
        self.assertEqual(current.document, self.doc)
        self.assertEqual(current.text, self.doc.text)
        self.assertTrue(self.selection.resolves(current.anchor))
        self.assertEqual(current.anchor.identifier, self.anchor.identifier)

    def test_windowed_copy_is_bounded_and_reaches_both_ends(self):
        doc = replace(self.doc, text=("field count\n" * 8500) + "last")
        middle = tuple(paragraphs(doc))[3840]
        initial = Preview.create(Selection("session", (doc,)), doc, middle)
        self.assertEqual(len(initial.text), CHAPTER)
        self.assertIsNotNone(initial.focus_range)
        before = initial.page(-1)
        self.assertIsNone(before.focus_range)
        self.assertEqual(before.page(1).text, initial.text)
        with self.assertRaises(ValueError):
            before.page(100)
        first = Preview.create(Selection("session", (doc,)), doc)
        self.assertIs(first.page(-1), first)
        combined = ""
        while True:
            combined += first.text
            if first.page(1) is first:
                break
            first = first.page(1)
        self.assertEqual(combined, doc.text)
