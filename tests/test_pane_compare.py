"""Compare independent live documents without changing revision or note identity."""

from __future__ import annotations

import random
import unittest
from dataclasses import replace
from unittest.mock import Mock

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QApplication, QMainWindow

from octobrowse.page_changes import MAX_DIFF_BLOCKS, align_panes, compare_pages
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse_ui.chrome import colors
from octobrowse_ui.pane_compare import PER_PAGE, PaneComparison
from octobrowse_ui.split import BrowserTabs
from tests.test_desktop_navigation import View

FIRST = ReadablePage("West\n\nThere are 57 birds.\n\nLow tide.", "West", "https://west.test/", byline="Pat")
SECOND = ReadablePage("East\n\nThere are 86 birds.\n\nLow tide.", "East", "https://east.test/")


class AlignmentTests(unittest.TestCase):
    def test_cross_source_alignment_does_not_allow_cross_source_revisions(self):
        with self.assertRaises(ValueError):
            compare_pages(FIRST, SECOND)
        rows = align_panes(FIRST, SECOND)
        self.assertEqual([r.left_label for r in rows], ["Byline", "Title and paragraph 1",
                                                       "Paragraph 2", "Paragraph 3"])
        self.assertEqual(rows[0].right_label, "")
        self.assertEqual(rows[0].find_phrases(), ("Pat", ""))
        self.assertEqual(rows[2].find_phrases(), ("There are 57 birds.", "There are 86 birds."))
        self.assertTrue(rows[-1].shared)
        self.assertEqual(rows[-1].highlights()[0], (("Low tide.", False),))
        self.assertIn(("57", True), rows[2].highlights()[0])
        self.assertIn(("86", True), rows[2].highlights()[1])

    def test_unmatched_ranges_do_not_shift_shared_paragraphs(self):
        a = replace(FIRST, title="Site", byline="", text="alpha\n\nbeta\n\ngamma")
        b = replace(SECOND, title="Site", text="before\n\nalpha\n\nextra\n\nnew\n\nbeta\n\ngamma")
        rows = align_panes(a, b)
        self.assertEqual(rows[0].left_label, "Title")
        self.assertEqual(rows[1].left_label, "")
        self.assertEqual((rows[3].left, rows[3].right_label), ("", "Paragraphs 3–4"))
        self.assertEqual(rows[3].find_phrases(), ("", "extra"))
        self.assertTrue(rows[-1].shared)
        self.assertEqual((rows[-1].left_label, rows[-1].right_label), ("Paragraph 3", "Paragraph 6"))
        self.assertTrue(all(r.shared for r in align_panes(a, a)))

    def test_repeated_and_unrelated_blocks_reconstruct_both_inputs(self):
        rng = random.Random(39)
        values = ("🦆", "duplicate", "2026 期", "very short", "A/B")
        for _ in range(120):
            a, b = (
                replace(page, text="\n\n".join(rng.choices(values, k=rng.randint(1, 90))), title="", byline="")
                for page in (FIRST, SECOND)
            )
            rows = align_panes(a, b)
            self.assertEqual("\n\n".join(s.left for s in rows if s.left), a.text)
            self.assertEqual("\n\n".join(s.right for s in rows if s.right), b.text)

    def test_bounds_grouping_and_literal_jump_phrases(self):
        for body in ("", "t" * (MAX_READABLE_CHARS + 1)):
            with self.assertRaises(ValueError):
                align_panes(FIRST, replace(SECOND, text=body))
        middle = "One.\n\n" * 12000
        rows = align_panes(replace(FIRST, text=middle + "tail"), replace(SECOND, text=middle + "end"))
        self.assertLessEqual(len(rows), MAX_DIFF_BLOCKS + 2)
        self.assertTrue(rows[-1].left.endswith("tail") and rows[-1].right.endswith("end"))
        single = align_panes(replace(FIRST, text="x" * 200), replace(SECOND, text="long word " * 500))[-1]
        a, b = single.find_phrases()
        self.assertEqual(a, "x" * 140)
        self.assertLessEqual(len(b), 140)
        self.assertTrue(b.endswith("word"))


class PaneComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["compare-test"])

    def setUp(self):
        window = self.window = QMainWindow()
        tabs = self.tabs = window.tabs = BrowserTabs()
        window.setCentralWidget(tabs)
        window.shutting_down = False
        window.current_browser = tabs.currentWidget
        window.is_internal_url = Mock(return_value=False)
        window.colors = colors(False)
        window.find_toolbar = Mock()
        self.calls = []
        window.extract_readable_page = lambda view, callback: self.calls.append((view, callback))
        profile = object()
        self.views = [View(p.url, p.title) for p in (FIRST, SECOND)]
        for view in self.views:
            view.setProperty("document_generation", 1)
            view.setProperty("load_ok", True)
            view.page().profile.return_value = profile
            tabs.addTab(view, view.property("raw_title"))
        self.assertTrue(tabs.split(*self.views))
        self.dialog = PaneComparison(window)

    def tearDown(self):
        self.dialog.reject()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def deliver(self, a=FIRST, b=SECOND):
        self.calls[-1][1](b)
        self.calls[-2][1](a)

    def test_out_of_order_reads_markup_and_selected_row(self):
        d = self.dialog
        self.assertFalse(d.find.isEnabled())
        d.find_row()
        self.deliver(replace(FIRST, title="<img src='file:///absent'>"))
        self.assertIn("<img", d.body.toPlainText())
        self.assertNotIn("<img ", d.body.toHtml())
        self.assertEqual([address.text() for address in d.addresses], [FIRST.url, SECOND.url])
        d.search.setText("57")
        self.assertEqual(len(d.filtered), 1)
        self.assertTrue(d.find.isEnabled())
        self.assertEqual([s.cursor.selectedText() for s in d.body.extraSelections()], ["Paragraph 2"] * 2)
        d.find.click()
        self.assertFalse(d.documents or d.pending or d.sections or d.body.toPlainText() or d.search.text())
        calls = self.window.find_toolbar.show_match.call_args_list
        self.assertEqual(calls[0].args, (self.views[0], "There are 57 birds.", False))
        self.assertEqual(calls[1].args, (self.views[1], "There are 86 birds.", False))

    def test_unmatched_row_finds_only_in_its_own_tab(self):
        self.deliver()
        self.tabs.setCurrentWidget(self.views[1])
        self.dialog.find_row()
        self.window.find_toolbar.show_match.assert_called_once_with(self.views[0], "Pat", False)
        self.assertIs(self.tabs.currentWidget(), self.views[0])

    def test_filter_and_paginate_shared_sections_without_reextracting(self):
        body = "\n\n".join(f"Señal {i}" for i in range(PER_PAGE * 2))
        self.deliver(replace(FIRST, text=body, byline=""), replace(SECOND, text=body, title=FIRST.title))
        d = self.dialog
        self.assertEqual(d.mode.currentIndex(), 1)
        self.assertEqual(len(d.filtered), 1 + 2 * PER_PAGE)
        d.next.click()
        self.assertEqual(d.start, PER_PAGE)
        d.next.click()
        self.assertFalse(d.next.isEnabled())
        self.assertIn(f"Señal {2 * PER_PAGE - 1}", d.body.toPlainText())
        d.previous.click()
        self.assertEqual(d.start, PER_PAGE)
        d.search.setText("senal 7")
        self.assertEqual(len(d.filtered), 1)
        self.assertEqual(d.start, 0)
        d.mode.setCurrentIndex(0)
        self.assertIn("No sections", d.body.toPlainText())
        self.assertFalse(d.find.isEnabled())
        self.assertEqual(len(self.calls), 2)

    def test_ignore_delayed_reads_on_retry_cancel_timeout_or_navigation(self):
        d = self.dialog
        d._timeout()
        self.deliver()
        self.assertFalse(d.pending or d.sections)
        d.read()
        self.calls[2][1](FIRST)
        self.views[1].setProperty("document_generation", 2)
        self.calls[3][1](SECOND)
        self.assertFalse(d.pending or d.sections)
        d.read()
        self.deliver()
        self.assertTrue(d.sections)
        self.views[0].source = QUrl("https://changed.test/")
        d.find_row()
        self.window.find_toolbar.show_match.assert_not_called()
        self.assertFalse(d.sections)
        self.assertFalse(d.addresses[0].text())
        d.read()
        d.reject()
        self.deliver()
        self.assertFalse(d.pending or d.sections or d.body.toPlainText())

    def test_reject_closed_split_unavailable_page_empty_text_or_changed_profile(self):
        d = self.dialog
        self.deliver(b=replace(SECOND, text=""))
        self.assertIn("readable text", d.body.toPlainText())
        self.views[1].setProperty("loading", True)
        d.read()
        self.assertIn("Pane B", d.body.toPlainText())
        self.views[1].setProperty("loading", False)
        self.views[0].page().profile.return_value = object()
        d.read()
        self.assertFalse(d.documents)
        self.assertEqual(len(self.calls), 2)
        self.tabs.end_split()
        d.read()
        self.assertIn("split view", d.body.toPlainText())

    def test_private_pair_and_extraction_limit(self):
        self.dialog.reject()
        for view in self.views:
            view.setProperty("private", True)
        d = self.dialog = PaneComparison(self.window)
        self.deliver(a=replace(FIRST, text="a" * MAX_READABLE_CHARS))
        self.assertIn("Extraction limit", d.note.text())
        self.assertTrue(d.sections)
        self.tabs.removeTab(1)
        self.assertFalse(d._check_pair())
        self.assertFalse(d.sections or d.pending)
