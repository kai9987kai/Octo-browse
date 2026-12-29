"""Source identity, conservative links and bounded question-selection behavior."""

from __future__ import annotations

import unittest
from dataclasses import replace

from octobrowse.cortex.budget import MAX_INSPECTIONS, MAX_PAIRS, Budget, Cancelled
from octobrowse.cortex.evidence import Difference, Graph, Layer, Relation, build_graph
from octobrowse.cortex.features import prepare
from octobrowse.cortex.inspection import SIGNALS, Policy, Trail, coverage, follow_up, offers, priority, suggest
from octobrowse.cortex.ranking import Order, Request, analyze
from octobrowse.cortex.sources import Document, Kind, Selection, collect
from octobrowse.cortex.tutorial import FOLLOW_UP, QUESTION, tutorial


def pair(left, right, question="harbor station") -> Graph:
    a = Document("x", "a", Kind.SAVED, 8, "Station", "https://harbor.test/story", left, 10000, 9000)
    b = replace(a, key="b", generation=4, text=right, dated=3000)
    return analyze(Request(1, Selection("x", (a, b)), question)).graph


class EvidenceTests(unittest.TestCase):
    def test_tutorial_one_difference_three_reprints(self):
        selection = tutorial("lesson")
        result = analyze(Request(1, selection, QUESTION))
        graph = result.graph
        self.assertEqual(graph.repeated, 3)
        self.assertEqual(len(graph.differences), 2)
        self.assertEqual([edge.flags for edge in graph.visible() if edge.flags], [(Difference.NUMBER,)])
        self.assertEqual(sum(e.relation == Relation.DUPLICATE for e in graph.visible()), 3)
        for edge in graph.edges:
            left, right = graph.pair(edge)
            self.assertTrue(selection.resolves(left) and selection.resolves(right))
            self.assertNotEqual(left.identifier, right.identifier)
            self.assertTrue(edge.hint)
            if edge.flags:
                self.assertIn("Candidate", edge.hint)
                self.assertEqual(edge.title, "Check number")
            else:
                self.assertEqual(left.quote, right.quote)
        self.assertEqual(result.graph, analyze(Request(2, selection, QUESTION, Order.SIMPLE)).graph)
        self.assertEqual(len(set(Layer)), 4)

    def test_same_url_distinct_versions_and_date_order(self):
        graph = pair("Harbor station counted 52 boats.", "Harbor station counted 42 boats.")
        self.assertEqual([d.generation for d in graph.timeline], [4, 8])
        self.assertEqual(graph.timeline[0].url, graph.timeline[1].url)
        self.assertNotEqual(graph.timeline[0].identity, graph.timeline[1].identity)
        self.assertEqual(graph.differences[0].flags, (Difference.NUMBER,))
        self.assertIn("station", graph.edges[0].anchors)

    def test_dates_comparable_precision(self):
        for a, b, expected in (
            ("2026-02-01", "2026-02-02", True), ("2026-02-01", "February 1, 2026", False),
            ("April 5", "05 April", False), ("May 2025", "May 2026", True),
            ("June 13, 2025", "13 June 2026", True), ("March 8", "March 9", True),
            ("2026", "June 13, 2026", False), ("2025", "2026", True),
        ):
            graph = pair(f"Harbor station reopened on {a}.", f"Harbor station reopened on {b}.")
            with self.subTest(date=a, other=b):
                self.assertEqual(bool(graph.differences), expected)
                if expected:
                    self.assertEqual(graph.differences[0].flags, (Difference.DATE,))

    def test_negation_is_a_candidate_only_with_subject_overlap(self):
        positive = "The harbor station included the east jetty in its spring survey."
        graph = pair(positive, positive.replace("included", "did not include"))
        self.assertEqual(graph.differences[0].flags, (Difference.NEGATION,))
        self.assertFalse(pair(positive, "The harbor did not fund construction of the hospital.").differences)

    def test_language_and_multiple_signals(self):
        graph = pair("La station du port a compté 42 bateaux en 2025.",
                     "La station du port a compté 37 bateaux en 2026.", "station port bateaux")
        self.assertEqual(graph.differences[0].flags, (Difference.NUMBER, Difference.DATE))
        self.assertEqual(len({p.source.identity for p in graph.pair(graph.differences[0])}), 2)
        percent = pair("Harbor station registered 45% occupancy.", "Harbor station registered 54% occupancy.")
        self.assertEqual(percent.differences[0].flags, (Difference.NUMBER,))

    def test_near_duplicate_cannot_swallow_differing_figures(self):
        base = ("The north harbor station closed its winter survey after a long storm and reported "
                "the last count of 42 boats near the old pier before sunset.")
        graph = pair(base, base + " — bulletin.")
        self.assertEqual(graph.edges[0].relation, Relation.NEAR)
        self.assertEqual(graph.repeated, 1)
        changed = pair(base, base.replace("42", "37") + " — bulletin.")
        self.assertEqual(changed.repeated, 0)
        self.assertIn(Difference.NUMBER, changed.differences[0].flags)
        changed = pair(base, base.replace("reported", "never reported"))
        self.assertEqual(changed.repeated, 0)

    def test_other_units_and_unrelated_facts_are_not_disagreements(self):
        first = "Harbor station identified 42 boats in the inlet."
        unrelated = pair(first, "The harbor station employed 15 workers in the inlet.")
        self.assertFalse(unrelated.differences)
        self.assertEqual(unrelated.edges[0].relation, Relation.SHARED)
        self.assertIn("cannot establish", unrelated.edges[0].hint)
        self.assertFalse(pair(first, "The harbor library registered 15 loans.").differences)
        self.assertFalse(pair(first, first.replace("42", "37"), "mountain pass").differences)

    def test_graph_validates_identity_caps_and_cancellation(self):
        selection = tutorial("one")
        pool, _ = collect(selection, QUESTION)
        rows = prepare(QUESTION, pool)
        for invalid in ((), (rows[0], rows[0]), rows * 9):
            with self.assertRaises(ValueError):
                build_graph(QUESTION, invalid)
        with self.assertRaises(ValueError):
            build_graph(QUESTION, rows, documents=selection.documents[:1])
        with self.assertRaises(Cancelled):
            build_graph(QUESTION, rows, Budget.start(0).check)
        doc = selection.documents[0]
        selected = Selection("one", tuple(replace(doc, key=str(i), text=("Harbor survey counted 42 nests.\n" * 8))
                                          for i in range(8)))
        graph = analyze(Request(1, selected, QUESTION)).graph
        self.assertLessEqual(len(graph.edges), MAX_PAIRS)
        self.assertTrue(all(g.left < g.right for g in graph.edges))
        self.assertNotIn("42 nests", repr(graph))


class SelectorTests(unittest.TestCase):
    def setUp(self):
        self.result = analyze(Request(1, tutorial("tutorial"), QUESTION, Order.SIMPLE))
        self.graph = self.result.graph
        self.ranked = self.result.ranked

    def test_budget_undo_and_offer_exhaustion(self):
        trail = Trail(limit=2)
        self.assertEqual(coverage(self.graph, trail).sources, 0)
        first = suggest(self.graph, self.ranked, trail)
        self.assertTrue(first.reason)
        self.assertEqual(len(SIGNALS), len(first.features))
        visited = trail.visit(self.graph, first.index)
        self.assertTrue(coverage(self.graph, visited).counterpart)
        second = suggest(self.graph, self.ranked, visited)
        self.assertIn("another side", second.reason)
        final = visited.visit(self.graph, second.index)
        self.assertIsNone(suggest(self.graph, self.ranked, final))
        summary = coverage(self.graph, final)
        self.assertEqual((summary.sources, summary.distinct), (2, 2))
        self.assertFalse(summary.counterpart)
        self.assertEqual(follow_up(self.graph, final), FOLLOW_UP)
        self.assertEqual(final.undo(), visited)
        self.assertEqual(trail.undo(), trail)

    def test_three_alternatives_and_repeat_suppression(self):
        options = offers(self.graph, self.ranked, Trail())
        self.assertEqual(len(options), len(self.ranked))
        self.assertEqual(suggest(self.graph, self.ranked, Trail(), Policy.ORIGINAL).index, 0)
        best = suggest(self.graph, self.ranked, Trail(), Policy.GREEDY)
        self.assertEqual(self.graph.rows[best.index], self.ranked[0])
        with self.assertRaises(ValueError):
            priority(options[0], "unknown")
        trail = Trail(limit=MAX_INSPECTIONS)
        while offer := suggest(self.graph, self.ranked, trail):
            self.assertNotIn(self.graph.groups[offer.index], [self.graph.groups[i] for i in trail.visited])
            trail = trail.visit(self.graph, offer.index)
        self.assertLess(len(trail.visited), len(self.graph.rows))

    def test_no_cross_graph_choices_or_dangling_indices(self):
        for limit in (0, -2, MAX_INSPECTIONS + 1, True):
            with self.assertRaises(ValueError):
                Trail(limit=limit)
        with self.assertRaises(ValueError):
            Trail((1, 1))
        with self.assertRaises(ValueError):
            Trail().visit(self.graph, 100)
        with self.assertRaises(ValueError):
            offers(self.graph, self.ranked[:-1], Trail())
        with self.assertRaises(ValueError):
            coverage(self.graph, Trail((300,)))

    def test_insufficient_and_repeated_evidence(self):
        graph = pair("Unidentified bird.", "Second bird.", "harbor station")
        self.assertIsNone(suggest(graph, graph.rows, Trail()))
        self.assertIn("Insufficient", follow_up(graph, Trail()))
        graph = pair("Harbor station is closed.", "Harbor station is closed.")
        self.assertIn("independently", follow_up(graph, Trail()))
        graph = pair("Harbor station is open.", "Harbor station is not open.")
        self.assertIn("scope", follow_up(graph, Trail()))
        self.assertIn("other account", follow_up(graph, Trail((0,))))
        shared = pair("Harbor station is open.", "The harbor station is open today.")
        self.assertIn("second account", follow_up(shared, Trail()))
        self.assertIn("original records", follow_up(shared, Trail((0, 1))))
