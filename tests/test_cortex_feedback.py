"""Adversarial receipts, bounded personalization and opt-in profile storage."""

from __future__ import annotations

import json
import math
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse.cortex.budget import MAX_RECEIPTS, MAX_STATE
from octobrowse.cortex.feedback import (
    LIFETIME, LIMIT, Adjustment, Cue, Preferences, ReceiptBook, Record, Reward, Rule, Vote, cue, rate_index,
)
from octobrowse.cortex.ranking import Order, Request, analyze
from octobrowse.cortex.rates import RATES
from octobrowse.cortex.sources import Selection
from octobrowse.cortex.storage import (
    MAX_SCOPES, NAME, Ledger, StorageError, Store, diagnostics, export_diagnostics, workspace_key,
)
from octobrowse.cortex.tutorial import QUESTION, tutorial
from research.cortex.schedules import REGIMES, stream

YES = Reward(Cue.DATE, Vote.HELPFUL, 0)
NO = Reward(Cue.BRIEF, Vote.UNHELPFUL, 6)


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.time = 60.0
        self.book = ReceiptBook(lambda: self.time)
        self.selection = tutorial("s")
        self.rows = analyze(Request(1, self.selection, QUESTION)).ranked
        self.row = self.rows[0]
        self.receipt = self.book.issue(self.row, 1, 0)

    def reward(self, **change):
        args = dict(token=self.receipt.token, vote=Vote.HELPFUL, serial=1, scope=0, selection=self.selection,
                    displayed=self.row.part, enabled=True, private=False)
        args.update(change)
        return self.book.redeem(**args)

    def test_credential_is_display_and_session_bound(self):
        other = tutorial("other")
        doc = self.row.part.source
        for change in (
            {"token": ""}, {"token": "fake" * 6}, {"vote": 1}, {"serial": 2}, {"scope": 3},
            {"selection": other}, {"selection": self.selection.without(doc.key)},
            {"selection": self.selection.add(replace(doc, generation=doc.generation + 1))},
            {"displayed": self.rows[1].part}, {"enabled": False}, {"private": True}, {"private": None},
        ):
            with self.subTest(change=tuple(change)):
                self.assertIsNone(self.reward(**change))
        self.assertEqual(self.book.issue(self.row, 1, 0), self.receipt)
        self.assertEqual(self.reward(), Reward(cue(self.row), Vote.HELPFUL, 0))
        self.assertIsNone(self.reward())
        self.assertIsNone(self.reward(vote=Vote.UNHELPFUL))
        self.assertIsNone(self.book.issue(self.row, 1, 0))

    def test_expired_negative_and_nonfinite_clocks_abstain(self):
        for invalid in (60 + LIFETIME + 0.01, 0, math.nan, math.inf):
            self.time = invalid
            self.assertIsNone(self.reward())
        self.time = 60
        self.book.clear()
        self.assertEqual(len(self.book), 0)
        self.assertIsNone(self.reward())

    def test_reordered_rewards_and_nonlearning_dismiss(self):
        receipt = self.book.issue(self.rows[1], 1, 0)
        newer = self.book.issue(self.rows[2], 1, 0)
        first = self.reward(token=newer.token, displayed=self.rows[2].part, vote=Vote.UNHELPFUL)
        self.assertEqual(first.lag, 0)
        self.time += 20
        dismiss = self.reward(token=receipt.token, displayed=self.rows[1].part, vote=Vote.DISMISS)
        self.assertEqual(dismiss.lag, 1)
        self.assertEqual(Ledger().update(0, dismiss), Ledger())
        self.assertEqual(self.reward().lag, 1)
        self.assertEqual(self.book.sequence, 2)

    def test_receipt_limit_never_evicts_one_to_allow_replay(self):
        self.assertIsNone(self.book.issue(self.row, -1, 0))
        self.assertIsNone(self.book.issue(replace(self.row, matched=()), 1, 0))
        for serial in range(2, MAX_RECEIPTS + 1):
            self.assertTrue(self.book.issue(self.row, serial, 0))
        self.assertEqual(len(self.book), MAX_RECEIPTS)
        self.assertIsNone(self.book.issue(self.row, 900, 0))
        self.assertTrue(self.reward())


class CounterTests(unittest.TestCase):
    def test_limits_and_rule_cells(self):
        self.assertEqual(len(RATES), 12)
        self.assertTrue(all(4 <= n <= 96 for n in RATES))
        self.assertEqual(len({rate_index(s, t, r, lag) for s in (-90, -10, 0, 15, 66) for t in (-90, 75)
                              for r in (1, -1) for lag in (0, 6)}), 12)
        for reward in (Vote.HELPFUL, Vote.UNHELPFUL):
            r = Record(votes=65534)
            for _ in range(1000):
                r = r.update(reward, 3)
            self.assertEqual(r.votes, 65535)
            self.assertEqual(r.value(Rule.STATIC), 0)
            self.assertTrue(all(100 <= reward * v <= LIMIT for v in (r.simple, r.adaptive, r.slow)))
            self.assertIs(r.update(Vote.DISMISS, 0), r)
        for bad in ({"votes": True}, {"votes": -1}, {"slow": 1}, {"simple": 128, "votes": 1}):
            with self.assertRaises(ValueError):
                Record(**bad)
        with self.assertRaises(ValueError):
            Record().update(Vote.HELPFUL, -1)
        with self.assertRaises(ValueError):
            Record().update(Vote.HELPFUL, 3, rates=(99,) * 12)
        with self.assertRaises(ValueError):
            Record().value("bad")

    def test_bounded_adjustment_never_changes_original_or_crosses_term_boundaries(self):
        docs = tutorial("sample")
        old = analyze(Request(9, docs, QUESTION))
        pref = Preferences().update(Cue.DATE, Vote.HELPFUL, 0)
        self.assertEqual(sum(r.votes for r in pref.counters), 1)
        for rule in Rule:
            change = Adjustment(pref, rule)
            self.assertEqual(analyze(Request(9, docs, QUESTION, Order.ORIGINAL, change)).ranked, old.ranked)
            advanced = analyze(Request(9, docs, QUESTION, Order.SIMPLE, change))
            self.assertEqual([r.matched for r in advanced.static], [r.matched for r in advanced.ranked])
            self.assertEqual(old.graph, advanced.graph)
            self.assertTrue(all(abs(change.offset(r)) <= 0.025 for r in advanced.ranked))
            if rule != Rule.STATIC:
                self.assertIn("preference", advanced.explanation(advanced.ranked[0]))
            self.assertEqual(change.offset(replace(old.ranked[0], matched=())), 0)
        with self.assertRaises(ValueError):
            Preferences((Record(),))
        with self.assertRaises(ValueError):
            pref.update(-1, Vote.HELPFUL, 0)
        with self.assertRaises(ValueError):
            Adjustment(pref, "wrong")

    def test_a_personalized_tie_actually_changes_and_reverses(self):
        source = replace(tutorial("m").documents[0], text="Harbor count total.\nHarbor count 42.")
        rows = analyze(Request(1, Selection("m", (source,)), "harbor count")).original
        self.assertEqual(cue(rows[0]), Cue.BRIEF)
        self.assertEqual(cue(rows[1]), Cue.NUMBER)
        yes = Preferences().update(Cue.NUMBER, Vote.HELPFUL, 0)
        for rule in (Rule.DECAY, Rule.LANTERN):
            self.assertEqual(Adjustment(yes, rule).apply(rows, lambda _: 1), rows[::-1])
            self.assertEqual(Adjustment(Preferences(), rule).apply(rows, lambda _: 1), rows)
        self.assertEqual(Adjustment(yes, Rule.STATIC).apply(rows, lambda _: 1), rows)

    def test_advances_only_the_requested_counter(self):
        state = Preferences()
        for key in Cue:
            state = state.update(key, Vote.HELPFUL, 1)
            self.assertEqual(state.counters[key].votes, 1)
            self.assertTrue(key.title)
        self.assertEqual(state.count, len(Cue))

    def test_schedule_streams_are_matched_and_deterministic(self):
        base = stream("calibration", 0, "immediate")
        for scenario in REGIMES:
            trace = stream("calibration", 0, scenario)
            self.assertEqual(trace, stream("calibration", 0, scenario))
            self.assertEqual([s.item for s in trace], [s.item for s in base])
            self.assertTrue(all(e.issued <= step.time for step in trace for e in step.arrivals))
        dropped = stream("calibration", 0, "omitted")
        self.assertTrue(any(step.gap for step in dropped))
        self.assertLess(sum(len(s.arrivals) for s in dropped), len(base))
        reordered = [e.issued for s in stream("calibration", 0, "reordered") for e in s.arrivals]
        self.assertNotEqual(reordered, sorted(reordered))


class StorageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.first = Store(self.root)
        self.state = Ledger().update(0, YES)

    def test_absent_profile_roundtrip_and_reset_no_other_changes(self):
        prior = self.root / "settings.json"
        prior.write_bytes(b"UNCHANGED")
        self.assertEqual(self.first.read(), Ledger())
        self.first.replace(Ledger(), Ledger())
        self.assertEqual(list(self.root.iterdir()), [prior])
        self.first.replace(Ledger(), self.state)
        self.assertEqual(Store(self.root).read(), self.state)
        self.assertEqual(Ledger.decode(self.state.encode()).encode(), self.state.encode())
        self.assertLessEqual(self.first.path.stat().st_size, MAX_STATE)
        self.assertEqual({p.name for p in self.root.iterdir()}, {NAME, "settings.json"})
        self.first.reset()
        self.first.reset()
        self.assertFalse(self.first.path.exists())
        self.assertEqual(prior.read_bytes(), b"UNCHANGED")

    def test_no_lost_updates_on_multiple_windows_and_no_cross_profile_data(self):
        second = Store(self.root)
        stale = second.read()
        self.first.replace(Ledger(), self.state)
        with self.assertRaises(StorageError):
            second.replace(stale, stale.update(0, NO))
        self.assertEqual(self.first.read(), self.state)
        other = self.root / "second"
        other.mkdir()
        self.assertEqual(Store(other).read(), Ledger())
        self.first.reset()
        with self.assertRaises(StorageError):
            second.replace(self.state, self.state.update(0, NO))
        self.assertFalse(self.first.path.exists())

    def test_workspace_scopes_numeric_only_and_limited(self):
        key = workspace_key("MY_PRIVATE_WORKSPACE_NAME")
        self.assertNotIn(b"WORKSPACE", Ledger().update(key, YES).encode())
        self.assertNotEqual(key, workspace_key("other"))
        self.assertEqual(key, workspace_key("MY_PRIVATE_WORKSPACE_NAME"))
        full = Ledger()
        for num in range(MAX_SCOPES):
            full = full.update(num, YES)
        self.assertEqual(full.without(0).state(0).count, 0)
        self.assertEqual(full.without(0).state(1).count, 1)
        with self.assertRaises(StorageError):
            full.update(100, NO)
        self.assertLess(len(full.encode()), MAX_STATE)
        with self.assertRaises(StorageError):
            workspace_key("")
        self.first.replace(Ledger(), self.state)
        self.first.replace(self.state, self.state.without(0))
        self.assertFalse(self.first.path.exists())

    def test_malformed_state_never_auto_replaced(self):
        for payload in (
            b"", b"{}", b"not-json", b"[" * MAX_STATE, b"x" * (MAX_STATE + 1), b'{"v":2,"groups":[]}',
            b'{"v":1,"v":1,"groups":[]}', b'{"v":1,"groups":[],"url":"secret"}',
            b'{"v":1,"groups":[[1,[]]]}', b'{"v":1,"groups":[[1,[[1]]]]}', b'{"v":1,"groups":true}',
            b'{"v":1,"groups":[[1,[[0,0,0,1],' + b'[0,0,0,0],' * 6 + b'[0,0,0,999999]]]]}',
        ):
            self.first.path.write_bytes(payload)
            with self.assertRaises(StorageError):
                self.first.read()
            with self.assertRaises(StorageError):
                self.first.replace(Ledger(), self.state)
            self.assertEqual(self.first.path.read_bytes(), payload)
        self.first.reset()
        self.assertFalse(self.first.path.exists())

    def test_interrupted_replace_preserves_old_content_and_releases_lock(self):
        self.first.replace(Ledger(), self.state)
        with patch("octobrowse.cortex.storage.os.replace", side_effect=OSError("simulated")):
            with self.assertRaises(OSError):
                self.first.replace(self.state, self.state.update(0, NO))
        self.assertEqual(self.first.read(), self.state)
        self.assertEqual(list(self.root.iterdir()), [self.first.path])
        existing = self.first.path.with_suffix(".lock")
        existing.write_bytes(b"busy")
        with self.assertRaises(StorageError):
            self.first.reset()
        self.assertEqual(existing.read_bytes(), b"busy")
        self.assertEqual(self.first.read(), self.state)

    def test_filesystem_redirects_are_rejected(self):
        other = self.root / "important.txt"
        other.write_bytes(b"untouched")
        os.link(other, self.first.path)
        for action in (self.first.reset, self.first.read):
            with self.assertRaises(StorageError):
                action()
        self.assertEqual(other.read_bytes(), b"untouched")
        with self.assertRaises(StorageError):
            Store(self.root / "missing").read()

    def test_export_schema_and_no_overwrite(self):
        report = diagnostics(self.state.state(0))
        self.assertEqual(json.loads(report),
                         {"v": 1, "votes": 1, "used_buckets": 1, "different_buckets": 1, "max_magnitude": 19})
        with patch("octobrowse.cortex.storage.secrets.token_hex", return_value="numeric"):
            path = export_diagnostics(self.state.state(0), self.root)
            with self.assertRaises(FileExistsError):
                export_diagnostics(self.state.state(0), self.root)
        self.assertEqual(path.read_bytes(), report)
