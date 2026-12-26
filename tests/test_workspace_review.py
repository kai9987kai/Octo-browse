"""Coverage, quote status and retained workspace controls."""

from __future__ import annotations

import time
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow, QMessageBox

from octobrowse.evidence import MAX_QUOTE_CHECKS
from octobrowse.readability import ReadablePage
from octobrowse.research import make_research_note
from octobrowse.saved_pages import SavedPages
from octobrowse.workspace_review import build_review
from octobrowse.workspaces import make_workspace
from octobrowse_ui.workspaces import WorkspaceDialog

URL = "https://research.test/survey?year=2026"
SECOND = URL.replace("2026", "2025")
PAGE = ReadablePage("The 42 birds.\n\nEarly\n\nspring. Sand. Sand.", "North shore", URL)


def workspace():
    return make_workspace("Migration", [
        {"url": URL, "title": "Report"}, {"url": SECOND, "title": "Prior year"},
        {"url": URL.replace(".test/", ".TEST:443/") + "#counts", "title": "Counts"},
        {"url": "file:///private/docs/copy.html"}, {"url": "https://user:pass@research.test/"},
    ], now=100.0)


def notes():
    return [
        make_research_note(URL, "Report", quote, "unrelated note commentary")
        for quote in ("The 42 birds.", "Early spring.", "Sand.", "Not in this revision.")
    ] + [make_research_note(SECOND, "Prior report", "Earlier season", "")]


class ReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = SavedPages()
        self.addCleanup(self.store.close)
        self.old, _ = self.store.save(replace(PAGE, text="Earlier survey."), private=False, now=90)
        self.current, _ = self.store.save(PAGE, private=False, now=10)

    def test_groups_only_same_source_tracks_positions_and_uses_insertion_order(self) -> None:
        review = build_review(workspace(), notes(), tuple(reversed(self.store.search())))
        self.assertIn("1 of 2", review.coverage)
        self.assertEqual(review.skipped_tabs, 2)
        first, last = review.sources
        self.assertEqual(first.versions, (self.current.id, self.old.id))
        self.assertEqual(first.tab_numbers, (1, 3))
        self.assertEqual(first.notes, 4)
        self.assertTrue(first.checkable)
        self.assertEqual(last.url, SECOND)
        self.assertFalse(last.checkable)
        self.assertEqual(last.notes, 1)
        self.assertIsNone(last.copy_id)
        self.assertIn("not been checked", review.report({}))
        with self.assertRaises(ValueError):
            first.check(self.old)
        with self.assertRaises(ValueError):
            first.check(replace(self.current, page=replace(PAGE, url=SECOND)))
        result = first.check(self.current)
        self.assertEqual((result.exact, result.normalized, result.missing, result.ambiguous), (1, 1, 1, 1))
        report = review.report({result.copy_id: result})
        for label in ("1 exact", "1 normalized", "1 missing", "1 ambiguous", "No saved text", self.current.timestamp):
            self.assertIn(label, report)
        for private in ("file://", "user:pass", "The 42 birds", "commentary", "Not in this revision", "Earlier season"):
            self.assertNotIn(private, report)

    def test_limit_reports_unchecked_quotes_and_does_not_count_unrelated_notes(self) -> None:
        many = [notes()[0]] * (MAX_QUOTE_CHECKS + 4)
        many.extend([{"url": None}, make_research_note(URL + "&extra", "Other", "Survey", "")])
        source = build_review(workspace(), many, self.store.search()).sources[0]
        result = source.check(self.current)
        self.assertEqual(result.exact, MAX_QUOTE_CHECKS)
        self.assertEqual(result.unchecked, 4)
        self.assertIn("4 unchecked", result.summary)
        self.assertEqual(source.notes, MAX_QUOTE_CHECKS + 4)

    def test_invalid_workspace_and_unsupported_tab(self) -> None:
        with self.assertRaises(ValueError):
            build_review({}, [], [])
        unknown = make_workspace("Local", [{"url": "https://octobrowse.local/"}], now=50.0)
        skipped = build_review(unknown, [], [])
        self.assertFalse(skipped.sources)
        self.assertIn("1 unsupported tab", skipped.coverage)
        self.assertNotIn("octobrowse.local", skipped.report({}))


class WorkspaceViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(["workspace-test"])

    def setUp(self) -> None:
        self.browser = QMainWindow()
        self.addCleanup(self.browser.deleteLater)
        self.store = self.browser.saved_pages = SavedPages()
        self.addCleanup(self.store.close)
        self.browser.notes = notes()
        self.a, _ = self.store.save(PAGE, private=False, now=1)
        self.b, _ = self.store.save(replace(PAGE, url=SECOND, text="Earlier season."), private=False, now=2)
        self.browser.workspaces = [workspace()]
        self.browser.workspace_by_id = lambda key: next(
            (w for w in self.browser.workspaces if w["id"] == key), None,
        )
        for action in (
            "save_current_workspace", "restore_workspace", "export_workspace", "export_workspace_research",
            "open_saved_pages", "save_settings",
        ):
            setattr(self.browser, action, Mock())
        self.dialog = WorkspaceDialog(self.browser)
        self.addCleanup(self.dialog.reject)

    def test_workspace_crud_and_both_exports_remain_available_without_saved_text(self) -> None:
        self.store.clear()
        view = self.dialog
        view._select()
        self.assertFalse(view.check.isEnabled())
        self.assertFalse(view.read.isEnabled())
        self.assertFalse(view.export_reader.isEnabled())
        for control in view.manage[:4]:
            control.click()
        record = self.browser.workspaces[0]
        self.browser.restore_workspace.assert_any_call(record, replace=False)
        self.browser.restore_workspace.assert_any_call(record, replace=True)
        self.browser.export_workspace.assert_called_once_with(record)
        self.browser.export_workspace_research.assert_called_once_with(record)
        view.search.setText("unmatched")
        self.assertFalse(view.sources.count())
        self.assertFalse(any(button.isEnabled() for button in view.manage))
        view._save()
        self.browser.save_current_workspace.assert_called_once()
        self.assertEqual(view.list.count(), 1)
        for answer, remaining in ((QMessageBox.StandardButton.No, 1), (QMessageBox.StandardButton.Yes, 0)):
            with patch.object(QMessageBox, "exec", return_value=answer):
                view._delete()
            self.assertEqual(view.list.count(), remaining)
        self.browser.save_settings.assert_called_once()
        self.assertEqual(len(self.browser.notes), 5)

    def test_batch_checks_each_latest_copy_and_rejects_late_result_after_cancel(self) -> None:
        view = self.dialog
        self.assertTrue(view.export_reader.isEnabled())
        view._check()
        self.assertFalse(view.export_reader.isEnabled())
        old = view.ticket
        view._check()
        self.assertFalse(view.running)
        self.assertTrue(view.export_reader.isEnabled())
        view._received(old, view.review.sources[0].check(self.a))
        self.assertFalse(view.tallies)
        view._check()
        end = time.monotonic() + 6
        while view.running and time.monotonic() < end:
            QTest.qWait(10)
        self.assertFalse(view.running)
        self.assertEqual(set(view.tallies), {self.a.id, self.b.id})
        self.assertEqual(view.tallies[self.b.id].exact, 1)
        with patch.object(QApplication, "clipboard") as clipboard:
            view.copy.click()
            report = clipboard.return_value.setText.call_args.args[0]
        self.assertIn("1 missing", report)
        self.assertNotIn(PAGE.text, report)
        view.sources.setCurrentRow(1)
        view.read.click()
        self.browser.open_saved_pages.assert_called_once_with(copy_id=self.b.id)
        self.assertFalse(view.tallies)

    def test_failure_leaves_restoration_usable(self) -> None:
        with patch.object(self.store, "get", return_value=None):
            self.dialog._check()
        self.assertIn("removed", self.dialog.status.text())
        self.assertFalse(self.dialog.running)
        with patch.object(self.store, "search", side_effect=ValueError("newer schema")):
            self.dialog._select()
        self.assertIn("unavailable", self.dialog.coverage.text())
        self.assertTrue(all(control.isEnabled() for control in self.dialog.manage))
        self.assertFalse(self.dialog.check.isEnabled())
