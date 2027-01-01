"""Queued callback tests with two public views and one application world."""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, Qt, pyqtSignal
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication, QMainWindow

from octobrowse.post_lesson import EXAMPLES, rates
from octobrowse_ui.chrome import colors
from octobrowse_ui.highlights import WORLD
from octobrowse_ui.table_demo import start
from octobrowse_ui.table_lens import TableLens, show_tables
from octobrowse_ui.table_session import CHANGED, INELIGIBLE
from tests.test_desktop_navigation import View
from tests.test_map_session import Pair, Renderer, Tabs


class Sources(Tabs):
    currentChanged = pyqtSignal(int)

    def partner(self, view):
        if self.active_pair:
            return self.views[1 - self.views.index(view)]
        return None

    def setCurrentWidget(self, view):
        self.active = view


def result(key, side):
    return [key, [[i, fn()[side].payload(), 0] for i, fn in enumerate(EXAMPLES)], 0, False]


class Frame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["TableLens"])

    def setUp(self):
        b = self.browser = QMainWindow()
        self.profile = Mock()
        self.profile.isOffTheRecord.return_value = False
        b.colors = colors(False)
        b.shutting_down = False
        b.profile_for_tab = lambda private: None if private else self.profile
        b.set_status = Mock()
        b.is_internal_url = lambda url: url.startswith("octo:")
        self.views = tuple(View(f"https://{word}.example.test/trail", word) for word in ("one", "two"))
        self.left, self.right = self.views
        self.a = Renderer(self.profile)
        self.b = Renderer(self.profile)
        for view, page in zip(self.views, (self.a, self.b), strict=True):
            view.setProperty("document_generation", 1)
            view.setProperty("load_ok", True)
            view.page.return_value = page
            view.isVisible = Mock(return_value=True)
            view.title = Mock(return_value="Postal report")
        self.tabs = b.tabs = Sources(self.views)
        self.pair = Pair(self.views)
        self.pair.focus = Mock()
        b.current_browser = Mock(return_value=self.left)
        b.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        b.move(-4000, -4000)
        b.show()
        self.lens = TableLens(b)
        self.lens.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.lens.move(-4000, -4000)
        self.lens.show()
        self.s = self.lens.session
        self.addCleanup(b.deleteLater)
        self.addCleanup(b.close)
        self.addCleanup(lambda: not sip.isdeleted(self.lens) and self.lens.close())
        self.app.processEvents()

    def read(self, *, both=False):
        if both:
            self.tabs.active_pair = self.pair
        self.lens.read(both)
        if both:
            self.b.answer(result(self.s.keys[1], 1))
        self.a.answer(result(self.s.keys[0], 0))


class Sessions(Frame):
    def test_open_and_in_memory_examples_only(self):
        self.assertFalse(self.s.docs or self.a.history or self.b.history)
        self.lens.example(0)
        self.assertTrue(self.lens.mix.breakdown.reversal)
        self.assertFalse(self.s.docs or self.a.history or self.b.history)
        self.lens.clear.click()
        self.assertTrue(self.lens.welcome.isVisible())
        self.assertFalse(self.lens.options[0] or self.lens.join)
        self.assertFalse(self.lens.explore.table or self.lens.columns.table or self.lens.groups.table)
        self.assertFalse(any(view.grid.sheet.rows for view in self.lens.linked))

    def test_no_read_of_private_hidden_sleeping_or_wrong_profile(self):
        for key, value in (("private", True), ("generated_page", True), ("loading", True), ("load_ok", False)):
            original = self.left.property(key)
            self.left.setProperty(key, value)
            self.s.read()
            self.left.setProperty(key, original)
            self.assertFalse(self.a.history)
        self.left.isVisible.return_value = False
        self.s.read()
        self.left.isVisible.return_value = True
        self.a.lifecycleState.return_value = QWebEnginePage.LifecycleState.Discarded
        self.s.read()
        self.a.lifecycleState.return_value = QWebEnginePage.LifecycleState.Active
        self.left.title.return_value = "Payment"
        self.s.read()
        self.left.title.return_value = "Normal"
        self.profile.isOffTheRecord.return_value = True
        self.s.read()
        self.profile.isOffTheRecord.return_value = False
        self.a.profile.return_value = Mock()
        self.s.read()
        self.assertFalse(self.a.history)
        self.assertEqual(self.lens.status.text(), INELIGIBLE)

    def test_both_preflight_before_either_request(self):
        self.s.read(True)
        self.assertIn("Split", self.lens.status.text())
        self.tabs.active_pair = self.pair
        self.right.setProperty("private", True)
        self.s.read(True)
        self.assertFalse(self.a.history or self.b.history)
        self.right.setProperty("private", False)
        self.pair.widget = Mock(return_value=Mock(view=None))
        self.s.read(True)
        self.assertFalse(self.a.history or self.b.history)

    def test_one_read_at_a_time(self):
        self.lens.single.click()
        self.assertTrue(self.lens.cancel.isVisible())
        self.lens.read(False)
        self.s.read()
        self.assertEqual(len(self.a.pending), 1)
        old, = self.s.keys
        self.lens.cancel.click()
        self.assertFalse(self.s.busy)
        self.lens.single.click()
        fresh, = self.s.keys
        self.assertNotEqual(fresh, old)
        self.a.answer(result(old, 1))
        self.assertTrue(self.s.busy)
        self.assertIsNone(self.lens.source(0))
        self.a.answer(result(fresh, 0))
        self.assertEqual(self.lens.source(0).table, rates()[0])
        self.assertTrue(all(world == WORLD for code, world in self.a.history))
        self.assertTrue(all("Island" not in code for code, world in self.a.history))

    def test_empty_limited_footers_and_unusable_reply(self):
        self.s.read()
        self.a.answer([self.s.keys[0], [], 4, True])
        self.assertIn("No eligible", self.lens.status.text())
        self.assertIn("scan limit", self.lens.status.text())
        self.assertFalse(self.s.docs)
        self.s.read()
        self.a.answer([self.s.keys[0], [[0, rates()[0].payload(), 2]], 0, False])
        self.assertIn("2 footer", self.lens.status.text())
        self.s.read()
        self.a.answer(None)
        self.assertFalse(self.s.docs or self.s.busy or self.lens.explore.table)

    def test_crash_title_navigation_and_sleep_drop_late_results(self):
        for signal, args in ((self.a.loadStarted, ()), (self.a.urlChanged, ("moved",)),
                             (self.a.renderProcessTerminated, (1, 4)), (self.a.titleChanged, ("changed",)),
                             (self.a.lifecycleStateChanged, (2,))):
            self.s.read()
            k, = self.s.keys
            signal.emit(*args)
            self.a.answer(result(k, 0))
            self.assertEqual(self.lens.status.text(), CHANGED)
            self.assertFalse(self.s.docs or self.s.scans or self.s.timeout.isActive() or self.s.connections)

    def test_redirect_during_scan_and_expiry(self):
        self.s.read()
        k, = self.s.keys
        self.left.setProperty("document_generation", 2)
        self.a.answer(result(k, 0))
        self.assertEqual(self.lens.status.text(), CHANGED)
        self.s.read()
        self.s.timeout.timeout.emit()
        self.a.answer(None)
        self.assertIn("timed out", self.lens.status.text())
        self.assertFalse(self.s.docs)

    def test_partial_pair_silently_discards_if_one_tab_changes(self):
        self.tabs.active_pair = self.pair
        self.s.read(True)
        one, two = self.s.keys
        self.b.answer(result(two, 1))
        self.assertFalse(self.s.scans)
        self.tabs.active_pair = None
        self.tabs.companionChanged.emit(None)
        self.a.answer(result(one, 0))
        self.assertFalse(any(self.lens.options))
        self.assertFalse(self.s.scans or self.s.docs)

    def test_unavailable_before_dispatch_or_cleanup(self):
        self.b.fail = True
        self.tabs.active_pair = self.pair
        self.s.read(True)
        self.assertFalse(self.s.docs or self.s.busy)
        self.a.answer(None)
        self.a.fail = True
        self.s.read()
        self.assertFalse(self.s.docs or self.s.busy)
        self.a.fail = False
        self.read()
        self.a.fail = True
        self.s.clear()
        self.assertFalse(self.s.connections)

    def test_only_originating_item_accepted(self):
        self.read(both=True)
        prior = self.s.scans[0].items[0]
        self.read(both=True)
        self.s.show_cell(0, prior, 0, 1)
        self.assertEqual(self.lens.status.text(), CHANGED)
        self.assertFalse(self.a.pending)
        self.read(both=True)
        self.s.show_cell(0, self.s.scans[1].items[0], 0, 0)
        self.assertFalse(self.a.pending or self.b.pending)

    def test_merged_cell_uses_physical_position_and_stale_target_is_rejected(self):
        self.read()
        self.lens.pickers[0].setCurrentIndex(2)
        self.lens.explore.reveal(1, 0)
        self.lens.jump.click()
        code, world = self.a.history[-1]
        self.assertIn(".jump(1,2,0)", code)
        self.assertEqual(world, WORLD)
        self.assertFalse(self.lens.report.isEnabled())
        self.a.answer(False)
        self.assertEqual(self.lens.status.text(), CHANGED)
        self.assertFalse(self.s.docs or self.lens.explore.indices)
        self.assertTrue(self.lens.isVisible())

    def test_only_validated_jump_closes_and_selects_source(self):
        self.read(both=True)
        self.lens.choose[1].click()
        self.lens.jump.click()
        self.assertFalse(self.pair.focus.called)
        self.b.answer(True)
        self.pair.focus.assert_called_once_with(self.right)
        self.assertFalse(self.s.scans or self.lens.isVisible())
        self.assertIn("row 2", self.browser.set_status.call_args.args[0])

    def test_single_jump_and_changed_guard(self):
        self.read()
        self.lens.jump.click()
        self.a.answer(True)
        self.assertIs(self.tabs.active, self.left)
        self.assertFalse(self.lens.isVisible())
        self.assertFalse(self.lens.eligible())

    def test_private_transition_clears_even_in_memory_values(self):
        self.lens.example(1)
        self.left.setProperty("private", True)
        self.tabs.currentChanged.emit(0)
        self.assertFalse(self.lens.isVisible() or self.lens.join or any(self.lens.options))

    def test_rapid_close_never_operates_on_deleted_qobject(self):
        self.s.read()
        k, = self.s.keys
        self.lens.close()
        self.lens.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.a.answer(result(k, 0))
        self.assertFalse(self.s.scans or self.s.docs)

    def test_entry_guards_and_reopening(self):
        self.lens.close()
        b = self.browser
        self.left.setProperty("private", True)
        show_tables(b)
        self.left.setProperty("private", False)
        show_tables(b, both=True)
        self.assertNotIn("_table_lens", vars(b))
        show_tables(b)
        with patch.object(b._table_lens, "raise_") as raised:
            show_tables(b)
            raised.assert_called_once()
        b._table_lens.reject()
        self.assertNotIn("_table_lens", vars(b))
        self.tabs.active_pair = self.pair
        show_tables(b, both=True)
        QTest.qWait(10)
        self.assertTrue(b._table_lens.session.busy)
        b._table_lens.close()
        b.store = Mock(isolated=False)
        with self.assertRaises(ValueError):
            start(b)
