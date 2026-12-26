"""Native navigation state and the script-free dashboard."""

from __future__ import annotations

import unittest
from html.parser import HTMLParser
from unittest.mock import Mock

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication, QMainWindow, QTabWidget, QWidget

from octobrowse.urls import is_internal_url
from octobrowse_ui.chrome import colors, stylesheet
from octobrowse_ui.dashboard import Dashboard, render_dashboard
from octobrowse_ui.find import PageFindBar
from octobrowse_ui.icons import icon
from octobrowse_ui.tabs import TabSwitcher


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.tags = set()
        self.attributes = set()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.attributes.update(key for key, _ in attrs)
        if tag == "a":
            self.links.append(dict(attrs)["href"])


class DashboardTests(unittest.TestCase):
    def sample(self, **overrides) -> Dashboard:
        fields = dict(
            history=[], bookmarks=[], workspaces=0, notes=0, tasks=0, reading=0, saved=0,
            tabs=0, blocked=0, downloads=0, weather="No location", features=1, version="3.x", chromium="test",
        )
        return Dashboard(**{**fields, **overrides})

    def test_original_collections_and_tools_remain_reachable_in_both_themes(self):
        commands = {
            "library", "workspaces", "saved", "notes", "reading", "todos", "history", "bookmarks", "tabs",
            "downloads", "privacy", "identity", "features", "extensions", "commands", "settings",
        }
        for dark in (True, False):
            page = render_dashboard(self.sample(), colors(dark), dark=dark)
            parser = Elements()
            parser.feed(page)
            self.assertEqual(set(parser.links), {f"octo:{key}" for key in commands})
            self.assertIn("default-src 'none'", page)
            self.assertFalse(parser.tags & {"script", "img", "iframe", "object", "embed", "link"})
            self.assertIn("Ctrl+Alt+S", page)
            self.assertIn("Ctrl+Shift+F", page)
            self.assertIn(colors(dark).panel, page)

    def test_untrusted_titles_urls_and_weather_cannot_create_controls_or_markup(self):
        url = 'https://docs.example/" onclick="bad'
        sample = self.sample(
            history=[
                {"url": url, "title": "<script>bad()</script>"},
                {"url": "javascript:bad()"}, {"url": "octo:settings"}, {"url": "https://[broken"},
                {"url": "https://docs.example/" + "x" * 9000}, {"url": ""},
            ],
            bookmarks=["data:text/html,unsafe", "octo:settings", "file:///C:/paper.txt", "mailto:info@example.test"],
            saved=None, weather="<img src=x onerror=bad()>", version="</span><script>bad",
        )
        page = render_dashboard(sample, colors(False), dark=False)
        parser = Elements()
        parser.feed(page)
        self.assertFalse(parser.tags & {"script", "img"})
        self.assertFalse(parser.attributes & {"onclick", "onerror"})
        self.assertEqual(parser.links.count("octo:settings"), 1)
        self.assertEqual(
            [link for link in parser.links if not link.startswith("octo:")],
            [url, "file:///C:/paper.txt", "mailto:info@example.test"],
        )
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("—", page)

    def test_blue_and_custom_palette_inputs_and_asset_paths(self):
        self.assertNotEqual(colors(False).base, colors(False, "blue").base)
        self.assertEqual(colors(True, "custom", "#1a2233").base, "#1a2233")
        self.assertEqual(colors(False, "custom", "invalid"), colors(False))
        sheet = stylesheet(colors(True), "C:/folder name/assets/tab-close.svg")
        for name in ("tab-close.svg", "chevron-down.svg"):
            self.assertIn(f'C:/folder name/assets/{name}', sheet)


class View(QWidget):
    def __init__(self, url: str, title: str, *, private=False, pinned=False, active=0):
        super().__init__()
        self.source = QUrl(url)
        self.setProperty("private", private)
        self.setProperty("pinned", pinned)
        self.setProperty("last_active", active)
        self.setProperty("raw_title", title)
        self.page = Mock()
        self.page.return_value.recentlyAudible.return_value = False
        self.page.return_value.isAudioMuted.return_value = False
        self.page.return_value.lifecycleState.return_value = QWebEnginePage.LifecycleState.Active

    def url(self):
        return self.source


class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["navigation-test"])

    def setUp(self):
        self.owner = QMainWindow()
        self.addCleanup(self.owner.deleteLater)
        self.tabs = self.owner.tabs = QTabWidget(self.owner)
        self.owner.current_browser = self.tabs.currentWidget
        self.owner.shutting_down = False
        self.owner.is_internal_url = is_internal_url
        self.owner.closed_tabs = [{"title": "Recently viewed", "url": "https://closed.test/"}]
        self.owner.reopen_closed_tab = Mock()
        self.owner.toggle_tab_pin = Mock()
        self.owner.toggle_tab_mute = Mock()
        self.first = View("https://field.test/report", "Review", pinned=True, active=1)
        self.second = View("https://field.test/report", "Revision", active=2)
        self.active = View("https://field.test/other", "Latest", active=3)
        self.private = View("https://private.test/", "Secret", private=True)
        for view in (self.first, self.second, self.active, self.private):
            self.tabs.addTab(view, view.property("raw_title"))
        self.tabs.setCurrentWidget(self.active)

    def test_tab_switcher_filters_active_audio_duplicates_and_history(self):
        self.first.page().setAudioMuted(True)
        self.first.page().isAudioMuted.return_value = True
        self.first.page().lifecycleState.return_value = QWebEnginePage.LifecycleState.Discarded
        self.second.page().recentlyAudible.return_value = True
        switch = TabSwitcher(self.owner)
        self.assertEqual([row.view for row in switch.choices], [self.second, self.first, self.active])
        for category, expected in (
            ("Duplicates", [self.second, self.first]), ("Pinned", [self.first]),
            ("Playing", [self.second]), ("Muted", [self.first]), ("Sleeping", [self.first]),
        ):
            switch.filter.setCurrentText(category)
            self.assertEqual([row.view for row in switch.choices], expected)
        switch.filter.setCurrentText("Recently closed")
        switch.activate()
        self.owner.reopen_closed_tab.assert_called_once_with(entry=self.owner.closed_tabs[0])
        self.tabs.setCurrentWidget(self.private)
        private = TabSwitcher(self.owner)
        self.assertEqual([row.view for row in private.choices], [self.private])
        self.assertEqual(private.filter.findText("Recently closed"), -1)

    def test_switcher_keys_reordering_and_closed_targets(self):
        switch = TabSwitcher(self.owner)
        switch.search.setText("fie rev")
        QTest.keyClick(switch.search, Qt.Key.Key_Down)
        self.assertIs(switch.selected().view, self.first)
        switch.toggle_pin()
        switch.toggle_mute()
        self.owner.toggle_tab_pin.assert_called_once_with(self.first)
        self.owner.toggle_tab_mute.assert_called_once_with(self.first)
        self.tabs.tabBar().moveTab(self.tabs.indexOf(self.first), 2)
        switch.activate()
        self.assertIs(self.tabs.currentWidget(), self.first)
        another = TabSwitcher(self.owner)
        another.search.setText("revision")
        self.tabs.removeTab(self.tabs.indexOf(self.second))
        another.activate()
        self.assertIs(self.tabs.currentWidget(), self.first)
        self.assertIsNone(another.selected())
        self.assertFalse(another.go.isEnabled())

    def test_find_ignores_hidden_and_background_results_and_preserves_search_flags(self):
        toolbar = PageFindBar(self.owner)
        self.owner.addToolBar(toolbar)
        toolbar.toggle()
        toolbar.field.setText("Birds")
        toolbar.case.setChecked(True)
        toolbar.previous.trigger()
        flags = QWebEnginePage.FindFlag.FindBackward | QWebEnginePage.FindFlag.FindCaseSensitively
        self.active.page().findText.assert_called_with("Birds", flags)
        result = Mock()
        result.numberOfMatches.return_value = 4
        result.activeMatch.return_value = 2
        self.tabs.setCurrentWidget(self.private)
        toolbar.sync(self.private)
        toolbar.result(self.active, result)
        self.assertEqual(toolbar.count.text(), "")
        self.assertEqual(toolbar.field.text(), "")
        self.assertTrue(toolbar.isHidden())
        self.tabs.setCurrentWidget(self.active)
        toolbar.sync(self.active)
        self.assertEqual(toolbar.count.text(), "2 / 4")
        self.assertEqual(toolbar.field.text(), "Birds")
        self.assertTrue(toolbar.case.isChecked())
        toolbar.toggle()
        self.active.page().findText.assert_called_with("")
        toolbar.result(self.active, result)
        self.assertEqual(toolbar.count.text(), "")
        self.assertTrue(toolbar.isHidden())

    def test_native_icons_render_and_cache(self):
        for name in ("private", "switch", "saved", "find", "calendar", "command", "dashboard"):
            result = icon(name, "#667799")
            self.assertIsInstance(result, QIcon)
            self.assertFalse(result.pixmap(20).isNull())
            self.assertIs(result, icon(name, "#667799"))
