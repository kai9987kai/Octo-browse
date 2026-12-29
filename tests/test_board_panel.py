"""Native research-board controls and asynchronous page boundaries with a controllable document."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QInputDialog, QMainWindow, QMenu, QMessageBox

from main import BrowserSettings, OctoBrowse, SettingsDialog
from octobrowse.boards import ROLES, Board, ResearchBoards
from octobrowse.evidence import MAX_QUOTE_CHECKS
from octobrowse.research import MAX_RESEARCH_NOTES, make_research_note
from octobrowse_ui import highlights
from octobrowse_ui.board_dialogs import AddNotesDialog, BoardExportDialog
from octobrowse_ui.boards import BoardPanel
from octobrowse_ui.chrome import colors
from octobrowse_ui.highlights import CAPTURE, CLEAR, CURRENT, WORLD, LiveSource

URL = "https://field.test/report"
OTHER = "https://other.test/report"
QUOTE = "The birds returned."
SECRET = "LOCAL_ONLY_COMMENT"


class View:
    def __init__(self, profile: object, url=URL, private=False):
        self.address = url
        self.props = {"document_generation": 2, "load_ok": True, "private": private}
        self.document = Mock()
        self.document.profile.return_value = profile
        self.document.title.return_value = "Field journal"
        self.document.selectedText.return_value = QUOTE

    def url(self):
        return QUrl(self.address)

    def property(self, key):
        return self.props.get(key)

    def page(self):
        return self.document


class Window(QMainWindow):
    research_note_by_id = OctoBrowse.research_note_by_id
    save_research_note = OctoBrowse.save_research_note
    research_source_is_persistable = OctoBrowse.research_source_is_persistable
    delete_research_note = OctoBrowse.delete_research_note
    is_internal_url = OctoBrowse.is_internal_url

    def __init__(self):
        super().__init__()
        self.shutting_down = False
        self.settings = BrowserSettings()
        self.profile = object()
        self.profile_for_tab = Mock(return_value=self.profile)
        self.view = View(self.profile)
        self.views = [self.view]
        self._tab_generation = 1
        self.tabs = SimpleNamespace(
            indexOf=lambda view: self.views.index(view) if view in self.views else -1, count=lambda: len(self.views),
            widget=self.views.__getitem__, setCurrentIndex=self.activate,
        )
        self.notes = [
            make_research_note(URL, "Field journal", QUOTE, SECRET, note_id="a"),
            make_research_note(OTHER, "Second study", "Nothing changed.", "", note_id="b"),
            make_research_note(URL, "New count", "Birds seen twice.", "notes", note_id="c"),
            make_research_note("file:///local", "Draft", "", "No quote", note_id="d"),
        ]
        self.set_status = Mock()
        self.open_quote_history = Mock()
        self.open_research_backup = Mock()
        self.open_research_capture_dialog = Mock()
        self.open_research_note = Mock()
        self.refresh_notes_sidebar = Mock()
        self.refresh_current_dashboard = Mock()
        self.rebuild_library_index = Mock()
        self.save_settings = Mock(return_value=True)
        self.board_panel = BoardPanel(self)
        self.board_panel.apply_colors(colors(False))
        self.setCentralWidget(self.board_panel)
        self.resize(390, 760)
        self.show()
        self.open_panel(self.board_panel)

    def current_browser(self):
        return self.view

    def activate(self, index):
        self._tab_generation += 1
        self.view = self.views[index]
        self.board_panel.page_changed()

    def add_tab(self, url, title, private):
        self.views.append(View(self.profile, url.toString(), private))
        self.activate(len(self.views) - 1)
        return self.view

    def open_panel(self, panel):
        panel.show()

    def toggle_panel(self, panel):
        panel.setVisible(not panel.isVisible())


class BoardPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["board-test"])

    def setUp(self):
        self.w = Window()
        self.p = self.w.board_panel
        self.js = self.w.view.document.runJavaScript
        self.app.processEvents()

    def tearDown(self):
        self.w.shutting_down = True
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def callback(self):
        args = self.js.call_args.args
        self.assertEqual(args[1], WORLD)
        return args[2]

    def scan(self, data):
        self.p.marks.timer.stop()
        self.p.marks._scan()
        self.callback()(data)

    def test_board_lifecycle_membership_roles_keys_filter_and_reload(self):
        p = self.p
        self.assertTrue(p.empty.isVisible())
        with patch.object(QInputDialog, "getText", side_effect=[("Book", True), ("Book two", True)]):
            p.new.click()
            p.create(rename=True)
        self.assertEqual(p.picker.currentText(), "Book two")
        with patch.object(QInputDialog, "getText", return_value=("My research", True)), \
                patch.object(QMessageBox, "information") as message:
            p.create()
            message.assert_called_once()
        p.add(["a", "b", "c", "d"])
        self.assertTrue(p.cards.isVisible())
        self.assertEqual(p.cards.count(), 4)
        self.assertEqual(p.stats.text(), "4 cards · 2 sources")
        self.assertEqual(p.source.text(), "Locate")
        p.classify("Question")
        p.search.setText("question RETURNED")
        self.assertEqual(p.cards.count(), 1)
        self.assertEqual(p.selected_id, "a")
        p.move_card(1)
        self.assertEqual(p.board.cards[0].note_id, "a")
        p.search.clear()
        p.here.click()
        self.assertEqual(p.cards.count(), 2)
        self.w.view.address = OTHER
        p.page_changed()
        self.assertEqual(p.cards.count(), 1)
        self.assertEqual(p.selected_id, "b")
        p.here.click()
        p.cards.setCurrentRow(0)
        p.cards.setFocus()
        QTest.keyClick(p.cards, Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(p.board.cards[1].note_id, "a")
        self.assertEqual(p.selected_id, "a")
        QTest.keyClick(p.cards, Qt.Key.Key_F2)
        self.w.open_research_capture_dialog.assert_called_once()
        p.history.click()
        self.w.open_quote_history.assert_called_once_with("a")
        QTest.keyClick(p.cards, Qt.Key.Key_Delete)
        self.assertEqual(len(p.board.cards), 3)
        self.assertIsNotNone(self.w.research_note_by_id("a"))
        p.undo.click()
        self.assertEqual(p.board.cards[1].role, "Question")
        p.picker.setCurrentIndex(0)
        self.assertFalse(p.board.cards)
        p.picker.setCurrentIndex(1)
        self.assertEqual(p.cards.count(), 4)
        p.cards.setCurrentRow(3)
        self.assertFalse(p.history.isEnabled())
        p.source.click()
        self.w.open_research_note.assert_called_once_with("d")
        self.app.processEvents()
        self.assertFalse(p.grab().isNull())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            p.delete()
        self.assertEqual(p.library, ResearchBoards())
        self.assertEqual(len(self.w.notes), 4)
        p.undo.click()
        self.assertEqual(p.cards.count(), 4)
        self.assertEqual(SettingsDialog(self.w.settings, self.w).to_settings(self.w.settings).boards, p.library)

    def test_context_actions_dialog_routing_and_native_drop(self):
        p = self.p
        p.add(["a", "b"])
        p.cards.setCurrentRow(1)
        self.app.processEvents()
        menus = []
        with patch.object(QMenu, "exec", lambda menu, *_: menus.append(menu)):
            p.more.click()
            p.context_menu(p.cards.visualItemRect(p.cards.item(0)).center())
        self.assertEqual([action.text() for action in menus[0].actions()],
                         ["Rename board…", "Research backup…", "", "Delete board…"])
        menus[0].actions()[1].trigger()
        self.w.open_research_backup.assert_called_once()
        self.assertEqual(p.selected_id, "a")
        next(a for a in menus[1].actions() if a.text() == "Idea").trigger()
        self.assertEqual(p.board.cards[0].role, "Idea")
        model = p.cards.model()
        root = model.index(-1, -1)
        self.assertTrue(model.moveRows(root, 0, 1, root, 2))
        self.app.processEvents()
        self.assertEqual(p.board.cards[1].note_id, "a")

        def choose(dialog):
            dialog.list.item(1).setCheckState(Qt.CheckState.Checked)
            dialog.kind.setCurrentText("Follow-up")
            return 1

        with patch.object(AddNotesDialog, "exec", choose):
            p.add_notes.click()
        self.assertEqual(p.board.cards[-1].role, "Follow-up")
        with patch.object(BoardExportDialog, "exec", return_value=1) as opened:
            p.export.click()
            opened.assert_called_once()

    def test_notes_keep_board_links_consistent_before_first_panel_open(self):
        w = self.w
        self.p.hide()
        del w.board_panel
        self.addCleanup(setattr, w, "board_panel", self.p)
        created = w.save_research_note(url=URL, title="Before opening", quote=QUOTE, add_to_board=True)
        self.assertEqual(w.settings.boards.current.cards[0].note_id, created["id"])
        edited = w.save_research_note(url=URL, title="Edited", quote=QUOTE, note_id=created["id"])
        self.assertEqual(edited["title"], "Edited")
        original = w.settings.boards
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.save_settings.return_value = False
            self.assertFalse(w.delete_research_note(created["id"]))
            self.assertEqual(w.settings.boards, original)
            self.assertEqual(w.research_note_by_id(created["id"]), edited)
            w.save_settings.return_value = True
            self.assertTrue(w.delete_research_note(created["id"]))
        self.assertFalse(w.settings.boards.current.cards)
        self.assertNotIn("board_panel", vars(w))

    def test_temporary_location_never_turns_on_another_page_or_card(self):
        p, w = self.p, self.w
        p.add(["a", "b", "c"])
        p.visible_marks.click()
        self.assertFalse(w.settings.board_highlights)
        self.assertEqual(p.source.text(), "Locate once")
        p.source.click()
        self.assertEqual(p.visible_marks.text(), "Only this card")
        self.scan({"text": f"{QUOTE} Birds seen twice."})
        self.callback()(1)
        self.assertEqual(p.cards.delegate.labels, {"a": "Marked"})
        self.assertFalse(w.settings.board_highlights)
        p.cards.setCurrentRow(1)
        p.source.click()
        self.assertFalse(p.visible_marks.isChecked())
        self.assertFalse(p.preview_note)
        self.assertFalse(p.marks.timer.isActive())
        self.assertEqual(p.source.text(), "Locate once")
        p.source.click()
        self.assertTrue(p.visible_marks.isChecked())
        p.hide()
        p.show()
        self.assertFalse(p.visible_marks.isChecked())
        self.assertFalse(w.settings.board_highlights)
        w.view.props["private"] = True
        p.page_changed()
        self.assertFalse(p.visible_marks.isEnabled())
        p.visible_marks.click()
        self.assertFalse(w.settings.board_highlights)

    def test_explicit_highlight_preference_survives_settings_and_failed_save_stays_local(self):
        p, w = self.p, self.w
        p.visible_marks.click()
        dialog = SettingsDialog(w.settings, w)
        self.assertFalse(dialog.to_settings(w.settings).board_highlights)
        dialog.deleteLater()
        alternative = BoardPanel(w)
        self.assertFalse(alternative.visible_marks.isChecked())
        alternative.deleteLater()
        w.save_settings.return_value = False
        p.visible_marks.click()
        self.assertFalse(w.settings.board_highlights)
        self.assertIn("Could not save", w.set_status.call_args.args[0])
        self.assertTrue(p.visible_marks.isChecked())

    def test_transaction_failure_note_consistency_delete_and_capacity(self):
        p, w = self.p, self.w
        p.add(["a"])
        p.change(p.library.create("Another"))
        p.add(["a"])
        old = p.library
        original = w.notes.copy()
        w.save_settings.return_value = False
        p.remove_card()
        self.assertEqual(p.library, old)
        self.assertIsNone(w.save_research_note(url=URL, title="Lost", quote="Unwritten", add_to_board=True))
        self.assertEqual(w.notes, original)
        self.assertEqual(p.library, old)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.assertFalse(w.delete_research_note("a"))
        self.assertEqual(w.notes, original)
        w.save_settings.return_value = True
        edited = w.save_research_note(url=URL, title="New title", quote=QUOTE, note_id="a")
        self.assertEqual(edited["created_at"], original[0]["created_at"])
        self.assertIn("New title", p.cards.currentItem().text())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(w.delete_research_note("a"))
        self.assertTrue(all(not board.cards for board in p.library.boards))
        self.assertFalse(p.undo.isEnabled())
        w.notes = [make_research_note(URL, "Full", "text", "", note_id=str(i)) for i in range(MAX_RESEARCH_NOTES)]
        p.add(["0"])
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            self.assertIsNone(w.save_research_note(url=URL, title="Overflow", quote="New", add_to_board=True))
        self.assertEqual(w.notes[0]["id"], "0")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            saved = w.save_research_note(url=URL, title="Overflow", quote="New", add_to_board=True)
        self.assertEqual(len(w.notes), MAX_RESEARCH_NOTES)
        self.assertEqual([c.note_id for c in p.board.cards], [saved["id"]])

    def test_open_source_reuses_standard_tab_and_ignores_private_view(self):
        p, w = self.p, self.w
        p.add(["b"])
        private = View(w.profile, OTHER, True)
        w.views.append(private)
        p.source.click()
        self.assertIsNot(w.view, private)
        self.assertEqual(w.view.address, OTHER)
        self.assertEqual(len(w.views), 3)
        p.page_changed()
        self.assertEqual(p.marks.focus, "b")
        w.activate(0)
        p.source.click()
        self.assertIs(w.view, w.views[2])
        self.assertEqual(len(w.views), 3)
        w.activate(0)
        w.views[2].props["loading"] = True
        w.views[2].address = ""
        w.views[2].page().requestedUrl.return_value = QUrl(OTHER)
        p.source.click()
        self.assertEqual(len(w.views), 3)
        self.assertIsNotNone(p.pending)
        w.activate(0)
        self.assertIsNone(p.pending)

    def test_highlights_only_send_positions_and_remove_after_mutation(self):
        p = self.p
        p.add(["a", "b", "c"])
        p.classify(ROLES[2])
        self.scan({"text": f"🌊 {QUOTE} Birds seen twice. Birds seen twice.", "clipped": True})
        command = self.js.call_args.args[0]
        self.assertIn("[2, 21, 2, false]", command)
        for private_text in (QUOTE, OTHER, SECRET, "Field journal", "Question", "Birds seen twice."):
            self.assertNotIn(private_text, command)
        self.callback()(1)
        self.assertEqual(p.cards.delegate.labels, {"a": "Marked", "c": "Repeated"})
        self.assertIn("limited scan", p.message.text())
        p.marks._check_visible()
        self.assertEqual(self.js.call_args.args[0], CURRENT)
        self.callback()(True)
        self.assertTrue(p.marks.watch.isActive())
        p.marks._check_visible()
        self.callback()(False)
        self.assertFalse(p.marks.watch.isActive())
        self.assertIn("Page changed", p.message.text())
        self.assertFalse(p.cards.delegate.labels)
        self.assertEqual(self.js.call_args.args, (CLEAR, WORLD))
        p.visible_marks.click()
        self.assertIn("off", p.message.text())
        p.source.click()
        self.assertTrue(p.visible_marks.isChecked())
        self.scan({"text": "Unrelated"})
        self.callback()(0)
        self.assertIn("Not found", p.message.text())
        p.refresh_marks.click()
        self.scan({"unsupported": True})
        self.assertIn("unavailable", p.message.text())
        self.scan({"text": QUOTE})
        self.callback()(-2)
        self.assertIn("unavailable", p.message.text())
        p.here.click()
        p.hide()
        self.assertFalse(p.marks.timer.isActive())

    def test_close_and_tab_changes_invalidate_queued_scan_paint_and_watch_callbacks(self):
        p = self.p
        p.add(["a"])
        p.marks._scan()
        scan = self.callback()
        p.hide()
        self.js.reset_mock()
        scan({"text": QUOTE})
        self.js.assert_not_called()
        p.show()
        self.scan({"text": QUOTE})
        painted = self.callback()
        p.marks.refresh()
        painted(1)
        self.assertFalse(p.marks.watch.isActive())
        self.scan({"text": QUOTE})
        self.callback()(1)
        self.assertEqual(p.message.text(), "1 quote marked")
        p.marks._check_visible()
        check = self.callback()
        self.w.view.props["private"] = True
        p.page_changed()
        check(True)
        self.assertFalse(p.marks.watch.isActive())
        self.assertFalse(p.capture.isEnabled())
        self.assertFalse(p.cards.delegate.labels)
        p.marks._scan()
        p.marks._check_visible()

    def test_selection_including_duplicates_must_be_verified_and_remain_current(self):
        p, w = self.p, self.w
        p.hide()
        data = {"text": QUOTE + " " + QUOTE, "start": len(QUOTE) + 1, "end": 2 * len(QUOTE) + 1}
        p.marks.capture()
        self.assertEqual(self.js.call_args.args[0], CAPTURE)
        self.callback()(data)
        self.assertEqual(len(w.notes), 5)
        self.assertTrue(p.isVisible())
        note = w.notes[-1]
        self.assertEqual(note["anchors"][0]["prefix"], QUOTE + " ")
        self.assertEqual(p.selected_id, note["id"])
        p.capture.click()
        self.callback()(data)
        self.assertEqual(len(w.notes), 5)
        self.assertEqual(len(p.board.cards), 1)
        w.view.document.selectedText.return_value = "a" * 8001
        self.js.reset_mock()
        p.marks.capture()
        self.js.assert_not_called()
        w.view.document.selectedText.return_value = ""
        p.marks.capture()
        self.callback()({**data, "verified": True})
        self.assertIn("Already highlighted", w.set_status.call_args.args[0])
        p.marks.capture()
        self.callback()(data)
        self.assertIn("visible article", w.set_status.call_args.args[0])
        w.view.document.selectedText.return_value = QUOTE
        p.marks.capture()
        w.view.document.selectedText.return_value = "a different selection"
        self.callback()(data)
        self.assertIn("changed", w.set_status.call_args.args[0])
        w.view.document.selectedText.return_value = QUOTE
        p.marks.capture()
        self.callback()(None)
        self.assertIn("visible article", w.set_status.call_args.args[0])
        p.marks.capture()
        stale = self.callback()
        p.marks.capture()
        stale(data)
        w.view.props["document_generation"] += 1
        self.callback()(data)
        self.assertIn("changed", w.set_status.call_args.args[0])
        p.marks.capture()
        w._tab_generation += 1
        self.callback()(data)
        self.assertIn("changed", w.set_status.call_args.args[0])
        p.marks.capture()
        w.settings.boards = w.settings.boards.create("Elsewhere")
        self.callback()(data)
        self.assertIn("changed", w.set_status.call_args.args[0])
        self.assertFalse(p.board.cards)
        self.assertEqual(len(w.notes), 5)

    def test_closed_private_generated_incomplete_and_different_profiles_blocked(self):
        w, p = self.w, self.p
        view = w.view
        p.marks.timer.stop()
        self.js.reset_mock()
        for key, bad in (("loading", True), ("load_ok", False), ("generated_page", True), ("private", True)):
            with patch.dict(view.props, {key: bad}):
                p.marks.capture()
                self.assertIsNone(LiveSource.active(w))
        for url in ("https://octobrowse.local/", "https://user:secret@field.test/", "file:///tmp/secret"):
            view.address = url
            p.marks.capture()
        view.address = URL
        view.page().profile.return_value = object()
        p.marks.capture()
        w.views.clear()
        p.marks.capture()
        self.js.assert_not_called()
        self.assertEqual(len(w.notes), 4)

    def test_no_source_quotes_degenerate_selections_priority_limit_and_untrusted_fields(self):
        self.p.add(["b"])
        self.p.marks._scan()
        self.assertIn("No quotes", self.p.message.text())
        self.assertFalse(highlights.targets(self.p.board, self.w.notes, "file:///old"))
        for data, selection in (
            (None, QUOTE), ({"text": "a"}, "a"), ({"text": [], "start": 0, "end": 1}, "x"),
            ({"text": QUOTE, "start": False, "end": 1}, QUOTE),
            ({"text": QUOTE, "start": 0, "end": 1}, QUOTE),
            ({"text": QUOTE, "start": 0, "end": 9999}, QUOTE),
            ({"text": "unselected", "start": 0, "end": 10}, "other"),
        ):
            self.assertIsNone(highlights.selection_anchor(data, selection))
        self.assertIn("%20", highlights.research_url(QUrl(URL + "/test page")))
        notes = [make_research_note(URL, "Doc", "words", "", note_id=str(i)) for i in range(120)]
        items = highlights.targets(Board().add(note["id"] for note in notes), notes, URL, "119")
        self.assertEqual(items[0].note_id, "119")
        self.assertEqual(len(items), MAX_QUOTE_CHECKS + 1)
        self.assertEqual(len(highlights.match("words", items)), MAX_QUOTE_CHECKS)
