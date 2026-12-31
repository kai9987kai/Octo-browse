"""Real Qt controls with fail-on-access private tabs, simulated navigation and disposable data."""

from __future__ import annotations

import tempfile
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import QMimeData, Qt, QUrl
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication

from octobrowse.ferry_lesson import FERRY, PIER, SHUTTLE, notices
from octobrowse.link_basket import MAX_INPUT, Basket
from octobrowse.saved_pages import SavedPages
from octobrowse.workspaces import MAX_WORKSPACES, make_workspace, workspace_to_markdown
from octobrowse_ui.basket_actions import PasteDialog, ReviewDialog
from octobrowse_ui.basket_review import encoded, normalized, open_selected, review, save_new
from octobrowse_ui.chrome import stylesheet
from octobrowse_ui.link_basket import BasketDialog, show_basket
from tests.test_tab_organizer import Browser

SECRET = "https://private.test/never-read"


class BasketFrame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["basket-tests"])

    def setUp(self):
        b = self.b = Browser()
        self.current = b.add(FERRY, "Standard title")
        self.private = b.add(SECRET, "Secret title", private=True)
        self.sleep = b.add(SHUTTLE, "Quiet")
        self.sleep.page.return_value.lifecycleState.return_value = QWebEnginePage.LifecycleState.Discarded
        self.auto = b.add("https://ignored.test/", "Generated")
        self.auto.setProperty("generated_page", True)
        self.auto.url.side_effect = AssertionError("generated tab read")
        self.ws = make_workspace("Samples", [FERRY, SHUTTLE, PIER, FERRY], now=1)
        b.workspaces = [self.ws]
        b.workspace_by_id = lambda key: next((w for w in b.workspaces if w["id"] == key), None)
        b.save_settings = Mock(return_value=True)
        b.refresh_address_suggestions = Mock()
        b.refresh_current_dashboard = Mock()
        b._add_web_tab = Mock(side_effect=lambda url, title, private, activate: b.add(url.toString(), title))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        b.saved_pages = SavedPages(Path(temp.name) / "catalog.sqlite")
        b.archive_workers = []
        for copy in notices():
            b.saved_pages.save(copy.page, private=False, now=copy.saved_at)
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.close()
        self.b.saved_pages.close()
        self.b.close()
        self.b.deleteLater()
        self.app.processEvents()

    def dialog(self, identifier="", **kwargs):
        d = BasketDialog(self.b, identifier, **kwargs)
        self.dialogs.append(d)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        self.app.processEvents()
        return d


class BasketTests(BasketFrame):
    def test_only_explicit_collection_no_private_or_automatic_access(self):
        with patch.object(QApplication, "clipboard") as clipboard:
            d = self.dialog()
            self.current.url.assert_not_called()
            self.assertTrue(d.list.empty.isVisible())
            d.tabs.click()
            self.assertEqual(d.basket.urls, (FERRY, SHUTTLE))
            self.assertEqual(d.list.table.item(1, 1).text(), "Sleeping")
            self.assertFalse(d.go.isEnabled())
            d.workspace.click()
            self.assertEqual(d.basket.urls, (FERRY, SHUTTLE, PIER))
            self.assertEqual(d.list.table.item(0, 3).text(), "3")
            self.assertEqual(d.list.table.item(0, 2).text(), "7")
            self.assertTrue(d.go.isEnabled())
            clipboard.assert_not_called()
            d.copy.click()
            clipboard().setText.assert_called_once_with("\n".join((FERRY, SHUTTLE, PIER)))
        self.private.url.assert_not_called()
        self.private.page.assert_not_called()
        self.b._add_web_tab.assert_not_called()
        self.b.save_settings.assert_not_called()
        self.sleep.page.return_value.setLifecycleState.assert_not_called()

    def test_presets_space_reorder_and_history_do_not_touch_tabs(self):
        before = self.b.order()
        d = self.dialog(self.ws["id"])
        panel = d.list
        for i, expected in enumerate(((0, 1, 2), (), (2,), (0, 1), (0, 1), (2,), (0,), (0,))):
            panel.preset.setCurrentIndex(i)
            panel.apply.click()
            self.assertEqual(panel.selected(), set(expected))
        panel.down.click()
        self.assertEqual(panel.address.text(), FERRY)
        self.assertEqual(panel.selected(), {1})
        QTest.keyClick(panel.table, Qt.Key.Key_Space)
        self.assertEqual(panel.selected(), set())
        self.assertFalse(d.copy.isEnabled())
        panel.undo.click()
        self.assertEqual(d.basket.urls, (FERRY,))
        panel.redo.click()
        self.assertEqual(d.basket.urls, ())
        panel.preset.setCurrentIndex(0)
        panel.apply.click()
        panel.up.click()
        self.assertEqual(d.basket.urls, (FERRY, SHUTTLE, PIER))
        panel.remove.click()
        self.assertEqual(d.basket.links, ())
        self.assertTrue(panel.undo.isVisible())
        panel.undo.click()
        self.assertEqual(d.basket.urls, (FERRY, SHUTTLE, PIER))
        self.assertEqual(self.b.order(), before)

    def test_open_waits_for_exact_confirmation_and_is_background_only(self):
        d = self.dialog(self.ws["id"])
        changed = QSignalSpy(self.b.tabs.currentChanged)

        def check(dialog):
            self.assertEqual(dialog.preview.toPlainText(), PIER)
            self.assertFalse(dialog.confirm.autoDefault())
            self.assertNotIn(SECRET, dialog.preview.toPlainText())
            self.b._add_web_tab.assert_not_called()
            return 1

        with patch.object(ReviewDialog, "exec", return_value=0):
            d.go.click()
        self.b._add_web_tab.assert_not_called()
        with patch.object(ReviewDialog, "exec", check):
            d.go.click()
        self.assertEqual(d.opened, 1)
        self.assertEqual(len(changed), 0)
        self.b._add_web_tab.assert_called_once_with(QUrl(PIER), "harbour.example.test", False, activate=False)
        self.sleep.page.return_value.setLifecycleState.assert_not_called()

    def test_refresh_required_after_navigation_or_another_change(self):
        d = self.dialog(self.ws["id"])
        for change in ("generation", "basket", "appeared"):
            def alter(dialog, change=change):
                if change == "generation":
                    self.current.setProperty("document_generation", 2)
                elif change == "basket":
                    d.list.down.click()
                else:
                    self.b.add(PIER, "New")
                return 1

            with patch.object(ReviewDialog, "exec", alter):
                d.go.click()
            self.b._add_web_tab.assert_not_called()
            self.assertIn("changed", d.status.text())
            d.refresh.click()
        self.assertFalse(d.go.isEnabled())
        self.assertEqual(d.list.table.item(2, 1).text(), "Open")

    def test_reject_modified_targets_and_unbounded_opening(self):
        b = self.b
        selection, _ = Basket().collect([PIER, SHUTTLE], "Pasted")
        before = review(b)
        for changed in ((), (SHUTTLE,), (FERRY, PIER), (PIER, PIER)):
            with self.assertRaises(ValueError):
                open_selected(b, selection, before, changed)
        for window in (replace(before.window, ordinary=50), replace(before.window, window_size=500)):
            with self.assertRaises(ValueError):
                replace(before, window=window).plan(selection)
        b._add_web_tab.assert_not_called()
        b._add_web_tab.side_effect = RuntimeError("load failed")
        with self.assertRaisesRegex(ValueError, "after 0 tabs"):
            open_selected(b, selection, before, (PIER,))
        b._add_web_tab.side_effect = None
        b.save_settings.return_value = False
        with self.assertRaisesRegex(ValueError, "Session settings"):
            open_selected(b, selection, before, (PIER,))

    def test_save_workspace_preserves_older_data_and_does_not_visit(self):
        b = self.b
        previous = deepcopy(self.ws)
        d = self.dialog(self.ws["id"])

        def name(dialog):
            self.assertFalse(dialog.confirm.isEnabled())
            dialog.name.setText("Ferry list")
            self.assertTrue(dialog.confirm.isEnabled())
            self.assertNotIn(SECRET, dialog.preview.toPlainText())
            return 1

        with patch.object(ReviewDialog, "exec", name):
            d.save.click()
            d.save.click()
        self.assertIn("exists", d.status.text())
        self.assertEqual(b.workspaces[0], previous)
        self.assertEqual(len(b.workspaces), 2)
        item = b.workspace_by_id(d.saved)
        self.assertEqual(item["name"], "Ferry list")
        self.assertEqual(tuple(row["url"] for row in item["tabs"]), (FERRY, SHUTTLE, PIER))
        self.assertNotIn("title from tab", str(item))
        b._add_web_tab.assert_not_called()
        b.save_settings.assert_called_once()

    def test_no_eviction_and_rollback_failed_settings(self):
        b = self.b
        basket, _ = Basket().collect([FERRY], "Pasted")
        original = b.workspaces
        b.save_settings.return_value = False
        with self.assertRaises(ValueError):
            save_new(b, basket, "New")
        self.assertIs(b.workspaces, original)
        b.refresh_address_suggestions.assert_called_once()
        b.save_settings.side_effect = OSError("disk error")
        with self.assertRaises(OSError):
            save_new(b, basket, "New")
        self.assertIs(b.workspaces, original)
        b.workspaces = [make_workspace(f"list{i}", [PIER], now=i) for i in range(MAX_WORKSPACES)]
        with self.assertRaisesRegex(ValueError, "in use"):
            save_new(b, basket, "Too many")
        self.assertEqual(len(b.workspaces), MAX_WORKSPACES)

    def test_paste_never_truncates_or_reads_html(self):
        d = self.dialog()
        form = PasteDialog(d, d.basket)
        source = QMimeData()
        source.setHtml("<a href='https://hidden.test'>Do not add</a>")
        self.assertFalse(form.text.canInsertFromMimeData(source))
        form.text.insertFromMimeData(source)
        self.assertFalse(form.text.toPlainText())
        source.setText("x" * (MAX_INPUT + 1))
        form.text.insertFromMimeData(source)
        self.assertIn("too large", form.status.text())
        self.assertFalse(form.text.toPlainText())
        form.text.setPlainText("file:///doc")
        form.collect()
        self.assertIsNone(form.receipt)
        form.markdown.setChecked(True)
        form.collect()
        self.assertIsNone(form.receipt)

        def paste_dialog(dialog):
            dialog.text.setPlainText(workspace_to_markdown(self.ws))
            dialog.markdown.setChecked(True)
            dialog.collect()
            return dialog.result()

        with patch.object(PasteDialog, "exec", paste_dialog):
            d.paste.click()
        self.assertEqual(d.basket.urls, (FERRY, SHUTTLE, PIER))
        self.b._add_web_tab.assert_not_called()

    def test_qt_address_normalization_and_disclosure(self):
        self.assertEqual(normalized("https://A.TEST:443/?#"), "https://a.test:443/?#")
        self.assertEqual(encoded(normalized("https://a.test/é")), "https://a.test/%C3%A9")
        self.assertEqual(normalized("https://a.test/%41"), "https://a.test/A")
        self.assertEqual(normalized("https://[::1]/"), "https://[::1]/")
        self.assertIn("xn--", encoded(normalized("https://bücher.test/")))
        for bad in ("https://u:secret@site.test", "https://octobrowse.local", "https://bad.test/one two"):
            self.assertFalse(normalized(bad))

    def test_saved_pages_and_constrained_reader(self):
        d = self.dialog()
        with patch.object(self.b.saved_pages, "_unpack", side_effect=AssertionError("body unpacked")):
            d.archive.click()
        self.assertEqual(d.basket.urls, (FERRY, SHUTTLE))
        self.assertTrue(d.reader.isEnabled())
        with patch("octobrowse_ui.number_trails.show_numbers", return_value=False) as numbers:
            d.numbers.click()
            numbers.assert_called_once_with(self.b, urls=(FERRY, SHUTTLE), example=False)
        with patch("octobrowse_ui.reader_export.ReaderExportDialog.exec", return_value=1):
            d.reader.click()
            self.assertIn("Saved the reviewed", d.status.text())
        self.b.saved_pages.clear()
        d.reader.click()
        self.assertIn("No saved copies", d.status.text())
        d.refresh.click()
        self.assertFalse(d.reader.isEnabled())
        self.assertFalse(d.numbers.isEnabled())

    def test_corrupt_library_is_unknown_and_cannot_select_by_coverage(self):
        with patch.object(self.b.saved_pages, "version_catalog", side_effect=ValueError("bad catalog")):
            d = self.dialog(self.ws["id"])
            self.assertEqual(d.list.table.item(0, 2).text(), "Unknown")
            self.assertIn("unavailable", d.list.totals.text())
            d.list.preset.setCurrentIndex(5)
            d.list.apply.click()
            self.assertIn("Refresh", d.list.detail.text())
            self.assertEqual(len(d.basket.checked), 3)
            self.assertFalse(d.reader.isEnabled())

    def test_private_switch_and_page_fullscreen(self):
        b = self.b
        b.tabs.page_fullscreen = True
        self.assertFalse(show_basket(b))
        b.tabs.page_fullscreen = False
        d = self.dialog(self.ws["id"])

        def switch(dialog):
            b.tabs.setCurrentWidget(self.private)
            return 1

        with patch.object(ReviewDialog, "exec", switch):
            d.go.click()
        self.assertFalse(d.isVisible())
        self.assertFalse(show_basket(b))
        b._add_web_tab.assert_not_called()
        b.save_settings.assert_not_called()
        with patch.object(QApplication, "clipboard") as clipboard:
            d.copy_links()
            clipboard.assert_not_called()

    def test_fictional_list_stays_separate(self):
        with patch.object(self.b.saved_pages, "version_catalog", side_effect=AssertionError("read profile")):
            d = self.dialog(example=True)
            self.assertEqual(d.basket.urls, (FERRY, SHUTTLE, PIER))
            self.assertTrue(d.go.isHidden())
            self.assertTrue(d.save.isHidden())
            d.collect("Workspace")
            d.confirm(False)
            d.confirm(True)
            with patch("octobrowse_ui.number_trails.show_numbers", return_value=False) as numbers:
                d.numbers.click()
                numbers.assert_called_once_with(self.b, urls=d.basket.urls, example=True)
            with self.assertRaises(ValueError):
                save_new(self.b, d.basket, "Fictional")
            self.b._add_web_tab.assert_not_called()
            self.b.save_settings.assert_not_called()
            self.current.url.assert_not_called()

    def test_reflow_and_keyboard(self):
        self.b.setStyleSheet(stylesheet(self.b.colors, "assets/close.svg"))
        d = self.dialog(self.ws["id"])
        for width in (480, 590, 780, 940, 1120, 480):
            d.resize(width, 620)
            QTest.qWait(40)
            self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0, width)
            self.assertTrue(d.list.address.isVisible())
        self.assertFalse(d.list.table.isColumnHidden(0))
