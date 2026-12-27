"""Phrase matching, tab eligibility, stale callbacks and explicit result routing."""

from __future__ import annotations

import random
import unittest
from unittest.mock import patch

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication, QMainWindow

from octobrowse.library_index import fold_search_text, original_offset
from octobrowse.passages import MAX_EXCERPTS, MAX_PHRASE, find_passages
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse_ui.chrome import colors
from octobrowse_ui.find import PageFindBar
from octobrowse_ui.split import BrowserTabs
from octobrowse_ui.tab_search import PARALLEL, TabSearch
from tests.test_desktop_navigation import View


class PassageTests(unittest.TestCase):
    def test_literals_punctuation_and_unicode_casefold_expansion(self):
        text = "🐙 Straße • CAFÉ plus .* [literal] • Cafe\u0301 • strasse"
        self.assertEqual(find_passages(text, " STRASSE ").count, 2)
        self.assertEqual(find_passages(text, "strasse").passages[0].exact, "Straße")
        self.assertEqual(find_passages(text, "cafe").count, 2)
        self.assertEqual(find_passages(text, "Cafe", case_sensitive=True).count, 1)
        self.assertEqual(find_passages(text, "STRASSE", case_sensitive=True).count, 0)
        match = find_passages(text, ".* [literal]").passages[0]
        self.assertEqual(match.before + match.exact + match.after, text)
        self.assertEqual(match.exact, ".* [literal]")

    def test_repeated_hits_are_counted_with_bounded_distinct_previews(self):
        result = find_passages("A" * 1000, "AA")
        self.assertEqual(result.count, 500)
        self.assertLessEqual(len(result.passages), MAX_EXCERPTS)
        self.assertEqual(result.passages[0].before, "")
        self.assertTrue(result.passages[-1].before.startswith("…"))
        spaced = find_passages(("ß" + " " * 300) * 30, "SS")
        self.assertEqual(spaced.count, 30)
        self.assertEqual(len(spaced.passages), MAX_EXCERPTS)
        self.assertTrue(all(p.exact == "ß" for p in spaced.passages))

    def test_partial_expansions_and_trailing_combining_marks_keep_the_full_letter(self):
        for text, phrase, exact in (
            ("Straße", "stras", "Straß"), ("Oﬃce", "off", "Oﬃ"), ("Cafe\u0301 shop", "fe", "fe\u0301"),
            ("start ﬃ", "fi", "ﬃ"), ("B\u0345", "b", "B"),
        ):
            self.assertEqual(find_passages(text, phrase).passages[0].exact, exact)

    def test_offset_shortcuts_match_individual_code_points_near_both_edges_and_in_the_middle(self):
        rng = random.Random(391)
        pool = "مَرْحَبًا Εὖ ﬃẞxſéİﬀ🐙囍 \u0301\u0301\u0312\u0345"
        samples = [
            "x" * 1100 + "ß", "ß" + "x" * 1032, ("ß\u0301" * 1000) + "x" * 1079,
            "\u0300" * 1012 + "end", "begin" + "\u0301" * 5000,
            "abc" * 400 + "\u0300" * 5000 + "end",
        ]
        samples.extend("".join(rng.choices(pool, k=rng.randrange(260, 3200))) for _ in range(30))
        for text in samples:
            folded = fold_search_text(text)
            reference = [i for i, c in enumerate(text) for _ in fold_search_text(c)]
            self.assertEqual(len(reference), len(folded))
            positions = {0, 1, 2, 46, 47, 48, 49, 96, 120, 255, len(folded) // 2}
            positions.update(len(folded) - i - 1 for i in tuple(positions))
            for pos in positions:
                if 0 <= pos < len(folded):
                    self.assertEqual(original_offset(text, folded, pos), reference[pos], (text[:20], pos))

    def test_limits_include_degenerate_and_unsearchable_inputs(self):
        for query in ("", "\n\t", "\u0301", "a" * (MAX_PHRASE + 1)):
            self.assertFalse(find_passages("a" * 800, query).count)
        self.assertFalse(find_passages("x" * MAX_READABLE_CHARS + "late", "late").count)
        self.assertLess(len(find_passages("a" + "\u0301" * 8000, "a").passages[0].exact), 500)


class TabSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["tab-search"])

    def setUp(self):
        self.window = w = QMainWindow()
        self.tabs = w.tabs = BrowserTabs()
        w.setCentralWidget(self.tabs)
        w.resize(960, 640)
        w.shutting_down = False
        w.colors = colors(False)
        w.current_browser = self.tabs.currentWidget
        w.is_internal_url = lambda url: "octobrowse.local" in url
        w.find_toolbar = PageFindBar(w)
        w.addToolBar(w.find_toolbar)
        self.calls = []
        w.extract_readable_page = lambda v, cb: self.calls.append((v, cb))
        self.profiles = (object(), object())
        self.a = self.add("source")
        self.b = self.add("other")
        self.private = self.add("private", True)
        self.sleeping = self.add("sleep")
        self.sleeping.page().lifecycleState.return_value = QWebEnginePage.LifecycleState.Discarded
        self.loading = self.add("loading")
        self.loading.setProperty("loading", True)
        self.internal = self.add("octobrowse.local")
        self.dialog = TabSearch(w)
        self.dialog.search.setText("thermometer")

    def add(self, title, private=False):
        view = View(f"https://{title}.test/", title, private=private)
        view.page().profile.return_value = self.profiles[private]
        view.setProperty("document_generation", 1)
        view.setProperty("load_ok", True)
        self.tabs.addTab(view, title)
        return view

    def tearDown(self):
        self.dialog.reject()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def answer(self, index=0, text="Check the Thermometer"):
        view, callback = self.calls[index]
        callback(ReadablePage(text, str(view.property("raw_title")), view.url().toString()))
        self.app.processEvents()

    def test_only_loaded_http_tabs_in_original_profile_are_read(self):
        self.add("private-with-wrong-flag", True).setProperty("private", False)
        self.add("internal").setProperty("generated_page", True)
        self.add("file").source = QUrl("file:///private.txt")
        self.add("credentials").source = QUrl("https://user:pwd@example.net")
        self.dialog._enter()
        self.assertEqual([v for v, _ in self.calls], [self.a, self.b])
        self.answer(1)
        self.answer(0)
        self.assertEqual(self.dialog.results.count(), 2)
        self.assertEqual(self.dialog.read, 2)
        self.assertIn("1 sleeping", self.dialog.coverage.text())
        self.assertIn("1 loading", self.dialog.coverage.text())
        self.assertNotIn("private", self.dialog.coverage.text())
        self.assertTrue(self.dialog.results.item(0).text().startswith("source"))
        self.a.page().findText.assert_not_called()
        self.b.page().findText.assert_not_called()
        self.sleeping.page().setLifecycleState.assert_not_called()

    def test_private_view_sees_only_private_matches(self):
        self.tabs.setCurrentWidget(self.private)
        dialog = TabSearch(self.window)
        dialog.search.setText("canary")
        dialog.start()
        self.assertEqual([v for v, _ in self.calls], [self.private])
        self.answer(text="private Canary")
        dialog.open_match()
        self.private.page().findText.assert_called_with("Canary", QWebEnginePage.FindFlag(0))
        self.assertFalse(dialog.matches)
        self.assertFalse(dialog.body.toPlainText())

    def test_old_callbacks_cannot_repopulate_restarted_cancelled_or_closed_results(self):
        d = self.dialog
        d.start()
        d.search.setText("Check")
        d.start()
        self.answer(0)
        self.assertFalse(d.matches)
        d.cancel()
        self.answer(2)
        self.assertFalse(d.matches)
        self.assertIn("2 cancelled", d.coverage.text())
        d.start()
        d.reject()
        self.answer(4)
        self.assertFalse(d.matches)
        self.assertFalse(d.pending)

    def test_timeout_navigation_empty_and_changed_profile_are_visible_skips(self):
        d = self.dialog
        d.start()
        self.a.setProperty("document_generation", 2)
        d._pump()
        self.answer(0)
        self.answer(1, "")
        self.assertEqual(d.reasons["changed or timed out"], 1)
        self.assertEqual(d.reasons["empty"], 1)
        d.start()
        for doc in d.pending:
            d.pending[doc] = -1
        self.answer(2)
        self.assertEqual(d.reasons["changed or timed out"], 2)
        d.start()
        self.b.source = QUrl("https://later.test/")
        self.a.setProperty("private", True)
        d._pump()
        self.assertFalse(d.pending)
        self.assertEqual(d.read, 0)

    def test_batch_size_concurrency_and_shutdown(self):
        for i in range(10):
            self.add(f"extra{i}")
        d = self.dialog
        with patch("octobrowse_ui.tab_search.BATCH", 5):
            d.start()
            self.assertEqual(len(d.pending), PARALLEL)
            self.assertEqual(len(d.more), 7)
            for i in range(5):
                self.answer(i)
                d._pump()
            self.assertEqual(d.read, 5)
            self.assertFalse(d.pending)
            d.next_batch.click()
            self.assertEqual(len(d.more), 2)
        self.window.shutting_down = True
        d._pump()
        self.assertFalse(d.pending or d.more or d.queue or d.matches)

    def test_preview_treats_source_as_text_and_open_rechecks_identity(self):
        d = self.dialog
        d.start()
        self.answer(1, '<img src="https://example.org"> <b>thermometer</b>')
        self.assertIn("<img", d.body.toPlainText())
        self.assertIn("<b>thermometer</b>", d.body.toPlainText())
        self.assertNotIn("<img ", d.body.toHtml())
        self.tabs.removeTab(1)
        d.open_match()
        self.assertIn("changed", d.hint.text())
        self.assertIs(self.tabs.currentWidget(), self.a)
        self.b.page().findText.assert_not_called()

    def test_enter_hands_exact_phrase_and_case_to_find_after_reorder(self):
        d = self.dialog
        d.case.setChecked(True)
        d.start()
        self.answer(1, "thermometer")
        self.tabs.tabBar().moveTab(1, 4)
        d._enter()
        self.assertIs(self.tabs.currentWidget(), self.b)
        self.b.page().findText.assert_called_with("thermometer", QWebEnginePage.FindFlag.FindCaseSensitively)
        self.assertTrue(self.b.property("find_open"))

    def test_compare_pair_highlights_both_pages_and_disallows_three(self):
        self.add("third")
        d = self.dialog
        d.start()
        for i in range(3):
            self.answer(i)
        d.results.item(1).setSelected(True)
        self.assertTrue(d.side.isEnabled())
        self.assertFalse(d.open.isEnabled())
        d.results.item(2).setSelected(True)
        d.compare()
        self.assertIsNone(self.tabs.active_pair)
        d.results.item(2).setSelected(False)
        d.compare()
        self.assertIs(self.tabs.partner(self.a), self.b)
        for view in (self.a, self.b):
            self.assertEqual(view.property("find_text"), "Thermometer")

    def test_open_alongside_original_rejects_self_pair(self):
        d = self.dialog
        d.start()
        self.answer(0)
        d.compare()
        self.assertIn("different", d.hint.text())
        self.answer(1)
        QTest.keyClick(d.search, Qt.Key.Key_Down)
        d.compare()
        self.assertIs(self.tabs.partner(self.a), self.b)
        self.assertIs(self.tabs.currentWidget(), self.b)
        self.assertFalse(self.a.property("find_open"))

    def test_scope_to_current_split_and_reuse_it_without_resetting_geometry(self):
        self.add("unrelated")
        self.assertTrue(self.dialog.pair_only.isHidden())
        self.tabs.split(self.a, self.b)
        pair = self.tabs.active_pair
        pair.swap()
        pair.configure({"layout": "rows", "share": 388})
        d = TabSearch(self.window)
        self.assertFalse(d.pair_only.isHidden())
        d.search.setText("thermometer")
        d.pair_only.click()
        self.assertIn("This split", d.count.text())
        d.start()
        self.assertEqual([v for v, _ in self.calls], [self.a, self.b])
        self.answer(1)
        self.assertTrue(d.side.isHidden())
        self.assertIn("1 hit  ·  1 tab", d.count.text())
        self.answer(0)
        d.results.item(0).setSelected(True)
        self.assertEqual(d.side.text(), "Find in both")
        self.assertTrue(d.side.isEnabled())
        d.side.click()
        self.assertIs(self.tabs.active_pair, pair)
        self.assertIs(pair.widget(0).view, self.b)
        self.assertEqual(pair.share, 388)
        self.assertEqual(pair.orientation(), Qt.Orientation.Vertical)
        for view in (self.a, self.b):
            self.assertEqual(view.property("find_text"), "Thermometer")

    def test_scope_change_drops_stale_results_and_never_widens_after_close(self):
        other = self.add("other-page")
        self.tabs.split(self.a, self.b)
        d = TabSearch(self.window)
        d.search.setText("thermometer")
        d.start()
        d.pair_only.click()
        self.answer(2)
        self.assertFalse(d.matches)
        self.assertIs(self.calls[2][0], other)
        self.tabs.removeTab(self.tabs.indexOf(self.b))
        d.start()
        self.assertEqual([v for v, _ in self.calls[3:]], [self.a])
        d.reject()
