"""Current and preceding local evidence across every card in an ordered board."""

from __future__ import annotations

import sqlite3
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QModelIndex, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow

from octobrowse.board_review import citations, counts_report, review, summary
from octobrowse.boards import Board
from octobrowse.quote_anchor import QuoteAnchor
from octobrowse.readability import ReadablePage
from octobrowse.research import MAX_NOTE_ANCHORS, MAX_RESEARCH_NOTES, make_research_note
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.board_review import BoardReviewDialog
from octobrowse_ui.chrome import colors
from octobrowse_ui.quote_history import QuoteHistoryDialog

URL = "https://inlet.test/north"
FIRST = "The shore was quiet."
SECOND = "At high tide."
THIRD = "The birds flew home."
PRIVATE = "COMMENT_CANARY"


def fixture():
    notes = [
        make_research_note(URL, "<b>Shore</b>", FIRST, PRIVATE, note_id="a"),
        make_research_note(URL + "?other=1", "Other", SECOND, PRIVATE, note_id="b"),
        make_research_note(URL + "#map", "Tide", SECOND, PRIVATE, note_id="c"),
        make_research_note(URL, "Summary", "", f"{THIRD} Reed beds. {PRIVATE}", note_id="d", anchors=[
            QuoteAnchor(THIRD).to_dict(), QuoteAnchor("Reed beds").to_dict(),
        ]),
        make_research_note(URL, "Comment", "", PRIVATE, note_id="e"),
        make_research_note("file:///private.txt", "Local", FIRST, PRIVATE, note_id="f"),
    ]
    return Board("Inlet").add([n["id"] for n in notes]), notes


def populate(store: SavedPages):
    store.save(ReadablePage(FIRST + " " + SECOND + " " + THIRD, "Previous", URL), now=60, private=False)
    store.save(ReadablePage("At high\n\ntide. " + THIRD + " Reed beds. Reed beds.", "Now", URL), now=2, private=False)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.store = SavedPages(":memory:")
        self.addCleanup(self.store.close)
        populate(self.store)
        self.board, self.notes = fixture()
        self.items = citations(self.board, self.notes)

    def test_grouping_fragment_and_query_rules_version_order_and_missing_categories(self):
        with (patch.object(self.store, "get", wraps=self.store.get) as get,
              patch.object(self.store, "revisions", wraps=self.store.revisions) as versions):
            findings = sorted(review(self.items, self.store), key=lambda f: (f.item.number, f.item.index))
        self.assertEqual((get.call_count, versions.call_count), (2, 2))
        self.assertEqual([f.current.status for f in findings],
                         ["missing", "unsaved", "normalized", "exact", "ambiguous", "unquoted", "local"])
        self.assertEqual([f.item.number for f in findings if f.lost_match], [1])
        self.assertEqual(findings[0].current.copy_id, 2)
        self.assertEqual(findings[0].previous.copy_id, 1)
        self.assertIn(FIRST, findings[0].previous.excerpt)
        self.assertIn("Unchecked  3", summary(findings))
        self.assertFalse(findings[6].item.url)
        report = counts_report(findings)
        self.assertIn("6 cards", report)
        self.assertIn("Spacing changed   1", report)
        for part in (URL, "file://", FIRST, PRIVATE, "Shore", "Summary", "Reed beds"):
            self.assertNotIn(part, report)

    def test_failed_read_different_source_or_missing_version_is_never_a_lost_match(self):
        items = self.items[:1]
        with patch.object(self.store, "revisions", side_effect=sqlite3.DatabaseError):
            self.assertEqual(next(review(items, self.store)).current.status, "unavailable")
        old = self.store.get(1)
        changed = replace(self.store.get(2), page=ReadablePage("Wrong", "", URL + "?other"))
        for broken in (None, changed, replace(old, id=2), OSError("gone")):
            with patch.object(self.store, "get", side_effect=[broken, old]):
                result = next(review(items, self.store))
            self.assertFalse(result.lost_match)
            self.assertEqual(result.current.status, "unavailable")
            self.assertEqual(result.previous.status, "exact")
        with patch.object(self.store, "get", side_effect=[self.store.get(2), None]):
            result = next(review(items, self.store))
        self.assertEqual(result.previous.status, "unavailable")
        self.assertFalse(result.lost_match)

    def test_full_board_multiple_passages_checks_every_row_and_reads_each_copy_once(self):
        anchors = [QuoteAnchor(f"Sighting {i}.").to_dict() for i in range(MAX_NOTE_ANCHORS)]
        body = " ".join(item["exact"] for item in anchors)
        notes = [make_research_note(URL, "Source", "", body, note_id=str(i), anchors=anchors)
                 for i in range(MAX_RESEARCH_NOTES)]
        board = Board().add(n["id"] for n in notes)
        with patch.object(self.store, "get", wraps=self.store.get) as get:
            results = list(review(citations(board, notes), self.store))
        self.assertEqual(get.call_count, 2)
        self.assertEqual(len(results), MAX_RESEARCH_NOTES * MAX_NOTE_ANCHORS)
        self.assertEqual(results[-1].item.index, MAX_NOTE_ANCHORS - 1)
        self.assertTrue(all(f.current.status == "missing" for f in results))


class ReviewControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["review-test"])

    def setUp(self):
        self.w = QMainWindow()
        self.w.colors = colors(True)
        self.board, self.w.notes = fixture()
        self.w.saved_pages = SavedPages(":memory:")
        populate(self.w.saved_pages)
        self.d = BoardReviewDialog(self.w, self.board)

    def tearDown(self):
        self.d.reject()
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()
        self.w.saved_pages.close()

    def ready(self):
        self.d.show()
        for _ in range(100):
            if self.d.copy.isEnabled():
                return
            QTest.qWait(5)
        self.fail("Review did not complete")

    def test_filter_detail_selection_accessible_ordinal_and_history_restore(self):
        self.ready()
        d = self.d
        self.assertEqual(d.selected.item.note_id, "a")
        self.assertEqual(d.model.rowCount(), 7)
        self.assertEqual(d.model.columnCount(), 4)
        self.assertEqual(d.model.data(d.model.index(3, 0)), "4.1")
        self.assertIsNone(d.model.data(QModelIndex()))
        self.assertIn("previous copy had a unique match", d.preview.toPlainText())
        self.assertNotIn(PRIVATE, d.preview.toPlainText())
        d.kind.setCurrentIndex(d.kind.findData("lost"))
        self.assertEqual(d.model.rowCount(), 1)
        d.kind.setCurrentIndex(0)
        d.search.setText("Tide inlet")
        self.assertEqual(d.model.rowCount(), 2)
        d.search.setText("Reed beds")
        self.assertEqual(d.model.rowCount(), 1)
        self.assertEqual(d.selected.item.note_id, "d")
        d.history.click()
        self.assertEqual(d.route, "history")
        history = QuoteHistoryDialog(self.w, self.w.notes[3], quote_index=d.selected.item.index)
        self.assertEqual(history.picker.currentIndex(), 1)
        self.assertEqual(history.quote.toPlainText(), "Reed beds")
        history.reject()

    def test_unverified_empty_filter_counts_copy_and_compact_layout(self):
        clipboard = Mock()
        with patch.object(QApplication, "clipboard", return_value=clipboard):
            self.ready()
            d = self.d
            d.resize(730, 705)
            self.app.processEvents()
            self.assertEqual(d.split.orientation(), Qt.Orientation.Vertical)
            d.kind.setCurrentIndex(d.kind.findData("unverified"))
            self.assertEqual(d.model.rowCount(), 3)
            d.search.setText("local")
            self.assertEqual(d.selected.item.note_id, "f")
            self.assertFalse(d.history.isEnabled())
            d.search.setText("nowhere")
            self.assertIsNone(d.selected)
            self.assertFalse(d.show_card.isEnabled())
            clipboard.setText.assert_not_called()
            d.copy.click()
            clipboard.setText.assert_called_once_with(counts_report(d.findings))
            d.search.clear()
            d.show_card.click()
            self.assertEqual(d.route, "card")

    def test_stop_midway_and_close_before_reading(self):
        d = self.d
        d.timer.stop()
        with patch("octobrowse_ui.board_review.perf_counter", side_effect=[0, 0, 1]):
            d.advance()
        self.assertEqual(len(d.findings), 1)
        self.assertFalse(d.copy.isEnabled())
        self.assertTrue(d.timer.isActive())
        d.reject()
        self.assertFalse(d.timer.isActive())
        self.assertEqual(list(d.pending), [])
        empty = BoardReviewDialog(self.w, Board())
        empty.show()
        QTest.qWait(30)
        self.assertIn("Add a card", empty.totals.text())
        empty.reject()
