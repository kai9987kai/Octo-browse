"""Exercise the review against real Qt widgets and fail on any private source read."""

from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication

from main import OctoBrowse
from octobrowse.session import MAX_SESSION_TABS
from octobrowse.tab_order import LIMIT
from octobrowse_ui.workspace_open import apply, capture, destination
from octobrowse_ui.workspace_plan import PlanDialog, show_plan
from tests.test_tab_organizer import Browser
from tests.test_workspace_plan import A, B, C, workspace


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        b = self.browser = Browser()
        self.first = b.add(A, "First")
        self.private = b.add(B, "Never read", private=True)
        self.ws = workspace(A, B, C, B, split=[(0, 1), (3, 2)])
        b.workspaces = [self.ws]
        b.workspace_by_id = lambda i: OctoBrowse.workspace_by_id(b, i)
        b.tabs.pair_background = Mock()
        b.update_tab_title = Mock()
        b.save_settings = Mock(return_value=True)
        b.save_current_workspace = Mock()

        def open_tab(url, title, private, *, activate):
            self.assertIs(private, False)
            self.assertIs(activate, False)
            return b.add(url.toString(), title)

        b._add_web_tab = Mock(side_effect=open_tab)
        self.dialog = None

    def show(self, identifier=""):
        self.dialog = d = PlanDialog(self.browser, identifier)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        self.app.processEvents()
        return d

    def tearDown(self):
        if self.dialog:
            self.dialog.close()
        self.browser.close()
        self.browser.deleteLater()
        self.app.processEvents()

    def test_only_open_on_explicit_click_with_fresh_copy_opt_in(self):
        b = self.browser
        changed = QSignalSpy(b.tabs.currentChanged)
        d = self.show()
        self.assertEqual(d.before.plan.missing, (1, 2, 3))
        self.assertFalse(d.partners.isChecked())
        self.assertEqual(d.requested.singles_from_pairs, 1)
        self.assertEqual(d.requested.pairs, 1)
        self.assertEqual(d.address.text(), B)
        d.partners.click()
        self.assertEqual(d.table.item(0, 0).text(), "Extra copy")
        self.assertEqual(d.requested.extra, (0,))
        d.table.setCurrentCell(2, 2)
        QTest.keyClick(d.table, Qt.Key.Key_Space)
        self.assertEqual(d.requested.indices, (0, 1, 3))
        self.assertIn("Skip", d.table.item(2, 0).text())
        self.assertEqual(d.requested.pairs, 1)
        self.assertEqual(d.requested.singles_from_pairs, 1)
        d.none.click()
        self.assertFalse(d.go.isEnabled())
        self.assertIn("Open", d.table.item(0, 0).text())
        d.all.click()
        self.assertEqual(d.requested.pairs, 2)
        b._add_web_tab.assert_not_called()
        b.save_settings.assert_not_called()
        d.go.click()
        self.assertEqual(d.opened, 4)
        self.assertEqual(len(changed), 0)
        self.assertIs(b.current_browser(), self.first)
        self.assertEqual(b.tabs.count(), 6)
        self.assertTrue(b.tabs.widget(3).property("pinned"))
        self.assertEqual([b.tabs.widget(i).url().toString() for i in range(2, 6)], [A, B, C, B])
        rows, added = b.tabs.pair_background.call_args.args
        self.assertEqual(rows, self.ws["tabs"])
        self.assertEqual(added, {i: b.tabs.widget(i + 2) for i in range(4)})
        b.save_settings.assert_called_once_with()

    def test_keyboard_includes_missing_only_and_return_does_not_submit(self):
        b = self.browser
        d = self.show()
        d.none.click()
        d.table.setCurrentCell(0, 0)
        QTest.keyClick(d.table, Qt.Key.Key_Space)
        self.assertEqual(d.requested.indices, ())
        d.table.setCurrentCell(3, 0)
        QTest.keyClick(d.table, Qt.Key.Key_Space)
        self.assertEqual(d.requested.indices, (3,))
        QTest.keyClick(d.table, Qt.Key.Key_Return)
        b._add_web_tab.assert_not_called()
        d.go.click()
        b.tabs.pair_background.assert_not_called()
        self.assertEqual(d.opened, 1)
        self.assertEqual(b.tabs.widget(2).url().toString(), B)

    def test_one_site_or_split_clears_extras_and_never_loads_a_page(self):
        d = self.show()
        self.assertIn("Pair 2", d.table.item(3, 3).text())
        self.assertIn("Pair 2", d.table.item(2, 3).text())
        d.partners.click()
        self.assertTrue(d.requested.extra)
        d.site.click()
        self.assertEqual(d.requested.indices, (1, 3))
        self.assertFalse(d.partners.isChecked())
        self.assertIn("2 without a saved partner", d.status.text())
        d.table.setCurrentCell(0, 2)
        self.assertFalse(d.site.isEnabled())
        self.assertTrue(d.pair.isEnabled())
        d.partners.click()
        d.pair.click()
        self.assertEqual(d.requested.indices, (1,))
        self.assertFalse(d.partners.isChecked())
        d.table.setCurrentCell(3, 1)
        d.pair.click()
        self.assertEqual(d.requested.indices, (2, 3))
        self.assertEqual(d.requested.pairs, 1)
        d.all.click()
        self.assertEqual(d.requested.indices, (1, 2, 3))
        self.browser._add_web_tab.assert_not_called()
        self.browser.save_settings.assert_not_called()

    def test_sleeping_loading_and_ineligible_tabs(self):
        b = self.browser
        sleeping = b.add(C, "Asleep").page()
        sleeping.lifecycleState.return_value = QWebEnginePage.LifecycleState.Discarded
        pending = b.add("", "Loading")
        pending.setProperty("loading", True)
        pending.page().requestedUrl.return_value = QUrl(B)
        foreign = b.add(B, "Detached")
        foreign.page().profile.return_value = object()
        foreign.url.side_effect = AssertionError("different profile")
        for key in ("ephemeral_path", "generated_page"):
            view = b.add(B, key)
            view.setProperty(key, True)
            view.url.side_effect = view.page.side_effect = AssertionError("ineligible")
        b.add("about:blank", "Empty")
        b.add("https://secret@b.example", "Credential")
        d = self.show()
        self.assertEqual(d.before.plan.missing, (3,))
        self.assertIn("Sleeping", d.table.item(2, 0).text())
        self.assertNotIn("secret", repr(d.before))
        sleeping.setLifecycleState.assert_not_called()
        d.close()
        b._add_web_tab.assert_not_called()

    def test_private_fullscreen_and_window_limits(self):
        b = self.browser
        d = self.show()
        b.tabs.setCurrentWidget(self.private)
        self.assertFalse(d.isVisible())
        self.assertFalse(show_plan(b))
        with self.assertRaises(ValueError):
            capture(b, self.ws["id"])
        b.tabs.setCurrentWidget(self.first)
        b.tabs.page_fullscreen = True
        with self.assertRaises(ValueError):
            capture(b, self.ws["id"])
        b.tabs.page_fullscreen = False
        with patch.object(b.tabs, "count", return_value=LIMIT + 1), self.assertRaises(ValueError):
            capture(b, self.ws["id"])
        b.shutting_down = True
        self.assertFalse(show_plan(b))
        b._add_web_tab.assert_not_called()

    def test_stale_navigation_generation_workspaces_and_active_tab(self):
        b = self.browser
        d = self.show()
        for change in (lambda: self.first.setProperty("document_generation", 2),
                       lambda: self.first.url.configure_mock(return_value=QUrl(A + "#now")),
                       lambda: self.ws.update(name="Edited"),
                       lambda: b.add(A, "Another"),
                       lambda: b.tabs.setCurrentIndex(2)):
            change()
            d.go.click()
            self.assertIn("Refresh", d.summary.text())
            self.assertFalse(d.go.isEnabled())
            self.assertEqual(d.table.rowCount(), 0)
            self.assertFalse(d.address.text())
            d.refresh.click()
            self.assertIsNotNone(d.before)
        b.workspaces.clear()
        d.go.click()
        self.assertIsNone(d.before)
        b._add_web_tab.assert_not_called()

    def test_bad_workspace_and_forged_selection_before_any_load(self):
        b = self.browser
        before = capture(b, self.ws["id"])
        opening = before.plan.choose((1, 2))
        for forged in [replace(opening, indices=(2, 2)), replace(opening, indices=(True, 2)),
                       replace(opening, indices=(1, 2, 0)), replace(opening, extra=(0,)), replace(opening, pairs=1)]:
            with self.assertRaises(ValueError):
                apply(b, before, forged)
        with patch.object(b, "is_internal_url", side_effect=lambda url: url == C), self.assertRaises(ValueError):
            apply(b, before, opening)
        self.ws["tabs"][0].pop("url")
        with self.assertRaises(ValueError):
            capture(b, self.ws["id"])
        b._add_web_tab.assert_not_called()

    def test_full_address_escaped_and_unsafe_labels_are_inert(self):
        b = self.browser
        ws = workspace("https://bücher.example/a%20b#é", "https://user:secret@a.example",
                       "https://octobrowse.local", "file:///C:/note")
        ws["tabs"][0]["title"] = '<img src="https://test.invalid/image">'
        b.workspaces.append(ws)
        ws["id"] += "other"
        d = self.show(ws["id"])
        self.assertEqual(d.before.plan.unavailable, 3)
        self.assertEqual(d.address.text(), "https://xn--bcher-kva.example/a%20b#%C3%A9")
        self.assertIn("xn--", d.table.item(0, 1).text())
        self.assertNotIn("<img", d.table.item(0, 2).toolTip())
        self.assertIn("&lt;img", d.table.item(0, 2).toolTip())
        d.table.setCurrentCell(1, 0)
        self.assertNotIn("secret", d.address.text())
        self.assertFalse(d.site.isEnabled())
        self.assertFalse(d.pair.isEnabled())
        self.assertEqual(d.table.item(1, 2).text(), "—")
        self.assertIsNone(destination("https://user@example/"))
        self.assertIsNone(destination("https://a.example/<a>"))
        d.workspaces.setCurrentIndex(0)
        self.assertEqual(d.before.plan.missing, (1, 2, 3))

    def test_empty_fully_open_and_save_entry(self):
        b = self.browser
        b.workspaces.clear()
        d = self.show()
        self.assertIn("Save a workspace", d.summary.text())
        self.assertFalse(d.go.isEnabled())
        entry = workspace(A)
        b.save_current_workspace.side_effect = lambda: b.workspaces.append(entry)
        d.save.click()
        self.assertIn("No missing", d.status.text())
        self.assertFalse(d.go.isEnabled())
        self.assertFalse(d.partners.isVisible())
        self.assertEqual(d.table.rowCount(), 1)
        b._add_web_tab.assert_not_called()

    def test_restore_limit_and_narrow_view(self):
        b = self.browser
        for i in range(MAX_SESSION_TABS - 2):
            b.add(A + str(i), str(i))
        d = self.show()
        d.resize(480, 515)
        self.app.processEvents()
        self.assertIn("Session recovery", d.status.text())
        self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0)
        self.assertTrue(d.go.isVisible())
        d.none.click()
        self.assertNotIn("Session recovery", d.status.text())
        b._add_web_tab.assert_not_called()

    def test_partial_failure_preserves_existing_tabs_and_prevents_blind_retry(self):
        b = self.browser
        d = self.show()
        b._add_web_tab.side_effect = [b.add(B, "New"), RuntimeError("untrusted text")]
        d.refresh.click()
        d.go.click()
        self.assertIn("after 1", d.summary.text())
        self.assertNotIn("untrusted", d.summary.text())
        self.assertFalse(d.go.isEnabled())
        self.assertIs(b.current_browser(), self.first)
        b.save_settings.assert_not_called()

    def test_session_save_failure_reports_that_tabs_opened(self):
        b = self.browser
        b.save_settings.return_value = False
        d = self.show()
        d.go.click()
        self.assertIn("Opened 3", d.summary.text())
        self.assertIn("could not be saved", d.summary.text())
        self.assertFalse(d.go.isEnabled())
        self.assertIs(b.current_browser(), self.first)
