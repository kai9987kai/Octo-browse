"""Split view invariants with real Qt tabs and synthetic pages."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtWidgets import QApplication, QMainWindow, QMenu

from octobrowse.session import make_session_snapshot, normalize_session_snapshot
from octobrowse.workspaces import make_workspace, normalize_workspaces
from octobrowse_ui.link_split import add_beside_action, eligible_link
from octobrowse_ui.split import BrowserTabs
from octobrowse_ui.tabs import TabSwitcher
from tests.test_desktop_navigation import View


class SplitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["split-test"])

    def setUp(self):
        self.window = QMainWindow()
        self.tabs = tabs = self.window.tabs = BrowserTabs()
        self.window.setCentralWidget(tabs)
        self.window.resize(1080, 640)
        self.window.current_browser = tabs.currentWidget
        self.window.is_internal_url = Mock(return_value=False)
        profiles = [object(), object()]
        views = []
        for name in ("one", "two", "three", "four", "hidden", "other"):
            private = name in ("hidden", "other")
            view = View(f"https://{name}.example.test", name, private=private)
            view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            view.page().profile.return_value = profiles[private]
            tabs.addTab(view, name)
            views.append(view)
        self.one, self.two, self.three, self.four, self.secret, self.other = views
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        for index in reversed(range(self.tabs.count())):
            self.tabs.removeTab(index)
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_same_profile_only_and_one_partner_per_tab(self):
        tabs = self.tabs
        self.assertFalse(tabs.split(self.one, self.one))
        self.assertFalse(tabs.split(self.one, self.secret))
        self.secret.setProperty("private", False)
        self.assertFalse(tabs.split(self.one, self.secret))
        self.assertTrue(tabs.split(self.one, self.two))
        self.assertFalse(tabs.split(self.three, self.two))
        self.assertFalse(tabs.split(self.one, self.three))
        self.assertEqual(tabs.count(), 6)
        self.assertIs(tabs.partner(self.one), self.two)
        self.assertIs(tabs.partner(self.two), self.one)
        self.assertIsNone(tabs.partner(self.three))

    def test_real_current_widget_moves_but_pair_identity_is_stable(self):
        t = self.tabs
        t.split(self.one, self.two)
        group = t.active_pair
        self.assertTrue(group.isVisible())
        self.assertTrue(self.one.isVisible() and self.two.isVisible())
        t.focus_other()
        self.assertIs(t.currentWidget(), self.two)
        self.assertEqual(t.currentIndex(), 1)
        t.tabBar().moveTab(1, 4)
        self.assertEqual(t.indexOf(self.two), 4)
        self.assertIs(t.widget(4), self.two)
        self.assertIs(t.currentWidget(), self.two)
        group.panes[0].address.click()
        self.assertIs(t.currentWidget(), self.one)
        self.assertIs(t.active_pair, group)
        self.assertTrue(group.panes[0].address.isChecked())
        t.setCurrentWidget(self.three)
        self.assertIsNone(t.active_pair)
        self.assertTrue(group.isHidden())
        t.setCurrentIndex(4)
        self.assertIs(t.active_pair, group)
        self.assertTrue(group.panes[1].address.isChecked())
        group.close_button.click()
        self.assertIsNone(t.partner(self.two))
        self.assertTrue(self.two.isVisible())
        self.assertFalse(self.one.isVisible())
        self.assertIs(t.currentWidget(), self.two)
        t.focus_other()
        t.end_split()

    def test_removal_from_hidden_and_active_pairs_preserves_the_survivors(self):
        t = self.tabs
        t.split(self.one, self.two)
        t.split(self.secret, self.other)
        pair = t.active_pair
        self.assertTrue(pair.panes[0].address.caption.startswith("Private"))
        self.assertFalse(self.one.isVisible())
        t.removeTab(t.indexOf(self.two))
        self.assertIsNone(t.partner(self.one))
        self.assertIs(t.active_pair, pair)
        self.assertFalse(t.split(self.one, self.two))
        t.removeTab(t.indexOf(self.secret))
        self.assertIsNone(t.partner(self.other))
        t.setCurrentWidget(self.other)
        self.assertTrue(self.other.isVisible())
        self.assertIsNone(t.widget(-1))
        self.assertIsNone(t.widget(t.count()))
        t.removeTab(-1)
        self.assertEqual(t.count(), 4)

    def test_swap_balance_resize_and_explicit_orientation(self):
        t = self.tabs
        t.split(self.one, self.two)
        pair = t.active_pair
        pair.setSizes([300, 700])
        self.assertGreater(pair.sizes()[1], pair.sizes()[0])
        pair.swap_button.click()
        self.assertIs(pair.widget(0).view, self.two)
        self.assertIs(t.currentWidget(), self.one)
        pair.balance_button.click()
        a, b = pair.sizes()
        self.assertLessEqual(abs(a - b), 1)
        self.window.resize(640, 580)
        self.app.processEvents()
        self.assertEqual(pair.orientation(), Qt.Orientation.Vertical)
        pair.rotate_button.click()
        self.assertEqual(pair.orientation(), Qt.Orientation.Horizontal)
        pair.rotate_button.click()
        self.window.resize(1040, 550)
        self.app.processEvents()
        self.assertEqual(pair.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(pair.size(), t.current_slot().size())
        self.window.hide()
        self.window.show()
        self.assertTrue(pair.isVisible())

    def test_fullscreen_hides_other_side_and_header_without_destroying_pair(self):
        t = self.tabs
        t.split(self.one, self.two)
        t.active_pair.moveSplitter(320, 1)
        left, right = t.active_pair.sizes()
        t.page_fullscreen = True
        t.refresh_split()
        self.assertTrue(self.one.isVisible())
        self.assertFalse(self.two.isVisible())
        self.assertTrue(t.active_pair.panes[0].header.isHidden())
        t.end_split()
        self.assertIs(t.partner(self.one), self.two)
        t.page_fullscreen = False
        t.refresh_split()
        self.assertTrue(self.two.isVisible())
        self.app.processEvents()
        self.assertLessEqual(abs(t.active_pair.sizes()[0] - left), 2)
        self.assertLessEqual(abs(t.active_pair.sizes()[1] - right), 2)

    def test_address_indicators_omit_query_path_and_credentials(self):
        t = self.tabs
        self.one.source = QUrl("https://user:pwd@one.example.test:8181/path?key=secret#fragment")
        self.two.setProperty("internal_page", "dashboard")
        t.split(self.one, self.two)
        a, b = t.active_pair.panes
        self.assertEqual(a.address.caption, "https://one.example.test:8181")
        self.assertEqual(b.address.caption, "octo:dashboard")
        self.one.source = QUrl("data:text/html,secret")
        t.refresh_split()
        self.assertNotIn("secret", a.address.accessibleName())

    def test_picker_is_bounded_to_current_profile_and_rejects_a_stale_source(self):
        picker = TabSwitcher(self.window, pairing=True)
        self.assertEqual({x.view for x in picker.choices}, {self.two, self.three, self.four})
        self.assertEqual(picker.filter.findText("Recently closed"), -1)
        self.tabs.setCurrentWidget(self.three)
        picker.activate()
        self.assertIsNone(self.tabs.active_pair)
        self.assertIn("changed", picker.hint.text())
        picker = TabSwitcher(self.window, pairing=True)
        picker.search.setText("one")
        picker.activate()
        self.assertIs(self.tabs.partner(self.three), self.one)
        switch = TabSwitcher(self.window)
        switch.filter.setCurrentText("Split")
        self.assertEqual({x.view for x in switch.choices}, {self.one, self.three})
        self.assertFalse(switch.split.isEnabled())

    def test_picker_excludes_existing_pairs_and_closed_views(self):
        self.tabs.split(self.secret, self.other)
        self.tabs.setCurrentWidget(self.one)
        self.tabs.split(self.three, self.four)
        self.tabs.setCurrentWidget(self.one)
        picker = TabSwitcher(self.window, pairing=True)
        self.assertEqual([c.view for c in picker.choices], [self.two])
        self.tabs.removeTab(self.tabs.indexOf(self.two))
        picker.activate()
        self.assertIsNone(self.tabs.active_pair)
        picker.refresh()
        self.assertEqual(len(picker.choices), 0)
        self.assertFalse(picker.go.isEnabled())

    def test_snapshot_uses_visual_order_and_ignores_incomplete_or_private_pairs(self):
        t = self.tabs
        t.split(self.one, self.two)
        pair = t.active_pair
        pair.rotate()
        pair.swap()
        pair.moveSplitter(230, 1)
        self.assertLess(pair.share, 470)
        t.split(self.secret, self.other)
        records = [{}, {}, {}, {}]
        t.capture_layouts([self.one, self.secret, self.two, self.other], records)
        self.assertEqual(records, [{}, {}, {"split": {"partner": 0, "layout": "rows", "share": pair.share}}, {}])
        filtered = [{}]
        t.capture_layouts([self.two], filtered)
        self.assertEqual(filtered, [{}])
        t.setCurrentWidget(self.one)
        t.end_split()
        t.restore_layouts(records, {0: self.one, 2: self.two})
        self.assertEqual(t.active_pair.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(t.active_pair.share, pair.share)
        self.assertIs(t.active_pair.widget(0).view, self.two)
        t.end_split()
        t.restore_layouts(records, {2: self.two})
        self.assertIsNone(t.partner(self.two))
        t.clear()
        self.assertEqual(t.count(), 0)
        t.insertTab(0, self.one, "Re-inserted")
        self.assertIs(t.currentWidget(), self.one)

    def test_normalization_remaps_partner_across_omissions_and_duplicate_addresses(self):
        layout = {"partner": 3, "share": 360, "layout": "columns", "unknown": "discard"}
        records = [None, {"url": "https://match.test", "split": layout}, {}, {"url": "https://match.test"}]
        session = make_session_snapshot(records, 3)
        workspace = make_workspace("Paired", records, 3)
        self.assertEqual(session["tabs"], workspace["tabs"])
        self.assertEqual(session["tabs"][0]["split"], {"partner": 1, "share": 360, "layout": "columns"})
        self.assertEqual(session["active_index"], 1)
        self.assertEqual(normalize_session_snapshot(session), session)
        self.assertEqual(normalize_workspaces([workspace]), [workspace])
        self.assertEqual(layout["partner"], 3)

    def test_invalid_conflicting_and_truncated_links_leave_ordinary_tabs(self):
        valid = {"layout": "auto", "share": 550, "partner": 1}
        for invalid in (
            {"partner": -1}, {"partner": True}, {"partner": 0}, {"partner": 50}, {"layout": []},
            {"layout": "bad"}, {"share": False}, {"share": 0}, {"share": 1000}, {"share": float("nan")},
        ):
            records = [{"url": "https://a.test", "split": {**valid, **invalid}}] + ["https://x.test"] * 55
            result = make_session_snapshot(records)
            self.assertEqual(len(result["tabs"]), 50)
            self.assertNotIn("split", result["tabs"][0])
            self.assertEqual(result["tabs"], make_workspace("Web", records)["tabs"])
        records = [
            {"url": "https://x.test", "split": valid},
            {"url": "https://y.test", "split": {**valid, "partner": 2}},
            {"url": "https://z.test", "split": valid},
        ]
        self.assertEqual(["split" in row for row in make_session_snapshot(records)["tabs"]], [True, False, False])

    def test_single_private_tab_can_open_a_new_private_partner(self):
        tabs = self.tabs
        tabs.setCurrentWidget(self.secret)
        tabs.removeTab(tabs.indexOf(self.other))
        picker = TabSwitcher(self.window, pairing=True)
        self.assertFalse(picker.choices)
        self.window.settings = SimpleNamespace(homepage="https://start.test/")
        self.window.focus_address = Mock()

        def create(url, title, private):
            self.assertEqual(url.toString(), self.window.settings.homepage)
            self.assertTrue(private)
            tabs.addTab(self.other, title)
            return self.other

        self.window.add_tab = create
        picker.create_partner()
        self.assertIs(tabs.partner(self.secret), self.other)
        self.assertIs(tabs.currentWidget(), self.other)
        self.window.focus_address.assert_called_once()

    def test_link_menu_only_accepts_ordinary_web_targets(self):
        for value in ("https://example.test/a#one", "http://example.test/", "https://example.test/?q=@"):
            self.assertTrue(eligible_link(QUrl(value)), value)
        for value in (
            "", "file:///secret", "javascript:foo", "octo:settings", "https://user:pwd@test.com/",
            "data:text/html,testing", "http://octobrowse.local./", "https://octobrowse.local:8443/", "/path",
        ):
            self.assertFalse(eligible_link(QUrl(value)), value)
        menu = QMenu(self.window)
        menu.addAction("Other command")
        add_beside_action(menu, self.window, QUrl("no-scheme"))
        self.tabs.split(self.one, self.two)
        add_beside_action(menu, self.window, QUrl("https://test.com"))
        self.assertEqual([action.text() for action in menu.actions()], ["Other command"])

    def test_link_menu_uses_captured_url_and_rechecks_source_document_and_profile(self):
        self.window.shutting_down = False
        self.window.set_status = Mock()
        self.window.profile_for_tab = Mock(return_value=self.one.page().profile())
        self.window.add_tab = Mock(return_value=self.two)
        target = QUrl("https://example.test/article")
        first = QMenu(self.window)
        add_beside_action(first, self.window, target)
        self.one.setProperty("document_generation", 42)
        first.actions()[0].trigger()
        self.window.add_tab.assert_not_called()
        self.window.set_status.assert_called_once()
        second = QMenu(self.window)
        add_beside_action(second, self.window, target)
        profile = self.one.page().profile()
        self.one.page().profile.return_value = object()
        second.actions()[0].trigger()
        self.window.add_tab.assert_not_called()
        self.one.page().profile.return_value = profile
        target.setPath("/changed")
        second.actions()[0].trigger()
        self.window.add_tab.assert_called_once_with(QUrl("https://example.test/article"), "New Tab", private=False)
        self.assertIs(self.tabs.currentWidget(), self.two)
        self.assertIs(self.tabs.partner(self.one), self.two)

    def test_linked_scroll_throttles_and_ignores_followers_and_stale_callbacks(self):
        self.tabs.split(self.one, self.two)
        pair = self.tabs.active_pair
        link = pair.scroll
        link.schedule(self.one)
        self.assertFalse(link.timer.isActive())
        pair.link_button.click()
        self.assertTrue(link.timer.isActive())
        link.timer.stop()
        link._read()
        callback = self.one.page().runJavaScript.call_args.args[2]
        link.schedule(self.one)
        self.assertFalse(link.timer.isActive())
        callback(0.25)
        self.assertTrue(link.timer.isActive())
        self.assertIn("0.25", self.two.page().runJavaScript.call_args.args[0])
        link.timer.stop()
        link.schedule(self.two)
        self.assertFalse(link.timer.isActive())
        link._read()
        late = self.one.page().runJavaScript.call_args.args[2]
        self.tabs.focus_other()
        late(0.6)
        self.assertEqual(self.two.page().runJavaScript.call_count, 1)
        pair.panes[1]._scrolled()
        link._read()
        late = self.two.page().runJavaScript.call_args.args[2]
        pair.panes[0]._navigating()
        self.assertFalse(link.enabled)
        self.assertFalse(pair.link_button.isChecked())
        late(0.9)
        self.assertEqual(self.one.page().runJavaScript.call_count, 2)

    def test_linked_scroll_rejects_invalid_values_and_pauses_outside_the_pair(self):
        self.tabs.split(self.one, self.two)
        pair = self.tabs.active_pair
        pair.link_button.click()
        link = pair.scroll
        for value in (-1, 1.5, True, None, float("nan"), "wrong"):
            link._read()
            self.one.page().runJavaScript.call_args.args[2](value)
        self.two.page().runJavaScript.assert_not_called()
        self.tabs.setCurrentWidget(self.three)
        link._read()
        link._apply(0.5)
        self.two.page().runJavaScript.assert_not_called()
        self.tabs.setCurrentWidget(self.one)
        self.assertTrue(link.enabled)
        self.assertIs(link.sender_view, self.one)
