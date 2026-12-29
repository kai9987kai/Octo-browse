"""A Lab excerpt becomes a normal anchored board note only after explicit, current approval."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import QApplication

from main import OctoBrowse
from octobrowse.boards import Board, ResearchBoards
from octobrowse.cortex.sources import Document
from octobrowse.research import MAX_NOTE_BODY_CHARS, MAX_NOTE_TITLE_CHARS, MAX_RESEARCH_NOTES
from octobrowse.trail_lesson import DEPARTURE, lesson
from octobrowse.trails import trace
from octobrowse_ui.cortex.clip import ClipDialog
from octobrowse_ui.cortex.lab import ResearchLab
from tests.test_cortex_ui import Window
from tests.test_trail_view import wait


class Browser(Window):
    research_source_is_persistable = OctoBrowse.research_source_is_persistable
    research_note_by_id = OctoBrowse.research_note_by_id
    save_research_note = OctoBrowse.save_research_note

    def __init__(self, path):
        super().__init__(path)
        self.profile = Mock()
        self.profile.isOffTheRecord.return_value = False
        for tab in self.tabs.views:
            tab.adapter.profile.return_value = self.profile
        self.profile_for_tab.return_value = self.profile
        self.notes = []
        self.settings = SimpleNamespace(boards=ResearchBoards())
        self.set_status = Mock()
        self.save_settings = Mock(return_value=True)
        self.refresh_current_dashboard = Mock()
        self.refresh_notes_sidebar = Mock()
        self.rebuild_library_index = Mock()
        self.open_evidence_trails = Mock()


class ClipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["clip-test"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Browser(Path(tmp.name))
        self.tab = self.w.current_browser()
        self.lab = ResearchLab(self.w)
        self.w.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.lab)
        self.lab.present()
        self.lab.enable()
        self.sample = lesson()[1][0]
        self.saved = None

    def tearDown(self):
        self.w.shutting_down = True
        self.lab.shutdown()
        if self.lab.queue.active:
            self.assertTrue(self.lab.queue.active.wait(5000))
        self.w.saved_pages.close()
        self.w.close()
        self.w.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def result(self, live=False):
        lab = self.lab
        if live:
            lab.capture()
            self.tab.resolve({"tag": lab.captures.pending.tag, "text": self.sample.page.text})
            lab.captures.timer.stop()
        else:
            self.saved, _ = self.w.saved_pages.save(self.sample.page, private=False)
            lab.add(Document.saved(lab.selection.owner, self.saved, captured=123))
            lab.guard.stop()
        lab.explore.query.setText("last tram research-input")
        lab.search()
        wait(lambda: not lab.queue.active)
        if live:
            wait(lambda: self.tab.callbacks)
            self.tab.resolve(True)
        wait(lambda: lab.result)
        self.assertEqual(lab.current().part.quote, DEPARTURE)
        self.assertTrue(lab.explore.clip.isEnabled())

    def clip(self):
        self.lab.clipping = d = ClipDialog(self.lab, self.lab.current().part)
        d.show()
        self.assertIsNone(d.pending)
        return d

    def test_non_bmp_title_is_displayed_in_full_before_explicit_edit(self):
        title = "🚋" * MAX_NOTE_TITLE_CHARS + "駅"
        self.sample = replace(self.sample, page=replace(self.sample.page, title=title))
        self.result()
        d = self.clip()
        self.assertEqual(d.title.text(), title)
        self.assertIn("Shorten", d.status.text())
        self.assertFalse(d.save.isEnabled())
        d.title.setText(title[:-1])
        self.assertTrue(d.save.isEnabled())
        d.save.click()
        self.assertEqual(self.w.notes[0]["title"], title[:-1])

    def test_saved_version_one_approval_to_trails_no_implicit_text(self):
        self.result()

        def confirm(d):
            d.show()
            self.assertFalse(d.nearby.isChecked() or d.attribution.isChecked())
            self.assertEqual(d.quote.toPlainText(), DEPARTURE)
            self.assertFalse(self.w.notes)
            d.save_trace.click()
            return d.result()

        with patch.object(ClipDialog, "exec", confirm):
            self.lab.explore.clip.click()
        note, = self.w.notes
        self.assertEqual(note["quote"], DEPARTURE)
        self.assertEqual(note["url"], self.sample.page.url)
        self.assertEqual(note["body"], "")
        self.assertEqual(note["anchors"][0]["prefix"], "")
        self.assertEqual(note["anchors"][0]["suffix"], "")
        self.assertNotIn("research-input", str(note))
        self.assertEqual(self.w.settings.boards.current.cards[0].note_id, note["id"])
        self.w.open_evidence_trails.assert_called_once_with(note_id=note["id"])
        checked = trace(self.w.settings.boards.current, self.w.notes, self.w.saved_pages.snapshot())
        self.assertEqual(checked.detail(0, 0).start, self.lab.current().part.start)
        self.assertEqual(checked.tracks[0].category, "current")
        self.assertIsNone(self.lab.clipping)
        self.w.open_saved_pages.assert_not_called()

    def test_optional_context_and_comment_exact_no_silent_shortening(self):
        self.result()
        d = self.clip()
        d.title.clear()
        self.assertFalse(d.save.isEnabled())
        d.title.setText("Weekend change")
        d.comment.setPlainText("a" * (2 * MAX_NOTE_BODY_CHARS + 1))
        self.assertFalse(d.save.isEnabled())
        d.comment.setPlainText("a" * MAX_NOTE_BODY_CHARS)
        self.assertTrue(d.save.isEnabled())
        d.attribution.click()
        self.assertFalse(d.save.isEnabled())
        d.comment.setPlainText("Verify this weekend.")
        d.nearby.click()
        self.assertTrue(d.context.isVisible())
        self.assertIs(d.context.window(), d)
        d.save.click()
        self.assertFalse(d.context.isVisible())
        note, = self.w.notes
        self.assertEqual(note["title"], "Weekend change")
        self.assertIn("Source fingerprint", note["body"])
        self.assertTrue(note["body"].endswith("Verify this weekend."))
        self.assertIn("Friday service", note["anchors"][0]["prefix"])
        self.assertEqual(note["anchors"][0]["offset_hint"], self.lab.current().part.start)
        self.w.open_evidence_trails.assert_not_called()

    def test_saved_missing_after_dialog_shown_is_never_saved(self):
        self.result()
        d = self.clip()
        self.w.saved_pages.delete(self.saved.id)
        d.save.click()
        self.assertFalse(d.isVisible())
        self.assertFalse(self.w.notes or self.lab.selection.documents)
        self.w.save_settings.assert_not_called()

    def test_board_changed_or_full_never_evicts_another_note(self):
        self.result()
        d = self.clip()
        self.w.settings.boards = ResearchBoards((Board("Other"),))
        d.save.click()
        self.assertFalse(d.isVisible())
        self.assertFalse(self.w.notes)
        self.lab.clipping = None
        self.w.notes = [{}] * MAX_RESEARCH_NOTES
        with patch.object(ClipDialog, "exec") as dialog:
            self.lab.save_quote()
        dialog.assert_not_called()
        self.assertIn("full", self.lab.status.text())
        self.w.save_settings.assert_not_called()

    def test_failed_settings_save_does_not_claim_success(self):
        self.result()
        d = self.clip()
        self.w.save_settings.return_value = False
        d.save.click()
        self.assertFalse(self.w.notes or self.w.settings.boards.current.cards)
        self.assertTrue(d.isVisible())
        self.assertIn("Could not save", d.status.text())
        self.w.save_settings.return_value = True
        d.save.click()
        self.assertEqual(len(self.w.notes), 1)

    def test_lesson_examples_disabled_and_private_cannot_open(self):
        self.lab.lesson()
        wait(lambda: self.lab.result)
        self.assertFalse(self.lab.explore.clip.isEnabled())
        with patch.object(ClipDialog, "exec") as dialog:
            self.lab.save_quote()
            self.tab.setProperty("private", True)
            self.lab.save_quote()
        dialog.assert_not_called()
        self.assertFalse(self.w.notes)

    def test_live_submission_waits_for_generation_and_commits_once(self):
        self.result(live=True)
        d = self.clip()
        d.save.click()
        d.submit()
        self.assertIsNotNone(d.pending)
        self.assertFalse(self.w.notes)
        callback, = self.tab.callbacks
        callback(True)
        callback(True)
        self.w.save_settings.assert_called_once()
        self.assertEqual(self.w.notes[0]["quote"], DEPARTURE)
        self.assertFalse(self.w.saved_pages.snapshot())

    def test_live_navigation_during_confirmation_ignores_late_reply(self):
        self.result(live=True)
        d = self.clip()
        d.submit()
        self.tab.setProperty("document_generation", 13)
        self.tab.resolve(True)
        self.assertFalse(d.isVisible() or self.w.notes)
        self.w.save_settings.assert_not_called()

    def test_private_transition_closes_prompt_before_late_success(self):
        self.result(live=True)
        d = self.clip()
        d.submit()
        self.w.tabs.views[1].setProperty("private", True)
        self.w.tabs.setCurrentIndex(1)
        self.tab.resolve(True)
        self.assertFalse(d.isVisible() or self.lab.enabled or self.w.notes)
        self.assertEqual(self.lab.status.text(), "")

    def test_cancel_timeout_and_late_response(self):
        self.result(live=True)
        for action in ("reject", "expired"):
            d = self.clip()
            d.submit()
            getattr(d, action)()
            self.assertIsNone(d.reviewed)
            self.tab.resolve(True)
            self.assertFalse(self.w.notes)

    def test_new_fields_cannot_be_substituted_after_save_click(self):
        self.result(live=True)
        d = self.clip()
        d.submit()
        d.comment.setPlainText("A different comment")
        self.tab.resolve(True)
        self.assertFalse(self.w.notes)
        self.w.save_settings.assert_not_called()

    def test_live_dom_mutation_and_disabled_lab_abstain(self):
        self.result(live=True)
        d = self.clip()
        d.submit()
        self.tab.resolve(False)
        self.assertFalse(d.isVisible() or self.w.notes or self.lab.selection.documents)
        self.lab.disable()
        self.lab.save_quote()
        self.w.save_settings.assert_not_called()
