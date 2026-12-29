"""Cross-check the compact column index with explicit histories and original offsets."""

from __future__ import annotations

import unittest
from dataclasses import replace
from itertools import groupby, pairwise, product

from octobrowse.boards import Board
from octobrowse.research import make_research_note
from octobrowse.trail_changes import KINDS, changes
from octobrowse.trail_lesson import DEPARTURE, NIGHT, lesson
from octobrowse.trails import trace
from tests.test_trails import page, scan


def run_labels(states):
    return [label for label, _ in groupby(states)]


def classify(start, end):
    if start == end or "unchecked" in (start, end):
        return None
    if "ambiguous" in (start, end):
        return "repeated"
    if "missing" in (start, end):
        return "found" if start == "missing" else "lost"
    return "spacing"


class ChangesTests(unittest.TestCase):
    def test_every_outcome_sequence_through_length_six(self):
        cases = {"exact": DEPARTURE, "normalized": DEPARTURE.replace(" ", "\n\n"),
                 "ambiguous": DEPARTURE * 2, "missing": "Wait for the train."}
        for length in range(1, 7):
            for history in product(cases, repeat=length):
                result = scan([cases[k] for k in history])
                index = changes(result)
                expected = [(i, i + 1, i + 2, tag)
                            for i, (a, b) in enumerate(pairwise(history)) if (tag := classify(a, b))]
                actual = [(pair.before, pair.after, pair.version, tag)
                          for pair in index.pairs for tag in KINDS if tag != "all" and pair.rows(tag)]
                self.assertEqual(actual, expected, history)
                keep = {0, length - 1}
                for i, j, _, _ in expected:
                    keep.update((i, j))
                self.assertEqual(index.retained, tuple(sorted(keep)), history)
                self.assertEqual(run_labels(history), run_labels(history[i] for i in index.retained))
                self.assertEqual(index.count(), len(expected))

    def test_interleaved_sources_lesson_spacing_and_return(self):
        lib, pages = lesson()
        result = trace(lib.boards.current, lib.notes, pages)
        index = changes(result)
        self.assertEqual([index.count(key) for key in KINDS], [6, 3, 1, 1, 1])
        self.assertEqual([(t.before, t.after, t.version) for t in index.pairs],
                         [(0, 1, 2), (1, 3, 3), (2, 4, 2), (3, 5, 4)])
        self.assertEqual(index.retained, tuple(range(6)))
        self.assertEqual(index.pairs[0].rows(), 3)
        self.assertEqual(index.pairs[2].rows("repeated"), 1 << 4)
        self.assertEqual(result.match_counts(), (3, 1, 2, 0, 1, 1))
        with self.assertRaises(ValueError):
            index.count("undescribed")

    def test_partial_sources_kept_without_inventing_a_direct_observation(self):
        texts = ["missing", DEPARTURE, DEPARTURE, "end", "later", DEPARTURE]
        for limit in range(len(texts)):
            index = changes(scan(texts, check_limit=limit))
            self.assertEqual(index.partial_sources, 1)
            self.assertEqual(index.retained, tuple(range(len(texts))))
            self.assertTrue(all(t.before >= len(texts) - limit for t in index.pairs))
        # Also exercise an unknown between otherwise known endpoints.
        result = scan(texts)
        row = replace(result.tracks[0], checked=0b100001, exact=0b100000)
        self.assertEqual(changes(replace(result, tracks=(row,))).count(), 0)

    def test_many_shared_quotation_rows_and_high_bits(self):
        texts = ["one", DEPARTURE] * 125
        result = scan(texts, [DEPARTURE] * 500)
        self.assertEqual(result.checks, 250)
        index = changes(result)
        self.assertEqual(len(index.pairs), 249)
        self.assertEqual(index.count(), 249 * 500)
        self.assertEqual(index.pairs[-1].found, (1 << 500) - 1)
        self.assertEqual(result.match_counts(), (0, 500) * 125)
        self.assertEqual(index.retained, tuple(range(250)))

    def test_empty_local_unquoted_and_interrupted(self):
        self.assertFalse(changes(scan([])).retained)
        note = make_research_note(NIGHT, "Review later", "", "Check the service hours.", note_id="body")
        summary = changes(trace(Board().add(["body"]), [note], tuple(page(v, i) for i, v in enumerate("ABC"))))
        self.assertEqual(summary.retained, (0, 2))
        self.assertEqual(summary.count(), 0)
        self.assertFalse(summary.partial_sources)
        received = []

        def stop():
            received.append(1)
            if len(received) == 3:
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            changes(scan(["A", "B", "C"]), check=stop)
