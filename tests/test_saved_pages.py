"""Regression checks for opt-in text storage, revisions and search."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse.library_index import LibraryIndex, LibraryRecord, MAX_RESULT_SNIPPET_CHARS
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse.saved_pages import PageUsage, SavedPages, prepare_copy, source_key

SOURCE = "https://field.example/report?month=may"
PAGE = ReadablePage(
    text="Shorebird counts rose.\n\nThe sandpiper was abundant.", title="Wetlands survey",
    url=SOURCE, byline="S. Rivers", method="semantic:article", site_name="Field journal", language="en",
)


class SavedPagesTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "saved-pages.sqlite"
        self.store = SavedPages(self.path)
        self.addCleanup(self.store.close)

    def save(self, page: ReadablePage = PAGE, at: float = 100.0):
        return self.store.save(page, private=False, now=at)

    def test_empty_read_operations_never_create_a_database(self) -> None:
        self.assertEqual(self.store.usage(), PageUsage())
        self.assertEqual(self.store.search(""), ())
        self.assertIsNone(self.store.latest(SOURCE))
        self.assertIsNone(self.store.get(1))
        self.assertEqual(self.store.clear(), 0)
        self.assertFalse(self.store.revisions(SOURCE))
        self.assertFalse(self.path.exists())

    def test_opening_excerpt_does_not_skip_later_terms_or_cut_prefix_at_scan_boundary(self) -> None:
        text = "Straße " + ("a" * 501) + " riverbank " + "東京 Cafe\u0301 " * 2000 + "sandpiper"
        self.assertEqual(text.index("riverbank"), 509)
        self.save(replace(PAGE, text=text))
        for enabled in (False, True):
            with self.subTest(enabled=enabled), SavedPages(self.path, enable_fts=enabled) as pages:
                self.assertIn("Straße", pages.search("strass")[0].snippet)
                self.assertIn("riverbank", pages.search("riverbank")[0].snippet)
                self.assertIn("sandpiper", pages.search("sand")[0].snippet)
                self.assertIn("Straße", pages.search("strasse sand")[0].snippet)
                self.assertFalse(pages.search("strasse nonexistent"))
                self.assertFalse(pages.search("strasse bank"))

    def test_invalid_input_leaves_no_file(self) -> None:
        for private in (True, None, 0, "false"):
            with self.subTest(private=private), self.assertRaises(ValueError):
                self.store.save(PAGE, private=private)
        for url in (
            "", "javascript:doIt()", "data:,hi", "file:///C:/secret.txt", "about:blank",
            "https://octobrowse.local/p", "http://OCTOBROWSE.LOCAL.:80/", "https://user:pass@site.test/",
            "https://@site.test/", "https://[invalid/", SOURCE + " " + "x", SOURCE + "x" * 4100, SOURCE + "\ud800",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.save(replace(PAGE, url=url))
        for page in (replace(PAGE, text="\n  "), replace(PAGE, title="\0"), replace(PAGE, text="\udfff")):
            with self.assertRaises(ValueError):
                self.save(page)
        for stamp in (-1, float("nan"), float("inf"), 253402300800):
            with self.assertRaises(ValueError):
                self.save(at=stamp)
        self.assertFalse(self.path.exists())

    def test_preview_is_the_persisted_text_and_bounded(self) -> None:
        raw = replace(PAGE, text="\tHello   world\n\n" + "a" * (2 * MAX_READABLE_CHARS), title=" ")
        preview = prepare_copy(raw, private=False)
        self.assertEqual(preview.title, PAGE.url)
        self.assertTrue(preview.text.startswith("Hello world\n\n"))
        self.assertEqual(len(preview.text), MAX_READABLE_CHARS)
        saved, _ = self.save(preview)
        self.assertEqual(self.store.get(saved.id).page, preview)

    def test_roundtrip_provenance_and_plain_text_export(self) -> None:
        saved, added = self.save(at=0)
        self.assertTrue(added)
        self.store.close()
        with SavedPages(self.path) as restarted:
            self.assertEqual(restarted.get(saved.id), saved)
            self.assertEqual(restarted.latest(SOURCE), saved)
            self.assertEqual(restarted.usage(), PageUsage(1, 1, len(PAGE.text)))
            self.assertEqual(saved.timestamp, "1970-01-01 00:00:00 UTC")
            self.assertEqual(saved.page, PAGE)
            for field in (PAGE.url, PAGE.title, PAGE.byline, PAGE.text, PAGE.method, saved.timestamp):
                self.assertIn(field, saved.export_text())

    def test_upper_date_is_platform_independent_and_corrupt_dates_fail_closed(self) -> None:
        saved, _ = self.save(at=253402300799)
        self.assertEqual(saved.timestamp, "9999-12-31 23:59:59 UTC")
        self.assertEqual(self.store.search()[0].date.year, 9999)
        with self.store._db as db:
            db.execute("UPDATE pages SET saved_at='broken'")
        for read in (self.store.search, lambda: self.store.get(saved.id), lambda: self.store.search("surv")):
            with self.assertRaisesRegex(ValueError, "date"):
                read()

    def test_strict_source_grouping_dedup_and_reversion(self) -> None:
        first, _ = self.save()
        same = "https://FIELD.example:443/report?month=may#birds"
        self.assertEqual(self.save(replace(PAGE, url=same), 101), (first, False))
        second, _ = self.save(replace(PAGE, text="New results.", url=same), 102)
        third, added = self.save(PAGE, 99)  # clocks can change
        self.assertTrue(added)
        self.assertEqual(self.store.latest(same), third)
        self.assertEqual([hit.id for hit in self.store.revisions(SOURCE)], [third.id, second.id, first.id])
        for different in (
            SOURCE.replace("may", "june"), SOURCE.replace("https", "http"), SOURCE.replace("report", "R"),
        ):
            self.assertIsNone(self.store.latest(different))
            self.assertNotEqual(source_key(different), source_key(SOURCE))
        self.assertNotEqual(source_key(SOURCE), source_key("https://x.octobrowse.local/"))
        self.assertTrue(self.save(replace(PAGE, byline="New author"))[1])
        self.assertTrue(self.save(replace(PAGE, title="New title"))[1])

    def test_all_revisions_are_searchable_and_stable_until_deleted(self) -> None:
        old, _ = self.save()
        new, _ = self.save(replace(PAGE, text="Current counts."))
        self.assertEqual([hit.id for hit in self.store.search()], [new.id, old.id])
        self.assertEqual(self.store.search("shorebi")[0].id, old.id)
        self.assertEqual(self.store.search("current")[0].id, new.id)
        self.assertEqual(self.store.delete(old.id), 1)
        self.assertEqual(self.store.delete(old.id), 0)
        self.assertFalse(self.store.search("shorebird"))
        self.assertEqual(self.store.get(new.id), new)
        self.assertEqual(self.store.clear(), 1)
        self.assertFalse(self.store.search("current"))
        self.assertEqual(self.store.usage(), PageUsage())
        self.assertGreater(self.save()[0].id, new.id)

    def test_long_body_safe_search_and_match_excerpt_with_and_without_fts(self) -> None:
        for mode in (True, False):
            with self.subTest(fts=mode), SavedPages(enable_fts=mode) as store:
                body = ("wetlands water " * 7500) + "unique-sentinel 🌊"
                store.save(replace(PAGE, text=body), private=False)
                for term in ("unique senti", '"unique"***', "survey water", "riv month", "shore"):
                    matches = store.search(term)
                    if term == "shore":
                        self.assertFalse(matches)
                        continue
                    self.assertEqual(len(matches), 1)
                    self.assertLessEqual(len(matches[0].snippet), MAX_RESULT_SNIPPET_CHARS)
                    if "unique" in term:
                        self.assertIn("unique-sentinel", matches[0].snippet)
                for term in ("tinel", "   -*)( ", "' OR 1=1", "ear NEAR(water)"):
                    self.assertFalse(store.search(term))
                self.assertFalse(store.search("water", limit=0))

    def test_casefold_and_word_boundaries_in_fallback(self) -> None:
        with SavedPages(enable_fts=False) as store:
            body = "ß" * 4000 + " swallows " + "other " * 100 + "wall of water"
            store.save(replace(PAGE, text=body), private=False)
            self.assertIn("wall of water", store.search("wall")[0].snippet)
            self.assertFalse(store.search("allow"))

    def test_search_folding_predictable_after_fallback_writes_and_full_index_rebuild(self) -> None:
        article = replace(PAGE, title="Café inventory", text="Stadt. Straße. BÄUME. Cre\u0300me brûlée.")
        first, _ = self.save(article)
        with SavedPages(self.path, enable_fts=False) as other:
            other.save(replace(article, text="Straße, Bäume, crème BRÛLÉE.", url=SOURCE + "&branch=2"), private=False)
            for store in (other, self.store):
                for query in ("stras", "STRASSE", "Straße", "creme brulee", "cafe baume", "café bäu"):
                    self.assertEqual({hit.id for hit in store.search(query)}, {first.id, first.id + 1})
        if self.store.fts_enabled:
            with self.store._db as db:
                db.execute("INSERT INTO page_search(page_search,rank) VALUES('integrity-check',1)")
        self.store.delete(first.id)
        self.assertEqual(len(self.store.search("STRASSE")), 1)
        self.assertFalse(self.store.search("Stadt"))

    def test_fallback_writes_resynchronize_without_resurrecting_removed_text(self) -> None:
        saved, _ = self.save()
        with SavedPages(self.path, enable_fts=False) as other:
            other.delete(saved.id)
            other.save(replace(PAGE, text="Cormorant count."), private=False)
        self.assertEqual(self.store.search("cormorant")[0].title, PAGE.title)
        self.assertFalse(self.store.search("sandpiper"))
        self.store.close()
        self.assertFalse(self.store.search("sandpiper"))
        self.assertTrue(self.store.search("cormorant"))

    def test_missing_fts_can_fall_back_then_rebuild(self) -> None:
        self.save()
        if self.store.fts_enabled:
            with self.store._db as db:
                db.execute("DROP TABLE page_search")
        self.assertTrue(self.store.search("abundant"))
        self.assertFalse(self.store.fts_enabled)
        self.store.close()
        self.assertTrue(self.store.search("abundant"))

    def test_limits_refuse_writes_without_silent_eviction(self) -> None:
        saved, _ = self.save()
        for key in ("MAX_COPIES", "MAX_TOTAL_CHARS"):
            with patch(f"octobrowse.saved_pages.{key}", 1):
                with self.assertRaisesRegex(ValueError, "full"):
                    self.save(replace(PAGE, text="More observations"))
                self.assertEqual(self.save(), (saved, False))
        self.assertEqual(self.store.usage().copies, 1)
        self.assertEqual(self.store.latest(SOURCE), saved)

    def test_failed_index_write_and_delete_rollback_rows_and_fts(self) -> None:
        first, _ = self.save()
        with patch.object(self.store, "_index_change", side_effect=sqlite3.IntegrityError("simulated failure")):
            with self.assertRaises(sqlite3.IntegrityError):
                self.save(replace(PAGE, text="incomplete"))
        with self.store._db as db:
            db.execute("CREATE TRIGGER stop BEFORE DELETE ON pages BEGIN SELECT RAISE(ABORT, 'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.clear()
        self.assertEqual(self.store.latest(SOURCE), first)
        self.assertTrue(self.store.search("sandpiper"))
        self.assertFalse(self.store.search("incomplete"))

    def test_future_schema_or_modified_record_is_not_opened_as_a_live_destination(self) -> None:
        saved, _ = self.save()
        with self.store._db as db:
            db.execute("UPDATE pages SET url='https://other.example' WHERE id=?", (saved.id,))
        with self.assertRaises(ValueError):
            self.store.get(saved.id)
        with db:
            db.execute("UPDATE pages SET url=?,characters=2", (SOURCE,))
        with self.assertRaises(ValueError):
            self.store.get(saved.id)
        with db:
            db.execute("PRAGMA user_version=71")
        self.store.close()
        with self.assertRaisesRegex(ValueError, "newer"):
            self.store.usage()


class CollectionFilterTests(unittest.TestCase):
    def test_kind_filter_is_applied_before_result_limit(self) -> None:
        records = [LibraryRecord("History", "Survey") for _ in range(120)]
        records.append(LibraryRecord("Note", "Survey"))
        for mode in (True, False):
            with self.subTest(fts=mode), LibraryIndex(enable_fts=mode) as index:
                index.rebuild(records)
                for query in ("", "sur"):
                    self.assertEqual(index.search(query, limit=1, kind="Note")[0].kind, "Note")
                    self.assertFalse(index.search(query, kind="Note' OR 1=1"))
                    self.assertEqual(index.search(query, limit=1)[0].kind, "History")
