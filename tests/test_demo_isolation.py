"""The preview must never seed the normal browser profile."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import QRect

import main
from octobrowse_ui.demo import start


class DemoIsolationTests(unittest.TestCase):
    def test_seed_refuses_ordinary_and_nonempty_stores_before_changes(self):
        browser = Mock(notes=[])
        with tempfile.TemporaryDirectory() as folder:
            browser.store = main.SettingsStore.__new__(main.SettingsStore)
            with self.assertRaisesRegex(ValueError, "temporary profile"):
                start(browser)
            browser.store = main.IsolatedSettingsStore(folder)
            browser.notes = [{"quote": "already saved"}]
            with self.assertRaisesRegex(ValueError, "empty"):
                start(browser)
            browser.notes = []
            browser.saved_pages.usage.return_value.copies = 1
            with self.assertRaisesRegex(ValueError, "empty"):
                start(browser)
            browser.add_tab.assert_not_called()
            browser.save_settings.assert_not_called()

    def test_interactive_demo_uses_temporary_storage_and_preserves_window_visibility(self):
        app, window = Mock(), Mock()
        window.screen.return_value.availableGeometry.return_value = QRect(10, 20, 1280, 800)
        window.rect.return_value = QRect(0, 0, 1240, 730)
        directories: list[Path] = []

        def create(*, settings_store):
            self.assertIsInstance(settings_store, main.IsolatedSettingsStore)
            directories.append(settings_store.directory)
            self.assertTrue(directories[-1].is_dir())
            self.assertFalse(settings_store.path.exists())
            return window

        app.exec.return_value = 0
        with (
            patch.object(main.sys, "argv", ["OctoBrowse.exe", "--research-demo"]),
            patch("main.QApplication", return_value=app) as application,
            patch("main.OctoBrowse", side_effect=create),
            patch("main.QStandardPaths.setTestModeEnabled"),
            patch("main.QCoreApplication.sendPostedEvents"),
            patch("main.resource_path", return_value=Path("__missing_demo_icon__")),
            patch("main.SettingsStore.__init__", side_effect=AssertionError("normal store")),
            patch("octobrowse_ui.demo.start") as seed,
        ):
            self.assertEqual(main.main(), 0)
            application.assert_called_once_with(["OctoBrowse.exe"])
            seed.assert_called_once_with(window)
            window.show.assert_called_once()
            window.resize.assert_called_once_with(1240, 730)
            window.setAttribute.assert_not_called()
            self.assertFalse(directories[0].exists())
