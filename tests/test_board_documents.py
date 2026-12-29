"""Selection, privacy and active-content boundaries for research board exports."""

from __future__ import annotations

import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QFileDialog, QWidget

from octobrowse.board_export import BoardDocument
from octobrowse.boards import Board
from octobrowse.research import make_research_note
from octobrowse_ui.board_dialogs import AddNotesDialog, BoardExportDialog
from octobrowse_ui.chrome import colors
from octobrowse_ui.dashboard import Dashboard, render_dashboard

URL = "https://journal.test/field?visit=2&site=3"
COMMENT = "Unpublished thoughts"
TRAP = '<img src="https://example.test/pixel"> ![alt](https://example.test/image)'


def sample():
    board = Board('Visit <script> · #1').add(["a", "b", "c", "d"]).classify("b", "Follow-up")
    notes = [
        make_research_note(URL, "Field journal *one*", TRAP, COMMENT, note_id="a"),
        make_research_note(URL, "Question", "How many?", "One\nTwo", note_id="b"),
        make_research_note("file:///C:/private.txt", "Home", "", COMMENT, note_id="c"),
        make_research_note("https://user:pass@domain.test/x", "Prompt", "Another page", "", note_id="d"),
    ]
    return board, notes


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "a":
            self.links.append(dict(attrs)["href"])


class BoardDocumentsTests(unittest.TestCase):
    def test_quotes_only_with_numbered_web_sources_and_inert_markup(self):
        board, notes = sample()
        doc = BoardDocument.build(board, notes, {"a", "b", "c", "d"})
        self.assertEqual(doc.sources, (URL,))
        self.assertEqual([e.source for e in doc.entries], [1, 1, 0])
        self.assertEqual(doc.summary, "3 cards   ·   1 web source")
        self.assertEqual(doc.entries[1].role, "Follow-up")
        markup = "".join(doc.html())
        markdown = doc.markdown()
        self.assertNotIn("![", markdown)
        self.assertIn("&lt;img", markup)
        for output in (markup, markdown):
            for unwanted in (COMMENT, "Home", "private.txt", "user:pass", "<script", "<img", "updated_at"):
                self.assertNotIn(unwanted, output)
        parser = Elements()
        parser.feed(markup)
        self.assertFalse(set(parser.tags) & {"script", "img", "link", "iframe", "object", "embed", "form"})
        self.assertEqual(parser.links, ["#source-1", "#source-1", "#top"])
        self.assertIn("default-src 'none'", markup)
        self.assertIn("@media print", markup)
        self.assertEqual(parser.tags.count("article"), 3)

    def test_order_explicit_commentary_and_omitted_cards(self):
        board, notes = sample()
        board = board.reorder(["c", "b", "a", "d"])
        doc = BoardDocument.build(board, notes, {"b", "c"}, include_notes=True)
        self.assertEqual([e.title for e in doc.entries], ["Home", "Question"])
        for output in ("".join(doc.html()), doc.markdown()):
            self.assertIn(COMMENT, output)
            self.assertIn("One\nTwo", output)
            self.assertNotIn("pixel", output)
            self.assertNotIn("Another page", output)
            self.assertNotIn("private.txt", output)
        self.assertFalse(BoardDocument.build(board, notes, {"c"}).entries)

    def test_dashboard_escapes_the_board_name_and_has_a_single_board_command(self):
        dashboard = Dashboard([], [], 0, 0, 0, 0, 0, 0, 0, 0, "", 0, "4.0", "", board=TRAP, cards=1)
        html = render_dashboard(dashboard, colors(False), dark=False)
        parser = Elements()
        parser.feed(html)
        self.assertEqual(parser.links.count("octo:boards"), 1)
        self.assertNotIn("img", parser.tags)
        self.assertIn("1 card", html)
        self.assertIn("Ctrl+Alt+H", html)


class BoardDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["board-dialogs"])

    def setUp(self):
        self.parent = QWidget()
        self.board, self.notes = sample()

    def tearDown(self):
        self.parent.close()
        self.parent.deleteLater()
        self.app.processEvents()

    def test_add_existing_notes_search_preserves_hidden_checks(self):
        d = AddNotesDialog(self.parent, Board().add(["b"]), self.notes)
        d.show()
        self.assertEqual(d.list.count(), 3)
        self.assertFalse(d.add.isEnabled())
        d.search.setText("pixel JOURNAL")
        self.assertEqual(d.list.currentRow(), 2)
        d.toggle(d.list.currentItem())
        d.search.setText("missing")
        self.assertTrue(d.empty.isVisible())
        self.assertIn("1 hidden", d.count.text())
        self.assertEqual(d.selected(), ["a"])
        d.search.clear()
        self.assertTrue(d.add.isEnabled())
        d.toggle(d.list.item(2))
        self.assertFalse(d.add.isEnabled())
        d.reject()
        d = AddNotesDialog(self.parent, self.board, self.notes)
        self.assertIn("No more", d.empty.text())
        self.assertEqual(d.selected(), [])

    def test_review_export_exact_selection_and_no_clipboard_write_until_requested(self):
        d = BoardExportDialog(self.parent, self.board, self.notes)
        d.show()
        self.assertIn("3 cards", d.summary.text())
        self.assertIn(TRAP, d.preview.toPlainText())
        self.assertNotIn(COMMENT, d.preview.toPlainText())
        d.list.setCurrentRow(2)
        self.assertIn("No quote", d.preview.toPlainText())
        d.include_notes.click()
        self.assertIn(COMMENT, d.preview.toPlainText())
        self.assertNotIn("file:", d.preview.toPlainText())
        self.assertIn("4 cards", d.summary.text())
        d.select_all(False)
        self.assertIn("Excluded", d.preview.toPlainText())
        self.assertFalse(d.html.isEnabled() or d.md.isEnabled() or d.copy.isEnabled())
        d.select_all(True)
        d.list.item(0).setCheckState(Qt.CheckState.Unchecked)
        with patch.object(QApplication, "clipboard") as clipboard:
            d.copy.click()
            clipboard.return_value.setText.assert_called_once_with(d.document.markdown())
        with tempfile.TemporaryDirectory() as folder:
            md = Path(folder) / "board.md"
            html = Path(folder) / "board.html"
            with patch.object(QFileDialog, "getSaveFileName", side_effect=[
                ("", ""), (str(md), ""), (str(md), ""), (str(html), ""), (str(html / "bad.html"), "")
            ]):
                d.html.click()
                d.html.click()
                self.assertIn("ending in .html", d.status.text())
                self.assertFalse(md.exists())
                d.md.click()
                self.assertEqual(md.read_text(encoding="utf-8"), d.document.markdown())
                d.html.click()
                self.assertEqual(html.read_text(encoding="utf-8"), "".join(d.document.html()))
                self.assertNotIn("pixel", html.read_text(encoding="utf-8"))
                d.html.click()
                self.assertIn("Could not save", d.status.text())
        d.list.setCurrentRow(-1)
        self.assertFalse(d.preview.toPlainText())
        d.reject()
