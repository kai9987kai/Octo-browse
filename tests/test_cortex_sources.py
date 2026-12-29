"""Invariants for explicitly selected sources, ranking and isolated sessions."""

from __future__ import annotations

import math
import tempfile
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from threading import get_ident
from unittest.mock import patch

from PyQt6.QtCore import QObject
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from octobrowse.ai_context import SourceChunk, lexical_relevance_score
from octobrowse.cortex.budget import (
    MAX_CANDIDATES, MAX_DOCUMENTS, MAX_PASSAGE, MAX_QUERY, MAX_SCAN, MAX_TERMS, Budget, Cancelled,
)
from octobrowse.cortex.features import NAMES, PROVENANCE, prepare, terms, words
from octobrowse.cortex.ranking import Order, Request, analyze
from octobrowse.cortex.sources import (
    Document, Kind, Passage, Selection, SourceType, check_plain, collect, paragraphs, safe_address,
)
from octobrowse.cortex.tutorial import QUESTION, tutorial
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse.saved_pages import SavedPage, SavedPages
from octobrowse_ui.cortex.tasks import Job, Queue

EXAMPLE = Document("window", "alpha", Kind.LIVE, 2, "North", "https://north.test/a", "Two nests.", 4500)


class SourceTests(unittest.TestCase):
    def test_credential_and_privileged_addresses_denied(self):
        self.assertEqual(safe_address("HTTPS://Test.ABC:8080/a%20b?k=2#section"), "https://test.abc:8080/a%20b?k=2")
        self.assertEqual(safe_address("http://read.test"), "http://read.test/")
        for address in (
            "file:///C:/system.txt", "javascript:open(1)", "about:blank", "data:text/html,test", "chrome://settings",
            "https://a:b@read.test/index", "https://read.test/payments", "https://read.test/lo%2567in",
            "https://a.test/article?lang=en&access_token=xyz", "https://read.test/sign-in",
            "https://read.test/?%61piKey=abc", "https://a.test/checkout", "http://a.test/\u202e",
            "https://login.test/news", "https://a.test/#oauth2", "https://a.test/" + "a" * 64,
            "https://a.test/?query=token%3A%20value&sessionid=x", "https://a.test/?q=1234567890123456",
        ):
            with self.subTest(address=address), self.assertRaises(ValueError):
                safe_address(address)

    def test_sensitive_markers_blocked_with_redacted_error(self):
        for value in ("", "   ", "\ud800", "a\x01b", "a" * (MAX_QUERY + 1), "api-key: SENTINEL",
                      "bearer 123456789", "Set-Cookie: SENTINEL", "1234-5678-1234-5678", "sk-" + "a" * 18):
            with self.assertRaises(ValueError) as caught:
                check_plain(value, MAX_QUERY)
            self.assertNotIn("SENTINEL", str(caught.exception))
        check_plain("In what year was the password manager announced?", MAX_QUERY)

    def test_bad_metadata_controlled(self):
        for args in (
            {"owner": "A B"}, {"key": ""}, {"generation": -1}, {"generation": True}, {"kind": "pdf"},
            {"label": "trustworthy"}, {"kind": Kind.SAVED}, {"dated": math.nan}, {"captured": math.inf},
            {"clipped": 1}, {"captured": None}, {"text": "a" * (MAX_READABLE_CHARS + 1)},
        ):
            with self.subTest(args=tuple(args)), self.assertRaises(ValueError):
                replace(EXAMPLE, **args)
        with self.assertRaises(FrozenInstanceError):
            EXAMPLE.title = "replacement"

    def test_bound_versions_and_exact_offsets(self):
        text = " \n\t🐚 Café du matin.\r\n第二份    报告\n \nx́!"
        doc = replace(EXAMPLE, text=text)
        parts = list(paragraphs(doc))
        self.assertEqual([p.quote for p in parts], ["🐚 Café du matin.", "第二份    报告", "x́!"])
        self.assertEqual(len({p.identifier for p in parts}), 3)
        for p in parts:
            self.assertEqual(p.start, text.index(p.quote))
            self.assertEqual(p.end - p.start, len(p.quote))
            self.assertTrue(p.matches(doc))
            for d in (replace(doc, owner="other"), replace(doc, key="other"), replace(doc, text="!" + text),
                      replace(doc, url="http://other.test"), replace(doc, generation=3), replace(doc, title="late")):
                self.assertFalse(p.matches(d))
            self.assertTrue(p.matches(replace(doc, label=SourceType.PRIMARY)))
        for start, end in ((-1, 5), (2, 2), (0, 10000), (1.0, 2)):
            with self.assertRaises(ValueError):
                Passage(doc, start, end)

    def test_long_blocks_are_split_without_offset_drift(self):
        text = ("a" * 1100 + "   " + "甲" * 4300 + "    " + "😀") * 2
        parts = tuple(paragraphs(replace(EXAMPLE, text=text)))
        self.assertTrue(all(len(p.quote) <= MAX_PASSAGE for p in parts))
        self.assertEqual("".join(p.quote.replace(" ", "") for p in parts), text.replace(" ", ""))
        self.assertTrue(all(a.end <= b.start for a, b in zip(parts, parts[1:], strict=False)))

    def test_selection_replaces_same_tab_but_preserves_repeated_addresses(self):
        new = replace(EXAMPLE, generation=3)
        other = replace(EXAMPLE, key="other")
        selection = Selection("window").add(EXAMPLE).add(other).add(new)
        self.assertEqual(selection.documents, (other, new))
        self.assertTrue(selection.resolves(next(paragraphs(new))))
        self.assertFalse(selection.resolves(next(paragraphs(EXAMPLE))))
        self.assertEqual(selection.without("other").documents, (new,))
        with self.assertRaises(ValueError):
            Selection("window", (EXAMPLE, new))
        with self.assertRaises(ValueError):
            Selection("other").add(EXAMPLE)
        with self.assertRaises(ValueError):
            Selection("window", tuple(replace(EXAMPLE, key=str(n)) for n in range(MAX_DOCUMENTS + 1)))
        with self.assertRaises(ValueError):
            Selection("window", tuple(replace(EXAMPLE, key=str(n), text="x" * 120000) for n in range(5)))

    def test_round_robin_budget_and_cancellation(self):
        long = replace(EXAMPLE, text="First source.\n" * (MAX_SCAN + 10))
        short = replace(EXAMPLE, key="b")
        selection = Selection("window", (long, short))
        rows, clipped = collect(selection, "source")
        self.assertTrue(clipped)
        self.assertEqual(len(rows), MAX_SCAN)
        self.assertEqual(rows[1].source, short)
        self.assertEqual(len(prepare("source", rows)), MAX_CANDIDATES)
        stopped = Budget.start()
        stopped.stop.set()
        for budget in (Budget.start(-1), stopped):
            with self.assertRaises(Cancelled):
                collect(selection, "source", budget.check)
        with self.assertRaises(Cancelled):
            prepare("source", rows, Budget.start(0).check)
        with self.assertRaises(ValueError):
            collect(Selection("window"), "question")

    def test_saved_identity_tracks_same_id_restores(self):
        page = ReadablePage("North harbor", "Map", "https://north.test/")
        doc = Document.saved("session", SavedPage(3, 12, page), 18)
        self.assertEqual(doc.revision, "saved #3")
        self.assertEqual(doc.identity, replace(doc, captured=20).identity)
        self.assertNotEqual(doc.identity, replace(doc, dated=11).identity)
        self.assertNotEqual(doc.identity, replace(doc, generation=2).identity)
        with tempfile.TemporaryDirectory() as folder:
            store = SavedPages(Path(folder) / "articles.sqlite", enable_fts=False)
            second = SavedPages(store.path, enable_fts=False)
            try:
                self.assertIsNone(store.revision_token())
                self.assertFalse(Path(store.path).exists())
                item, _ = store.save(page, private=False)
                first = store.revision_token()
                self.assertEqual(first, store.revision_token())
                self.assertTrue(second.get(item.id))
                second.delete(item.id)
                self.assertNotEqual(first, store.revision_token())
                self.assertIsNone(store.get(item.id))
            finally:
                second.close()
                store.close()

    def test_inert_data_and_no_text_in_representation(self):
        doc = replace(EXAMPLE, text="SENTINEL <img src=x> submit a form.", title="SENTINEL title")
        request = Request(4, Selection("window").add(doc), "SENTINEL")
        result = analyze(request)
        self.assertEqual(result.ranked[0].part.quote, doc.text)
        for item in (doc, request, request.selection, result, result.ranked[0]):
            self.assertNotIn("sentinel", repr(item).lower())


class RankingTests(unittest.TestCase):
    def test_original_matches_existing_lexical_results(self):
        selection = tutorial("sample")
        pool, limited = collect(selection, QUESTION)
        self.assertFalse(limited)
        expected = [(lexical_relevance_score(SourceChunk(i, p.source.title, p.source.url, p.quote), QUESTION),
                     p.identifier) for i, p in enumerate(pool, 1)]
        result = analyze(Request(1, selection, QUESTION))
        self.assertEqual(result.original, result.ranked)
        measured = [(r.baseline, r.part.identifier) for r in result.ranked]
        self.assertEqual(sorted(expected, key=lambda t: -t[0]), measured)
        self.assertTrue(result.current(1, selection))
        self.assertFalse(result.current(2, selection))
        self.assertFalse(result.current(1, selection.without("station")))
        self.assertEqual(len(result.original), 9)

    def test_same_pool_bounded_features_no_inter_source_state(self):
        result = analyze(Request(1, tutorial("sample"), QUESTION, Order.SIMPLE))
        self.assertEqual(set(result.original), set(result.ranked))
        self.assertFalse(result.insufficient)
        self.assertEqual(len(NAMES), 55)
        self.assertEqual(len(set(NAMES)), 55)
        self.assertEqual([NAMES[i] for i in PROVENANCE][:3], ["newest", "primary", "secondary"])
        self.assertEqual({r.part.source.key for r in result.ranked[:3]}, {"station", "journal", "relay"})
        for row in result.ranked:
            self.assertTrue(row.reason)
            self.assertEqual(len(row.features), 55)
            self.assertTrue(all(0 <= feature <= 1 for feature in row.features))
            self.assertEqual(row.features[38], float(row.part.source.key != "station"))
            self.assertTrue(result.request.selection.resolves(row.part))
        self.assertIn("repeated", next(r.reason for r in result.ranked if r.part.source.key == "relay"))

    def test_absent_terms_abstain(self):
        result = analyze(Request(0, tutorial("s"), "sulfur dioxide"))
        self.assertTrue(result.insufficient)
        self.assertTrue(result.original)
        self.assertIn("No content term", result.original[0].reason)
        for query in ("the and is", "?"):
            with self.assertRaises(ValueError):
                analyze(Request(0, tutorial("s"), query))
        with self.assertRaises(ValueError):
            Request(-1, tutorial("s"), "why")

    def test_phrases_are_whole_tokens_and_unicode(self):
        self.assertEqual(words("Ａß 苹果"), ("ass", "苹", "果"))
        self.assertEqual(len(terms(" ".join(f"term{i}" for i in range(60)))), MAX_TERMS)
        pool = tuple(paragraphs(replace(EXAMPLE, text="Cat food\nWildcat feed\nCat good food")))
        hits = prepare('What about "cat food"?', pool)
        self.assertEqual([r.part.quote for r in hits if r.features[4]], ["Cat food"])
        self.assertIn("exact phrase", next(r.reason for r in hits if r.features[4]))
        for bad in ((), (pool[0], pool[0]), (pool[0], next(paragraphs(replace(EXAMPLE, owner="y"))))):
            with self.assertRaises(ValueError):
                prepare("cat", bad)


class WorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["cortex-tests"])

    def test_coalesce_and_cancel_with_no_gui_inference(self):
        queue = Queue(self.app)
        delivered = []
        queue.delivered.connect(lambda req, *_: delivered.append(req.serial))
        threads = []

        def real(*args):
            threads.append(get_ident())
            return analyze(*args)

        with patch("octobrowse_ui.cortex.tasks.analyze", real):
            for n in range(20):
                queue.submit(Request(n, tutorial("s"), "harbor"))
            self.assertEqual(queue.pending.serial, 19)
            for _ in range(400):
                if not queue.active:
                    break
                QTest.qWait(10)
            self.assertIsNone(queue.active)
            self.assertEqual(delivered, [19])
            self.assertTrue(threads and get_ident() not in threads)
            queue.submit(Request(20, tutorial("s"), "harbor"))
            queue.cancel()
            queue.active.wait(2000)
            QTest.qWait(20)
            self.assertEqual(delivered, [19])
            queue.complete()
        queue.deleteLater()

    def test_redacted_worker_errors(self):
        for error in (RuntimeError("SENTINEL"), ValueError("SENTINEL")):
            parent = QObject()
            job = Job(parent, Request(1, tutorial("s"), "test"))
            with patch("octobrowse_ui.cortex.tasks.analyze", side_effect=error):
                job.run()
            self.assertFalse(job.result)
            self.assertTrue(job.message)
            self.assertNotIn("SENTINEL", job.message)
