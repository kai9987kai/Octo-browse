"""Finish encrypted pairs safely under temporary Windows read locks."""

from __future__ import annotations

import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from octobrowse import trail_transfer as transfer
from tests.test_trail_transfer import selected


def denied(number=5):
    problem = PermissionError("Reader prevents the directory rename.")
    problem.winerror = number
    return problem


class PublishPair(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.stage = self.root / "pending" / "pair"
        self.target = self.root / "destination"
        self.stage.mkdir(parents=True)
        for name in (transfer.NOTES, transfer.PAGES):
            (self.stage / name).write_bytes(b"test file")

    def test_windows_reader_of_either_file_can_finish_before_the_pair_is_exposed(self):
        # On Windows this exercises a real deny-delete handle inside the pair.
        # POSIX allows that rename, so supply the corresponding error there.
        for i, filename in enumerate((transfer.NOTES, transfer.PAGES)):
            target = self.root / f"received{i}"
            with (self.stage / filename).open("rb") as reader, patch.object(transfer, "time") as timer:
                def release(delay, reader=reader, target=target):
                    self.assertFalse(target.exists())
                    self.assertTrue(self.stage.is_dir())
                    reader.close()

                rename = Path.rename

                def move(path, to, original=rename, reader=reader):
                    if os.name != "nt" and not reader.closed:
                        raise denied()
                    return original(path, to)

                timer.sleep.side_effect = release
                check = Mock()
                with patch.object(Path, "rename", move):
                    transfer._publish_pair(self.stage, target, check)
                timer.sleep.assert_called_once_with(.02)
                check.assert_called_once()
                self.assertEqual({p.name for p in target.iterdir()}, {transfer.NOTES, transfer.PAGES})
            target.rename(self.stage)

    def test_cancellation_during_wait_does_not_create_a_destination(self):
        with patch.object(transfer, "time"), patch.object(Path, "rename", side_effect=denied(32)) as rename:
            with self.assertRaises(InterruptedError):
                transfer._publish_pair(self.stage, self.target, Mock(side_effect=InterruptedError))
            self.assertEqual(rename.call_count, 1)
        self.assertFalse(self.target.exists())

    def test_rejects_an_arriving_destination_without_overwrite(self):
        def arrive(delay):
            self.target.mkdir()
            (self.target / "another copy").write_text("keep")

        with patch.object(transfer, "time") as timer, patch.object(Path, "rename", side_effect=denied(33)) as rename:
            timer.sleep.side_effect = arrive
            with self.assertRaises(FileExistsError):
                transfer._publish_pair(self.stage, self.target, None)
            self.assertEqual(rename.call_count, 1)
        self.assertEqual((self.target / "another copy").read_text(), "keep")
        self.assertEqual(len(list(self.target.iterdir())), 1)

    def test_changed_or_unexpected_staged_files_prevent_retry(self):
        with patch.object(transfer, "time") as timer, patch.object(Path, "rename", side_effect=denied()) as rename:
            timer.sleep.side_effect = lambda delay: (self.stage / transfer.NOTES).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "changed"):
                transfer._publish_pair(self.stage, self.target, None)
            (self.stage / "extra").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "changed"):
                transfer._publish_pair(self.stage, self.target, None)
            self.assertEqual(rename.call_count, 1)
        self.assertFalse(self.target.exists())

    def test_persistent_denial_is_bounded_and_unrelated_errors_do_not_retry(self):
        for error, calls in [(denied(), 6), (denied(19), 1), (PermissionError(), 1), (FileExistsError(), 1)]:
            with patch.object(transfer, "time") as timer, patch.object(Path, "rename", side_effect=error) as rename:
                with self.assertRaises(type(error)):
                    transfer._publish_pair(self.stage, self.target, None)
                self.assertEqual(rename.call_count, calls)
                self.assertLessEqual(sum(args[0][0] for args in timer.sleep.call_args_list), .56)
        self.assertFalse(self.target.exists())

    def test_encrypted_pair_round_trips_after_a_transient_denial_without_rewriting(self):
        pair = selected()
        password = secrets.token_hex(16)
        attempts = []
        rename = Path.rename

        def move(path, target):
            if path.name == "pair":
                attempts.append(tuple((path / f).read_bytes() for f in (transfer.NOTES, transfer.PAGES)))
                if len(attempts) == 1:
                    raise denied()
            return rename(path, target)

        with patch.object(Path, "rename", move):
            dest = transfer.write_pair(pair, self.root, password)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0], attempts[1])
        received = transfer.read_pair(dest / transfer.NOTES, dest / transfer.PAGES, password)
        self.assertEqual(received.library, pair.library)
        self.assertEqual([p.page for p in received.pages], [p.page for p in pair.pages])
        self.assertFalse(any(p.name.startswith(".octoresearch-") for p in self.root.iterdir()))
