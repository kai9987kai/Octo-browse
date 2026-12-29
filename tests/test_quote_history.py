"""Exercise quote history against real Saved Pages stores, entirely offline."""

from __future__ import annotations

import sqlite3
import unittest
from unittest.mock import patch

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow

from octobrowse.quote_anchor import QuoteAnchor
from octobrowse.readability import ReadablePage
from octobrowse.research import make_research_note
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.quote_history import QuoteHistoryDialog

URL = "https://field.test/read?site=7"
QUOTE = "The birds returned."


class QuoteHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["quote-history"])

    def setUp(self):
        self.browser = QMainWindow()
        self.store = self.browser.saved_pages = SavedPages(":memory:")
        self.note = make_research_note(URL + "#results", "Field work", QUOTE, "")

    def tearDown(self):
        self.browser.close()
        self.browser.deleteLater()
        self.app.processEvents()
        self.store.close()

    def save(self, text, at=15, url=URL):
        return self.store.save(ReadablePage(text, "Field work", url), now=at, private=False)[0]

    def wait(self, dialog):
        for _ in range(200):
            if not dialog.timer.isActive():
                break
            QTest.qWait(5)
        self.assertEqual(len(dialog.versions), len(dialog.results))

    def test_saved_order_unicode_selection_and_exact_version_handoff(self):
        self.save("Migration started.", 800)
        self.save("🌊 In May. The birds returned. The birds returned.", 400)
        spaced = self.save("The birds\n\nreturned.", 200)
        self.save("A different source", 9000, URL + "0")
        self.save("東京 🌊 " + QUOTE, 20)
        snapshot = self.store.snapshot()
        dialog = QuoteHistoryDialog(self.browser, self.note)
        dialog.show()
        self.wait(dialog)
        self.assertEqual(
            [r.status for r in dialog.results], ["exact", "normalized", "ambiguous", "missing"]
        )
        self.assertIn("Current", dialog.timeline.item(0).text())
        self.assertEqual(dialog.context.textCursor().selectedText(), QUOTE)
        self.assertFalse(dialog.progress.isVisible())
        dialog.timeline.setCurrentRow(2)
        self.assertIn("2 times", dialog.reason.text())
        self.assertFalse(dialog.context.textCursor().hasSelection())
        dialog.timeline.setCurrentRow(3)
        self.assertIn("not found", dialog.reason.text())
        dialog.timeline.setCurrentRow(1)
        self.assertEqual(dialog.context.textCursor().selectedText().replace("\u2029", "\n"), spaced.page.text)
        dialog.open.click()
        self.assertEqual(dialog.chosen_id, spaced.id)
        self.assertFalse(dialog.isVisible())
        self.assertEqual(self.store.snapshot(), snapshot)

    def test_multi_quote_switch_resets_pending_work_and_close_cancels(self):
        note = make_research_note(URL, "Summary", "", QUOTE + "\nWind picked up.", anchors=[
            QuoteAnchor(t).to_dict() for t in (QUOTE, "Wind picked up.")
        ])
        self.save("Wind picked up.")
        self.save(QUOTE)
        d = QuoteHistoryDialog(self.browser, note)
        d.show()
        self.assertTrue(d.picker.isVisible())
        d.picker.setCurrentIndex(1)
        self.wait(d)
        self.assertEqual([r.status for r in d.results], ["missing", "exact"])
        self.assertEqual(d.quote.toPlainText(), "Wind picked up.")
        d.picker.setCurrentIndex(0)
        self.assertFalse(d.results)
        self.assertTrue(d.timer.isActive())
        d.reject()
        self.assertFalse(d.timer.isActive())
        self.assertIsNone(d.chosen_id)

    def test_invalid_unavailable_and_deleted_versions_do_not_count_as_missing(self):
        d = QuoteHistoryDialog(self.browser, self.note)
        self.assertIn("No saved versions", d.summary.text())
        self.assertFalse(d.open.isEnabled())
        d.reject()
        d = QuoteHistoryDialog(self.browser, make_research_note("file:///tmp/secret", "Draft", "", "note"))
        self.assertIn("ordinary web page", d.summary.text())
        self.assertFalse(d.address.text())
        d.reject()
        with patch.object(self.store, "revisions", side_effect=sqlite3.OperationalError("busy")):
            d = QuoteHistoryDialog(self.browser, self.note)
            self.assertIn("busy", d.summary.text())
            d.reject()
        item = self.save(QUOTE)
        d = QuoteHistoryDialog(self.browser, self.note)
        self.store.delete(item.id)
        self.wait(d)
        self.assertIn("1 unavailable", d.summary.text())
        self.assertIn("0 not found", d.summary.text())
        self.assertFalse(d.open.isEnabled())
        self.save(QUOTE)
        d.restart()
        with patch.object(self.store, "get", side_effect=ValueError("bad row")):
            self.wait(d)
            self.assertFalse(d.open.isEnabled())
            self.assertIn("unavailable", d.reason.text())
        d.reject()
