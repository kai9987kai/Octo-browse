"""Source lifetimes, keyboard routing and actual Qt offline views."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QComboBox, QDialog, QMainWindow, QMessageBox, QPlainTextEdit, QTextEdit

from main import LibrarySearchDialog, OctoBrowse, research_url
from octobrowse.evidence import check_quote
from octobrowse.library_index import LibraryIndex, LibraryRecord
from octobrowse.quote_anchor import QuoteAnchor
from octobrowse.readability import ReadablePage
from octobrowse.research import make_research_note
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.saved import ReviewPageDialog, SavedPagesDialog, _difference_text

URL = "https://example.test/report"
PAGE = ReadablePage(
    title="Field report", url=URL, text="Field notes.\n\nA sunbird was sighted by the river. More records followed.",
)
CHANGED = replace(PAGE, text="A new migration route was observed.\n\nThe birds were tagged.")


class CaptureBindingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.browser = OctoBrowse.__new__(OctoBrowse)
        self.browser.shutting_down = False
        self.browser._tab_generation = 1
        self.browser.profile = Mock()
        self.browser.profile.isOffTheRecord.return_value = False
        self.browser.set_status = Mock()
        self.browser.saved_pages = SavedPages()
        self.addCleanup(self.browser.saved_pages.close)
        self.view = Mock()
        self.browser.current_browser = Mock(return_value=self.view)
        self.browser.tabs = Mock()
        self.browser.tabs.indexOf.return_value = 0
        self.view.page.return_value.profile.return_value = self.browser.profile
        self.view.url.return_value = QUrl(URL)
        self.properties = {"private": False, "load_ok": True, "document_generation": 42}
        self.view.property.side_effect = self.properties.get
        self.browser.extract_readable_page = Mock()
        self.browser.open_saved_pages = Mock()

    def test_refuse_ineligible_source_before_extraction(self) -> None:
        for key, value in (
            ("private", True), ("private", None), ("generated_page", True), ("ephemeral_path", "temp"),
            ("loading", True), ("load_ok", False),
        ):
            with self.subTest(key=key), patch.dict(self.properties, {key: value}):
                self.browser.save_page_text()
        for url in ("file:///tmp/page", "https://octobrowse.local/", "data:text/html,hi", "http://u:p@ex.test/"):
            self.view.url.return_value = QUrl(url)
            self.browser.save_page_text()
        self.view.url.return_value = QUrl(URL)
        self.browser.profile.isOffTheRecord.return_value = True
        self.browser.save_page_text()
        self.view.page.return_value.profile.return_value = Mock()
        self.browser.save_page_text()
        self.browser.extract_readable_page.assert_not_called()

    def test_encoded_path_uses_the_full_browser_address(self) -> None:
        self.assertEqual(research_url(QUrl(URL + "/a%20b")), URL + "/a%20b")

    def test_cancel_before_review_if_the_source_disappears_or_changes(self) -> None:
        with patch("main.ReviewPageDialog") as review:
            for change in ("tab", "source", "switched_back", "generation", "destroyed", "profile"):
                with self.subTest(change=change):
                    self.setUp()
                    self.browser.save_page_text()
                    callback = self.browser.extract_readable_page.call_args.args[1]
                    if change == "tab":
                        self.browser.current_browser.return_value = Mock()
                    elif change == "switched_back":
                        self.browser._tab_generation += 2
                    elif change == "generation":
                        self.properties["document_generation"] += 1
                    elif change == "destroyed":
                        self.view.page.side_effect = RuntimeError("view removed")
                    elif change == "profile":
                        self.view.page.return_value.profile.return_value = Mock()
                    callback(replace(PAGE, url=URL + "/changed") if change == "source" else PAGE)
                    self.assertFalse(self.browser.saved_pages.usage().copies)
            review.assert_not_called()

    def test_review_rejection_and_nested_navigation_never_persist(self) -> None:
        with patch("main.ReviewPageDialog") as review:
            review.return_value.unchanged = False
            self.browser.save_page_text()
            callback = self.browser.extract_readable_page.call_args.args[1]
            review.return_value.exec.return_value = QDialog.DialogCode.Rejected
            callback(PAGE)
            self.assertFalse(self.browser.saved_pages.usage().copies)

            def navigate():
                self.view.url.return_value = QUrl(URL + "/other")
                return QDialog.DialogCode.Accepted

            review.return_value.exec.side_effect = navigate
            callback(PAGE)
            self.assertFalse(self.browser.saved_pages.usage().copies)

    def test_review_saves_once_then_opens_unchanged_copy(self) -> None:
        with patch("main.ReviewPageDialog") as review:
            review.return_value.unchanged = False
            review.return_value.exec.return_value = QDialog.DialogCode.Accepted
            self.browser.save_page_text()
            self.browser.extract_readable_page.call_args.args[1](PAGE)
            saved = self.browser.saved_pages.latest(URL)
            self.assertEqual(saved.page, PAGE)
            review.return_value.unchanged = True
            self.browser.save_page_text()
            self.browser.extract_readable_page.call_args.args[1](PAGE)
            self.browser.open_saved_pages.assert_called_once_with(copy_id=saved.id)
            self.assertEqual(self.browser.saved_pages.usage().copies, 1)


class OfflineDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(["octobrowse-test"])

    def setUp(self) -> None:
        self.browser = QMainWindow()
        self.browser.current_browser = Mock(return_value=None)
        self.addCleanup(self.browser.deleteLater)
        self.store = self.browser.saved_pages = SavedPages()
        self.addCleanup(self.store.close)
        self.browser.dark_mode = False
        self.browser.notes = [make_research_note(URL, "Older report", "Field notes.", "")]
        self.browser.open_research_capture_dialog = Mock()
        self.browser.show_quote_check_report = Mock()
        self.browser.show_local_summary = Mock()
        self.browser.add_tab = Mock()
        self.old, _ = self.store.save(PAGE, private=False, now=100)
        self.new, _ = self.store.save(CHANGED, private=False, now=200)

    def test_preview_is_plain_text_and_no_review_write(self) -> None:
        incoming = replace(PAGE, text="<b>Still literal.</b>")
        preview = ReviewPageDialog(self.browser, incoming, self.new)
        self.assertEqual(preview.findChild(QPlainTextEdit).toPlainText(), incoming.text)
        self.assertFalse(preview.unchanged)
        self.assertTrue(ReviewPageDialog(self.browser, CHANGED, self.new).unchanged)
        self.assertEqual(self.store.usage().copies, 2)

    def test_diff_treats_html_as_text_and_shows_removed_quotes(self) -> None:
        incoming = replace(CHANGED, text='<img src="https://sentinel.example/test">')
        view = _difference_text(self.old, incoming, [("Test", "Field notes.", None)], False)
        self.assertIn("EXACT → MISSING", view.toPlainText())
        self.assertIn(incoming.text, view.toPlainText())
        self.assertIn("−  Field notes.", view.toPlainText())
        view.deleteLater()

    def test_select_version_search_within_it_and_save_a_quote(self) -> None:
        dialog = SavedPagesDialog(self.browser)
        self.assertEqual(dialog.results.count(), 1)
        self.assertEqual(dialog.current, self.new)
        self.assertTrue(dialog.compare_button.isEnabled())
        dialog.versions.setCurrentIndex(1)
        self.assertEqual(dialog.current, self.old)
        self.assertFalse(dialog.compare_button.isEnabled())
        dialog.find.setText("sunbird")
        dialog.find_next()
        self.assertEqual(dialog.text.textCursor().selectedText(), "sunbird")
        dialog.find_next()
        self.assertEqual(dialog.find_status.text(), "Wrapped")
        dialog.find_next(backward=True)
        dialog.take_note()
        kwargs = self.browser.open_research_capture_dialog.call_args.kwargs
        self.assertEqual(kwargs["saved_copy"], self.old)
        self.assertEqual(kwargs["quote"], "sunbird")
        self.assertIn("was sighted", kwargs["anchors"][0]["suffix"])
        dialog.check_quotes()
        self.assertEqual(self.browser.show_quote_check_report.call_args.args[0], self.old.page)
        self.assertEqual(self.browser.show_quote_check_report.call_args.kwargs["saved_at"], self.old.timestamp)
        dialog.summarize()
        self.browser.show_local_summary.assert_called_once_with(
            self.old.page, source_private=False, saved_copy=self.old,
        )
        self.browser.add_tab.assert_not_called()
        dialog.open_live()
        self.browser.add_tab.assert_called_once_with(QUrl(URL), PAGE.title, private=False)

    def test_matching_older_copy_and_empty_state(self) -> None:
        dialog = SavedPagesDialog(self.browser)
        dialog.search.setText("sunbird")
        dialog._open_match()
        self.assertEqual(dialog.current, self.old)
        self.assertEqual(dialog.text.textCursor().selectedText(), "sunbird")
        dialog.search.setText("nohit")
        dialog.refresh()
        self.assertIsNone(dialog.current)
        self.assertEqual(dialog.text.toPlainText(), "")
        self.assertEqual(dialog.content.currentWidget(), dialog.empty)
        self.assertIn("No saved text", dialog.empty.text())

    def test_selected_revision_and_query_survive_routing_and_stale_links_fail_closed(self) -> None:
        dialog = SavedPagesDialog(self.browser, copy_id=self.old.id, query="field")
        self.assertEqual(dialog.search.text(), "field")
        self.assertEqual(dialog.current, self.old)
        self.assertIn("A sunbird", dialog.results.item(0).text())
        self.store.delete(self.old.id)
        stale = SavedPagesDialog(self.browser, copy_id=self.old.id)
        self.assertIsNone(stale.current)
        self.assertIn("no longer", stale.empty.text())
        self.assertEqual(stale.text.toPlainText(), "")

    def test_offline_selection_disambiguates_repeated_passages_with_non_bmp_characters(self) -> None:
        article = replace(PAGE, text="🌊 swallows. Inland wall. 🌏 The coastal wall. More details.")
        self.store.save(article, private=False)
        dialog = SavedPagesDialog(self.browser, query="wall")
        self.assertEqual(dialog.text.textCursor().selectedText(), "wall")
        self.assertEqual(dialog.text.textCursor().selectionStart(), article.text.index("wall.") + 1)
        dialog.find_next()
        dialog.take_note()
        anchor = QuoteAnchor.from_dict(self.browser.open_research_capture_dialog.call_args.kwargs["anchors"][0])
        self.assertEqual(anchor.offset_hint, article.text.rindex("wall"))
        self.assertTrue(anchor.prefix.endswith("coastal "))
        self.assertEqual(check_quote(article.text, "wall", anchor).status, "exact")

    def test_open_live_keeps_the_originating_private_profile(self) -> None:
        self.browser.current_browser.return_value = Mock()
        self.browser.current_browser.return_value.property.return_value = True
        dialog = SavedPagesDialog(self.browser)
        dialog.open_live()
        self.browser.add_tab.assert_called_once_with(QUrl(URL), PAGE.title, private=True)

    def test_folding_and_keyboard_navigation_flush_before_acting(self) -> None:
        for suffix in ("a", "b"):
            self.store.save(
                replace(PAGE, text="🌳 İ̇. Straße and café.", url=URL + suffix), private=False,
            )
        dialog = SavedPagesDialog(self.browser)
        dialog.search.setText("strasse")
        QTest.keyClick(dialog.search, Qt.Key.Key_Down)
        self.assertEqual(dialog.results.count(), 2)
        self.assertEqual(dialog.current.page.url, URL + "a")
        self.assertEqual(dialog.find.text(), "Straße")
        self.assertEqual(dialog.text.textCursor().selectedText(), "Straße")
        dialog.search.setText("cafe")
        dialog._open_match()
        self.assertEqual(dialog.text.textCursor().selectedText(), "café")

    def test_original_decomposed_spelling_after_thousands_of_variable_width_characters(self) -> None:
        text = ("🌊 Straße 東京 e\u0301 " * 3200) + "Cafe\u0301 Suq\u0301 Nachtweiß"
        self.store.save(replace(PAGE, text=text), private=False)
        dialog = SavedPagesDialog(self.browser, query="cafe")
        # The readability pipeline composes e + acute. No precomposed q + acute exists.
        self.assertEqual(dialog.text.textCursor().selectedText(), "Café")
        dialog.search.setText("suq")
        dialog._open_match()
        self.assertEqual(dialog.text.textCursor().selectedText(), "Suq\u0301")
        dialog.search.setText("nachtweis")
        dialog._open_match()
        self.assertEqual(dialog.text.textCursor().selectedText(), "Nachtweiß")

    def test_compare_nonadjacent_revisions_and_handle_an_earlier_copy_removed_elsewhere(self) -> None:
        third, _ = self.store.save(replace(PAGE, text="Newest text."), private=False)
        dialog = SavedPagesDialog(self.browser)
        self.assertEqual(dialog.current, third)
        self.assertEqual(dialog.compare_button.text(), "Compare versions…")

        def inspect(view: QDialog) -> None:
            earlier = view.findChild(QComboBox)
            report = view.findChild(QTextEdit)
            self.assertEqual(earlier.currentData(), self.new.id)
            self.assertIn("migration", report.toPlainText())
            earlier.setCurrentIndex(1)
            self.assertIn("sunbird", report.toPlainText())
            self.assertIn("Newest text", report.toPlainText())
            self.assertNotIn("migration", report.toPlainText())
            self.store.delete(self.new.id)
            earlier.setCurrentIndex(0)
            self.assertIn("deleted", report.toPlainText())

        with patch.object(QDialog, "exec", inspect):
            dialog.compare()

    def test_export_includes_provenance_and_uses_selected_version(self) -> None:
        dialog = SavedPagesDialog(self.browser, copy_id=self.old.id)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "saved.txt"
            with patch("octobrowse_ui.saved.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                dialog.export()
            self.assertEqual(target.read_text(encoding="utf-8"), self.old.export_text())

    def test_overlong_note_and_deletion_confirmation(self) -> None:
        extra, _ = self.store.save(replace(PAGE, text="a" * 8100), private=False)
        dialog = SavedPagesDialog(self.browser)
        cursor = dialog.text.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        dialog.text.setTextCursor(cursor)
        dialog.take_note()
        self.browser.open_research_capture_dialog.assert_not_called()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            dialog.delete_version()
            dialog.clear_all()
        self.assertEqual(self.store.usage().copies, 3)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            dialog.delete_version()
            self.assertIsNone(self.store.get(extra.id))
            self.assertEqual(dialog.current, self.new)
            dialog.clear_all()
            self.assertFalse(self.store.usage().copies)
            self.assertEqual(dialog.text.toPlainText(), "")
            self.assertIsNone(dialog.current)
            self.assertFalse(dialog.clear_button.isEnabled())
            self.assertEqual(len(self.browser.notes), 1)

    def test_library_routes_exact_revision_without_copying_bodies_into_metadata(self) -> None:
        browser = self.browser
        browser.library_index = LibraryIndex()
        self.addCleanup(browser.library_index.close)
        browser.rebuild_library_index = lambda: browser.library_index.rebuild(
            [LibraryRecord("Task", "Field study"), LibraryRecord("Note", "Field observation")],
        )
        browser.library_entry_for_result = dict
        browser.open_library_entry = Mock()
        dialog = LibrarySearchDialog(browser)
        self.assertEqual(dialog.results.count(), 4)
        QTest.keyClick(dialog.search, Qt.Key.Key_Down)
        self.assertEqual(dialog.results.currentRow(), 1)
        QTest.keyClick(dialog.search, Qt.Key.Key_Up)
        self.assertEqual(dialog.results.currentRow(), 0)
        dialog.kind.setCurrentIndex(dialog.kind.findData("Note"))
        self.assertEqual(dialog.results.count(), 1)
        dialog.kind.setCurrentIndex(dialog.kind.findData("Saved"))
        self.assertEqual(dialog.results.count(), 2)
        dialog.search.setText("sunbird")
        dialog.open_selected()
        route = browser.open_library_entry.call_args.args[0]
        self.assertEqual(route["copy_id"], self.old.id)
        self.assertEqual(route["query"], "sunbird")
        self.assertFalse(browser.library_index.search("sunbird"))
        route_target = Mock()
        OctoBrowse.open_library_entry(route_target, route)
        route_target.open_saved_pages.assert_called_once_with(copy_id=self.old.id, query="sunbird")
        route_target.add_tab.assert_not_called()
