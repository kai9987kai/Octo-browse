"""Reader controls with controllable page callbacks and no real browsing state."""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget

from main import BrowserSettings
from octobrowse.reader import MAX_SIZE, MIN_SIZE, ReaderStyle
from octobrowse.research import make_research_note
from octobrowse_ui.board_dialogs import AddNotesDialog
from octobrowse_ui.reader import WORLD, ReaderBar, ReaderSession, session
from octobrowse_ui.reader_dialogs import AppearanceDialog, PassageDialog

URL = "https://inlet.test/notes"
PARTS = ("Counting at station #2 again.", "🌊 Seabirds over water.", "Notes from the north.")


class View(QWidget):
    def __init__(self, window, private=False):
        super().__init__(window)
        self.address = "https://octobrowse.local/"
        self.document = Mock()
        self.setProperty("generated_page", True)
        self.setProperty("reader", ReaderSession(PARTS, ReaderStyle(), URL, "Inlet"))
        self.setProperty("load_ok", True)
        self.setProperty("private", private)

    def url(self):
        return QUrl(self.address)

    def page(self):
        return self.document


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.shutting_down = self.dark_mode = False
        self._tab_generation = 1
        self.settings = BrowserSettings()
        self.views = [View(self), View(self, private=True)]
        self.view = self.views[0]
        self.tabs = Mock()
        self.tabs.count = lambda: len(self.views)
        self.tabs.widget = self.views.__getitem__
        self.set_status = Mock()
        self.save_settings = Mock(return_value=True)
        self.open_research_capture_dialog = Mock()
        self.bar = ReaderBar(self)
        self.addToolBar(self.bar)
        self.bar.loaded(self.view)
        self.bar.sync(self.view)

    def current_browser(self):
        return self.view


class ReaderControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["reader-test"])

    def setUp(self):
        self.w = Window()
        self.view = self.w.view
        self.bar = self.w.bar
        self.state = session(self.view)
        self.run = self.view.document.runJavaScript

    def tearDown(self):
        self.w.shutting_down = True
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def callback(self):
        args = self.run.call_args.args
        self.assertEqual(args[1], WORLD)
        return args[2]

    def test_bar_belongs_only_to_a_loaded_generated_reader_and_detaches(self):
        self.assertFalse(self.bar.isHidden())
        for key, value in (("internal_page", "dashboard"), ("generated_page", False), ("reader", "forged")):
            original = self.view.property(key)
            self.view.setProperty(key, value)
            self.assertIsNone(session(self.view))
            self.view.setProperty(key, original)
        self.view.address = "https://octobrowse.local.example.test/"
        self.assertIsNone(session(self.view))
        self.bar.sync(self.view)
        self.assertTrue(self.bar.isHidden())
        self.view.address = "https://octobrowse.local/"
        self.view.setProperty("generated_navigation_pending", True)
        self.bar.leave(self.view)
        self.assertIs(session(self.view), self.state)
        self.view.setProperty("generated_navigation_pending", False)
        self.bar.sync(self.view)
        self.bar.leave(self.view)
        self.assertIsNone(self.view.property("reader"))
        self.assertTrue(self.bar.isHidden())
        self.view.document.scrollPositionChanged.disconnect.assert_called_once()
        self.run.reset_mock()
        self.bar.loaded(self.view)
        self.bar.move_by(1)
        self.bar.configure()
        self.bar.choose()
        self.bar.position()
        self.bar.capture()
        self.run.assert_not_called()

    def test_progress_and_late_results_across_tabs(self):
        self.bar.position()
        callback = self.callback()
        callback([2, 61])
        self.assertEqual(self.bar.percent.text(), "61%")
        self.assertEqual(self.state.paragraph, 2)
        callback([0, -1])
        self.assertEqual(self.bar.meter.value(), 100)
        self.w.view = self.w.views[1]
        self.bar.sync(self.w.view)
        self.assertFalse(self.bar.note.isEnabled())
        callback([1, 87])
        callback(None)
        self.assertEqual(self.bar.percent.text(), "")
        self.w.shutting_down = True
        self.bar.position()
        self.w.view.document.runJavaScript.assert_not_called()

    def test_size_clamps_guide_and_choice(self):
        self.bar.resize_text(100)
        self.assertEqual(self.state.style.size, MAX_SIZE)
        self.assertFalse(self.bar.larger.isEnabled())
        self.bar.resize_text(-100)
        self.assertEqual(self.state.style.size, MIN_SIZE)
        self.assertFalse(self.bar.smaller.isEnabled())
        self.bar.following.trigger()
        self.assertTrue(self.state.guide)
        self.assertIn("move(1,null)", self.run.call_args.args[0])
        self.bar.previous.trigger()
        self.assertIn("move(-1,null)", self.run.call_args.args[0])

        def choose(dialog):
            self.assertEqual(dialog.results.currentIndex().row(), 1)
            dialog.search.setText("north")
            dialog.choose()
            return 1

        with patch.object(PassageDialog, "exec", choose):
            self.bar.choose()
            self.callback()(1)
        self.assertIn("move(0,2,[15, 20])", self.run.call_args.args[0])

    def test_pending_passage_picker_ignores_repeated_click_and_navigation(self):
        self.bar.choose()
        first = self.callback()
        self.run.reset_mock()
        self.bar.choose()
        self.run.assert_not_called()
        self.w._tab_generation += 1
        with patch.object(PassageDialog, "exec") as opened:
            first(1)
            opened.assert_not_called()
        self.assertFalse(self.bar.choosing)

    def test_passage_preview_finds_numeric_text_and_exact_utf16_range_after_emoji(self):
        body = "🌊 " + "long " * 2500 + "42 birds in the marsh. " + "far " * 900
        parts = (body,) + ("Another paragraph",) * 53
        dialog = PassageDialog(self.w, parts, 0)
        dialog.search.setText("42")
        self.assertEqual(dialog.proxy.rowCount(), 1)
        self.assertEqual(dialog.match, (12503, 12505))
        self.assertEqual(dialog.excerpt.textCursor().selectedText(), "42")
        self.assertIn("42 birds", dialog.excerpt.toPlainText())
        self.assertLess(len(dialog.excerpt.toPlainText()), 500)
        dialog.search.setText("#42")
        self.assertEqual(dialog.proxy.rowCount(), 1)
        self.assertIsNone(dialog.match)
        self.assertEqual(dialog.excerpt.toPlainText(), "Another paragraph")
        dialog.search.setText("BIRDS")
        self.assertEqual(dialog.excerpt.textCursor().selectedText(), "birds")
        dialog.search.setText(".*")
        self.assertEqual(dialog.proxy.rowCount(), 0)
        self.assertFalse(dialog.excerpt.toPlainText())

    def test_cancel_save_default_write_failure_and_private_guard(self):
        def apply(dialog):
            dialog.reset()
            dialog.fields["font"].setCurrentIndex(1)
            dialog.size_px.setValue(28)
            dialog.remember.setChecked(True)
            return 1

        def cancel(dialog):
            apply(dialog)
            self.assertEqual(self.state.style.font, "sans")
            return 0

        with patch.object(AppearanceDialog, "exec", cancel):
            self.bar.configure()
        self.assertEqual(self.state.style, ReaderStyle())
        self.w.save_settings.assert_not_called()
        with patch.object(AppearanceDialog, "exec", apply):
            self.w.save_settings.return_value = False
            self.bar.configure()
            self.assertEqual(self.state.style.size, 28)
            self.assertEqual(self.w.settings.reader_style, ReaderStyle())
            self.w.save_settings.return_value = True
            self.bar.configure()
            self.assertEqual(self.w.settings.reader_style, self.state.style)
            self.w.view = self.w.views[1]
            self.bar.configure()
            self.assertEqual(self.w.save_settings.call_count, 2)

    def test_switch_or_closed_tab_discards_preview_and_cancels_queued_capture(self):
        self.bar.capture()
        callback = self.callback()

        def swap(dialog):
            dialog.size_px.setValue(35)
            dialog.remember.setChecked(True)
            self.w.view = self.w.views[1]
            self.w.views.remove(self.view)
            self.w._tab_generation += 1
            return 1

        with patch.object(AppearanceDialog, "exec", swap):
            self.bar.configure()
        self.assertEqual(self.state.style, ReaderStyle())
        self.w.save_settings.assert_not_called()
        callback([0, 0, 0, 5])
        self.w.open_research_capture_dialog.assert_not_called()
        self.bar.capture()
        self.w.view.document.runJavaScript.assert_not_called()

    def test_capture_uses_verified_paragraph_boundaries_and_unicode_offsets(self):
        self.bar.capture()
        callback = self.callback()
        callback([1, 1, 2, 5])
        args = self.w.open_research_capture_dialog.call_args.kwargs
        self.assertEqual(args["quote"], "Seabirds over water.\n\nNotes")
        self.assertEqual(args["anchors"][0]["exact"], args["quote"])
        self.assertEqual(self.state.quote([1, 2, 1, 10]), ("Seabirds", len(PARTS[0]) + 4))
        callback([])
        self.assertEqual(self.w.open_research_capture_dialog.call_args.kwargs["quote"], "")
        for invalid in (None, [-1, 0, 0, 5], [0, 2, 0, 2], [0, 4, 1, 90], [1, 0, 0, 2], [True, 0, 1, 1]):
            callback(invalid)
        self.assertEqual(self.w.open_research_capture_dialog.call_count, 2)
        self.state.passages = ("x" * 8200,)
        with self.assertRaisesRegex(ValueError, "8,000"):
            self.state.quote([0, 0, 0, 8100])
        self.w.view = self.w.views[1]
        callback([0, 0, 0, 2])
        self.assertEqual(self.w.open_research_capture_dialog.call_count, 2)

    def test_numbered_and_filtered_passages_keep_source_indices(self):
        dialog = PassageDialog(self.w, PARTS, 1)
        self.assertEqual(dialog.results.currentIndex().row(), 1)
        dialog.search.setText("#2")
        self.assertEqual(dialog.proxy.rowCount(), 1)
        dialog.search.setText("no results")
        dialog.choose()
        self.assertEqual(dialog.chosen, -1)
        dialog.search.setText("o")
        QTest.keyClick(dialog.search, Qt.Key.Key_Up)
        self.assertEqual(dialog.results.currentIndex().row(), 2)
        QTest.keyClick(dialog.search, Qt.Key.Key_Down)
        self.assertEqual(dialog.results.currentIndex().row(), 0)
        dialog.search.setText("SEABIRDS")
        QTest.keyClick(dialog.search, Qt.Key.Key_Return)
        self.assertEqual(dialog.chosen, 1)

    def test_board_note_search_keys_skip_hidden_matches(self):
        notes = [make_research_note(URL, title, "Passage", "") for title in ("West", "East", "West")]
        dialog = AddNotesDialog(self.w, self.w.settings.boards.current, notes)
        dialog.search.setText("west")
        self.assertEqual(dialog.list.currentRow(), 0)
        QTest.keyClick(dialog.search, Qt.Key.Key_Down)
        self.assertEqual(dialog.list.currentRow(), 2)
        QTest.keyClick(dialog.search, Qt.Key.Key_Up)
        self.assertEqual(dialog.list.currentRow(), 0)
        dialog.search.setText("none at all")
        QTest.keyClick(dialog.search, Qt.Key.Key_Down)
        self.assertEqual(dialog.list.currentRow(), -1)
