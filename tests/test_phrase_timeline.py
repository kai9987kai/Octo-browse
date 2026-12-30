"""Literal histories must never follow a URL or cross a stored version boundary."""

import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse.phrase_match import Phrases, Span
from octobrowse.phrase_timeline import scan, scan_file
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPage, SavedPages
from octobrowse.trail_lesson import NIGHT, lesson


def copy(n, text="X", url="https://note.test/item"):
    return SavedPage(n, 1_800_000_000 - n, ReadablePage(text, f"Edition {n}", url))


class TimelineTests(unittest.TestCase):
    def test_order_preserves_reappearance_absence_repetition_and_switch(self):
        versions = [copy(i, value) for i, value in enumerate(("X", "Y", "Y", "—", "x", "xx", "xy"), 1)]
        results = scan(versions, Phrases("x", "y"))
        self.assertEqual(results.characters, 9)
        self.assertEqual(results.copies, 7)
        history, = results.sources
        self.assertEqual(history.positions("any"), (0, 1, 2, 4, 5, 6))
        self.assertEqual(history.positions("all"), tuple(range(7)))
        self.assertEqual(history.positions("switch"), (1,))
        self.assertEqual(history.positions("both"), (6,))
        self.assertEqual(history.positions("lost"), (1,))
        self.assertEqual(history.positions("returned"), (4,))
        self.assertEqual(history.positions("changes"), (1, 3, 4, 5, 6))
        self.assertEqual(history.latest.copy_id, 7)
        self.assertIn("v1", history.summary(0))
        self.assertIn("first v2", history.summary(1))
        self.assertIn("First", history.describe(0))
        self.assertIn("Same", history.describe(2))
        self.assertIn("B 0 → 1", history.describe(6))
        with self.assertRaises(ValueError):
            history.positions("invalid")

    def test_no_connections_across_query_or_other_source(self):
        copies = (copy(1), copy(2, "Y", "https://note.test/item?query"),
                  copy(3, "Y", "https://other.test/item"), copy(4, "X", "https://NOTE.TEST:443/item#2"))
        result = scan(copies, Phrases("X", "Y"))
        self.assertEqual([src.latest.copy_id for src in result.sources], [4, 3, 2])
        self.assertFalse(result.filtered("switch"))
        self.assertFalse(result.filtered("lost"))
        self.assertFalse(result.filtered("returned"))
        self.assertEqual(result.sources[1].summary(0), "No matches")

    def test_exact_match_details_and_obsolete_sources(self):
        record = copy(17, "𐀀 Xx")
        query = Phrases("x")
        edition = scan([record], query).sources[0].latest
        self.assertEqual(edition.locate(record, query, 0, 2), Span(3, 4))
        for stale in (None, copy(17), copy(18), replace(record, saved_at=123),
                      replace(record, page=replace(record.page, title="different")),
                      replace(record, page=replace(record.page, url=NIGHT))):
            with self.assertRaises(ValueError):
                edition.verify(stale)
        with self.assertRaises(ValueError):
            edition.locate(record, query, 0, 3)

    def test_example_search_includes_all_versions_and_excludes_notes(self):
        result = scan(lesson()[1], Phrases("23:40", "23:15"))
        route, = result.filtered("any")
        self.assertEqual(route.positions("switch"), (1,))
        self.assertEqual(len(result.sources), 2)
        self.assertEqual([entry.counts for entry in route.editions], [(1, 0), (0, 1), (0, 1), (0, 1)])
        self.assertFalse(scan(lesson()[1], Phrases("before we set out")).filtered("any"))
        self.assertFalse(scan([], Phrases("x")).copies)

    def test_reject_invalid_records_and_budgets(self):
        for seq in ([copy(0)], [copy(1), copy(1)], [replace(copy(3), saved_at=float("nan"))],
                    [copy(1, url="https://secret@note.test")], [copy(i) for i in range(1, 252)]):
            with self.assertRaises(ValueError):
                scan(seq, Phrases("x"))
        with patch("octobrowse.phrase_timeline.MAX_TOTAL_CHARS", 3), self.assertRaises(ValueError):
            scan([copy(1, "1234")], Phrases("x"))


class ReadOnlyTimeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "漢 字%23 #!.sqlite"
        self.q = Phrases("23:40", "23:15")

    def populate(self):
        store = SavedPages(self.path, enable_fts=False)
        self.addCleanup(store.close)
        for page in lesson()[1]:
            store.save(page.page, private=False, now=page.saved_at)
        return store

    def test_no_side_effects_on_absence_or_invalid_path(self):
        self.assertFalse(scan_file(self.path, self.q).sources)
        self.assertFalse(self.path.exists())
        with self.assertRaises(ValueError):
            scan_file(":memory:", self.q)
        with self.assertRaises(ValueError):
            scan_file(self.path, self.q, url="file:///test")

    def test_all_or_scoped_read_preserves_storage_and_matches_snapshot(self):
        store = self.populate()
        before = self.path.read_bytes()
        token = store.revision_token()
        self.assertEqual(scan_file(self.path, self.q), scan(store.snapshot(), self.q))
        scoped = scan_file(self.path, self.q, url=NIGHT + "#there")
        self.assertEqual(scoped.copies, 4)
        self.assertEqual(scoped.sources[0].latest.copy_id, 6)
        self.assertEqual(store.revision_token(), token)
        self.assertEqual(before, self.path.read_bytes())

    def test_reordered_restores_use_positions_instead_of_ids_or_clocks(self):
        store = self.populate()
        old = store.snapshot()
        earlier = replace(copy(8, "23:40", NIGHT), id=0)
        receipt = store.restore(old, (earlier, *old))
        result = scan_file(self.path, self.q, url=NIGHT)
        self.assertEqual([e.copy_id for e in result.sources[0].editions], [7, 1, 2, 4, 6])
        self.assertEqual(result.sources[0].positions("switch"), (2,))
        store.undo_restore(receipt)
        self.assertEqual(scan_file(self.path, self.q), scan(old, self.q))

    def test_cancelled_stream_releases_reader_before_subsequent_write(self):
        store = self.populate()
        calls = []

        def check():
            calls.append(1)
            if len(calls) == 4:
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            scan_file(self.path, self.q, check=check)
        self.assertEqual(len(calls), 4)
        self.assertEqual(store.delete(3), 1)

    def test_old_unordered_store_and_rejection_of_newer_schema(self):
        store = self.populate()
        expected = store.snapshot()
        store.close()
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        db.execute("DROP TABLE page_order")
        self.assertEqual(scan_file(self.path, self.q), scan(expected, self.q))
        self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='page_order'").fetchone())
        db.execute("PRAGMA user_version=100")
        with self.assertRaises(ValueError):
            scan_file(self.path, self.q)

    def test_corrupt_order_and_text_budgets_fail_closed(self):
        self.populate().close()
        with patch("octobrowse.saved_pages.MAX_TOTAL_CHARS", 1), self.assertRaises(ValueError):
            scan_file(self.path, self.q)
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        with db:
            db.execute("INSERT INTO page_order VALUES(3,1)")
        with self.assertRaises(ValueError):
            scan_file(self.path, self.q)
