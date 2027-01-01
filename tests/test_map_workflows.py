"""Large filters, stale catalogs, trace destinations and isolation of the guided tour."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from octobrowse.revision_map import scan
from octobrowse.ridge_article import article
from octobrowse.ridge_lesson import CAR, GLASS, RIDGE, chapters, guides
from octobrowse.saved_pages import SavedPages
from octobrowse.section_history import section
from octobrowse_ui.map_demo import LocalOnly, start
from octobrowse_ui.revision_index import Index
from octobrowse_ui.revision_map import RevisionDialog
from octobrowse_ui.section_history import CompareSection
from tests.benchmark_maps import copies
from tests.test_revision_map import copy
from tests.test_revision_ui import ready
from tests.test_trail_view import Frame, wait


class DemoGuards(unittest.TestCase):
    def test_lesson_refuses_nonempty_or_persistent_settings(self):
        for isolated, notes, workspaces, saves in (
            (1, [], [], 0), (False, [], [], 0), (True, [1], [], 0), (True, [], [1], 0), (True, [], [], 1),
        ):
            pages = Mock()
            pages.usage.return_value.copies = saves
            b = SimpleNamespace(store=SimpleNamespace(isolated=isolated), notes=notes, workspaces=workspaces,
                                saved_pages=pages)
            with self.assertRaisesRegex(ValueError, "empty temporary profile"):
                start(b)
            self.assertFalse(hasattr(b, "_map_demo"))

    def test_lesson_tabs_block_nonlocal_requests(self):
        blocker = LocalOnly(None)
        for scheme in ("about", "data", "http", "https", "file", "custom"):
            info = Mock()
            info.requestUrl.return_value.scheme.return_value = scheme
            blocker.interceptRequest(info)
            if scheme in ("about", "data"):
                info.block.assert_not_called()
            else:
                info.block.assert_called_once_with(True)
        self.assertEqual(blocker.blocked, 4)

    def test_article_and_saved_fixture_share_text_and_order(self):
        for i in range(1, 7):
            raw = article(i)
            self.assertIn("default-src 'none'", raw)
            for marker in ("<script", "href=", "<link", " src=", "<form", "<input", "url("):
                self.assertNotIn(marker, raw)
            expected = [word for title, words in chapters(i) for word in (title, *words)]
            self.assertEqual("\n\n".join(expected), guides()[i - 1].page.text)
            self.assertEqual(raw.count("<h2>"), 8)
            position = 0
            for word in expected:
                position = raw.index(word, position) + len(word)
        with self.assertRaises(ValueError):
            article(7)


class MapWorkflowTests(Frame):
    def dialog(self):
        d = RevisionDialog(self.w)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        QTest.qWait(8)
        return d

    def test_revalidate_scope_before_start_and_after_changes_in_another_window(self):
        for guide in guides():
            self.w.saved_pages.save(guide.page, private=False)
        d = self.dialog()
        self.assertEqual(d.scope.url.text(), RIDGE)
        with SavedPages(self.w.saved_pages.path) as other:
            other.save(guides()[0].page, private=False)
        with patch.object(d, "work") as worker:
            d.scope.run.click()
            worker.assert_not_called()
        self.assertIn("changed", d.status.text())
        self.assertFalse(d.data or d.report.isEnabled() or d.compare.isEnabled())
        d.scope.reload.click()
        d.scope.run.click()
        ready(d)
        self.assertEqual(len(d.data.versions), 7)
        d.reject()

    def test_pending_negative_search_cancels_and_latest_query_wins(self):
        chart = scan(copies(8, 130, 120))
        with self.assertRaises(InterruptedError):
            chart.select("all", "nonsense", check=Mock(side_effect=InterruptedError))
        index = Index(self.w.colors)
        index.show_map(chart)
        wait(lambda: index.pending is None)
        index.mode.setCurrentIndex(index.mode.findData("all"))
        self.assertEqual(index.model.ids, tuple(range(1040)))
        with patch("octobrowse_ui.revision_index.time") as clock:
            clock.perf_counter.side_effect = [0, 1, 2, 3]
            index.search.setText("not present")
            index.focus_first()
            self.assertTrue(index.take_focus)
            self.assertTrue(index.slice.isActive())
            self.assertFalse(index.model.ids)
            index.search.setText("Passage 00099")
            self.assertIsNone(index.pending)
            index.filter()
            self.assertTrue(index.pending)
        wait(lambda: index.pending is None)
        self.assertEqual(index.model.ids, (99,))
        self.assertFalse(index.slice.isActive() or index.timer.isActive())
        index.trace(4)
        self.assertEqual(index.list.currentIndex().row(), 4)
        index.show_map(None)
        index.advance()
        index.filter()
        self.assertIsNone(index.pending)
        self.assertEqual(index.model.ids, ())

    def test_trace_second_duplicate_and_missing_comparison(self):
        chart = scan([copy(4, "DADB"), copy(3, "DADDB"), copy(2, "DAB")])
        d = self.dialog()
        d.data = chart
        part = section(chart, 0, 0, 2)
        c = CompareSection(d, part, 0)
        c.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        c.show()
        self.assertEqual(c.second.model.rowCount(), 2)
        first = c.second.model.index(0)
        self.assertEqual(c.second.model.rowCount(first), 0)
        self.assertIsNone(c.second.model.data(first, Qt.ItemDataRole.ToolTipRole))
        self.assertIn("¶3", c.second.model.data(first))
        c.next.click()
        self.assertFalse(c.second.visit.isEnabled())
        self.assertIn("no paragraphs", c.second.text.toPlainText())
        c.previous.click()
        c.second.list.setCurrentIndex(c.second.model.index(1))
        c.second.visit.click()
        self.assertEqual(c.route.occurrence, 3)
        self.assertEqual(c.route.place.paragraph, 4)
        d.reject()

    def test_keyboard_disclosure_bounds_safely_omit_outermost_paragraph(self):
        d = self.dialog()
        d.scope.demo.click()
        ready(d)
        d.index.trace(0)
        d.compare.click()
        ready(d)
        self.assertIn("No common", d.status.text())
        self.assertIsNotNone(d.data)
        d.index.trace(d.data.select("returned")[0])
        i = d.detail.row
        self.assertEqual(d.data.tracks[i].text, GLASS)
        part = section(d.data, i, 0)
        c = CompareSection(d, part, 0)
        c.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        c.show()
        self.assertIn(CAR, c.upper.text())
        self.assertEqual(c.upper.textFormat(), Qt.TextFormat.PlainText)
        QTest.keyClick(c.first.list, Qt.Key.Key_Down)
        self.assertIn("18 min", c.first.text.toPlainText())
        c.first.visit.click()
        self.assertEqual(c.route.place.paragraph, 5)
        d.reject()

    def test_long_markup_is_plain_and_keeps_original_range(self):
        text = '<img src="outside">' + ("A" * 9000)
        chart = scan([copy(1, ("North", text, "South")), copy(2, ("North", "Changed", "South"))])
        d = self.dialog()
        d.data = chart
        c = CompareSection(d, section(chart, 1, 0), 0)
        self.assertIn("<img ", c.first.text.toPlainText())
        self.assertIn("shortened", c.first.text.toPlainText())
        self.assertEqual(c.first.line().place.end - c.first.line().place.start, len(text))
        self.assertEqual(c.second.text.toPlainText(), "Changed")
        c.reject()
        d.reject()
