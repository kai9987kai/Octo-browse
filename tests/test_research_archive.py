"""Research transfers keep references intact without replacing a local edit."""

import copy
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse import protected_backup as protection
from octobrowse.boards import MAX_BOARDS, MAX_NAME, Board, ResearchBoards
from octobrowse.evidence import capture_quote_anchor
from octobrowse.research import MAX_RESEARCH_NOTES, make_research_note
from octobrowse.research_archive import (
    MAX_LINE, SUFFIX, ResearchLibrary, _decode, _encode, plan_research, read_research, write_research,
)

SECRET = "A long field journal 🦉 2026"


def example():
    quote = "Étude du marais 鸟"
    anchor = capture_quote_anchor(f"Birds · {quote} · 水", quote)
    a = make_research_note("https://field.test/a", "Observation", quote, "My journal", "selection",
                           now=1, note_id="first", anchors=[anchor.to_dict()])
    b = make_research_note("https://field.test/b", "Next trip", "", "Check again", now=2, note_id="second")
    c = make_research_note("", "Unfiled", "", "Only in Notes", now=3, note_id="other")
    boards = ResearchBoards((
        Board("Shorebirds").add(["second", "first"]).classify("second", "Question"),
        Board("Ideas").add(["first"], "Idea"),
    ), 1)
    return ResearchLibrary((a, b, c), boards)


class ResearchArchiveTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / ("Research" + SUFFIX)
        self.library = example()

    def test_ciphertext_round_trip_with_private_fields_and_no_plaintext_fallback(self):
        self.assertEqual(write_research(self.library, self.file, SECRET), 3)
        self.assertEqual(read_research(self.file, SECRET), self.library)
        raw = self.file.read_bytes()
        self.assertTrue(raw.startswith(protection.RESEARCH_MAGIC))
        for sensitive in ("field.test", "My journal", "Shorebirds", "Observation", SECRET, "Only in Notes"):
            self.assertNotIn(sensitive.encode("utf-8"), raw)
        with patch("octobrowse.research_archive._decode", side_effect=AssertionError("parsed before verifying")):
            with self.assertRaisesRegex(ValueError, "password"):
                read_research(self.file, SECRET + "!")
            self.file.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "password"):
                read_research(self.file, SECRET)
            with self.assertRaisesRegex(ValueError, "unsupported"):
                protection.unlock(raw, SECRET)
            with self.assertRaisesRegex(ValueError, "Unknown"):
                protection.seal(b"ignored", SECRET, magic=b"wrong")

    def test_backup_checks_limits_and_cancelled_readback_never_overwrites(self):
        self.file.write_bytes(b"previous")
        with self.assertRaisesRegex(ValueError, "ending"):
            write_research(self.library, self.file.with_suffix(".octopagesx"), SECRET)
        with self.assertRaisesRegex(ValueError, "Create"):
            write_research(ResearchLibrary(), self.file, SECRET)
        with self.assertRaisesRegex(ValueError, "12"):
            write_research(self.library, self.file, "")
        with patch("octobrowse.research_archive.MAX_BYTES", 3):
            with self.assertRaisesRegex(ValueError, "size"):
                write_research(self.library, self.file, SECRET)
        with patch("octobrowse.research_archive.MAX_BYTES", -100):
            with self.assertRaisesRegex(ValueError, "256 MiB"):
                read_research(self.file, SECRET)
        with patch("octobrowse.research_archive.seal", return_value=b"ciphertext"):
            with patch("octobrowse.research_archive.read_research", return_value=ResearchLibrary()):
                with self.assertRaisesRegex(ValueError, "read-back"):
                    write_research(self.library, self.file, SECRET)

            def cancel():
                temporary = list(self.file.parent.glob(".octoresearch-*"))
                if temporary:
                    self.assertEqual(temporary[0].read_bytes(), b"ciphertext")
                    raise InterruptedError()

            with patch("octobrowse.research_archive.read_research", return_value=self.library):
                with self.assertRaises(InterruptedError):
                    write_research(self.library, self.file, SECRET, cancel)
        self.assertEqual(self.file.read_bytes(), b"previous")
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])

    def test_strict_canonical_schema_rejects_lossy_input_duplicate_fields_and_trailing_data(self):
        raw = _encode(self.library, None)
        self.assertEqual(_decode(raw, lambda: None), self.library)
        rows = raw.splitlines(keepends=True)
        for data in (
            b"", b"bad\n", b"[]\n", raw[:-1], raw + b"\n", b" " * 1025 + b"\n",
            rows[0] + b" " * MAX_LINE + b"\n", rows[0] + rows[1] * 3 + b"".join(rows[4:]),
            raw.replace(b'"version":1', b'"version":true'), raw.replace(b'"notes":3', b'"notes":501'),
            raw.replace(b'"boards":2', b'"boards":true'), raw.replace(b'"selected":1', b'"selected":2'),
            raw.replace(b'"role":"Idea"', b'"role":"execute"'), raw.replace(b'"id":"first"', b'"id":"?"', 1),
            raw.replace(b'"body":"My journal"', b'"body":"first","body":"My journal"'),
            raw.replace(b'"quote":', b'"other":{},"quote":'), raw.replace(b'"cards":[', b'"cards":[{},'),
            raw.replace(b'"created_at":1.0', b'"created_at":NaN'), raw.replace(b'Notes', b'\xff'),
            raw.replace(b'Check again', b""), raw.replace(b'Ideas', b'Shorebirds'),
            raw.replace(b'Observation', b'x' * 501), raw.replace(b'Observation', b'\\ud800'),
        ):
            with self.subTest(sample=data[:50]), self.assertRaises(ValueError):
                _decode(data, None)
        raw_note = json.loads(rows[1])
        other_url = dict(raw_note, url="file:///tmp/local")
        local = ResearchLibrary((other_url,))
        self.assertEqual(_decode(_encode(local, None), None), local)

    def test_empty_profile_gets_exact_order_active_board_and_shared_cards_once(self):
        plan = plan_research(ResearchLibrary(), self.library)
        self.assertEqual([group.name for group in plan.groups], ["Shorebirds", "Ideas", "Notes outside boards"])
        self.assertEqual(plan.merge({0, 1, 2}), self.library)
        only = plan.merge({1})
        self.assertEqual(only.notes, self.library.notes[:1])
        self.assertEqual(only.boards.current, self.library.boards.current)
        self.assertEqual(only.boards.selected, 0)
        self.assertEqual(plan.merge({2}), ResearchLibrary(self.library.notes[2:]))
        self.assertEqual(plan.merge({0, 1}).notes, self.library.notes[:2])
        rerun = plan_research(self.library, self.library)
        self.assertTrue(all(g.existing for g in rerun.groups))
        self.assertEqual(rerun.merge({0, 1, 2}), self.library)
        for invalid in (set(), {3}, {-1}):
            with self.assertRaisesRegex(ValueError, "Select"):
                plan.merge(invalid)

    def test_conflicting_identifier_and_occupied_names_keep_both_edits_and_repeat_cleanly(self):
        original = self.library.notes[0]
        local = ResearchLibrary(
            (dict(original, body="My newer text"),),
            ResearchBoards((Board("shorebirds"), Board("Ideas"), Board("Ideas (2)")), 1),
        )
        incoming = copy.deepcopy(self.library)
        plan = plan_research(local, incoming)
        after = plan.merge({0, 1, 2})
        self.assertEqual(after.notes[0]["body"], "My newer text")
        self.assertEqual(after.boards.current, local.boards.current)
        self.assertEqual([b.name for b in after.boards.boards[-2:]], ["Shorebirds (2)", "Ideas (3)"])
        restored_id = after.notes[1]["id"]
        self.assertEqual(plan.conflicts, {restored_id: local.notes[0]})
        self.assertEqual(after.notes[1], dict(original, id=restored_id))
        self.assertEqual(after.boards.boards[-2].cards[1].note_id, restored_id)
        self.assertEqual(after.boards.boards[-1].cards[0].note_id, restored_id)
        self.assertEqual(incoming, self.library)
        self.assertEqual(plan_research(after, incoming).merge({0, 1, 2}), after)
        edited = replace(after, notes=(after.notes[0], dict(after.notes[1], body="Edit again"), *after.notes[2:]))
        retry = plan_research(edited, incoming).merge({0, 1})
        self.assertEqual(len(retry.notes), 5)
        self.assertEqual(retry.notes[-1]["body"], "My journal")
        self.assertEqual(retry.notes[1]["body"], "Edit again")

    def test_capacity_and_renaming_cannot_evict_any_local_records(self):
        template = self.library.notes[0]
        full = ResearchLibrary(tuple(dict(template, id=str(i)) for i in range(MAX_RESEARCH_NOTES)))
        with self.assertRaisesRegex(ValueError, "500 note"):
            plan_research(full, self.library).merge({0})
        groups = ResearchLibrary((), ResearchBoards(tuple(Board(str(i)) for i in range(MAX_BOARDS))))
        plan = plan_research(groups, self.library)
        with self.assertRaisesRegex(ValueError, "32 board"):
            plan.merge({0, 1})
        self.assertEqual(plan.merge({2}).boards, groups.boards)
        loose = ResearchLibrary((template,))
        self.assertEqual(plan_research(groups, loose).merge({0, 1}).boards, groups.boards)
        title = "n" * MAX_NAME
        reserved = title[:-4] + " (2)"
        source = ResearchLibrary((template,), ResearchBoards((Board(title).add(["first"]), Board(reserved))))
        local = ResearchLibrary((), ResearchBoards((Board(title),)))
        after = plan_research(local, source).merge({0, 1})
        self.assertEqual([b.name for b in after.boards.boards], [title, title[:-4] + " (3)", reserved])
        self.assertEqual(plan_research(after, source).merge({0, 1}), after)
