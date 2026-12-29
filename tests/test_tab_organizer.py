"""Exercise the real Qt strip and organizer against controlled views and stale state."""

from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QEvent, QModelIndex, Qt, QUrl
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication, QMainWindow, QTabWidget, QWidget

from main import OctoBrowse
from octobrowse.boards import Board, ResearchBoards
from octobrowse.tab_order import LIMIT, Order, arrange
from octobrowse_ui.chrome import colors, stylesheet
from octobrowse_ui.tab_moves import _site, apply, capture, undo
from octobrowse_ui.tab_organizer import Organizer, organize


class Strip(QTabWidget):
    page_fullscreen = False

    def __init__(self):
        super().__init__()
        self.setMovable(True)
        self.pairs = {}
        self.refresh_split = Mock()

    def partner(self, view):
        return self.pairs.get(view)


class Page(QWidget):
    def __init__(self, profile, address, title, private=False):
        super().__init__()
        self.setProperty("private", private)
        self.setProperty("raw_title", title)
        self.setProperty("last_active", 10)
        self.setProperty("load_ok", True)
        self.setProperty("document_generation", 1)
        self.url = Mock(return_value=QUrl(address))
        self.page = Mock()
        self.page.return_value.profile.return_value = profile
        self.page.return_value.lifecycleState.return_value = QWebEnginePage.LifecycleState.Active
        if private:
            self.page.side_effect = self.url.side_effect = AssertionError("private access")


class Browser(QMainWindow):
    open_tab_organizer = OctoBrowse.open_tab_organizer

    def __init__(self):
        super().__init__()
        self.shutting_down = False
        self.profile = Mock()
        self.profile.isOffTheRecord.return_value = False
        self.profile_for_tab = Mock(return_value=self.profile)
        self.tabs = Strip()
        self.setCentralWidget(self.tabs)
        self.current_browser = self.tabs.currentWidget
        self.notes = [{"id": "first", "url": "https://beta.test/1#paragraph"}]
        self.settings = SimpleNamespace(boards=ResearchBoards((Board("Weekly").add(["first"]),)))
        self.colors = colors(True)
        self.set_status = Mock()
        self.is_internal_url = Mock(side_effect=lambda url: url.startswith("about:"))

    def add(self, name, title, private=False):
        page = Page(self.profile, name, title, private)
        self.tabs.addTab(page, title)
        return page

    def order(self):
        return tuple(self.tabs.widget(i) for i in range(self.tabs.count()))


class OrganizerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test-tab-organizer"])

    def setUp(self):
        w = self.w = Browser()
        self.tabs = w.tabs
        self.first = w.add("about:blank", "Dashboard")
        self.a = w.add("https://alpha.test/1", "River")
        self.b = w.add("https://beta.test/1", "Field study")
        self.private = w.add("https://private.example/", "Private data", private=True)
        self.c = w.add("https://alpha.test/1", "River")
        self.d = w.add("https://charlie.test/1", "Birds")
        self.e = w.add("https://beta.test/2", "Documents")
        self.before = w.order()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_stable_duplicates_card_order_and_undo_across_dialogs(self):
        spy = QSignalSpy(self.tabs.currentChanged)
        d = Organizer(self.w)
        d.show()
        m = d.model
        self.assertEqual(m.rows, (1, 2, 4, 5, 6))
        self.assertEqual(m.slots[2].card, 1)
        self.assertIn("5 of 5", d.total.text())
        self.assertIn("4 positions", d.total.text())
        self.assertFalse(d.undo.isEnabled())
        self.assertEqual(m.preview.order, (0, 1, 4, 3, 2, 6, 5))
        d.mode.setCurrentText(Order.BOARD.value)
        self.assertIn("Weekly", d.explain.text())
        self.assertEqual(m.preview.order[1], 2)
        d.mode.setCurrentText(Order.SITE.value)
        d.preview.click()
        self.assertTrue(m.proposed)
        self.assertEqual(m.rows, (1, 4, 2, 6, 5))
        d.apply.click()
        self.assertEqual(self.w.order(), (self.first, self.a, self.c, self.private, self.b, self.e, self.d))
        self.assertTrue(d.undo.isEnabled())
        self.assertNotIn("private.example", repr(self.w._tab_order_undo))
        self.assertNotIn("https", repr(self.w._tab_order_undo))
        d.close()
        with patch.object(Organizer, "exec", lambda dlg: dlg.undo.click()):
            self.w.open_tab_organizer()
        self.assertEqual(self.w.order(), self.before)
        self.assertIsNone(self.w._tab_order_undo)
        self.assertFalse(len(spy))
        self.private.page.assert_not_called()
        self.private.url.assert_not_called()

    def test_filter_selects_without_hiding_and_space_includes_current_row(self):
        d = Organizer(self.w)
        d.show()
        d.search.setText("alpha River")
        self.assertEqual(d.model.matching, {1, 4})
        d.matches.click()
        self.assertEqual(d.model.selected, {1, 4})
        self.assertEqual(d.model.rowCount(), 5)
        self.assertFalse(d.apply.isEnabled())
        d.none.click()
        self.assertFalse(d.model.selected)
        d.all.click()
        d.table.setCurrentIndex(d.model.index(1, 0))
        QTest.keyClick(d.table, Qt.Key.Key_Space)
        self.assertNotIn(2, d.model.selected)
        self.assertEqual(d.model.preview.order[2], 2)
        d.search.clear()
        self.assertFalse(d.matches.isEnabled())
        d.mode.setCurrentText(Order.RECENT.value)
        self.assertFalse(d.apply.isEnabled())
        d.mode.setCurrentText(Order.TITLE.value)
        self.assertTrue(d.apply.isEnabled())
        d.resize(520, 520)
        QTest.qWait(30)
        self.assertFalse(d.title.isVisible())
        self.assertFalse(d.grab().isNull())
        d.close()

    def test_accessible_roles_and_proposed_order_is_read_only(self):
        d = Organizer(self.w)
        model = d.model
        self.assertEqual(model.headerData(3, Qt.Orientation.Horizontal), "Page")
        self.assertEqual(model.index(0, 0).data(Qt.ItemDataRole.AccessibleTextRole), "Included")
        self.assertEqual(model.index(0, 3).data(Qt.ItemDataRole.AccessibleTextRole), "River")
        self.assertIsNotNone(model.index(1, 2).data(Qt.ItemDataRole.ForegroundRole))
        self.assertIsNotNone(model.index(1, 2).data(Qt.ItemDataRole.BackgroundRole))
        self.assertFalse(model.flags(QModelIndex()))
        self.assertIsNone(model.data(QModelIndex()))
        self.assertEqual(model.rowCount(model.index(0, 0)), 0)
        d.none.click()
        self.assertIn("Hold", model.index(0, 0).data(Qt.ItemDataRole.AccessibleTextRole))
        d.preview.click()
        self.assertFalse(model.setData(model.index(0, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole))
        self.assertFalse(model.flags(model.index(0, 0)) & Qt.ItemFlag.ItemIsUserCheckable)
        d.close()

    def test_protected_tabs_never_enter_the_preview(self):
        self.a.setProperty("pinned", True)
        self.b.setProperty("loading", True)
        self.c.page.return_value.lifecycleState.return_value = QWebEnginePage.LifecycleState.Discarded
        self.tabs.pairs.update({self.d: self.e, self.e: self.d})
        d = Organizer(self.w)
        self.assertEqual(d.model.rowCount(), 0)
        self.assertIn("No movable", d.total.text())
        self.assertFalse(d.apply.isEnabled())
        self.tabs.pairs.clear()
        self.e.page.return_value.profile.return_value = Mock()
        d.refresh.click()
        self.assertEqual(d.model.rows, (5,))
        self.assertIn("One available", d.total.text())
        self.d.setProperty("ephemeral_path", "local")
        d.refresh.click()
        self.assertEqual(d.model.rowCount(), 0)
        self.c.page.return_value.setLifecycleState.assert_not_called()
        d.close()

    def test_invalid_userinfo_internal_and_control_characters(self):
        self.a.url.return_value = QUrl("https://user:pass@alpha.test/")
        self.b.setProperty("generated_page", True)
        self.c.setProperty("raw_title", "X\u202e<script>\nY")
        self.d.setProperty("document_generation", None)
        self.e.setProperty("last_active", float("nan"))
        state = capture(self.w)
        self.assertIsNone(state.slots[1])
        self.assertIsNone(state.slots[2])
        self.assertIsNone(state.slots[5])
        self.assertEqual(state.slots[4].title, "X <script> Y")
        self.assertEqual(state.slots[6].active_at, 0)
        self.assertEqual(_site(QUrl("https://bücher.test:443/1?x=2")), "https://xn--bcher-kva.test")
        self.assertEqual(_site(QUrl("http://[::1]:8080/path")), "http://[::1]:8080")
        self.assertEqual(_site(QUrl("http://alpha.test:80/")), "http://alpha.test")

    def test_private_and_fullscreen_entry_and_switch(self):
        self.tabs.page_fullscreen = True
        with patch.object(Organizer, "exec") as opened:
            organize(self.w)
            with self.assertRaises(ValueError):
                capture(self.w)
            self.tabs.page_fullscreen = False
            self.tabs.setCurrentWidget(self.private)
            organize(self.w)
        opened.assert_not_called()
        self.tabs.setCurrentWidget(self.first)
        d = Organizer(self.w)
        d.show()
        self.tabs.setCurrentWidget(self.private)
        self.assertFalse(d.isVisible())
        self.private.page.assert_not_called()
        self.private.url.assert_not_called()

    def test_refresh_guard_and_invalid_receipt(self):
        d = Organizer(self.w)
        self.a.setProperty("document_generation", 2)
        d.apply.click()
        self.assertIn("changed", d.status.text())
        self.assertFalse(d.apply.isEnabled())
        self.assertEqual(self.w.order(), self.before)
        d.refresh.click()
        d.apply.click()
        self.b.setProperty("pinned", True)
        d.undo.click()
        self.assertIn("no longer", d.status.text())
        self.assertFalse(d.undo.isEnabled())
        d.refresh.click()
        self.assertIsNone(self.w._tab_order_undo)
        d.close()

    def test_rejected_sequences_and_blocked_strip_make_no_moves(self):
        state = capture(self.w)
        plan = arrange(state.slots, {1, 2, 4, 5, 6}, Order.SITE)
        for p in (replace(plan, order=(0,)), replace(plan, moves=((0, 2),)), replace(plan, moves=((1, 2),))):
            with self.assertRaises(ValueError):
                apply(self.w, state, p)
        self.tabs.tabBar().blockSignals(True)
        with self.assertRaises(ValueError):
            apply(self.w, state, plan)
        self.tabs.tabBar().blockSignals(False)
        self.assertEqual(self.w.order(), self.before)
        receipt = apply(self.w, state, plan)
        self.w.add("https://new.test/", "Added")
        with self.assertRaises(ValueError):
            undo(self.w, receipt)

    def test_interrupted_native_move_rolls_back_only_completed_prefix(self):
        state = capture(self.w)
        plan = arrange(state.slots, {1, 2, 4, 5, 6}, Order.SITE)
        bar = self.tabs.tabBar()
        move = bar.moveTab
        calls = []

        def partial(start, end):
            calls.append((start, end))
            if len(calls) != 2:
                move(start, end)

        with patch.object(bar, "moveTab", partial), self.assertRaises(ValueError):
            apply(self.w, state, plan)
        self.assertEqual(self.w.order(), self.before)
        self.assertEqual(len(calls), 3)
        self.assertTrue(self.tabs.updatesEnabled())

    def test_session_limit_and_window_budget(self):
        for i in range(50):
            self.w.add(f"https://coast.test/{i}", str(100 - i))
        d = Organizer(self.w)
        self.assertEqual(sum(1 for item in d.model.slots if item and item.overflow), 5)
        self.assertIn("ordered separately", d.explain.text())
        with patch.object(self.tabs, "count", return_value=LIMIT + 1):
            d.reload()
        self.assertFalse(d.apply.isEnabled())
        self.assertIn(str(LIMIT), d.total.text())
        d.close()

    def test_fixed_navigation_that_shifts_the_restore_boundary_expires_undo(self):
        with patch("octobrowse_ui.tab_moves.MAX_SESSION_TABS", 3):
            original = capture(self.w)
            plan = arrange(original.slots, {1, 2, 4, 5, 6}, Order.SITE)
            receipt = apply(self.w, original, plan)
            arranged = self.w.order()
            self.assertNotEqual(arranged, self.before)
            self.first.url.return_value = QUrl("https://new.test/")
            with self.assertRaisesRegex(ValueError, "Undo"):
                undo(self.w, receipt)
            self.assertEqual(self.w.order(), arranged)

    def test_narrow_view_and_literal_title_tooltips(self):
        self.w.setStyleSheet(stylesheet(self.w.colors, (Path(__file__).resolve().parents[1] /
                                                        "assets/tab-close.svg").as_posix()))
        self.a.setProperty("raw_title", "<b>Navigation</b>")
        d = Organizer(self.w)
        d.show()
        for width in (970, 545, 480, 970):
            d.resize(width, 515)
            QTest.qWait(35)
            self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0)
            self.assertLessEqual(d.width(), width)
        self.assertIn("&lt;b&gt;Navigation", d.model.index(0, 3).data(Qt.ItemDataRole.ToolTipRole))
        self.assertNotIn("/1", d.model.index(0, 4).data(Qt.ItemDataRole.ToolTipRole))
        d.close()
