"""Local command search, optional pins, and a reference derived from live keys."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow, QToolBar, QWidget

from main import BrowserCommand, BrowserSettings, CommandPalette, IsolatedSettingsStore, SettingsDialog
from octobrowse.commands import MAX_PINS, CommandInfo, load_pins, rank_commands
from octobrowse_ui.chrome import colors


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.entries = [
            CommandInfo("Review research board", "quotes check", "Research", "Check changes"),
            CommandInfo("Research backup", "restore boards", "Research", "Encrypt notes"),
            CommandInfo("Research boards", "notes quotes review", "Research", "See cards", "Ctrl+Alt+R"),
            CommandInfo("Summarize page on device", "offline", "Research", "Local reading"),
            CommandInfo("Summarize page", "OpenAI", "Research", "Use OpenAI"),
        ]

    def test_empty_order_explicit_pins_and_all_legacy_substrings(self):
        pins = ("Research backup", "Research boards")
        self.assertEqual(rank_commands(self.entries, ""), (list(range(5)), False))
        self.assertEqual(rank_commands(self.entries, "", pins)[0], [1, 2, 0, 3, 4])
        self.assertEqual(rank_commands(self.entries, "research boards", pins), ([2, 1], False))
        self.assertEqual(rank_commands(self.entries, "Q UoTes  review")[0], [0, 2])
        self.assertEqual(rank_commands(self.entries, "ctrl+alt+r"), ([2], False))
        self.assertEqual(rank_commands(self.entries, "Ctrl Alt R"), ([2], False))
        self.assertEqual(rank_commands(self.entries, "EneRy"), ([], False))
        self.assertEqual(rank_commands(self.entries, "encrypt restore"), ([1], False))
        self.assertEqual(rank_commands(self.entries, "summarize page")[0], [3, 4])
        self.assertEqual(rank_commands(self.entries, "OpenAI")[0], [4])

    def test_typos_never_compete_with_a_literal_or_match_very_short_keys(self):
        for phrase in ("borads", "researhc boards", "boardz", "reseach", "boardss"):
            with self.subTest(phrase=phrase):
                matches, suggestion = rank_commands(self.entries, phrase)
                self.assertTrue(suggestion)
                self.assertIn(2, matches)
        for phrase in ("boad", "b0ards", ".*", "xxxxyyyyy", " ", "unknown"*500):
            self.assertFalse(rank_commands(self.entries, phrase)[1])
        self.assertEqual(rank_commands(self.entries, "boards")[1], False)
        self.assertEqual(rank_commands([], ""), ([], False))

    def test_bounded_unique_command_names(self):
        self.assertEqual(load_pins(None), ())
        self.assertEqual(load_pins("not a list"), ())
        self.assertEqual(load_pins([[], None, 1, "name", "name", " title", "\n", "x"*81]), ("name",))
        self.assertEqual(len(load_pins([str(i) for i in range(50)])), MAX_PINS)


class CommandWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = BrowserSettings()
        self.colors = colors(False)
        self.reader_bar = QToolBar(self)
        self.find_toolbar = QToolBar(self)
        self.reader_bar.hide()
        self.view = QWidget(self)
        self.save_settings = Mock(return_value=True)
        self.current_browser = lambda: self.view
        self.calls = []
        self.actions_by_key = {}
        for title, key in (
            ("Command Palette", "Ctrl+K"), ("Keyboard Shortcuts", "F1"), ("Highlight on Board", "Ctrl+Alt+H"),
            ("Tab 9", "Ctrl+9"), ("Next", "Alt+Down"), ("Zoom In", "Ctrl++"), ("Extra", "Ctrl+G"),
        ):
            owner = self.reader_bar if key == "Alt+Down" else self
            action = QAction(title, owner)
            action.setShortcut(key)
            action.triggered.connect(lambda _, k=key: self.calls.append(k))
            owner.addAction(action)
            self.actions_by_key[key] = action
        foreign = QAction("Unrelated", self.view)
        foreign.setShortcut("Ctrl+Q")
        self.view.addAction(foreign)

    def available_commands(self):
        commands = [("Open dashboard", "workspace overview"), ("Highlight on board", "mark Ctrl+Alt+H"),
                    ("Keyboard shortcuts", "help F1"), ("Zoom in", "Ctrl++")]
        commands.extend((f"Entry {n}", "extra") for n in range(8))
        return [BrowserCommand(name, hint, lambda label=name: self.calls.append(label)) for name, hint in commands]


class CommandPaletteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["commands"])

    def setUp(self):
        self.window = CommandWindow()
        self.dialog = CommandPalette(self.window)
        self.dialog.show()
        self.app.processEvents()

    def tearDown(self):
        self.dialog.close()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_spelling_suggestion_only_fills_the_query_then_enter_runs_one_action(self):
        d = self.dialog
        d.search.setText("xxxx")
        self.assertTrue(d.empty.isVisible())
        d.run_selected()
        self.assertFalse(d.run.isEnabled())
        d.search.setText("hihglight")
        self.assertTrue(d.suggesting)
        self.assertFalse(d.pin.isEnabled())
        QTest.keyClick(d.search, Qt.Key.Key_Return)
        self.assertEqual(d.search.text(), "Highlight on board")
        self.assertEqual(self.window.calls, [])
        self.assertTrue(d.isVisible())
        QTest.keyClick(d.search, Qt.Key.Key_Return)
        self.assertEqual(self.window.calls, ["Highlight on board"])
        self.assertFalse(d.isVisible())

    def test_pin_persistence_unpin_category_and_private_tab_guard(self):
        d, w = self.dialog, self.window
        d.modes.button(1).click()
        self.assertIn("No pins", d.empty.text())
        d.mode(0)
        d.category.setCurrentText("Research")
        self.assertEqual(d.results.count(), 1)
        d.pin.click()
        self.assertEqual(d.pins, ("Highlight on board",))
        self.assertEqual(w.settings.pinned_commands, d.pins)
        d.mode(0)
        self.assertIn("Pinned", d.results.item(0).text())
        d.mode(1)
        self.assertEqual(d.results.count(), 1)
        w.view.setProperty("private", True)
        d.toggle_pin()
        d.update_actions()
        self.assertFalse(d.pin.isEnabled())
        w.save_settings.assert_called_once()
        w.view.setProperty("private", False)
        d.update_actions()
        w.save_settings.return_value = False
        d.toggle_pin()
        self.assertEqual(w.settings.pinned_commands, ("Highlight on board",))
        self.assertIn("unchanged", d.feedback.text())
        w.save_settings.return_value = True
        d.pin.click()
        self.assertFalse(d.pins)
        self.assertFalse(w.settings.pinned_commands)

    def test_full_pin_list_never_evicts_and_settings_dialog_preserves_it(self):
        d, w = self.dialog, self.window
        for i in range(MAX_PINS):
            d.search.setText(f"Entry {i}")
            d.pin.click()
        prior = d.pins
        d.search.setText("Zoom in")
        d.pin.click()
        self.assertEqual(len(d.pins), MAX_PINS)
        self.assertEqual(d.pins, prior)
        self.assertIn("Unpin", d.feedback.text())
        with tempfile.TemporaryDirectory() as folder:
            store = IsolatedSettingsStore(Path(folder))
            store.save(w.settings, [], [], [], {}, [], {}, {}, [], {}, [])
            settings = store.load()[0]
            self.assertEqual(settings.pinned_commands, prior)
            self.assertNotIn("Zoom in", store.path.read_text(encoding="utf-8"))
            settings.pinned_commands = ()
            store.save(settings, [], [], [], {}, [], {}, {}, [], {}, [])
            self.assertNotIn("pinned_commands", store.path.read_text(encoding="utf-8"))
        settings_dialog = SettingsDialog(w.settings, w)
        self.assertEqual(settings_dialog.to_settings(w.settings).pinned_commands, prior)

    def test_live_keyboard_bindings_only_filter_copy_and_context(self):
        d, w = self.dialog, self.window
        d.search.setText("F1")
        d.run_selected()
        self.assertTrue(d.reference)
        self.assertEqual({info.key for info in d.guide}, set(w.actions_by_key))
        self.assertNotIn("Ctrl+Q", d.bindings)
        d.search.setText("last tab")
        self.assertIn("Ctrl+9", d.results.item(0).text())
        with patch.object(QApplication, "clipboard") as clipboard:
            d.copy.click()
            clipboard.return_value.setText.assert_called_once_with("Ctrl+9\tGo to last tab\tTabs")
        d.search.setText("Alt+Down")
        d.run_selected()
        self.assertFalse(d.run.isEnabled())
        self.assertFalse(w.calls)
        w.reader_bar.show()
        d.update_actions()
        self.assertTrue(d.run.isEnabled())
        d.search.setText("Ctrl+K")
        d.run_selected()
        self.assertFalse(d.reference)
        self.assertFalse(w.calls)
        d.mode(2)
        d.search.setText("Ctrl++")
        d.run_selected()
        self.assertEqual(w.calls, ["Ctrl++"])
