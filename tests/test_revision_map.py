"""Checks against whole saved paragraphs, including restored copies and ambiguous repetitions."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse import revision_map as rm
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPage, SavedPages

URL = "https://ridge.example.test/funicular"
SAMPLE = ("East", "Glass", "West", "West", "North", "Lantern")


def copy(i, words=SAMPLE, url=URL):
    return SavedPage(i, 1_740_000_000 - i, ReadablePage("\n\n".join(words), f"Guide {i}", url))


def example():
    return (copy(11), copy(5, ("Lantern", "West", "East", "Temporary", "North", "Turn")),
            copy(2, ("North", "East", "West", "West", "Glass", "Turn"), URL + "#part"))


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.map = rm.scan(iter(example()))
        self.rows = {track.text: track for track in self.map.tracks}

    def test_missed_by_ends_only_and_unique_filters(self):
        data = self.map
        self.assertEqual([v.edition.copy_id for v in data.versions], [11, 5, 2])
        self.assertEqual(data.occurrences, 18)
        self.assertEqual(data.characters, sum(len(c.page.text) for c in example()))
        self.assertEqual(data.versions[0].edition.counts, (6, 5))
        self.assertEqual([t.kind for t in data.tracks], [
            "throughout", "returned", "counts", "throughout", "lost", "between", "added",
        ])
        self.assertEqual(data.select("hidden"), (1, 2, 5))
        self.assertEqual(data.select("order_ends"), (0, 1, 3))
        self.assertEqual(data.select("order"), (0, 1, 3, 4))
        self.assertEqual(data.select("repeats"), (2,))
        self.assertEqual(data.select("all", "EAST"), (0,))
        self.assertEqual(data.select(), data.select("all"))
        self.assertEqual(data.select("between", "not here"), ())
        self.assertEqual(sorted(x for mode in rm.KINDS for x in data.select(mode)), list(range(7)))
        for mode, query in [("new", ""), ("all", None), ("all", "X" * 201)]:
            with self.assertRaises(ValueError):
                data.select(mode, query)

    def test_boundaries_internal_line_breaks_combining_text_and_exact_counts(self):
        text = "\n\n  A\nB\n\n\n🍎\n\nÉ\n\ne\u0301\n\nÉ\n\n   \n\n"
        self.assertEqual([text[a:b] for a, b in rm.paragraphs(text)], ["  A\nB", "🍎", "É", "e\u0301", "É"])
        before, after = copy(1, [text]), copy(2, ["🍎", "<button>not a button</button>", "É", "Straße"])
        data = rm.scan([before, after])
        self.assertEqual(data.select("all", "STRASSE"), (5,))
        self.assertEqual(data.select("all", "é"), (2,))
        second = data.locate(before, 2, 0, 2)
        self.assertEqual(second, rm.Place(0, 5, text.rindex("É"), text.rindex("É") + 1))
        self.assertEqual(data.tracks[2].counts(2), (2, 1))
        self.assertNotIn(text, repr(data))
        self.assertNotIn("button", repr(data))
        west = self.rows["West"]
        self.assertEqual((west.present, west.repeated, west.variations), (7, 5, 6))
        self.assertEqual([hit.paragraph for hit in west.in_version(2)], [3, 4])
        self.assertEqual(west.in_version(-1), ())
        self.assertEqual(west.in_version(10**12), ())
        self.assertEqual(self.rows["Glass"].in_version(1), ())

    def test_reversals_need_an_actual_witness_even_when_an_index_stays_fixed(self):
        data = rm.scan([copy(1, "ABC"), copy(2, "CBA"), copy(3, "ABC")])
        self.assertEqual(data.select("order"), (0, 1, 2))
        self.assertFalse(data.select("order_ends"))
        middle = data.tracks[1]
        self.assertEqual([(w.before, w.after) for w in middle.turns], [(0, 1), (1, 2)])
        self.assertEqual(middle.turns[0].witness, 0)
        shifted = rm.scan([copy(1, "ABC"), copy(2, "XABC"), copy(3, "ACBA")])
        self.assertEqual(shifted.select("order"), (1, 2))
        self.assertFalse(shifted.tracks[0].turns)
        self.assertEqual(shifted.tracks[1].endpoints, rm.Reversal(0, 2, 2))
        self.assertEqual(shifted.tracks[2].turns, (rm.Reversal(1, 2, 1),))
        stable = rm.scan([copy(1, "ABC"), copy(2, "ABC")])
        self.assertFalse(stable.select())

    def test_gaps_and_identical_end_counts_do_not_hide_edits(self):
        data = rm.scan(copy(i, word) for i, word in enumerate(["G", "AAB", "AAB", "AAB", "A", "G"], 1))
        self.assertEqual([t.variations for t in data.tracks], [34, 50, 18])
        self.assertEqual(data.select("hidden"), (0, 1, 2))
        self.assertEqual(data.select("returned"), (0,))
        self.assertEqual(data.select("between"), (1, 2))
        self.assertFalse(data.select("order"))

    def test_revalidation_of_exact_metadata_quote_and_version(self):
        c = example()[0]
        for invalid in (None, replace(c, id=19), replace(c, saved_at=9),
                        *(replace(c, page=replace(c.page, **{key: value})) for key, value in (
                            ("url", URL + "#new"), ("title", "Other"), ("byline", "C"), ("language", "fr"),
                            ("method", "other"), ("site_name", "Other"), ("text", c.page.text + "!")
                        ))):
            with self.assertRaises(ValueError):
                self.map.locate(invalid, 0, 0)
        for args in ((-1, 0), (1, False), (0, 4), (100, 0), (0, 0, 0), (0, 0, 2), (0, 0, True), (5, 0)):
            with self.assertRaises(ValueError):
                self.map.locate(c, *args)
        row = replace(self.map.tracks[0], places=(rm.Place(0, 1, 4, 6),))
        with self.assertRaises(ValueError):
            replace(self.map, tracks=(row,)).locate(c, 0, 0)

    def test_size_scope_cancellation_and_malformed_records(self):
        for items in ([], [copy(1)], [copy(1), copy(1)], [copy(1), copy(2, url=URL + "?different")],
                      [copy(1), copy(2, ["\0"])], [copy(1), replace(copy(2), saved_at=float("inf"))]):
            with self.assertRaises(ValueError):
                rm.scan(items)
        for name in ("MAX_PASSAGES", "MAX_PLACES"):
            with patch.object(rm, name, 4), self.assertRaisesRegex(ValueError, "shorter"):
                rm.scan(example())
        for stop in (1, 3, 4, 7):
            calls = []

            def cancelled(calls=calls, stop=stop):
                calls.append(None)
                if len(calls) == stop:
                    raise InterruptedError()

            with self.assertRaises(InterruptedError):
                rm.scan([copy(1, [str(i) for i in range(300)]), copy(2)], check=cancelled)
        with self.assertRaises(InterruptedError):
            self.map.select(check=lambda: (_ for _ in ()).throw(InterruptedError()))


class StoredRevisionTests(unittest.TestCase):
    def test_file_exact_contiguous_scope_oldest_first_no_side_effects(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "Séries #1.db"
            with self.assertRaises(ValueError):
                rm.scan_file(path, URL, (1, 2))
            self.assertFalse(path.exists())
            store = SavedPages(path, enable_fts=False)
            try:
                copies = []
                for i, c in enumerate(example(), 1):
                    store.save(copy(i, url=URL + "?other").page, private=False)
                    copies.append(store.save(c.page, private=False, now=c.saved_at)[0])
                before, token = path.read_bytes(), store.revision_token()
                ids = tuple(c.id for c in copies)
                calls = []
                self.assertEqual(rm.scan_file(path, URL, ids, check=lambda: calls.append(1)), rm.scan(copies))
                self.assertTrue(calls)
                self.assertEqual(rm.scan_file(path, URL, ids[1:]), rm.scan(copies[1:]))
                for wrong in ([], (), (1,), (True, 3), (1, 1), (1, 2), (0, -1), ids[::2], ids[::-1], (*ids, 999)):
                    with self.assertRaises(ValueError):
                        rm.scan_file(path, URL, wrong)
                self.assertEqual((path.read_bytes(), store.revision_token()), (before, token))
            finally:
                store.close()
