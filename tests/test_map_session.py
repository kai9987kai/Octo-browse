"""Deterministic queued-renderer tests. No browser engine or real page needed."""

from __future__ import annotations

import hashlib
import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from PyQt6.QtCore import QObject, QPoint, Qt, pyqtSignal
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication, QCheckBox, QMainWindow

from octobrowse.landmarks import MAX_BLOCKS
from octobrowse_ui import map_script
from octobrowse_ui.chrome import colors
from octobrowse_ui.cortex.live import _CAPTURE
from octobrowse_ui.highlights import WORLD
from octobrowse_ui.map_session import CHANGED, DISPATCH_MS, MAX_RETURNS, REPLY_MS
from octobrowse_ui.page_map import PageMap, show_map
from tests.test_desktop_navigation import View

TAG = "0123456789abcdef" * 2
ROWS = [["Café bay", 1], ["A field note from the shore.", 0], ["Lookout", 2], ["Lookout", 2], ["New port", 2]]
SAMPLE = {"position": 0, "revision": 1, "tops": [200, 510, 720, 810, 950], "h": 500, "extent": 1600}


def reply(tag=TAG):
    return {"blocks": ROWS, "limited": False, "tag": tag, "layout": SAMPLE}


class ScriptTests(unittest.TestCase):
    def test_shared_article_guard_preserves_the_cortex_program(self):
        self.assertEqual(hashlib.sha256(_CAPTURE.encode()).hexdigest(),
                         "3e5894f59d1e50acded62b822b815c825e346a15fa82005c5ea61c1835782f1a")

    def test_only_random_tags_and_bounded_numbers_are_substituted(self):
        for bad in ("", "1234", "g" * 32, TAG + ";location.href=''", TAG + "\n", TAG.upper()):
            with self.assertRaises(ValueError):
                map_script.capture(bad)
        for bad in (True, math.nan, math.inf, "12", -1, 10**64):
            with self.assertRaises(ValueError):
                map_script.measure(TAG, bad)
            with self.assertRaises(ValueError):
                map_script.move(TAG, row=bad)
        with self.assertRaises(ValueError):
            map_script.move(TAG, top="123")
        with self.assertRaises(ValueError):
            map_script.move(TAG, row=MAX_BLOCKS)
        for expected in ("password", "contenteditable", "data-private", "MutationObserver", "takeRecords"):
            self.assertIn(expected, map_script.capture(TAG))
        for denied in ("fetch(", ".click(", "innerHTML", "postMessage(", ".value;", "eval(", "location.assign"):
            self.assertNotIn(denied, map_script.capture(TAG))
        self.assertIn("measure(1, true)", map_script.measure(TAG, 1, idle=True))
        self.assertIn("dispose()", map_script.dispose(TAG))

    def test_malformed_tokens_dimensions_and_positions(self):
        outline, sample = map_script.parse(TAG, reply())
        self.assertIs(map_script.Sample.read({"position": 3, "revision": 1}, 5, sample).layout, sample.layout)
        self.assertEqual(outline.blocks[0].text, "Café bay")
        for bad in (None, True, {}, reply("x"), reply() | {"limited": "yes"},
                    *(reply() | {"blocks": value} for value in
                      ([], ["hit"], None, [["hidden"]], [[False, 1]], ROWS * MAX_BLOCKS, [["A", 8]])),
                    *(reply() | {"layout": value} for value in
                      (None, {}, SAMPLE | {"tops": [1]}, SAMPLE | {"h": 0}, SAMPLE | {"revision": True},
                       SAMPLE | {"extent": -1}, SAMPLE | {"position": 1700}, SAMPLE | {"position": -1}))):
            with self.assertRaises(ValueError):
                map_script.parse(TAG, bad)


class Tabs(QObject):
    companionChanged = pyqtSignal(object)
    page_fullscreen = False
    active_pair = None

    def __init__(self, views):
        super().__init__()
        self.views = views

    def indexOf(self, view):
        return self.views.index(view) if view in self.views else -1


class Pair(QObject):
    def __init__(self, views):
        super().__init__()
        self.link_button = QCheckBox()
        self.scroll = SimpleNamespace(map_driver=None)
        self.views = views

    def widget(self, i):
        return SimpleNamespace(view=self.views[i])


class Renderer(QObject):
    loadStarted = pyqtSignal()
    urlChanged = pyqtSignal(object)
    titleChanged = pyqtSignal(object)
    renderProcessTerminated = pyqtSignal(int, int)
    lifecycleStateChanged = pyqtSignal(int)
    scrollPositionChanged = pyqtSignal(object)
    contentsSizeChanged = pyqtSignal(object)

    def __init__(self, profile):
        super().__init__()
        self.profile = Mock(return_value=profile)
        self.lifecycleState = Mock(return_value=QWebEnginePage.LifecycleState.Active)
        self.pending = []
        self.history = []
        self.fail = False

    def runJavaScript(self, code, world, callback=None):
        if self.fail:
            raise RuntimeError("renderer gone")
        self.history.append((code, world))
        if callback:
            self.pending.append(callback)

    def answer(self, value):
        self.pending.pop(0)(value)


class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["page-map"])

    def setUp(self):
        b = self.browser = QMainWindow()
        self.profile = Mock()
        self.profile.isOffTheRecord.return_value = False
        b.colors = colors(False)
        b.shutting_down = False
        b.profile_for_tab = lambda private: None if private else self.profile
        b.is_internal_url = lambda url: url.startswith("octo:")
        b.set_status = Mock()
        self.views, self.pages = [], []
        for name in ("one", "two"):
            view = View(f"https://{name}.example.test/trail", name)
            view.setProperty("document_generation", 3)
            view.setProperty("load_ok", True)
            view.isVisible = Mock(return_value=True)
            view.title = Mock(return_value=name)
            page = Renderer(self.profile)
            view.page.return_value = page
            self.views.append(view)
            self.pages.append(page)
        self.a, self.b = self.pages
        b.current_browser = Mock(return_value=self.views[0])
        self.tabs = b.tabs = Tabs(self.views)
        self.pair = Pair(self.views)
        d = self.dock = b._page_map = PageMap(b)
        b.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, d)
        b.resize(1050, 855)
        b.move(-4000, -4000)
        b.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        b.show()
        self.s = d.session
        self.addCleanup(b.deleteLater)
        self.addCleanup(b.close)
        self.addCleanup(self.s.clear)

    def open(self, both=False, *, limited=False):
        if both:
            self.tabs.active_pair = self.pair
        self.dock.read(both)
        for i, key in enumerate(self.s.keys):
            self.pages[i].answer(reply(key) | {"limited": limited})
        self.assertEqual(len(self.s.outlines), 2 if both else 1, self.dock.status.text())

    def test_navigation_crash_discard_and_late_return_cannot_revive_results(self):
        for signal, args in ((self.a.loadStarted, ()), (self.a.urlChanged, ("another",)),
                             (self.a.titleChanged, ("Sign in",)), (self.a.renderProcessTerminated, (1, 2)),
                             (self.a.lifecycleStateChanged, (1,))):
            self.dock.read(False)
            key, = self.s.keys
            signal.emit(*args)
            self.a.answer(reply(key))
            self.assertEqual(self.dock.status.text(), CHANGED)
            self.assertFalse(self.s.docs or self.s.outlines or self.s.watch.isActive())
            self.assertFalse(self.s.timeout.isActive() or self.s.connections)
        self.assertTrue(all(world == WORLD for _, world in self.a.history))

    def test_after_a_stall_dispatch_a_queued_measurement_without_resending(self):
        self.open(True)
        s = self.s
        s._poll()
        initial = s.timeout.interval()
        s.timeout.timeout.emit()
        self.assertEqual(s.timeout.interval(), DISPATCH_MS)
        self.assertEqual(initial + DISPATCH_MS, REPLY_MS)
        self.assertTrue(s.valid() and s.timeout.isActive())
        self.assertEqual((len(self.a.pending), len(self.b.pending)), (1, 1))
        self.b.answer(SAMPLE)
        self.a.answer(SAMPLE)
        self.assertTrue(s.valid())
        self.assertFalse(s.busy or s.timeout.isActive())
        s._poll()
        self.assertEqual(s.timeout.interval(), initial)
        self.a.answer(SAMPLE)
        s.timeout.timeout.emit()
        s.timeout.timeout.emit()
        self.assertIn("timed out", self.dock.status.text())
        self.b.answer(SAMPLE)
        self.assertFalse(s.valid() or s.docs or s.timeout.isActive())

    def test_navigation_wins_during_the_final_dispatch_and_jumps_are_never_retried(self):
        self.open()
        s = self.s
        s._poll()
        s.timeout.timeout.emit()
        self.a.loadStarted.emit()
        self.a.answer(SAMPLE)
        self.assertFalse(s.valid() or s.docs or s.timeout.isActive())
        self.assertEqual(self.dock.status.text(), CHANGED)
        self.open()
        s.jump(0, 1)
        self.assertEqual(s.timeout.interval(), REPLY_MS)
        s.timeout.timeout.emit()
        self.assertIn("timed out", self.dock.status.text())
        self.a.answer({"before": 0})
        self.assertFalse(self.a.pending or s.past or s.docs or s.timeout.isActive())

    def test_rapid_reads_and_close_own_exactly_their_callbacks(self):
        self.dock.read(False)
        first, = self.s.keys
        self.dock.read(False)
        second, = self.s.keys
        self.a.answer(reply(first))
        self.assertFalse(self.s.outlines)
        self.a.answer(reply(second))
        self.assertTrue(self.s.outlines)
        self.dock.pin.click()
        self.s._poll()
        self.dock.close()
        self.a.answer(SAMPLE)
        self.assertFalse(self.s.outlines or self.dock.ribbon.marks or self.dock.detail.toPlainText())
        self.assertFalse(self.s.watch.isActive() or self.s.connections or self.s.started)

    def test_no_script_sent_to_ineligible_view_even_during_cleanup(self):
        v = self.views[0]
        for key, value in (("private", True), ("generated_page", True), ("loading", True), ("load_ok", False)):
            old = v.property(key)
            v.setProperty(key, value)
            self.dock.read(False)
            v.setProperty(key, old)
        self.a.profile.return_value = object()
        self.dock.read(False)
        self.a.profile.return_value = self.profile
        self.a.lifecycleState.return_value = QWebEnginePage.LifecycleState.Discarded
        self.dock.read(False)
        self.a.lifecycleState.return_value = QWebEnginePage.LifecycleState.Active
        for title in ("Checkout", "Sign in", "Enter passcode", "Account payment"):
            v.title.return_value = title
            self.dock.read(False)
            self.assertFalse(self.s.docs)
        self.assertFalse(self.a.history)
        self.tabs.page_fullscreen = True
        show_map(self.browser)
        self.browser.set_status.assert_called_once()
        self.tabs.page_fullscreen = False
        show_map(self.browser, match=True)
        self.assertIn("Split", self.browser.set_status.call_args.args[0])
        self.browser.current_browser.return_value = None
        self.dock.read(False)
        self.dock.read(True)
        self.assertFalse(self.s.docs)

    def test_generation_switch_profile_and_renderer_failures_close_cleanly(self):
        self.open()
        self.views[0].setProperty("document_generation", 4)
        self.s.jump(0, 1)
        self.assertFalse(self.s.docs)
        self.open()
        self.browser.current_browser.return_value = self.views[1]
        self.tabs.companionChanged.emit(None)
        self.assertFalse(self.s.docs)
        self.browser.current_browser.return_value = self.views[0]
        self.a.fail = True
        self.dock.read(False)
        self.assertEqual(self.dock.status.text(), CHANGED)
        self.a.fail = False
        self.dock.read(False)
        self.s.timeout.timeout.emit()
        self.a.answer(reply())
        self.assertIn("timed out", self.dock.status.text())
        self.dock.read(False)
        self.a.answer(None)
        self.assertFalse(self.s.outlines)
        self.assertIn("eligible", self.dock.status.text())

    def test_pinned_search_guide_keyboard_and_exact_jump_history_limits(self):
        self.open()
        d, s = self.dock, self.s
        show_map(self.browser)
        d.help.click()
        self.assertTrue(d.tips.isVisible())
        d.help.click()
        d.search.setText("LOOKOUT")
        self.assertEqual(d.list.count(), 2)
        QTest.keyClick(d.search, Qt.Key.Key_Down)
        self.assertEqual(d.selection[0], 3)
        d.mark()
        d.display.setCurrentText("Pins")
        self.assertEqual(d.list.count(), 1)
        d.mark()
        self.assertFalse(d.go.isEnabled())
        d.mark()
        d.reveal(0, 1)
        QTest.keyClick(d.ribbon, Qt.Key.Key_End)
        self.assertEqual(d.selection[0], 4)
        QTest.keyClick(d.ribbon, Qt.Key.Key_Left)
        QTest.keyClick(d.ribbon, Qt.Key.Key_Right)
        QTest.keyClick(d.ribbon, Qt.Key.Key_Enter)
        d.jump()
        self.assertEqual(len(self.a.pending), 1)
        self.a.answer({"before": 0, "landed": {"revision": 1, "position": 860}})
        self.assertEqual(s.samples[0].top, 860)
        for n in range(MAX_RETURNS + 4):
            d.jump()
            self.a.answer({"before": n})
        self.assertEqual((len(s.past[0]), s.past[0][0]), (MAX_RETURNS, 4))
        d.back.click()
        self.a.answer({"before": 400})
        d.forward.click()
        self.a.answer({"before": 3})
        self.assertEqual(s.past[0][-1], 3)
        self.assertFalse(s.future[0])
        s.jump(0, history=1)
        s.jump(0, -1)
        self.assertFalse(self.a.pending)
        d.go.click()
        self.a.answer(None)
        self.assertFalse(s.outlines)

    def test_pair_inspection_manual_override_crossing_rejection_and_undo(self):
        self.open(True)
        d, s = self.dock, self.s
        self.assertIsNotNone(s.path)
        d.see.click()
        self.assertEqual(d.side, 1)
        d.reveal(1, 0)
        QTest.keyClick(d.ribbon, Qt.Key.Key_Up)
        self.assertEqual(d.side, 0)
        d.reveal(0, 3)
        QTest.keyClick(d.ribbon, Qt.Key.Key_Down)
        self.assertEqual((d.side, d.selection[1]), (1, 3))
        QTest.mouseClick(d.ribbon, Qt.MouseButton.LeftButton, pos=QPoint(27, 53))
        self.assertEqual(d.selection[1], 0)
        d.display.setCurrentText("Other")
        self.assertEqual(d.list.count(), 2)
        d.display.setCurrentText("Paired")
        self.assertEqual(d.list.count(), 3)
        d.only.click()
        self.assertFalse(s.matches.pairs or s.automatic or s.path)
        d.reveal(0, 1)
        d.tie.click()
        d.reveal(1, 2)
        d.tie.click()
        self.assertEqual(s.manual, ((1, 2),))
        d.reveal(1, 1)
        d.tie.click()
        d.reveal(0, 2)
        d.tie.click()
        self.assertIn("same order", d.status.text())
        d.undo.click()
        self.assertFalse(d.pending)
        d.reveal(0, 3)
        d.tie.click()
        d.reveal(1, 4)
        d.tie.click()
        self.assertTrue(s.path)
        d.sync.click()
        self.assertTrue(s.linked)
        d.undo.click()
        self.assertFalse(s.linked)
        d.only.click()
        self.assertTrue(s.automatic)
        d.ribbon.grab()
        d.pause.click()
        self.assertFalse(s.cautious)
        d.reset.click()
        self.assertTrue(d.pause.isChecked())
        self.assertFalse(self.pair.scroll.map_driver or s.manual)

    def test_partial_sample_disables_autolink_and_map_button_toggle(self):
        self.open(True, limited=True)
        d, s = self.dock, self.s
        self.assertIn("Partial", d.position.text())
        self.assertFalse(d.sync.isEnabled())
        s.link(True)
        self.assertFalse(s.linked)
        d.reset.click()
        show_map(self.browser, match=True)
        for i, key in enumerate(s.keys):
            self.pages[i].answer(reply(key))
        self.assertTrue(s.linked)
        show_map(self.browser, match=True)
        self.assertFalse(s.linked)
        self.tabs.active_pair = None
        self.tabs.companionChanged.emit(None)
        self.assertFalse(s.docs)

    def test_throttled_follow_no_feedback_loop_and_proportional_override(self):
        self.open(True)
        s = self.s
        self.pair.link_button.setChecked(True)
        s.link(True)
        self.assertFalse(self.pair.link_button.isChecked())
        self.a.scrollPositionChanged.emit(None)
        s._measure()
        for _ in range(100):
            self.a.scrollPositionChanged.emit(None)
            s._measure()
        self.assertEqual((len(self.a.pending), len(self.b.pending)), (1, 1))
        self.b.answer(SAMPLE)
        self.a.answer(SAMPLE | {"position": 530})
        self.assertEqual(s.busy, "follow")
        self.assertIn("530", self.b.history[-1][0])
        self.b.answer({"before": 0})
        self.b.scrollPositionChanged.emit(None)
        s._measure()
        for page in self.pages:
            page.answer(SAMPLE | {"position": 530})
        self.assertFalse(s.busy)
        self.pair.scroll.map_driver(self.views[1])
        self.assertEqual(s.driver, 1)
        self.b.scrollPositionChanged.emit(None)
        s._measure()
        self.a.answer(SAMPLE)
        self.b.answer(SAMPLE | {"position": 1000})
        self.assertTrue(s.paused)
        self.assertFalse(self.a.pending)
        self.dock.pause.click()
        s._measure()
        self.a.answer(SAMPLE)
        self.b.answer(SAMPLE | {"position": 1000})
        self.a.answer({"resized": True})
        self.assertTrue(s.dirty)
        self.pair.link_button.setChecked(True)
        self.assertFalse(s.linked or s.paused)
        s._measure()
        self.a.answer(SAMPLE | {"revision": 2, "tops": [200, 200, 299, 310, 400]})
        self.b.answer(SAMPLE)
        self.assertIsNone(s.path)
        self.assertFalse(s.busy)

    def test_scroll_during_idle_measurement_waits_for_new_positions_in_either_direction(self):
        self.open(True)
        s = self.s
        s.link(True)
        s._measure()
        self.a.answer(SAMPLE)
        self.b.answer(SAMPLE)
        for i, top in ((0, 530), (1, 310)):
            driver, other = self.pages[i], self.pages[1 - i]
            self.pair.scroll.map_driver(self.views[i])
            start = s.samples[i].top
            s._poll()
            driver.answer(SAMPLE | {"position": start})
            driver.scrollPositionChanged.emit(None)
            other.answer(SAMPLE | {"position": start})
            self.assertFalse(s.busy)
            self.assertTrue(s.dirty and s.clock.isActive())
            s._measure()
            other.answer(SAMPLE | {"position": start})
            driver.answer(SAMPLE | {"position": top})
            self.assertEqual(s.busy, "follow")
            self.assertIn(str(top), other.history[-1][0])
            other.answer({"before": start})
            other.scrollPositionChanged.emit(None)
            s._measure()
            for page in self.pages:
                page.answer(SAMPLE | {"position": top})
            self.assertFalse(s.busy or s.dirty or s.follow)

    def test_new_scroll_during_a_requested_read_is_not_spent_on_the_first_reply(self):
        self.open(True)
        s = self.s
        self.dock.pause.click()
        s.link(True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 160})
        for _ in range(100):
            self.a.scrollPositionChanged.emit(None)
        self.b.answer(SAMPLE)
        self.assertEqual(s.busy, "follow")
        self.b.answer({"before": 0})
        self.assertTrue(s.dirty)
        s._measure()
        self.b.answer(SAMPLE | {"position": 160})
        self.a.answer(SAMPLE | {"position": 410})
        self.assertEqual(s.busy, "follow")
        self.assertIn("410", self.b.history[-1][0])
        self.b.answer({"before": 160})
        self.assertFalse(s.dirty or s.clock.isActive() or self.a.pending or self.b.pending)

    def start_handoff(self, *, switch_early=False):
        """The follower has 20px of text where the driver has 310px."""
        self.open(True)
        self.dock.pause.click()
        s = self.s
        s.link(True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 271})
        self.b.answer(SAMPLE | {"revision": 2, "tops": [200, 220, 720, 810, 950]})
        self.assertEqual(s.busy, "follow")
        self.assertAlmostEqual(s.path.project(271), 120 + 12 / 31)
        self.assertEqual(s.path.project(120, reverse=True), 265)

        def switch():
            self.pair.scroll.map_driver(self.views[1])
            self.b.scrollPositionChanged.emit(None)

        if switch_early:
            switch()
        self.b.answer({"before": 0, "landed": {"revision": 2, "position": 120}})
        if not switch_early:
            switch()
        self.assertTrue(s.follow)
        return s

    def test_late_follower_event_does_not_back_project_a_rounded_pixel(self):
        s = self.start_handoff()
        s._measure()
        self.a.answer(SAMPLE | {"position": 271})
        self.b.answer({"revision": 2, "position": 120})
        self.assertFalse(s.busy or self.a.pending or s.dirty)
        self.assertEqual(s.samples[1].top, 120)
        self.b.scrollPositionChanged.emit(None)
        s._measure()
        self.b.answer({"revision": 2, "position": 121})
        self.a.answer(SAMPLE | {"position": 271})
        self.assertEqual(s.busy, "follow")
        self.assertIn("280.5", self.a.history[-1][0])

    def test_handoff_before_move_reply_keeps_a_later_explicit_sync(self):
        s = self.start_handoff(switch_early=True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 271})
        self.b.answer({"revision": 2, "position": 120})
        self.assertFalse(s.busy or self.a.pending)
        s.schedule(sync=True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 271})
        self.b.answer({"revision": 2, "position": 120})
        self.assertEqual(s.busy, "follow")
        self.assertIn("265", self.a.history[-1][0])

    def test_changed_layout_wins_even_at_the_previous_scroll_position(self):
        s = self.start_handoff()
        s._measure()
        self.a.answer(SAMPLE | {"position": 271})
        self.b.answer(SAMPLE | {"revision": 3, "position": 120, "tops": [200, 230, 720, 810, 950]})
        self.assertEqual(s.busy, "follow")
        self.assertIn("213.33", self.a.history[-1][0])

    def test_different_driver_offset_during_handoff_still_follows(self):
        s = self.start_handoff(switch_early=True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 271})
        self.b.answer({"revision": 2, "position": 119})
        self.assertEqual(s.busy, "follow")
        self.assertIn("249.5", self.a.history[-1][0])

    def test_relinking_at_the_same_offsets_forces_a_new_projection(self):
        s = self.start_handoff()
        s.link(False)
        self.assertIsNone(s._landing)
        s.link(True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 271})
        self.b.answer({"revision": 2, "position": 120})
        self.assertEqual(s.busy, "follow")
        self.assertIn("265", self.a.history[-1][0])
        s.clear()
        self.a.answer({"before": 271, "landed": {"revision": 1, "position": 265}})
        self.assertIsNone(s._landing)
        self.assertFalse(s.samples)

    def test_invalid_follow_result_does_not_mask_the_next_driver_signal(self):
        for receipt in ({"revision": 1, "position": -1}, SAMPLE | {"revision": 2}, {"position": True}):
            self.open(True)
            s = self.s
            s.link(True)
            s._measure()
            self.a.answer(SAMPLE | {"position": 310})
            self.b.answer(SAMPLE)
            self.assertEqual(s.busy, "follow")
            self.b.answer({"before": 0, "landed": receipt})
            self.assertFalse(s.linked or s.samples or s._landing)

    def test_driver_switch_and_unlink_cancel_an_outstanding_follow(self):
        self.open(True)
        s = self.s
        s.link(True)
        s._measure()
        self.b.answer(SAMPLE)
        self.pair.scroll.map_driver(self.views[1])
        self.a.answer(SAMPLE | {"position": 160})
        self.assertFalse(s.busy or self.a.pending or self.b.pending)
        self.b.scrollPositionChanged.emit(None)
        s._measure()
        s.link(False)
        self.b.answer(SAMPLE | {"position": 455})
        self.a.answer(SAMPLE | {"position": 160})
        self.assertFalse(s.busy or self.a.pending or self.b.pending)
        s._measure()
        for page in self.pages:
            page.answer(SAMPLE)
        self.assertFalse(s.busy or s.linked)

    def test_switching_away_and_back_never_reinstates_an_earlier_scroll(self):
        self.open(True)
        s = self.s
        s.link(True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 480})
        for i in (1, 0):
            self.pair.scroll.map_driver(self.views[i])
        self.b.answer(SAMPLE)
        self.assertFalse(s.busy or self.b.pending)
        self.a.scrollPositionChanged.emit(None)
        s._measure()
        self.a.answer(SAMPLE | {"position": 555})
        self.b.answer(SAMPLE)
        self.assertEqual(s.busy, "follow")
        self.assertIn("555", self.b.history[-1][0])
        self.b.answer({"before": 0})
        self.assertFalse(s.follow or s.dirty)

    def test_pair_edit_keeps_only_the_new_alignment_in_flight(self):
        self.open(True)
        s = self.s
        s.link(True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 420})
        s.set_pairs(((1, 2), (3, 4)), automatic=False)
        self.b.answer(SAMPLE)
        self.assertFalse(s.busy or self.b.pending)
        self.assertTrue(s.dirty and s.follow)
        s._measure()
        self.a.answer(SAMPLE | {"position": 420})
        self.b.answer(SAMPLE)
        self.assertEqual(s.busy, "follow")
        self.assertIn("630", self.b.history[-1][0])
        self.b.answer({"before": 0})
        self.assertFalse(s.follow or s.dirty)

    def test_here_waits_for_fresh_geometry_and_malformed_result_aborts(self):
        self.open()
        s = self.s
        s._poll()
        self.dock.here.click()
        self.a.answer(SAMPLE)
        self.assertTrue(s.dirty)
        s._measure()
        self.a.answer(SAMPLE | {"position": 721})
        self.assertEqual(self.dock.selection[0], 3)
        s._measure()
        self.a.answer({"revision": 2})
        self.assertFalse(s.outlines)
        self.open(True)
        s.link(True)
        s._measure()
        self.a.answer(SAMPLE | {"position": 530})
        self.b.answer(SAMPLE)
        self.b.answer(None)
        self.assertFalse(s.outlines)

    def order_ties(self):
        self.tabs.active_pair = self.pair
        self.dock.read(True)
        for i, key in enumerate(self.s.keys):
            blocks = [[f"Station number {k + 1}", 2] for k in ((1, 0, 3, 2, 4) if i else range(5))]
            self.pages[i].answer(reply(key) | {"blocks": blocks})
        self.assertTrue(self.dock.review.isEnabled())
        self.assertEqual(len(self.s.path.anchors), 3)

    def test_tie_exclusion_suspends_the_link_and_manual_pairs_survive(self):
        self.order_ties()
        s = self.s
        default = s.matches
        s.link(True)
        self.assertTrue(s.linked)
        s.set_pairs((), skip_ties=True)
        self.assertTrue(s.skip_ties)
        self.assertFalse(s.linked or s.path or self.dock.sync.isEnabled())
        self.assertEqual(s.matches.pairs, ((4, 4),))
        self.assertTrue(self.dock.review.isEnabled())
        s.set_pairs(((1, 0),))
        self.assertEqual(s.path.anchors, ((1, 0), (4, 4)))
        self.assertFalse(s.linked)
        self.dock.only.click()
        self.assertFalse(self.dock.review.isEnabled() or s.path)
        self.assertEqual(s.matches.pairs, ((1, 0),))
        self.dock.only.click()
        self.assertEqual(s.path.anchors, ((1, 0), (4, 4)))
        self.dock.undo.click()
        self.assertFalse(s.path)
        s.set_pairs((), skip_ties=False)
        self.assertEqual(s.matches, default)
        s.set_pairs((), skip_ties=True)
        s.clear()
        self.assertFalse(s.skip_ties)

    def test_pair_review_observes_without_scrolling_and_closes_on_invalidation(self):
        from octobrowse_ui.pair_review import PairReview

        self.order_ties()
        before = (self.a.history.copy(), self.b.history.copy())
        dialog = PairReview(self.dock)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.assertEqual(dialog.review.orders, 4)
        dialog.mode.setCurrentIndex(dialog.mode.findData("tie"))
        self.assertEqual(dialog.list.count(), 4)
        dialog.query.setText("STATION 1")
        self.assertEqual(dialog.list.count(), 1)
        self.assertEqual(dialog.choice.pair, (0, 1))
        self.assertTrue(dialog.use.isEnabled())
        dialog.query.setText("absent")
        self.assertFalse(dialog.use.isEnabled() or dialog.locate.isEnabled())
        dialog.confirm("use")
        self.assertFalse(dialog.action)
        dialog.query.clear()
        self.assertEqual(before, (self.a.history, self.b.history))
        self.a.loadStarted.emit()
        self.assertFalse(dialog.isVisible() or dialog.choice or dialog.action or dialog.valid())
        self.assertTrue(all(not field.toPlainText() for field in dialog.quotes))
        dialog.confirm("use")
        self.assertFalse(dialog.action)

    def test_review_cannot_confirm_after_recomputation(self):
        from octobrowse_ui.pair_review import PairReview

        self.order_ties()
        dialog = PairReview(self.dock)
        self.addCleanup(dialog.deleteLater)
        self.s.set_pairs(((1, 0),))
        dialog.confirm("skip")
        self.assertFalse(dialog.action or self.s.skip_ties)
        self.assertEqual(self.s.manual, ((1, 0),))

    def test_diagram_selection_respects_filter_menu_list_and_size(self):
        from octobrowse_ui.pair_review import PairReview

        self.order_ties()
        starts = [len(page.history) for page in self.pages]
        dialog = PairReview(self.dock)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        dialog.move(-4000, -4000)
        dialog.show()
        dialog.resize(760, 700)
        self.app.processEvents()
        graph = dialog.diagram
        self.assertTrue(graph.isVisible())
        self.assertFalse(graph.grab().isNull())
        for side, height in ((0, 28), (1, 72)):
            for pair in graph.pairs:
                QTest.mouseClick(graph, Qt.MouseButton.LeftButton,
                                 pos=QPoint(round(graph.position(side, pair[side])), height))
                self.assertEqual((dialog.choice.pair, graph.current), (pair, pair))
        QTest.mouseClick(graph, Qt.MouseButton.RightButton, pos=QPoint(30, 15))
        self.assertEqual(graph.current, graph.pairs[-1])
        for mode in ("used", "left"):
            dialog.mode.setCurrentIndex(dialog.mode.findData(mode))
            self.assertTrue(graph.pairs)
            self.assertTrue(all((key in self.s.matches.pairs) == (mode == "used") for key in graph.pairs))
        dialog.resize(475, 430)
        self.app.processEvents()
        self.assertFalse(graph.isVisible())
        QTest.keyClick(dialog.list, Qt.Key.Key_Home)
        self.assertEqual(dialog.choice.pair, graph.pairs[0])
        QTest.keyClick(dialog.list, Qt.Key.Key_End)
        self.assertEqual(dialog.choice.pair, graph.pairs[-1])
        dialog.query.setText("absent")
        self.assertFalse(graph.pairs or graph.current)
        # The idle geometry timer may have fired during painting. Only measurements are allowed.
        self.s._poll()
        for page, start, key in zip(self.pages, starts, self.s.keys, strict=True):
            allowed = {map_script.measure(key, 1, idle=idle) for idle in (False, True)}
            self.assertTrue(page.pending)
            for code, world in page.history[start:]:
                self.assertIn(code, allowed)
                self.assertEqual(world, WORLD)

    def test_apply_skip_restore_and_pick_without_sending_scroll_commands(self):
        from unittest.mock import patch

        from octobrowse_ui.pair_review import PairReview, inspect_pairs

        self.order_ties()
        dock, session = self.dock, self.s
        before = (self.a.history.copy(), self.b.history.copy())
        original = session.matches.pairs

        def action(name, term=""):
            def confirm(dialog):
                dialog.query.setText(term)
                if name == "cancel":
                    dialog.reject()
                else:
                    getattr(dialog, name).click()
                return dialog.result()

            with patch.object(PairReview, "exec", confirm):
                inspect_pairs(dock)

        dock.reveal(0, 4)
        action("cancel")
        action("locate", "station 2")
        self.assertEqual((dock.side, dock.selection[0]), (0, 1))
        self.assertEqual(session.matches.pairs, original)
        action("skip")
        self.assertTrue(session.skip_ties)
        self.assertEqual(session.matches.pairs, ((4, 4),))
        action("skip")
        self.assertFalse(session.skip_ties)
        self.assertEqual(session.matches.pairs, original)
        action("use", "station 1")
        self.assertEqual(session.manual, ((0, 1),))
        self.assertIn((0, 1), session.matches.pairs)
        self.assertNotIn((1, 0), session.matches.pairs)
        self.assertFalse(self.a.pending or self.b.pending)
        self.assertEqual(before, (self.a.history, self.b.history))

    def test_pair_review_rechecks_the_session_after_a_choice(self):
        from unittest.mock import patch

        from octobrowse_ui.pair_review import PairReview, inspect_pairs

        with patch.object(PairReview, "exec") as prompt:
            inspect_pairs(self.dock)
            prompt.assert_not_called()
        self.order_ties()

        def reload_after_accept(dialog):
            dialog.use.click()
            accepted = dialog.result()
            self.b.loadStarted.emit()
            return accepted

        with patch.object(PairReview, "exec", reload_after_accept):
            inspect_pairs(self.dock)
        self.assertFalse(self.s.manual or self.s.outlines or self.a.pending or self.b.pending)
