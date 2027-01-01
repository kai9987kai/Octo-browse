"""Native tab history UI with a controllable, in-memory stand-in for the Qt history."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QObject, QPoint, Qt, QUrl, pyqtSignal
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication, QMainWindow

from octobrowse.journey import STALE
from octobrowse_ui.journey import JourneyDialog, capture, show_journey, travel
from tests.test_map_session import Renderer, View, colors

FIRST = "https://ridge.example.test/timetable"
SECOND = "https://platform.example.test/"
STOPS = (
    FIRST, SECOND + "north", SECOND + "signin", FIRST, FIRST + "#view",
    "about:blank", SECOND + "%C3%89t%C3%A9", FIRST + "#finish",
)


class Tabs(QObject):
    currentChanged = pyqtSignal(int)
    page_fullscreen = False

    def indexOf(self, _view):
        return 0


class History:
    def __init__(self):
        self.addresses = list(STOPS)
        self.titles = ["Guide"] * len(STOPS)
        self.titles[1] = "<img src='https://outside.example.test/'>"
        self.index = 3
        self.reads = []
        self.visits = []

    def itemAt(self, i):
        self.reads.append(i)
        url = QUrl(self.addresses[i])
        return SimpleNamespace(index=i, url=lambda: url, originalUrl=lambda: url, title=lambda: self.titles[i],
                               lastVisited=lambda: SimpleNamespace(toMSecsSinceEpoch=lambda: i * 10),
                               isValid=lambda: True)

    def count(self):
        return len(self.addresses)

    def currentItemIndex(self):
        return self.index

    def goToItem(self, item):
        self.visits.append(item.index)


class JourneyWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["tab-journey"])

    def setUp(self):
        b = self.b = QMainWindow()
        b.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        b.move(-4000, -4000)
        b.shutting_down = False
        b.set_status = Mock()
        b.colors = colors(False)
        b.is_internal_url = lambda url: False
        b.tabs = Tabs(b)
        view = self.view = View(FIRST, "Local")
        view.setProperty("document_generation", 4)
        view.setProperty("load_ok", True)
        view.isVisible = Mock(return_value=True)
        profile = self.profile = Mock()
        profile.isOffTheRecord.return_value = False
        b.profile_for_tab = Mock(return_value=profile)
        b.current_browser = Mock(return_value=view)
        self.page = Renderer(profile)
        view.page.return_value = self.page
        self.history = History()
        self.page.history = Mock(return_value=self.history)
        self.addCleanup(b.deleteLater)
        self.addCleanup(b.close)

    def dialog(self, mode="all"):
        dialog = JourneyDialog(self.b, *capture(self.b), mode)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        dialog.move(-4000, -4000)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_keyboard_skips_hidden_entries_and_preserves_offsets(self):
        d = self.dialog()
        self.assertEqual((d.bar.index, d.bar.visible), (3, (0, 1, 3, 4, 6, 7)))
        self.assertFalse(d.go.isEnabled())
        for key, position in ((Qt.Key.Key_Left, 1), (Qt.Key.Key_Home, 0), (Qt.Key.Key_Left, 0),
                              (Qt.Key.Key_End, 7), (Qt.Key.Key_Right, 7), (Qt.Key.Key_Left, 6)):
            QTest.keyClick(d.bar, key)
            self.assertEqual(d.bar.index, position)
        self.assertIn("Forward 3", d.go.text())
        self.assertEqual(d.detail.toPlainText(), STOPS[6])
        QTest.keyClick(d.bar, Qt.Key.Key_Left, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(d.bar.index, 6)
        d.here.click()
        self.assertEqual(d.bar.index, 3)
        self.assertFalse(self.history.visits)

    def test_origin_hops_pointer_and_exact_paths_in_both_themes(self):
        for dark in (False, True):
            self.b.colors = colors(dark)
            d = self.dialog()
            d.before.click()
            self.assertEqual(d.bar.index, 1)
            self.assertIn("<img src=", d.info.text())
            self.assertEqual(d.info.textFormat(), Qt.TextFormat.PlainText)
            d.after.click()
            self.assertEqual(d.bar.index, 3)
            d.after.click()
            self.assertEqual(d.bar.index, 6)
            d.resize(530, 535)
            self.app.processEvents()
            self.assertFalse(d.grab().isNull())
            QTest.mouseClick(d.bar, Qt.MouseButton.LeftButton, pos=QPoint(round(d.bar.position(4)), 20))
            self.assertEqual(d.bar.index, 4)
            self.assertIn("#view", d.list.currentItem().text())
            self.assertIn("#view", d.list.currentItem().data(Qt.ItemDataRole.AccessibleTextRole))
            d.reject()
            self.assertFalse(d.watch.isActive() or self.history.visits)

    def test_empty_filter_with_enter_never_travels(self):
        d = self.dialog("repeats")
        self.assertEqual(d.bar.visible, (0, 3))
        self.assertIn("Visit 2 of 2", d.info.text())
        d.search.setText("No results")
        self.assertFalse(d.go.isEnabled() or d.before.isEnabled() or d.after.isEnabled())
        self.assertFalse(d.detail.toPlainText())
        QTest.keyClick(d.search, Qt.Key.Key_Return)
        d.confirm()
        self.assertTrue(d.isVisible())
        self.assertIsNone(d.target)
        d.here.click()
        d.search.setText("e\u0301te\u0301")
        self.assertEqual(d.bar.visible, (6,))
        self.assertEqual(d.go.text(), "Go Forward 3")
        self.assertFalse(self.history.visits)

    def test_history_update_or_page_change_closes_without_travel(self):
        for signal, args in ((self.b.tabs.currentChanged, (1,)), (self.page.titleChanged, ("new",)),
                             (self.page.urlChanged, (QUrl(SECOND),)), (self.page.loadStarted, ()),
                             (self.page.renderProcessTerminated, (1, 1)), (self.page.lifecycleStateChanged, (1,))):
            d = self.dialog("back")
            signal.emit(*args)
            d.confirm()
            self.assertFalse(d.isVisible() or d.watch.isActive())
            self.assertTrue(d.stale and d.target is None)
        d = self.dialog()
        self.history.addresses.pop()
        d.check()
        self.assertTrue(d.stale)
        self.assertFalse(self.history.visits)

    def test_no_access_to_an_inactive_off_record_or_unrelated_profile(self):
        for name in ("hidden", "private", "full", "sleeping", "loading", "profile", "offline"):
            with self.subTest(name):
                self.view.isVisible.return_value = name != "hidden"
                self.view.setProperty("private", name == "private")
                self.view.setProperty("loading", name == "loading")
                self.b.tabs.page_fullscreen = name == "full"
                self.page.lifecycleState.return_value = (QWebEnginePage.LifecycleState.Frozen if name == "sleeping"
                                                         else QWebEnginePage.LifecycleState.Active)
                self.page.profile.return_value = Mock() if name == "profile" else self.profile
                self.profile.isOffTheRecord.return_value = name == "offline"
                with self.assertRaises(ValueError):
                    capture(self.b)
        self.page.history.assert_not_called()

    def test_current_entry_must_be_eligible_and_agree_with_url(self):
        self.history.index = 1
        with self.assertRaises(ValueError):
            capture(self.b)
        for i in (2, 5):
            self.history.index = i
            with self.assertRaises(ValueError):
                capture(self.b)
        self.assertFalse(self.history.visits)

    def test_zero_to_a_hundred_native_steps_stay_bounded(self):
        self.history.addresses = [FIRST] * 100_000
        self.history.titles = ["Same title"] * 100_000
        self.history.index = 65_500
        doc, snapshot = capture(self.b)
        self.assertEqual(self.history.reads, list(range(65_450, 65_551)))
        self.assertFalse(travel(self.b, doc, snapshot, 65_449))
        self.assertTrue(travel(self.b, doc, snapshot, 65_460))
        self.assertEqual(self.history.visits, [65_460])

    def test_go_uses_exact_history_item_and_fails_closed_after_race(self):
        for reason in ("none", "address", "generation", "cancel"):
            self.history.addresses[0] = FIRST
            self.view.setProperty("document_generation", 4)
            self.b.set_status.reset_mock()

            def activate(dialog, change=reason):
                dialog.select(0)
                if change == "cancel":
                    dialog.reject()
                else:
                    dialog.go.click()
                if change == "address":
                    self.history.addresses[0] = FIRST + "#changed"
                if change == "generation":
                    self.view.setProperty("document_generation", 5)
                return dialog.result()

            with patch.object(JourneyDialog, "exec", activate):
                self.assertEqual(show_journey(self.b), reason == "none")
            if reason in ("address", "generation"):
                self.b.set_status.assert_called_once_with(STALE)
            else:
                self.b.set_status.assert_not_called()
        self.assertEqual(self.history.visits, [0])
