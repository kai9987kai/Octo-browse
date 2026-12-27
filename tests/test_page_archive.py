"""Round trips, malformed files, merge ordering and transaction guarantees."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse.page_archive import MAX_LINE, plan_restore, read_backup, write_backup
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse.saved_pages import SavedPage, SavedPages, source_key
from octobrowse.workspace_review import build_review
from octobrowse.workspaces import make_workspace

URL = "https://field.test/spring?year=2026"
NEXT = "https://field.test/spring?year=2025"
PAGE = ReadablePage("Counted 63 birds.\n\nLow tide.", "March 🌊", URL, "Noël", "", "Field", "fr", "semantic:main")


def with_digest(lines):
    payload = b"".join(line + b"\n" for line in lines)
    return payload + json.dumps({"sha256": hashlib.sha256(payload).hexdigest()}).encode() + b"\n"


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = SavedPages(self.root / "pages.sqlite")
        self.addCleanup(self.store.close)
        self.file = self.root / "観察 notes.octopages"

    def save(self, text=PAGE.text, at=100, url=URL):
        return self.store.save(replace(PAGE, text=text, url=url), private=False, now=at)[0]

    def backup(self):
        write_backup(self.store, self.file)
        return read_backup(self.file)

    def test_empty_collection_invalid_output_and_live_database_are_protected(self):
        with self.assertRaisesRegex(ValueError, "no saved pages"):
            write_backup(self.store, self.file)
        self.assertFalse(self.file.exists() or Path(self.store.path).exists())
        with self.assertRaises(ValueError):
            write_backup(self.store, self.root / "settings.json")
        with SavedPages(self.file) as db:
            db.save(PAGE, private=False)
            with self.assertRaisesRegex(ValueError, "database"):
                write_backup(db, self.file)
            self.assertEqual(db.usage().copies, 1)

    def test_exact_round_trip_preserves_fields_order_and_primary_search(self):
        old = self.save()
        self.save("Another source", 900, NEXT)
        new = self.save("Changed count", 20)
        self.save(PAGE.text, 100)  # reversion at the same timestamp as the first
        self.save("A\u200b\u0301", 130)
        self.store.save(replace(PAGE, title="x" * 511 + " abc"), private=False, now=0)
        copies = self.backup()
        expected = self.store.snapshot()
        self.assertEqual(copies, tuple(replace(item, id=0) for item in expected))
        self.assertEqual(copies[4].page.text, "A\u0301")
        self.assertEqual(len(copies[5].page.title), 512)
        payload = self.file.read_bytes()
        self.assertNotIn(b'"id":', payload)
        self.assertNotIn(b"sqlite", payload)
        with SavedPages(self.root / "new.sqlite") as destination:
            plan = plan_restore(destination.snapshot(), copies)
            receipt = destination.restore(plan.local, plan.order({s.key for s in plan.sources}))
            self.assertEqual(destination.snapshot(), expected)
            self.assertEqual(destination.get(new.id), new)
            self.assertEqual(destination.get(old.id), old)
            self.assertEqual(destination.search("Changed")[0].id, new.id)
            self.assertEqual(len(destination.search("Counted")), 3)
            again = plan_restore(receipt.after, copies)
            self.assertTrue(all(not source.missing for source in again.sources))
            no_op = destination.restore(again.local, again.order({s.key for s in again.sources}))
            self.assertEqual(destination.undo_restore(no_op), 0)
            self.assertEqual(destination.snapshot(), expected)
            self.assertEqual(destination.undo_restore(receipt), len(copies))
            self.assertFalse(destination.search("Changed"))
            self.assertFalse(destination.snapshot())

    def test_merge_inserts_gap_keeps_current_and_preserves_ids_across_reopen(self):
        first = self.save("Initial survey", 7)
        second = self.save("Intermediate survey", 6)
        third = self.save("Current survey", 5)
        later = self.save("New survey", 4)
        missing_source = self.save("Other subject", 10, NEXT)
        copies = self.backup()
        for item in (second, later, missing_source):
            self.store.delete(item.id)
        expected = self.store.snapshot()
        plan = plan_restore(expected, copies)
        self.assertEqual(plan.sources[0].current, third)
        self.assertEqual([s.missing for s in plan.sources], [2, 1])
        self.assertIsNone(plan.sources[1].current)
        ordered = plan.order({source_key(URL)})
        receipt = self.store.restore(plan.local, ordered)
        self.assertIsNone(self.store.latest(NEXT))
        self.assertEqual(self.store.latest(URL), third)
        a, b = receipt.inserted
        self.assertGreater(a, missing_source.id)
        self.assertEqual(self.store.get(first.id), first)
        self.assertEqual(self.store.get(a).page, second.page)
        self.assertEqual(self.store.get(b).page, later.page)
        ids = [third.id, b, a, first.id]
        self.store.close()
        self.assertEqual([h.id for h in self.store.revisions(URL)], ids)
        self.assertEqual([h.id for h in self.store.search()], ids)
        workspace = make_workspace("Report", [{"url": URL}], 0)
        review = build_review(workspace, [], tuple(reversed(self.store.search())))
        self.assertEqual(list(review.sources[0].versions), ids)
        self.assertEqual(self.save("Current survey", 1000), third)
        self.assertEqual(self.store.undo_restore(receipt), 2)
        self.assertEqual(self.store.snapshot(), expected)
        self.assertFalse(self.store.search("Intermediate"))
        self.assertGreater(self.save("Normal later save").id, b)

    def test_optional_promote_after_last_common_capture_and_fallback_reindex(self):
        original = self.save("Initial")
        added = self.save("Seabird survey", 1, URL + "#details")
        copies = self.backup()
        self.store.delete(added.id)
        with SavedPages(self.store.path, enable_fts=False) as other:
            plan = plan_restore(other.snapshot(), copies)
            receipt = other.restore(plan.local, plan.order({source_key(URL)}, keep_current=False))
            self.assertEqual(other.latest(URL).page, added.page)
            self.assertEqual(other.search("seabird")[0].id, receipt.inserted[0])
            self.assertEqual(other.search("initial")[0].id, original.id)
        self.assertEqual(len(self.store.search("seabird")), 1)
        self.store.undo_restore(receipt)
        self.assertEqual(self.store.latest(URL), original)
        self.assertEqual(self.store.search("seabird"), ())

    def test_near_duplicate_same_time_different_content_and_canonical_source(self):
        original = self.save()
        archive = replace(original, id=9999, page=replace(PAGE, text="Independent observation", url=URL + "#count"))
        plan = plan_restore((original,), (archive,))
        self.assertEqual(len(plan.sources), 1)
        self.assertEqual(plan.sources[0].missing, 1)
        self.assertEqual(plan.sources[0].characters, len(archive.page.text))
        receipt = self.store.restore(plan.local, plan.order({source_key(URL)}))
        self.assertNotIn(9999, receipt.inserted)
        self.assertEqual(self.store.latest(URL), original)
        self.store.delete(original.id)
        self.assertEqual(self.store.latest(URL).page.text, "Independent observation")

    def test_second_window_cannot_invalidate_preview_or_undo_silently(self):
        first = self.save()
        copies = self.backup()
        self.store.clear()
        incoming = plan_restore((), copies).order({source_key(URL)})
        with SavedPages(self.store.path) as second:
            other, _ = second.save(replace(PAGE, url=NEXT), private=False)
            with self.assertRaisesRegex(ValueError, "after preview"):
                self.store.restore((), incoming)
            self.assertEqual(self.store.snapshot(), (other,))
            second.clear()
            receipt = self.store.restore((), incoming)
            self.assertGreater(receipt.inserted[0], first.id)
            second.save(replace(PAGE, url=NEXT), private=False)
            with self.assertRaisesRegex(ValueError, "after the restore"):
                self.store.undo_restore(receipt)
            self.assertEqual(len(second.snapshot()), 2)

    def test_restore_failure_rolls_back_rows_order_and_index(self):
        base = self.save()
        item = SavedPage(0, 1, replace(PAGE, text="Uncommitted"))
        with patch.object(self.store, "_index_change", side_effect=sqlite3.OperationalError("disk full")):
            with self.assertRaises(sqlite3.OperationalError):
                self.store.restore((base,), (item, base, item))
        self.assertEqual(self.store.snapshot(), (base,))
        self.assertEqual(len(self.store.search("Counted")), 1)
        self.assertFalse(self.store.search("Uncommitted"))

    def test_invalid_or_oversize_merge_writes_nothing(self):
        base = self.save()
        entry = SavedPage(0, 20, replace(PAGE, text="Different"))
        for incoming in (
            (), (entry,), (base, base), (base, replace(entry, saved_at=-1)),
            (base, replace(entry, saved_at=float("nan"))),
            (base, replace(entry, page=replace(PAGE, url="file:///example"))),
            (base, replace(entry, page=replace(PAGE, text="\n"))),
            (base, replace(entry, page=replace(PAGE, excerpt="must not discard"))),
            (base, replace(entry, page=replace(PAGE, text="\x00"))),
        ):
            with self.assertRaises(ValueError):
                self.store.restore((base,), incoming)
        for limit in ("MAX_COPIES", "MAX_TOTAL_CHARS"):
            with patch("octobrowse.saved_pages." + limit, 1), self.assertRaisesRegex(ValueError, "space"):
                self.store.restore((base,), (base, entry))
        self.assertEqual(self.store.snapshot(), (base,))

    def test_replaced_file_does_not_change_the_reviewed_restore(self):
        self.save()
        copies = self.backup()
        self.store.clear()
        plan = plan_restore((), copies)
        self.file.write_bytes(b"unrelated data")
        receipt = self.store.restore((), plan.order({source_key(URL)}))
        self.assertEqual(receipt.after[0].page, PAGE)

    def test_cancel_and_write_failures_leave_the_previous_backup_intact(self):
        self.save()
        self.backup()
        original = self.file.read_bytes()
        self.save("Update")
        with patch("octobrowse.page_archive.os.replace", side_effect=OSError("locked")), self.assertRaises(OSError):
            write_backup(self.store, self.file)
        with patch("octobrowse.page_archive.read_backup", return_value=()), self.assertRaises(ValueError):
            write_backup(self.store, self.file)

        def interrupted():
            raise InterruptedError("cancelled")

        with self.assertRaises(InterruptedError):
            write_backup(self.store, self.file, check=interrupted)
        self.assertEqual(self.file.read_bytes(), original)
        self.assertFalse(list(self.root.glob(".octopages-*")))

    def test_damaged_or_forged_records_even_with_recomputed_checksum(self):
        self.save()
        self.backup()
        original = self.file.read_bytes()
        header, row, _ = original.splitlines()
        fields = json.loads(row)
        forged = [
            {"url": "file:///not-a-web-page"}, {"url": "https://user:password@host.test/"},
            {"url": "https://octobrowse.local/"}, {"url": "javascript:bad"}, {"url": "octo:saved"},
            {"title": 7}, {"title": ""}, {"title": "\ud800"}, {"title": "X" * 513},
            {"title": "Forged\nsecond line"}, {"language": "en\u2028fr"}, {"text": "\ud800"},
            {"text": "X" * (MAX_READABLE_CHARS + 1)}, {"text": "control\x01"},
            {"text": None}, {"saved_at": True}, {"saved_at": -1}, {"saved_at": float("inf")},
            {"saved_at": 253402300800}, {"saved_at": float("nan")}, {"extra": "unexpected"},
        ]
        for data in forged:
            with self.subTest(fields=list(data)), self.assertRaises(ValueError):
                self.file.write_bytes(with_digest([header, json.dumps({**fields, **data}).encode()]))
                read_backup(self.file)
        for field, value in (("copies", 251), ("copies", True), ("version", 99), ("characters", -1),
                             ("characters", 12000001), ("format", "other"), ("characters", 1)):
            self.file.write_bytes(with_digest([json.dumps({**json.loads(header), field: value}).encode(), row]))
            with self.assertRaises(ValueError):
                read_backup(self.file)
        for data in (
            b"", b"PK\x03\x04", original + b"\n", original[:-10], original.replace(b"63", b"98", 1),
            with_digest([header, b"{}"]), with_digest([header, b"\xff"]),
            with_digest([header, b'{"title":"first",' + row[1:]]),
            with_digest([header, b"[" * 1600 + b"]" * 1600]), with_digest([header, b"x" * (MAX_LINE + 2)]),
        ):
            self.file.write_bytes(data)
            with self.assertRaises(ValueError):
                read_backup(self.file)
        self.file.write_bytes(original)
        with patch("octobrowse.page_archive.MAX_BYTES", 1), self.assertRaises(ValueError):
            read_backup(self.file)
        self.assertEqual(self.store.usage().copies, 1)
