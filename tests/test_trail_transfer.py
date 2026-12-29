"""4.2 selection, established file formats, source reads and additive restore boundaries."""

from __future__ import annotations

import secrets
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse import page_archive, research_archive
from octobrowse.boards import Board, ResearchBoards
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse.research import make_research_note
from octobrowse.research_archive import ResearchLibrary
from octobrowse.saved_pages import MAX_COPIES, SavedPage, SavedPages
from octobrowse.trail_lesson import DEPARTURE, NIGHT, RAMP, lesson
from octobrowse.trail_pack import coverage, plan
from octobrowse.trail_transfer import NOTES, PAGES, Pair, prepare, preview, read_pair, write_pair
from octobrowse.trail_wording import possible_edit
from octobrowse.trails import related_pages


def selected():
    library, pages = lesson()
    prepared = prepare(library.boards.current, library, pages)
    ids = {n["id"] for n in library.notes}
    return prepared.select(ids, set(plan(prepared.scan).selected))


def copies(store, pages):
    store.restore((), tuple(replace(p, id=0) for p in pages))


def cancelled():
    raise InterruptedError


class SourceBoundaries(unittest.TestCase):
    def setUp(self):
        self.library, self.pages = lesson()
        self.board = self.library.boards.current
        self.note = make_research_note("https://unrelated.example.test", "U", "secret", "")
        self.unrelated = SavedPage(7, 2000.0, ReadablePage("secret", "Secret", self.note["url"]))

    def test_only_selected_sources_are_read_once(self):
        with SavedPages() as store:
            copies(store, self.pages + (self.unrelated,))
            with patch.object(store, "get", wraps=store.get) as get:
                self.assertEqual(related_pages(store, self.board, self.library.notes), self.pages)
                self.assertEqual([c.args[0] for c in get.call_args_list], list(range(1, 7)))
            with self.assertRaises(InterruptedError):
                related_pages(store, self.board, self.library.notes, cancelled)
            self.assertEqual(related_pages(store, Board(), ()), ())

    def test_db_changes_are_never_treated_as_misses(self):
        with SavedPages() as store:
            copies(store, self.pages)
            with patch.object(store, "get", return_value=self.unrelated), self.assertRaises(ValueError):
                related_pages(store, self.board, self.library.notes)
            with patch.object(store, "revision_token", side_effect=[1, 2]), self.assertRaises(ValueError):
                related_pages(store, self.board, self.library.notes)
            with patch("octobrowse.trails.MAX_TOTAL_CHARS", 3), self.assertRaises(ValueError):
                related_pages(store, self.board, self.library.notes)

    def test_selected_cards_never_include_other_board_or_unrelated_sources(self):
        library = ResearchLibrary(self.library.notes + (self.note,), self.library.boards.create("Other"))
        bundle = prepare(self.board, library, self.pages + (self.unrelated,))
        self.assertEqual(bundle.notes, self.library.notes)
        self.assertEqual(bundle.scan.pages, self.pages)
        ids = {"night-0", "night-2"}
        self.assertEqual(bundle.focus(ids).related, (0, 1, 3, 5))
        x = bundle.select(ids, {0, 5})
        self.assertEqual(x.pages, (self.pages[0], self.pages[5]))
        self.assertEqual([c.role for c in x.library.boards.current.cards], ["Evidence", "Question"])
        self.assertEqual(len(x.library.boards.boards), 1)
        self.assertEqual([n["id"] for n in x.library.notes], ["night-0", "night-2"])
        for keys, positions in ((ids, {2}), (ids, set()), (set(), {0}), ({self.note["id"]}, {0}),
                                (ids, {False}), (ids, {-1}), (ids, {100})):
            with self.assertRaises(ValueError):
                bundle.select(keys, positions)
        with self.assertRaises(ValueError):
            prepare(Board("Other name"), library, ())
        with self.assertRaises(ValueError):
            prepare(self.board, replace(library, notes=()), ())
        with self.assertRaises(ValueError):
            preview(ResearchLibrary(), (), Pair(library, self.pages))
        with self.assertRaises(ValueError):
            preview(ResearchLibrary(), (), Pair(x.library, (self.unrelated,)))
        with self.assertRaises(ValueError):
            replace(bundle, board=Board()).select(ids, {0})

    def test_copy_selection_never_counts_an_unchecked_quote(self):
        prepared = prepare(self.board, self.library, self.pages)
        self.assertEqual(coverage(prepared.focus({"night-1"}), [5]).located, 1)
        self.assertEqual(coverage(prepared.focus({"night-0"}), [5]).located, 0)
        self.assertEqual(prepared.focus(set()).related, ())


class RestoreTests(unittest.TestCase):
    def test_conflicted_edit_and_same_name_keep_both_without_growing_on_repeat(self):
        pair = selected()
        previous = dict(pair.library.notes[0], body="Earlier work.")
        board = Board(pair.library.boards.current.name).add([previous["id"]])
        local = ResearchLibrary((previous,), ResearchBoards((board,)))
        change = preview(local, (), pair)
        self.assertEqual(len(change.research.conflicts), 1)
        self.assertEqual(change.after.notes[0], previous)
        self.assertEqual(change.after.boards.boards[0], board)
        self.assertEqual(change.new_notes, 6)
        self.assertEqual(change.additions, 2)
        self.assertFalse(change.incomplete)
        self.assertEqual(change.merged_coverage.located - change.local_coverage.located, 5)
        self.assertTrue(change.after.boards.boards[1].name.endswith("(2)"))
        with SavedPages() as store:
            receipt = change.restore_pages(store)
            again = preview(change.after, store.snapshot(), pair)
            self.assertTrue(again.identical)
            self.assertFalse(again.restore_pages(store).inserted)
            self.assertEqual(store.undo_restore(receipt), 2)
            with self.assertRaisesRegex(ValueError, "changed"):
                again.restore_pages(store)

    def test_current_copy_order_and_guarded_undo(self):
        pair = selected()
        with SavedPages() as store:
            current = store.save(ReadablePage("local newer", "Local", NIGHT), private=False)[0]
            change = preview(ResearchLibrary(), store.snapshot(), pair)
            receipt = change.restore_pages(store)
            self.assertEqual(store.latest(NIGHT), current)
            self.assertEqual(store.get(current.id), current)
            with self.assertRaises(ValueError):
                change.restore_pages(store)
            store.save(ReadablePage("another edit", "Local", NIGHT), private=False)
            with self.assertRaises(ValueError):
                store.undo_restore(receipt)
            self.assertEqual(len(store.snapshot()), 4)

    def test_capacity_and_cancellation(self):
        pair = selected()
        with self.assertRaises(InterruptedError):
            preview(ResearchLibrary(), (), pair, cancelled)
        same = tuple(replace(pair.pages[0], id=i + 1, saved_at=1.0) for i in range(MAX_COPIES))
        with self.assertRaisesRegex(ValueError, "full"):
            preview(ResearchLibrary(), same, pair)


class FileRoundTrip(unittest.TestCase):
    def test_new_pair_verifies_with_both_existing_readers_and_wrong_password(self):
        pair = selected()
        password = secrets.token_hex(16)
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp).resolve()
            dest = write_pair(pair, parent, password)
            self.assertEqual(set(dest.iterdir()), {dest / NOTES, dest / PAGES})
            for p in dest.iterdir():
                raw = p.read_bytes()
                for value in (DEPARTURE, NIGHT, password):
                    self.assertNotIn(value.encode(), raw)
            reopened = read_pair(dest / NOTES, dest / PAGES, password)
            self.assertEqual(reopened.library, pair.library)
            self.assertEqual(reopened.pages, tuple(replace(p, id=0) for p in pair.pages))
            self.assertEqual(research_archive.read_research(dest / NOTES, password), pair.library)
            self.assertEqual(page_archive.read_backup(dest / PAGES, password=password), reopened.pages)
            with self.assertRaises(ValueError):
                read_pair(dest / NOTES, dest / PAGES, "wrong password")
            with self.assertRaises(InterruptedError):
                read_pair(dest / NOTES, dest / PAGES, password, check=cancelled)
            with self.assertRaises(ValueError):
                read_pair(dest / PAGES, dest / NOTES, password)
            with SavedPages() as store:
                copies(store, reopened.pages)
                plain = parent / "plain.octopages"
                page_archive.write_backup(store, plain)
                self.assertEqual(read_pair(dest / NOTES, plain, password), reopened)

    def test_two_passwords_and_no_boards(self):
        pair = selected()
        with tempfile.TemporaryDirectory() as tmp:
            n, p = Path(tmp).resolve() / NOTES, Path(tmp).resolve() / PAGES
            n.touch()
            p.touch()
            with patch.object(research_archive, "read_research", return_value=pair.library), patch.object(
                page_archive, "read_backup", return_value=pair.pages,
            ) as reader:
                self.assertEqual(read_pair(n, p, "first", "second"), pair)
                self.assertEqual(reader.call_args.kwargs["password"], "second")
            with patch.object(research_archive, "read_research", return_value=ResearchLibrary()):
                with self.assertRaisesRegex(ValueError, "No board"):
                    read_pair(n, p, "first")

    def test_interrupted_pair_leaves_no_half_folder_and_never_replaces(self):
        password = secrets.token_hex(16)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            old = root / "OctoBrowse Transfer taken"
            old.mkdir()
            (old / "old").write_text("unchanged")
            with patch("octobrowse.trail_transfer.secrets.token_hex", return_value="taken"), self.assertRaises(OSError):
                write_pair(selected(), root, password)
            with self.assertRaises(InterruptedError):
                write_pair(selected(), root, password, cancelled)
            with self.assertRaises(ValueError):
                write_pair(selected(), old / "old", password)
            with patch.object(research_archive, "write_research", side_effect=OSError("interrupted")):
                with self.assertRaisesRegex(OSError, "interrupted"):
                    write_pair(selected(), root, password)
            self.assertEqual(list(root.iterdir()), [old])
            self.assertEqual((old / "old").read_text(), "unchanged")


class WordingTests(unittest.TestCase):
    def test_unique_changed_time_is_a_literal_slice(self):
        _, pages = lesson()
        text = "🚲 \n\n" + pages[-1].page.text
        hint = possible_edit(DEPARTURE, text)
        self.assertEqual(text[hint.start:hint.end], hint.text)
        self.assertTrue(hint.different_numbers)
        self.assertEqual(hint.text, DEPARTURE.replace("23:40", "23:15"))
        self.assertFalse(possible_edit(RAMP, RAMP.replace("entrance", "door")).different_numbers)

    def test_abstains_on_repetition_weak_short_and_oversized_context(self):
        other = DEPARTURE.replace("23:40", "23:15")
        for text in (other + " " + other, DEPARTURE, DEPARTURE.upper(), "unrelated", "", "A" * MAX_READABLE_CHARS + "A",
                     "gap. " * 3100 + other, (other + "\n\n") * 60):
            self.assertIsNone(possible_edit(DEPARTURE, text))
        for quote in ("Too short", "so " * 6, "X" * 1001):
            self.assertIsNone(possible_edit(quote, other))
        with self.assertRaises(InterruptedError):
            possible_edit(DEPARTURE, other, check=cancelled)
