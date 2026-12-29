"""Regression for a brief unobserved window when re-selecting a marked quote."""

from __future__ import annotations

import unittest

from PyQt6.QtWidgets import QApplication

from octobrowse_ui.highlights import CURRENT
from tests.test_board_panel import QUOTE, Window


class QuoteWatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["repeat-quote"])

    def setUp(self):
        self.window = w = Window()
        self.panel = p = w.board_panel
        self.js = w.view.document.runJavaScript
        self.app.processEvents()
        self.data = {"text": QUOTE, "start": 0, "end": len(QUOTE)}
        self.capture()
        p.marks.timer.stop()
        p.marks._scan()
        self.callback()(self.data)
        self.callback()(1)
        self.assertTrue(p.marks.watch.isActive())

    def tearDown(self):
        self.window.shutting_down = True
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def callback(self):
        return self.js.call_args.args[2]

    def capture(self):
        self.panel.marks.capture()
        self.callback()(self.data)

    def test_repeat_reveals_hidden_card_without_interrupting_mutation_check(self):
        p = self.panel
        serial = p.marks.serial
        p.search.setText("unmatched filter")
        self.assertEqual(p.cards.count(), 0)
        p.marks._check_visible()
        self.assertEqual(self.js.call_args.args[0], CURRENT)
        report = self.callback()
        self.capture()
        self.assertEqual(p.cards.count(), 1)
        self.assertEqual(p.selected_id, self.window.notes[-1]["id"])
        self.assertEqual(p.marks.serial, serial)
        self.assertFalse(p.marks.timer.isActive())
        report(False)
        self.assertIn("Page changed", p.message.text())
        self.assertFalse(p.cards.delegate.labels)
        self.assertFalse(p.marks.watch.isActive())

    def test_unpainted_duplicate_still_refreshes(self):
        p = self.panel
        p.marks._check_visible()
        self.callback()(False)
        self.capture()
        self.assertTrue(p.marks.timer.isActive())
        self.assertIn("Checking", p.message.text())
        self.assertEqual(len(p.board.cards), 1)

    def test_duplicate_with_marks_off_keeps_them_off(self):
        p = self.panel
        p.visible_marks.click()
        self.capture()
        self.assertFalse(p.visible_marks.isChecked())
        self.assertFalse(p.marks.watch.isActive())
        self.assertFalse(p.marks.timer.isActive())
        self.assertEqual(len(p.board.cards), 1)
