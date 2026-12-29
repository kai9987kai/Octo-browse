"""Temporary profiles, entry points, late file handles and explicit exit review."""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QLabel, QMessageBox, QPushButton

import main
from octobrowse.temporary import TemporaryProfile
from octobrowse_ui.temporary import TemporaryProbe, TemporarySession, cleanup_warning
from tests.test_trail_view import Frame, wait


class ProfileLifetime(unittest.TestCase):
    def setUp(self):
        outer = tempfile.TemporaryDirectory()
        self.addCleanup(outer.cleanup)
        self.root = Path(outer.name).resolve()
        parent = patch("octobrowse.temporary.tempfile.gettempdir", return_value=str(self.root))
        parent.start()
        self.addCleanup(parent.stop)
        pause = patch("octobrowse.temporary.time.sleep")
        self.pause = pause.start()
        self.addCleanup(pause.stop)

    def test_sessions_cannot_remove_their_siblings(self):
        first, second = TemporaryProfile(), TemporaryProfile(interactive=True)
        self.assertNotEqual(first.directory, second.directory)
        self.assertEqual(first.directory.parent, self.root)
        self.assertTrue(second.directory.name.startswith("octobrowse-temporary-"))
        for p in (first, second):
            (p.directory / "data").write_text("Contents", encoding="utf-8")
        self.assertTrue(first.cleanup())
        self.assertTrue(first.cleanup())
        self.assertFalse(first.directory.exists())
        self.assertTrue((second.directory / "data").is_file())
        self.assertTrue(second.cleanup())

    def test_delayed_file_release_and_explicit_recovery(self):
        profile = TemporaryProfile()
        original = shutil.rmtree
        busy = 2

        def delayed(path):
            nonlocal busy
            self.assertEqual(path, profile.directory)
            if busy:
                busy -= 1
                raise PermissionError("Busy")
            original(path)

        with patch("octobrowse.temporary.shutil.rmtree", side_effect=delayed) as remove:
            self.assertTrue(profile.cleanup())
            self.assertEqual(remove.call_count, 3)
        self.assertFalse(profile.directory.exists())

    def test_failure_has_a_time_limit(self):
        profile = TemporaryProfile()
        with patch("octobrowse.temporary.shutil.rmtree", side_effect=PermissionError) as remove:
            self.assertFalse(profile.cleanup())
            self.assertGreater(remove.call_count, 1)
            self.assertLessEqual(sum(c.args[0] for c in self.pause.call_args_list), 2)
        self.assertTrue(profile.directory.is_dir())
        self.assertTrue(profile.cleanup())

    def test_a_reused_name_never_authorizes_a_second_cleanup(self):
        profile = TemporaryProfile()
        self.assertTrue(profile.cleanup())
        profile.directory.mkdir()
        self.assertTrue(profile.cleanup())
        self.assertTrue(profile.directory.exists())

    def test_identity_rechecked_after_a_failed_attempt(self):
        p = TemporaryProfile()
        original = self.root / "original"
        self.assertEqual(p.directory.parent, original.parent)

        def replace(path):
            self.assertEqual(path, p.directory)
            path.rename(original)
            path.mkdir()
            (path / "other.txt").write_text("Keep", encoding="utf-8")
            raise OSError("Directory changed")

        with patch("octobrowse.temporary.shutil.rmtree", side_effect=replace) as remove:
            self.assertFalse(p.cleanup())
            self.assertEqual(remove.call_count, 1)
        self.assertEqual((p.directory / "other.txt").read_text(encoding="utf-8"), "Keep")
        self.assertTrue(original.exists())

    def test_missing_or_redirected_profile(self):
        p = TemporaryProfile()
        p.directory.rmdir()
        self.assertTrue(p.cleanup())
        q = TemporaryProfile()
        with patch("octobrowse.temporary.os.path.samestat", return_value=False):
            self.assertFalse(q.cleanup())
        self.assertTrue(q.directory.exists())
        self.assertTrue(q.cleanup())

    def entry(self, *, fail=False, crash=False, smoke=False):
        instance, browser, profile = Mock(), Mock(), Mock(directory=self.root)
        profile.cleanup.return_value = not fail
        browser.store.isolated = True
        instance.exec.return_value = 0
        if crash:
            instance.exec.side_effect = RuntimeError("Exit")
        with (
            patch.object(sys, "argv", ["OctoBrowse", "--temporary", *(["--temporary-smoke"] if smoke else [])]),
            patch("main.QApplication", return_value=instance) as application,
            patch("main.QStandardPaths.setTestModeEnabled") as isolated,
            patch("main.QCoreApplication.sendPostedEvents"),
            patch("main.resource_path", return_value=self.root / "missing.ico"),
            patch("main.SettingsStore.__init__", side_effect=AssertionError("ordinary profile")),
            patch("main.OctoBrowse", return_value=browser) as launch,
            patch("octobrowse.temporary.TemporaryProfile", return_value=profile) as make,
            patch("octobrowse_ui.temporary.TemporarySession") as session,
            patch("octobrowse_ui.temporary.TemporaryProbe", return_value=Mock(passed=True)) as probe,
            patch("octobrowse_ui.temporary.cleanup_warning") as warning,
            patch.dict(os.environ, {"OPENAI_API_KEY": "ignore", "NEWS_API_KEY": "ignore"}),
        ):
            if crash:
                with self.assertRaisesRegex(RuntimeError, "Exit"):
                    main.main()
            else:
                self.assertEqual(main.main(), int(fail))
            isolated.assert_called_once_with(True)
            make.assert_called_once_with(interactive=True)
            application.assert_called_once_with(["OctoBrowse"])
            session.assert_called_once_with(browser)
            self.assertEqual(warning.called, fail and not smoke)
            self.assertEqual(probe.called, smoke)
            browser.deleteLater.assert_called_once()
            profile.cleanup.assert_called_once()
            store = launch.call_args.kwargs["settings_store"]
            self.assertIsInstance(store, main.IsolatedSettingsStore)
            settings = store.load()[0]
            self.assertEqual((settings.openai_api_key, settings.news_api_key), ("", ""))

    def test_temporary_entry_does_not_inherit_keys(self):
        self.entry()

    def test_failed_cleanup_reports_to_interactive_user_only(self):
        self.entry(fail=True)
        self.entry(fail=True, smoke=True)

    def test_exception_still_releases_profile(self):
        self.entry(crash=True)


class TemporaryReview(Frame):
    def setUp(self):
        super().setUp()
        self.w.store.isolated = True
        self.w.bookmarks = []
        self.w.todos = []
        self.w.settings.openai_api_key = ""
        self.w.settings.weather_api_key = ""
        self.w.settings.news_api_key = ""
        self.w.open_research_backup = Mock()
        self.w.open_page_backups = Mock()
        self.w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.w.move(-4000, -4000)
        self.w.resize(1150, 740)
        self.w.show()

    def start(self):
        owner = TemporarySession(self.w)
        wait(lambda: owner.panel and owner.panel.isVisible())
        return owner

    def tearDown(self):
        if state := getattr(self.w, "_temporary_session", None):
            state.ending = True
            if state.panel is not None:
                state.panel.reject()
        super().tearDown()

    def test_no_controller_on_normal_or_duplicate_launch(self):
        self.w.store.isolated = False
        with self.assertRaises(ValueError):
            TemporarySession(self.w)
        self.w.store.isolated = True
        self.start()
        with self.assertRaises(ValueError):
            TemporarySession(self.w)

    def test_exit_defaults_to_keeping_work_and_confirms_once(self):
        owner = self.start()
        self.assertTrue(owner.badge.isVisible())
        self.assertIn("Temporary session", self.w.windowTitle())
        owner.panel.keep.click()
        self.assertIsNone(owner.panel)
        self.fill()
        self.w.todos.append("hidden task")
        self.assertFalse(self.w.close())
        d = owner.panel
        self.assertEqual(d.counts, (6, 6, 0, 1))
        self.assertFalse(self.w.close())
        self.assertIs(d, owner.panel)
        self.assertTrue(d.keep.isDefault())
        self.assertFalse(d.end.isDefault())
        self.assertFalse(any("hidden task" in t.text() for t in d.findChildren(QLabel)))
        QTest.keyClick(d.keep, Qt.Key.Key_Escape)
        self.assertFalse(owner.ending)
        self.assertTrue(self.w.isVisible())
        self.assertFalse(self.w.close())
        owner.panel.end.click()
        self.assertTrue(owner.ending)
        wait(lambda: not self.w.isVisible())

    def test_session_backup_returns_to_the_browser(self):
        owner = self.start()
        owner.panel.research.click()
        self.w.open_research_backup.assert_called_once()
        self.assertFalse(self.w.close())
        owner.panel.pages.click()
        self.w.open_page_backups.assert_called_once()
        self.assertFalse(owner.ending)
        self.assertTrue(self.w.isVisible())

    def test_private_tab_hides_standard_data_and_blocks_stale_actions(self):
        self.fill()
        owner = self.start()
        public = owner.panel
        with patch.object(self.w.saved_pages, "usage", side_effect=AssertionError("standard library read")):
            self.w.tabs.setCurrentIndex(1)
            self.assertEqual(owner.panel.counts, ())
            public.route(self.w.open_research_backup)
            self.w.open_research_backup.assert_not_called()
            self.assertFalse(self.w.close())
            self.assertEqual(owner.panel.counts, ())
            self.assertFalse(hasattr(owner.panel, "research"))
        self.w.tabs.setCurrentIndex(0)
        self.assertTrue(owner.panel.closing)
        self.assertEqual(owner.panel.counts, (6, 6, 0, 0))

    def test_unavailable_database_allows_exit_review(self):
        with patch.object(self.w.saved_pages, "usage", side_effect=sqlite3.OperationalError):
            owner = self.start()
            self.assertEqual(owner.panel.counts[1], "?")
            self.assertFalse(self.w.close())
            self.assertTrue(owner.panel.end.isEnabled())

    def test_usable_on_small_windows(self):
        owner = self.start()
        for closing in (False, True):
            owner.show(closing)
            d = owner.panel
            d.resize(480, 390)
            QTest.qWait(30)
            self.assertLessEqual(d.width(), 480)
            self.assertLessEqual(d.height(), 400)
            for control in d.findChildren(QPushButton):
                self.assertTrue(control.isVisible())
                self.assertGreaterEqual(control.width(), control.sizeHint().width())
                self.assertTrue(d.rect().contains(control.geometry()))

    def test_launch_probe_requires_real_controls_and_zero_secrets(self):
        self.start()
        p = TemporaryProbe(self.w)
        p.timer.stop()
        self.w.settings.news_api_key = "unexpected"
        self.assertFalse(p.exercise())
        self.w.settings.news_api_key = ""
        p.check()
        self.assertTrue(p.passed)

    def test_failed_probe_cannot_stall_the_exit_review(self):
        owner = self.start()
        p = TemporaryProbe(self.w)
        with patch.object(p, "exercise", side_effect=RuntimeError("deleted")):
            p.check()
        self.assertFalse(p.passed)
        self.assertTrue(owner.ending)
        self.assertFalse(self.w.isVisible())

    def test_cleanup_warning_uses_plain_text(self):
        seen = []
        with patch.object(QMessageBox, "exec", new=lambda box: seen.append((box.textFormat(), box.informativeText()))):
            cleanup_warning(Path("Folder & <Example>"))
        self.assertEqual(seen, [(Qt.TextFormat.PlainText, "Folder & <Example>")])
