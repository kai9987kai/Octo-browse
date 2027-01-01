"""Explicit dates, counterfactual costs, constrained minima and the terminal view."""

import secrets
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from examples import revision_map
from examples.check_reading_routes import coordination, large
from octobrowse.page_archive import write_backup
from octobrowse.reading_plan import Included, plan
from octobrowse.reading_routes import routes
from octobrowse.revision_map import scan
from octobrowse.ridge_lesson import GLASS, RIDGE, TITLE, TURN, guides
from octobrowse.saved_pages import SavedPages
from tests.test_reading_plan import readings
from tests.test_revision_cli import invoke


def overlap():
    chart = readings("", "A", "AB", "BC", "C", "")
    return plan(chart, chart.select("between"))


class CoordinatedPlanTests(unittest.TestCase):
    def test_reaches_a_plan_that_would_require_two_moves(self):
        old = overlap()
        self.assertEqual(old.stops, (0, 2, 4, 5))
        self.assertNotIn(1, old.options(1))
        free = routes(old, ())
        self.assertEqual(free.preview, old)
        self.assertEqual(free.through, (3, 1, 2, 2, 1, 3))
        only = routes(old, (1,))
        self.assertEqual(only.preview.stops, (0, 1, 3, 5))
        self.assertEqual(only.through, (1, 1, 0, 1, 0, 1))
        self.assertEqual(only.label(4), "One extra visit")
        self.assertEqual(only.preview.reset(), old)

    def test_two_individually_optional_dates_can_cost_an_extra_visit(self):
        old = overlap()
        jointly = routes(old, (4, 1))
        self.assertEqual(jointly.total, 2)
        self.assertEqual(jointly.preview.stops, (0, 1, 2, 4, 5))
        self.assertEqual(jointly.preview.included, (1, 4))
        self.assertEqual(tuple(jointly.preview.options(1)), (1,))
        self.assertIsInstance(jointly.preview.reasons[0], Included)
        self.assertIsNone(jointly.preview.evidence(1))
        self.assertEqual(jointly.label(2), "Some shortest plans")
        self.assertIn("You included v2", jointly.text())
        other = jointly.preview.choose(2, 3)
        self.assertEqual(routes(other, other.included).preview, other)
        self.assertEqual(routes(other, ()).preview.stops, (0, 1, 3, 5))
        self.assertEqual(other.reset(), old)
        with self.assertRaises(ValueError):
            other.choose(3, 3)

    def test_exact_preference_for_reusing_the_current_stops_and_later_tie(self):
        chart = scan(guides())
        original = plan(chart, chart.select("returned", GLASS))
        early = original.choose(1, 2)
        self.assertEqual(routes(early, ()).preview, early)
        self.assertEqual(routes(early, (1,)).preview.stops, (0, 1, 2, 5))
        self.assertEqual(routes(original, (1,)).preview.stops, (0, 1, 3, 5))
        self.assertEqual(routes(early, (2, 3)).preview.reset(), original)
        two = routes(early, (2, 3))
        self.assertEqual(routes(two.preview, ()).preview, original)
        self.assertEqual(two.preview.rules, original.rules)

    def test_request_at_a_compulsory_reversal_keeps_the_evidence(self):
        chart = scan(guides())
        original = plan(chart, chart.select("order", TURN))
        result = routes(original, (4, 3, 4, 0, 5))
        self.assertEqual(result.preview.reasons, original.reasons)
        self.assertEqual(result.preview.included, (3, 4))
        self.assertEqual(result.preview.evidence(2).turn.before, 3)
        self.assertIn("switch order", result.text())
        self.assertEqual(result.label(3), "Every shortest plan")
        self.assertEqual(result.preview.reset(), original)

    def test_limit_and_independent_multiple_choice_panel(self):
        self.assertEqual(large(), dict(saves=250, minimum=85, plans=3 ** 82 * 2,
                                       unchanged=2, all_included=250))
        result = coordination()
        self.assertEqual(result["totals"]["requests"], 48)
        self.assertEqual(result["totals"]["no_single_swap"], 4)
        self.assertEqual(result["examples"]["v2+v5"]["plans"], 2)

    def test_reject_invalid_requests_and_bad_internal_bounds(self):
        current = overlap()
        for visits in ((-1,), (6,), ("3",), (1.0,), (True,), [1], (0,) * 7):
            with self.subTest(visits=visits), self.assertRaises(ValueError):
                routes(current, visits)
        self.assertEqual(routes(current, (0, 5, 5)).preview, current)
        for record in (replace(current, versions=251), replace(current, versions=1),
                       replace(current, rules=current.rules * 3),
                       replace(current, rules=(replace(current.rules[0], first=0),))):
            with self.assertRaises(ValueError):
                routes(record, ())
        with self.assertRaises(ValueError):
            routes(current, ()).label(-1)


class RoutesCommandTests(unittest.TestCase):
    def test_filter_stays_hidden_and_plan_command_keeps_original_text(self):
        chart = scan(guides())
        actual = plan(chart, chart.select("returned", GLASS))
        with patch.object(revision_map, "prompt", return_value=GLASS):
            options = ("--example", "--list", "returned", "--ask")
            self.assertEqual(invoke(*options, "--plan"), actual.text() + "\n")
            self.assertEqual(invoke(*options, "--routes"), routes(actual, ()).text() + "\n")
            result = invoke(*options, "--routes", 2, 3)
            self.assertEqual(result, routes(actual, (1, 2)).text() + "\n")
            self.assertFalse(any(value in result for value in (TITLE, TURN, GLASS, RIDGE, "2025-06")))

    def test_only_local_version_numbers_within_a_subinterval(self):
        chart = scan(guides()[1:5])
        actual = plan(chart, chart.select())
        options = ("--example", "--interval", 2, 5, "--routes")
        self.assertEqual(invoke(*options, 2), routes(actual, (1,)).text() + "\n")
        for invalid in (0, 5):
            invoke(*options, invalid, status=1)
        for incompatible in ("--sources", "--details", "--plan"):
            with self.assertRaises(SystemExit):
                invoke(*options, incompatible)

    def test_backup_is_read_only(self):
        with tempfile.TemporaryDirectory() as home:
            p = Path(home) / "pages.octopages"
            store = SavedPages(enable_fts=False)
            self.addCleanup(store.close)
            for copy in guides():
                store.save(copy.page, private=False, now=copy.saved_at)
            self.assertEqual(write_backup(store, p), 6)
            original = p.read_bytes()
            self.assertEqual(invoke("--backup", p, "--routes", 2), invoke("--example", "--routes", 2))
            self.assertEqual(list(p.parent.iterdir()), [p])
            self.assertEqual(p.read_bytes(), original)
            secret = secrets.token_hex(12)
            secured = p.with_suffix(".octopagesx")
            self.assertEqual(write_backup(store, secured, password=secret), 6)
            before = secured.read_bytes()
            with patch("examples.backup_review.prompt", return_value=secret):
                self.assertEqual(invoke("--backup", secured, "--routes", 3), invoke("--example", "--routes", 3))
            self.assertEqual(secured.read_bytes(), before)
