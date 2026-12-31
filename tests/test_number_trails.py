"""No invented transitions, hidden text retention, or changes to existing Saved Pages data."""

import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from octobrowse.ferry_lesson import FERRY, FIELD, PIER, SHUTTLE, notices
from octobrowse.measurements import parse
from octobrowse.number_trails import MAX_LABELS, MAX_SAMPLES, discover, scan, transition
from octobrowse.phrase_report import citation
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import MAX_COPIES, SavedPage, SavedPages


def version(i, text, url=FERRY):
    return SavedPage(i, 1_800_000_000 - i, ReadablePage(text, f"Day {i}", url))


class TrailTests(unittest.TestCase):
    def test_lesson_and_adjacent_comparisons(self):
        collection = scan(notices(), "CROSSING   TIME:")
        self.assertEqual(collection.copies, 9)
        self.assertEqual(collection.characters, sum(len(p.page.text) for p in notices()))
        ferry, other = collection.matches()
        self.assertEqual(ferry.latest.url, FERRY)
        self.assertEqual(other.latest.url, SHUTTLE)
        self.assertEqual(ferry.summary(), "5/7 clear readings · 2 changes")
        self.assertEqual(ferry.changes(), (2, 6))
        self.assertEqual(other.changes(), (1,))
        self.assertEqual([ferry.at(i).description for i in range(7)], [
            "First reading", "Equivalent value", "−15 min", "No field", "Repeated label", "After a gap", "−5 min",
        ])
        self.assertEqual(other.at(1).description, "+10 min")
        self.assertEqual(ferry.readings[4].display, "2 fields")
        self.assertEqual(ferry.at(1).delta.amount, 0)
        self.assertEqual(ferry.at(2).status, "Decreased")
        self.assertEqual(other.at(1).status, "Increased")

    def test_threshold_crossings_do_not_jump_gaps(self):
        ferry, other = scan(notices(), FIELD).sources
        self.assertEqual(ferry.crossings(parse("75 min")), (2,))
        self.assertEqual(ferry.crossings(parse("61 min")), ())
        self.assertEqual(ferry.crossings(parse("59 min")), (6,))
        self.assertEqual(ferry.crossings(parse("2 m")), ())
        self.assertEqual(other.crossings(parse("50 min")), (1,))
        self.assertEqual(scan(notices(), "Adult fare").sources[0].crossings(parse("£5")), (6,))
        with self.assertRaises(ValueError):
            ferry.at(-1)

    def test_mixed_invalid_and_ambiguous(self):
        texts = ["Fare: 5 GBP", "Fare: €3", "Fare: €3", "No fare", "Fare: 2 to 5", "Fare: £3;Fare: unknown",
                 "Fare: 0", "Fare: unknown", "Fare: 1"]
        source, = scan((version(i, text) for i, text in enumerate(texts, 1)), "Fare").sources
        self.assertEqual([source.at(i).status for i in range(len(texts))], [
            "First reading", "Different units", "Same value", "No field", "Unrecognized", "Repeated label",
            "After a gap", "Unrecognized", "After a gap",
        ])
        self.assertEqual(source.readings[5].edition.counts, (1, 1))
        self.assertFalse(source.changes())
        self.assertFalse(source.crossings(parse("0")))
        with self.assertRaises(ValueError):
            source.readings[4].inspect(version(5, texts[4]), 0)

    def test_separate_sources_same_label_and_logical_order(self):
        pages = (version(6, "Wait: 1 min"), version(3, "Wait: 4 min", FERRY + "?other"),
                 version(4, "No match", PIER), version(2, "Wait: 3 min", FERRY + "#top"))
        collection = scan(pages, "wait")
        self.assertEqual([s.latest.copy_id for s in collection.sources], [2, 4, 3])
        self.assertEqual(len(collection.matches()), 2)
        self.assertEqual(collection.sources[0].at(1).description, "+2 min")
        self.assertFalse(scan([], "Wait").matches())
        self.assertFalse(scan(pages, "Other").matches())

    def test_exact_citation_for_repeated_occurrence_and_stale_content(self):
        text = "🛥 Vessel.\n\nWait: 2 min.\n\nWait: 2 min"
        page = version(7, text)
        row = scan([page], "Wait").sources[0].readings[0]
        field = row.inspect(page, 1)
        self.assertEqual(field.start, text.rindex("Wait"))
        quote = citation(row.edition, page, field.span)
        self.assertTrue(quote.startswith("Wait: 2 min\n\n"))
        self.assertIn(f"[{field.start}, {len(text)})", quote)
        self.assertIn(hashlib.sha256(text.encode()).hexdigest(), quote)
        for item in (None, version(8, text), version(7, text + "!"), version(7, text, SHUTTLE)):
            with self.assertRaises(ValueError):
                row.inspect(item, 1)
        for i in (-1, 2):
            with self.assertRaises(ValueError):
                row.inspect(page, i)
        with self.assertRaises(ValueError):
            replace(row, samples=(replace(field, end=100),)).inspect(page, 0)

    def test_discovery_counts_across_pages_and_unicode_labels(self):
        entries = [version(1, "Straße: 1 h; Fare: £5; Fare: £6; News: text"),
                   version(2, "STRASSE: 3 min", SHUTTLE)]
        catalog = discover(entries)
        a, b = catalog.labels
        self.assertEqual((a.name, a.editions, a.sources, a.occurrences), ("Straße", 2, 2, 2))
        self.assertEqual((b.name, b.editions, b.sources, b.occurrences), ("Fare", 1, 1, 2))
        self.assertFalse(catalog.limited)
        self.assertEqual(catalog.scanned, 2)
        self.assertEqual(len(scan(entries, a.name).matches()), 2)

    def test_dense_repetitions_keep_counts_with_bounded_samples(self):
        copies = [version(1, "N: 1\n" * 20000)]
        row = scan(copies, "N").sources[0].readings[0]
        self.assertEqual(row.count, 20000)
        self.assertIsNone(row.value)
        self.assertEqual(len(row.samples), MAX_SAMPLES)
        self.assertEqual(transition(None, row).status, "Repeated label")
        self.assertEqual(discover(copies).labels[0].occurrences, 20000)

    def test_catalog_limit_does_not_hide_manual_query(self):
        entries = [version(1, "\n".join(f"Field {n}: 7 W" for n in range(MAX_LABELS + 1)))]
        catalog = discover(entries)
        self.assertTrue(catalog.limited)
        self.assertEqual(len(catalog.labels), MAX_LABELS)
        row = scan(entries, f"Field {MAX_LABELS}").sources[0].readings[0]
        self.assertEqual(row.display, "7 W")

    def test_bounds_cancel_and_corruption(self):
        for fn in (discover, lambda items, **kwargs: scan(items, "A", **kwargs)):
            for entries in [[version(1, "Text")] * 2, [version(0, "Bad")], [version(1, "X", "file:///bad")],
                            [version(i, "A: 1") for i in range(1, MAX_COPIES + 2)]]:
                with self.assertRaises(ValueError):
                    fn(entries)
            with self.assertRaises(InterruptedError):
                fn(notices(), check=Mock(side_effect=InterruptedError))


class SourceSelectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "saved.sqlite"

    def test_only_selected_sources_are_unpacked(self):
        with SavedPages(self.path, enable_fts=False) as pages:
            for page in notices():
                pages.save(page.page, private=False, now=page.saved_at)
        before = self.path.read_bytes()
        with patch.object(SavedPages, "_unpack", wraps=SavedPages._unpack) as read:
            result = tuple(SavedPages.read_sources(self.path, (SHUTTLE + "#two", SHUTTLE)))
            self.assertEqual(read.call_count, 2)
        self.assertEqual([p.id for p in result], [3, 7])
        self.assertEqual(tuple(SavedPages.read_versions(self.path, url=SHUTTLE)), result)
        self.assertEqual(tuple(SavedPages.read_sources(self.path, (FERRY, SHUTTLE))), notices())
        self.assertEqual(tuple(SavedPages.read_sources(self.path, None)), notices())
        self.assertEqual(tuple(SavedPages.read_sources(self.path, ())), ())
        self.assertEqual(tuple(SavedPages.read_sources(self.path, (PIER,))), ())
        self.assertEqual(self.path.read_bytes(), before)

    def test_scope_is_fail_closed(self):
        for bad in (("file:///bad",), ("",), ("https://user@host.test",), (FERRY,) * (MAX_COPIES + 1), FERRY):
            with self.assertRaises(ValueError):
                tuple(SavedPages.read_sources(self.path, bad))
        self.assertEqual(list(SavedPages.read_sources(self.path, (FERRY,))), [])
        self.assertFalse(self.path.exists())
        with self.assertRaises(ValueError):
            list(SavedPages.read_sources(":memory:", (FERRY,)))

    def test_cancelled_stream_releases_the_read_lock(self):
        with SavedPages(self.path) as pages:
            pages.save(notices()[0].page, private=False)
        stream = SavedPages.read_sources(self.path, (FERRY,))
        self.assertTrue(next(stream))
        stream.close()
        with closing(sqlite3.connect(self.path, timeout=0.1)) as writer, writer:
            writer.execute("UPDATE pages SET title='Second title'")
        with closing(SavedPages.read_versions(self.path)) as reopened:
            self.assertEqual(next(reopened).page.title, "Second title")
