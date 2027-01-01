"""Exercise plain and password-protected Saved Pages backups without importing them."""

import contextlib
import io
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from examples import backup_review, revision_map
from octobrowse.page_archive import write_backup
from octobrowse.readability import ReadablePage
from octobrowse.reading_plan import plan
from octobrowse.revision_map import scan
from octobrowse.ridge_lesson import GLASS, RIDGE, TURN, guides
from octobrowse.saved_pages import SavedPages


def invoke(*args, status=0):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        actual = revision_map.run([str(a) for a in args])
    if status != actual:
        raise AssertionError((actual, out.getvalue()))
    return out.getvalue()


class RevisionCliTests(unittest.TestCase):
    def test_plan_uses_the_exact_map_scope_and_only_discloses_counts(self):
        chart = scan(guides())
        options = ("--example", "--plan")
        for args, rows in (((), chart.select()), (("--list", "order"), chart.select("order")), (("--row", 4), (3,))):
            result = invoke(*options, *args)
            self.assertEqual(result, plan(chart, rows).text() + "\n")
            self.assertFalse(any(s in result for s in (RIDGE, GLASS, TURN)))
        with patch.object(revision_map, "prompt", return_value="blue star"):
            self.assertIn("3 of 6", invoke(*options, "--list", "all", "--ask"))
        with patch.object(revision_map, "prompt", return_value="unmatched needle"):
            self.assertIn("No paragraphs", invoke(*options, "--list", "order", "--ask"))
        self.assertIn("2 of 2", invoke(*options, "--interval", 2, 3, "--list", "all"))
        for invalid in (0, 22):
            invoke(*options, "--row", invalid, status=1)
        for incompatible in (("--sources",), ("--turn", 1), ("--details",), ("--check", "report.html"),
                             ("--html", "report.html"), ("--list", "all", "--row", 4)):
            with self.assertRaises(SystemExit):
                invoke(*options, *incompatible)

    def test_example_and_selection_by_number(self):
        self.assertNotIn(GLASS, invoke("--example"))
        self.assertIn(GLASS, invoke("--example", "--details"))
        self.assertIn("Source 1   ·   6 saves", invoke("--example", "--sources"))
        self.assertIn("Row 9", invoke("--example", "--list", "order"))
        self.assertIn(TURN, invoke("--example", "--list", "order", "--details"))
        self.assertIn("v4 and v5", invoke("--example", "--row", 9, "--turn", 2))
        with patch.object(revision_map, "prompt", return_value="lantern"):
            self.assertIn("1 of 21", invoke("--example", "--list", "all", "--ask"))
        for selection in (("--source", 2), ("--row", -1), ("--row", 3, "--turn", 1), ("--interval", 6, 1),
                          ("--interval", 2, 5, "--check", "missing.html")):
            self.assertIn("Could not complete", invoke("--example", *selection, status=1))
        for combination in (("--sources", "--list", "all"), ("--ask",), ("--list", "all", "--row", 2)):
            with self.assertRaises(SystemExit):
                invoke("--example", *combination)

    def test_compare_after_review_never_overwrites(self):
        with tempfile.TemporaryDirectory() as name:
            target = Path(name, "local.html")
            invoke("--example", "--html", target)
            before = target.read_bytes()
            self.assertIn("Exact document", invoke("--example", "--check", target))
            self.assertIn("Different", invoke("--example", "--check", target, "--details", status=1))
            invoke("--example", "--row", 5, "--html", target, status=1)
            self.assertEqual(target.read_bytes(), before)
            invoke("--backup", target, status=1)

    def test_previews_preserve_both_archives_and_leave_the_library_alone(self):
        secret = secrets.token_hex(12)
        with tempfile.TemporaryDirectory() as name:
            store = SavedPages(enable_fts=False)
            self.addCleanup(store.close)
            for page in guides():
                store.save(page.page, private=False, now=page.saved_at)
            store.save(ReadablePage("Not included.", "Other", RIDGE + "?edition=elsewhere"), private=False)
            plain = Path(name, "collection.octopages")
            protected = Path(name, "copies.octopagesx")
            self.assertEqual(write_backup(store, plain), 7)
            self.assertEqual(write_backup(store, protected, password=secret), 7)
            originals = (plain.read_bytes(), protected.read_bytes(), store.snapshot())
            self.assertNotIn(GLASS.encode(), originals[1])
            self.assertIn("Source 2   ·   6 saves", invoke("--backup", plain, "--sources"))
            self.assertNotIn(RIDGE, invoke("--backup", plain, "--source", 2))
            args = ("--source", 2, "--interval", 2, 6, "--row", 4, "--details")
            expected = invoke("--backup", plain, *args)
            self.assertIn(GLASS, expected)
            self.assertNotIn("elsewhere", expected)
            with patch.object(backup_review, "prompt", return_value=secret) as password:
                actual = invoke("--backup", protected, *args)
                password.assert_called_once()
                self.assertEqual(actual, expected)
                self.assertNotIn(secret, actual)
                self.assertEqual(invoke("--backup", protected, "--source", 2, "--plan"), invoke("--example", "--plan"))
            with patch.object(backup_review, "prompt", return_value=secret + "wrong"):
                refused = invoke("--backup", protected, *args, status=1)
                self.assertNotIn(secret, refused)
                self.assertNotIn(RIDGE, refused)
            self.assertEqual((plain.read_bytes(), protected.read_bytes(), store.snapshot()), originals)
            self.assertEqual(set(Path(name).iterdir()), {plain, protected})
