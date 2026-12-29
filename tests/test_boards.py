"""Reference semantics, settings migration and complete quote spans."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from main import IsolatedSettingsStore
from octobrowse.boards import MAX_BOARDS, MAX_NAME, Board, Card, ResearchBoards, web_key
from octobrowse.evidence import check_quote
from octobrowse.quote_anchor import QuoteAnchor
from octobrowse.research import MAX_RESEARCH_NOTES, make_research_note

SOURCE = "https://example.test/journal"


def notes():
    return [
        make_research_note(SOURCE, "Field journal", "Birds returned.", "Private commentary", note_id="n1"),
        make_research_note(SOURCE + "#new", "Another", "", "A question", note_id="n2"),
    ]


class BoardTests(unittest.TestCase):
    def test_order_roles_edit_linkage_and_safe_removal(self):
        original = notes()
        library = ResearchBoards().create("  Field   trip  ")
        board = library.current.add(["n1", "n2", "n2", ""]).classify("n2", "Question").reorder(["n2", "n1"])
        library = library.update(board)
        self.assertEqual(library.current.name, "Field trip")
        self.assertEqual(library.current.cards, (Card("n2", "Question"), Card("n1")))
        self.assertEqual(library.select(0).current.cards, ())
        self.assertEqual(library.rename("FIELD TRIP").current.name, "FIELD TRIP")
        self.assertEqual(library.current.add(["n2"]), library.current)
        original[1]["body"] = "Revised question"
        self.assertEqual(library.current.entries(original)[0][1]["body"], "Revised question")
        self.assertEqual(library.current.remove("n2").cards, (Card("n1"),))
        self.assertEqual(library.retain(original[1:]).current.cards, (Card("n2", "Question"),))
        self.assertEqual(library.delete(), ResearchBoards())
        self.assertEqual(library.select(0).delete().delete(), ResearchBoards())
        self.assertEqual(len(original), 2)

    def test_bounded_valid_workflow_and_rejections(self):
        library = ResearchBoards().create("Café")
        for name in ("", "  ", "\x00", "Cafe\u0301", "MY RESEARCH", "x" * (MAX_NAME + 1)):
            with self.assertRaises(ValueError):
                library.create(name)
        for i in range(2, MAX_BOARDS):
            library = library.create(f"Board {i}")
        with self.assertRaises(ValueError):
            library.create("One more")
        with self.assertRaises(ValueError):
            library.select(-1)
        with self.assertRaises(ValueError):
            library.rename("Café")
        board = Board().add(["n1", "n2"])
        for invalid in (["n1"], ["n1", "n1"], ["n1", "n2", "n3"]):
            with self.assertRaises(ValueError):
                board.reorder(invalid)
        with self.assertRaises(ValueError):
            board.add(["n3"], "x")
        with self.assertRaises(ValueError):
            board.classify("n2", "x")
        with self.assertRaises(ValueError):
            board.add(str(i) for i in range(MAX_RESEARCH_NOTES))

    def test_persistence_keeps_only_known_identifiers(self):
        items = notes()
        data = {"version": 1, "selected": 3, "boards": [
            None, {"name": " A ", "cards": "junk"}, {"name": "a"},
            {"name": "B", "cards": [
                None, {"id": "gone"}, {"id": []}, {"id": "n1", "role": []}, {"id": "n1"},
                {"id": "n2", "role": "Question", "body": "never imported"},
            ]},
        ]}
        library = ResearchBoards.load(data, items)
        self.assertEqual(library.selected, 1)
        self.assertEqual(library.current, Board("B", (Card("n1"), Card("n2", "Question"))))
        self.assertEqual(library, ResearchBoards.load(library.to_dict(), items))
        for raw in (False, [], {"version": True}, {"version": 1}, {"version": 1, "boards": [None]}):
            self.assertEqual(ResearchBoards.load(raw, items), ResearchBoards())
        for text in ("never imported", "Private commentary", SOURCE, "Birds returned"):
            self.assertNotIn(text, json.dumps(library.to_dict()))

    def test_settings_roundtrip_without_changing_legacy_empty_state(self):
        with tempfile.TemporaryDirectory() as directory:
            store = IsolatedSettingsStore(Path(directory))
            settings, _history, bookmarks, _notes, *other = store.load()
            items = notes()
            store.save(settings, bookmarks, items, *other)
            self.assertNotIn("research_boards", json.loads(store.path.read_text(encoding="utf-8")))
            library = settings.boards.create("Spring")
            settings.boards = library.update(library.current.add(["n1", "n2"]))
            store.save(settings, bookmarks, items, *other)
            self.assertEqual(store.load()[0].boards, settings.boards)
            store.save(settings, bookmarks, items[1:], *other)
            self.assertEqual(store.load()[0].boards.current.cards, (Card("n2"),))

    def test_ordinary_sources_only(self):
        self.assertEqual(web_key(SOURCE), web_key(SOURCE + "#page"))
        self.assertNotEqual(web_key(SOURCE), web_key(SOURCE + "?q=1"))
        for url in ("file:///path", "data:text/html,hello", "https://a:b@example.test", "https://octobrowse.local/"):
            self.assertFalse(web_key(url))


class RangeTests(unittest.TestCase):
    def test_original_positions_unicode_whitespace_and_verified_context(self):
        text = "🌊\t\n The\n  tide.\u00a0\n潮\nThe tide.  "
        anchor = QuoteAnchor("The tide.", "🌊 ", " 潮")
        result = check_quote(text, "The tide.", anchor)
        self.assertEqual(result.candidates, 2)
        self.assertEqual(result.start, text.index("The"))
        self.assertEqual(text[result.start:result.end], "The\n  tide.")
        self.assertEqual(result.matched_text, text[result.start:result.end])
        for quote in ("The tide.", "", "unknown"):
            result = check_quote(text, quote)
            self.assertEqual((result.start, result.end), (-1, -1))

    def test_long_overlapping_runs_and_mixed_suffixes(self):
        for text, quote in (
            ("a" * 120_000, "a" * 8000), ("aba" * 1000, "abaaba"),
            ("abababa " * 50, "ababa"), ("a" * 40 + "b" + "a" * 40, "aaa"),
        ):
            expected = sum(text.startswith(quote, i) for i in range(len(text)))
            result = check_quote(text, quote)
            self.assertEqual(result.candidates, expected)
            self.assertEqual(result.status, "ambiguous")
