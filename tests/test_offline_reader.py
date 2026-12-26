"""The reader must contain exactly the versions and notes a user approved."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QMainWindow

from octobrowse.offline_reader import Chapter, group_notes, reader_html
from octobrowse.readability import ReadablePage
from octobrowse.research import make_research_note
from octobrowse.saved_pages import SavedPages, source_key
from octobrowse.workspace_review import build_review
from octobrowse.workspaces import make_workspace
from octobrowse_ui.reader_export import ReaderExportDialog, write_reader

SOURCE = "https://survey.example/notes?season=1&years=2"
OTHER = SOURCE.replace("season=1", "season=2")
TEXT = 'Count <img src="https://unexpected.test/pixel"> & "title".\n\nCafé 🌊.'
PAGE = ReadablePage(TEXT, "Shore </h2><script>test()</script>", SOURCE, byline="Tom & May")
NOTE = make_research_note(SOURCE + "#point", "Count", "Café 🌊.", "My private comment <iframe>.")
SECOND_NOTE = make_research_note(OTHER, "Other season", "", "Other comment")


class Inspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: set[str] = set()
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.paragraphs: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        for name, value in attrs:
            if name == "id":
                self.ids.add(value)
            if name in ("href", "src", "srcset", "action", "poster", "data"):
                self.links.append(value)

    def handle_data(self, data):
        self.paragraphs.append(data)


class ReaderHtmlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = SavedPages()
        self.addCleanup(self.store.close)
        self.a, _ = self.store.save(PAGE, private=False, now=100)
        self.b, _ = self.store.save(replace(PAGE, url=OTHER, title="Other"), private=False, now=200)

    def test_plain_text_only_and_internal_navigation(self) -> None:
        notes = group_notes([NOTE, SECOND_NOTE, make_research_note("file:///C:/tmp/report", "Local", "", "secret")])
        self.assertEqual(set(notes), {source_key(SOURCE), source_key(OTHER)})
        first = Chapter(self.a, notes[source_key(SOURCE)])
        second = Chapter(self.b)
        html = "".join(reader_html('Field & </title><img src="remote">', [first, second]))
        inspector = Inspector()
        inspector.feed(html)
        self.assertFalse({"img", "iframe", "script", "base", "link", "form", "object"} & inspector.tags)
        self.assertEqual(inspector.links, ["#source-1", "#source-2", "#contents", "#contents"])
        self.assertTrue(all(target[1:] in inspector.ids for target in inspector.links))
        self.assertIn("default-src 'none'", html)
        self.assertIn(TEXT, inspector.paragraphs)
        self.assertIn(SOURCE, inspector.paragraphs)
        self.assertIn(NOTE["body"], inspector.paragraphs)
        self.assertIn("2 saved sources", html)
        self.assertIn("1 note", html)
        self.assertIn("1970-01-01 00:01:40 UTC", html)
        self.assertNotIn("Other comment", html)
        self.assertNotIn(NOTE["id"], html)
        self.assertNotIn("secret", html)
        self.assertIn(NOTE["quote"], first.preview())
        self.assertNotIn(NOTE["body"], second.preview())

    def test_rejects_mixed_sources_empty_sets_and_duplicate_versions(self) -> None:
        notes = group_notes([NOTE])
        with self.assertRaises(ValueError):
            Chapter(self.b, notes[source_key(SOURCE)])
        for chapters in ([], [Chapter(self.a), Chapter(self.a)], [Chapter(self.a)] * 51):
            with self.assertRaises(ValueError):
                list(reader_html("Example", chapters))

    def test_atomic_export_and_invalid_output_never_destroy_a_previous_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "survey.html"
            write_reader(str(path), "Export", [Chapter(self.a)])
            expected = path.read_bytes()
            self.assertIn("Café 🌊.".encode(), expected)
            self.assertEqual(expected.decode(), "".join(reader_html("Export", [Chapter(self.a)])))

            def broken(*_args):
                yield "half-written"
                raise OSError("disk full")

            with patch("octobrowse_ui.reader_export.reader_html", broken), self.assertRaises(OSError):
                write_reader(str(path), "Export", [Chapter(self.b)])
            self.assertEqual(path.read_bytes(), expected)
            self.assertEqual(list(Path(folder).iterdir()), [path])
            with self.assertRaises(ValueError):
                write_reader(str(path.with_suffix(".js")), "Export", [Chapter(self.b)])
            with self.assertRaises(OSError):
                write_reader(str(path / "no-dir.html"), "Export", [Chapter(self.b)])


class ReaderDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(["octobrowse-reader-test"])

    def setUp(self) -> None:
        self.parent = QMainWindow()
        self.addCleanup(self.parent.deleteLater)
        self.store = SavedPages()
        self.addCleanup(self.store.close)
        self.first, _ = self.store.save(PAGE, private=False, now=200)
        self.latest, _ = self.store.save(replace(PAGE, text="Newer count"), private=False, now=100)
        self.other, _ = self.store.save(replace(PAGE, url=OTHER, text="Other version"), private=False)
        workspace = make_workspace("Parts", [
            {"url": SOURCE, "title": "Article"}, {"url": OTHER, "title": "Second article"},
            {"url": "https://unavailable.example/"}, {"url": SOURCE + "#again"},
        ])
        notes = [NOTE, SECOND_NOTE]
        review = build_review(workspace, notes, self.store.search())
        self.dialog = ReaderExportDialog(self.parent, self.store, review, notes, self.other.id)
        self.addCleanup(self.dialog.reject)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "offline.html"

    def test_selected_source_only_with_notes_off_by_default(self) -> None:
        view = self.dialog
        self.assertEqual(view.list.count(), 2)
        self.assertEqual(view.list.currentRow(), 1)
        self.assertEqual(view._checked(), [1])
        self.assertIn("Other version", view.preview.toPlainText())
        self.assertNotIn("Other comment", view.preview.toPlainText())
        self.assertFalse(view.with_notes.isChecked())
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.path), "")):
            view.save.click()
        self.assertEqual(view.result(), QDialog.DialogCode.Accepted)
        result = self.path.read_text(encoding="utf-8")
        self.assertIn("Other version", result)
        for omitted in ("Newer count", "Other comment", "private comment", "unavailable.example", "season=1"):
            self.assertNotIn(omitted, result)

    def test_nonlatest_version_per_source_note_consent_and_clear_selection(self) -> None:
        view = self.dialog
        view._select_all(True)
        view.list.setCurrentRow(0)
        self.assertEqual(view.version.currentData(), self.latest.id)
        view.version.setCurrentIndex(1)
        self.assertEqual(view.version.currentData(), self.first.id)
        view.with_notes.click()
        self.assertIn(NOTE["body"], view.preview.toPlainText())
        view.list.item(0).setCheckState(Qt.CheckState.Unchecked)
        self.assertNotIn(NOTE["body"], view.preview.toPlainText())
        self.assertFalse(view.with_notes.isChecked())
        view._select_all(False)
        self.assertFalse(view.save.isEnabled())
        view._select_all(True)
        self.assertFalse(view.included)
        view.with_notes.click()
        view.list.setCurrentRow(1)
        self.assertFalse(view.with_notes.isChecked())
        self.assertIn("2 sources selected", view.summary.text())
        self.assertIn("1 note", view.summary.text())
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.path), "")):
            view.save.click()
        document = self.path.read_text(encoding="utf-8")
        self.assertIn("My private comment &lt;iframe&gt;", document)
        self.assertIn("Other version", document)
        self.assertNotIn("Newer count", document)
        self.assertNotIn("Other comment", document)

    def test_removed_copy_during_save_keeps_existing_output_and_marks_the_failed_source(self) -> None:
        view = self.dialog
        view._select_all(True)
        self.path.write_bytes(b"previous file")

        def after_deletion(*_args):
            self.store.delete(self.latest.id)
            return str(self.path), ""

        with patch.object(QFileDialog, "getSaveFileName", side_effect=after_deletion):
            view.save.click()
        self.assertEqual(self.path.read_bytes(), b"previous file")
        self.assertEqual(view.list.currentRow(), 0)
        self.assertFalse(view.save.isEnabled())
        self.assertIn("no longer available", view.preview.toPlainText())
        view.version.setCurrentIndex(1)
        self.assertTrue(view.save.isEnabled())

    def test_cancel_invalid_extension_and_mismatched_copy(self) -> None:
        view = self.dialog
        with patch.object(QFileDialog, "getSaveFileName", return_value=("", "")):
            view.save.click()
        self.assertFalse(self.path.exists())
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.path.with_suffix(".exe")), "")):
            view.save.click()
        self.assertIn(".html", view.status.text())
        self.assertFalse(self.path.with_suffix(".exe").exists())
        with patch.object(self.store, "get", return_value=replace(self.other, page=self.first.page)):
            view._preview(1)
        self.assertFalse(view.save.isEnabled())
        self.assertNotIn(TEXT, view.preview.toPlainText())
