"""Full-history and copy-selection contracts, independent of SQLite or Qt."""

from __future__ import annotations

import itertools
import random
import unittest
from dataclasses import replace

from octobrowse.boards import Board
from octobrowse.evidence import capture_quote_anchor, check_quote
from octobrowse.quote_anchor import QuoteAnchor
from octobrowse.readability import ReadablePage
from octobrowse.research import make_research_note
from octobrowse.saved_pages import SavedPage
from octobrowse.trail_lesson import DEPARTURE, NIGHT, RAMP, lesson
from octobrowse.trail_pack import MAX_TRIALS, coverage, plan
from octobrowse.trails import MAX_CHECKS, MAX_WORK, trace


def page(text, i=0, url=NIGHT):
    return SavedPage(i + 1, 100 - i, ReadablePage(text, "Bulletin", url))


def scan(texts, quotes=(DEPARTURE,), **kwargs):
    notes = [make_research_note(NIGHT, "Night train", q, "", note_id=f"q{i}") for i, q in enumerate(quotes)]
    board = Board().add(n["id"] for n in notes)
    return trace(board, notes, tuple(page(text, i) for i, text in enumerate(texts)), **kwargs)


def score(result, indices):
    return len(indices), coverage(result, indices).characters, -sum(1 << i for i in indices)


def brute_force(result):
    """Independent power set minimum. Only used on small cases."""
    choices = result.related
    for count in range(len(choices) + 1):
        valid = [indices for indices in itertools.combinations(choices, count)
                 if all(not row.matches or any(row.strongest & (1 << i) for i in indices) for row in result.tracks)]
        if valid:
            return min(valid, key=lambda x: score(result, x))
    raise AssertionError("A complete set should always exist.")


class TrailTests(unittest.TestCase):
    def test_tram_bulletin_observations_and_positions(self):
        lib, pages = lesson()
        t = trace(lib.boards.current, lib.notes, pages)
        self.assertEqual([r.category for r in t.tracks],
                         ["earlier", "returned", "earlier", "current", "earlier", "unsaved"])
        self.assertEqual(t.latest, (4, 5))
        self.assertEqual(t.prepared, 6)
        self.assertEqual(t.checks, 16)
        self.assertEqual(t.tracks[0].positions, (0, 1, 3, 5))
        self.assertEqual(t.tracks[4].status(4), "ambiguous")
        self.assertEqual(t.tracks[3].status(4), "normalized")
        for n, row in enumerate(t.tracks):
            for i in row.positions:
                result = t.detail(n, i)
                self.assertEqual(result, check_quote(pages[i].page.text, row.item.quote, row.item.anchor))
                if result.start >= 0:
                    self.assertEqual(result.matched_text, pages[i].page.text[result.start:result.end])

    def test_earlier_return_repeated_missing_and_empty_versions(self):
        for texts, category in [
            ([DEPARTURE, "revised", "later"], "earlier"),
            ([DEPARTURE, "revised", DEPARTURE], "returned"),
            ([DEPARTURE, DEPARTURE * 2, DEPARTURE], "current"),
            ([DEPARTURE * 2, "revised"], "repeated"),
            (["revised", "later"], "absent"), ([], "unsaved"),
        ]:
            with self.subTest(category):
                self.assertEqual(scan(texts).tracks[0].category, category)
        self.assertEqual(scan([], []).tracks, ())

    def test_exact_context_resolves_only_one_occurrence_and_offsets_use_code_points(self):
        text = "🚆 時刻表\n\n" + DEPARTURE + " Later " + DEPARTURE
        pos = text.rfind(DEPARTURE)
        anchor = capture_quote_anchor(text, DEPARTURE, offset=pos)
        note = make_research_note(NIGHT, "時刻", DEPARTURE, "", anchors=[anchor.to_dict()])
        result = trace(Board().add([note["id"]]), [note], (page(text), page(text, 1)))
        self.assertEqual(result.detail(0, 1).start, pos)
        self.assertEqual(result.detail(0, 0).candidates, 2)
        self.assertEqual(scan([text]).tracks[0].category, "repeated")

    def test_shared_and_separate_check_inputs(self):
        note = make_research_note(NIGHT, "Two items", "", DEPARTURE + " " + RAMP,
                                  anchors=[QuoteAnchor(x).to_dict() for x in (DEPARTURE, RAMP)])
        result = trace(Board().add([note["id"]]), [note], (page(DEPARTURE), page(RAMP)))
        self.assertEqual([item.item.index for item in result.tracks], [0, 1])
        self.assertEqual(result.tracks[0].category, "earlier")
        other = scan([DEPARTURE] * 3, (DEPARTURE,) * 8)
        self.assertEqual((other.prepared, other.checks, len(other.tracks)), (3, 3, 8))
        self.assertEqual(coverage(other, [0]).located, 8)

    def test_url_identity_ignores_fragment_retains_query_and_scheme(self):
        note = make_research_note(NIGHT + "#stop", "Stop", DEPARTURE, "")
        pages = tuple(page(DEPARTURE, i, url) for i, url in enumerate(
            [NIGHT + "#abc", NIGHT + "?q=other", NIGHT.replace("https", "http"), NIGHT + "/other"]))
        t = trace(Board().add([note["id"]]), [note], pages)
        self.assertEqual(t.related, (0,))
        self.assertEqual(t.detail(0, 0).status, "exact")
        for row, i in [(0, 1), (0, -1), (-1, 0), (2, 0)]:
            with self.assertRaises(ValueError):
                t.detail(row, i)
        with self.assertRaises(ValueError):
            coverage(t, [3])
        with self.assertRaises(ValueError):
            replace(t, pages=tuple(reversed(t.pages))).detail(0, 0)
        with self.assertRaises(ValueError):
            replace(t, pages=(page("other"),)).detail(0, 0)

    def test_local_and_unquoted_notes(self):
        notes = [make_research_note(url, "Note", "", "Text") for url in ("", NIGHT)]
        t = trace(Board().add(n["id"] for n in notes), notes, (page("Text"),))
        self.assertEqual([r.category for r in t.tracks], ["local", "unquoted"])
        self.assertEqual(t.related, (0,))
        self.assertEqual(t.detail(1, 0).status, "unquoted")
        self.assertEqual((t.checks, t.prepared), (0, 0))
        self.assertFalse(plan(t).selected)

    def test_interruptible_partial_scan_never_assumes_absence(self):
        progress = []
        t = scan([DEPARTURE] * 4, check_limit=1, progress=lambda *v: progress.append(v))
        self.assertEqual(progress[-1], (4, 4))
        self.assertEqual(t.tracks[0].exact, 8)  # clocks run backwards, logical order wins
        self.assertEqual(t.tracks[0].category, "partial")
        self.assertEqual(t.detail(0, 0).status, "unchecked")
        self.assertFalse(plan(t).minimum)
        self.assertEqual(scan([DEPARTURE], work_limit=0).checks, 0)

        def cancel():
            raise InterruptedError

        with self.assertRaises(InterruptedError):
            scan([DEPARTURE], check=cancel)
        with self.assertRaises(InterruptedError):
            plan(t, check=cancel)
        for args in (dict(work_limit=MAX_WORK + 1), dict(check_limit=MAX_CHECKS + 1)):
            with self.assertRaises(ValueError):
                scan([], **args)
        with self.assertRaises(ValueError):
            scan(["other"] * 251)


class PackingTests(unittest.TestCase):
    def test_prioritize_exact_then_shorter_then_logically_later(self):
        t = scan(["Extra details " + DEPARTURE, DEPARTURE, DEPARTURE, DEPARTURE.replace(" ", "\n")])
        result = plan(t)
        self.assertEqual(result.selected, (2,))
        self.assertEqual(coverage(t, (3,)).located, 1)
        self.assertEqual(coverage(t, (3,)).strongest, 0)
        self.assertTrue(result.minimum)
        spaced = scan([DEPARTURE.replace(" ", "\n")])
        self.assertEqual(plan(spaced).selected, (0,))
        self.assertEqual(coverage(spaced, []).unresolved, 1)
        self.assertEqual(coverage(spaced, [0, 0]).copies, 1)

    def test_union_avoids_late_reprints_and_unrelated_versions(self):
        lib, pages = lesson()
        t = trace(lib.boards.current, lib.notes, tuple(replace(p, id=0) for p in pages))
        result = plan(t)
        self.assertEqual(result.selected, (0, 2))
        self.assertEqual(result.last_matches, (0, 1, 2, 5))
        self.assertEqual(coverage(t, result.selected).strongest, 5)
        self.assertEqual(coverage(t, result.selected).unresolved, 1)
        self.assertTrue(result.minimum)

    def test_budget_never_excludes_required_text_or_claims_minimum(self):
        t = scan(["A B", "B C", "A C"], ("A", "B", "C"))
        self.assertFalse(plan(t, budget=0).minimum)
        self.assertFalse(plan(t, budget=1).minimum)
        self.assertEqual(coverage(t, plan(t, budget=0).selected).strongest, 3)
        with self.assertRaises(ValueError):
            plan(t, budget=MAX_TRIALS + 1)

    def test_complete_plans_agree_with_independent_exhaustive_search(self):
        rng = random.Random(219)
        for _ in range(120):
            quotes = tuple(f"Q{i}." for i in range(7))
            versions = [" ".join(q for q in quotes if rng.randrange(3)) or "unrelated" for _ in range(8)]
            t = scan(versions, quotes)
            result = plan(t)
            self.assertTrue(result.minimum)
            self.assertEqual(result.selected, brute_force(t))
            self.assertLessEqual(score(t, result.selected), score(t, result.greedy))
            self.assertLessEqual(score(t, result.selected), score(t, result.last_matches))
