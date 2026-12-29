"""Temporary storage must survive neither a late writer nor an unrelated busy cache."""

from __future__ import annotations

import errno
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from octobrowse import temporary


def sharing_violation() -> PermissionError:
    error = PermissionError(errno.EACCES, "Shared file")
    error.winerror = 32
    return error


class BusyTemporaryStorage(unittest.TestCase):
    def setUp(self):
        outer = tempfile.TemporaryDirectory()
        self.addCleanup(outer.cleanup)
        self.parent = Path(outer.name).resolve()
        with patch.object(tempfile, "gettempdir", return_value=str(self.parent)):
            self.profile = temporary.TemporaryProfile(interactive=True)
        self.root = self.profile.directory
        self.sibling = self.parent / "untouched"
        self.sibling.write_bytes(b"outside")
        self.note = self.root / "note"
        self.note.write_bytes(b"fictional text")
        self.clock = 0.0
        self.calls = 0

    def wait(self, seconds):
        self.clock += seconds

    def tearDown(self):
        self.assertEqual(self.sibling.read_bytes(), b"outside")

    def test_real_lock_codes_get_extra_time(self):
        for code in (32, 33, 145):
            err = sharing_violation()
            err.winerror = code
            self.assertTrue(temporary._busy(err))
        self.assertTrue(temporary._busy(OSError(errno.ENOTEMPTY, "Writing")))
        self.assertFalse(temporary._busy(PermissionError(errno.EACCES, "Permanently denied")))

    def test_released_during_extended_retry(self):
        remove = shutil.rmtree

        def delete(directory, *, ignore_errors=False):
            self.calls += 1
            self.assertEqual(directory, self.root)
            if self.clock >= 2.1:
                return remove(directory)
            if not ignore_errors:
                raise sharing_violation()
            self.note.unlink(missing_ok=True)

        with patch.object(temporary.time, "sleep", self.wait), patch.object(shutil, "rmtree", delete):
            self.assertTrue(self.profile.cleanup())
        self.assertFalse(self.root.exists())
        self.assertGreater(self.calls, 2)
        self.assertLess(self.clock, 3)

    def test_unreleased_lock_leaves_only_inaccessible_data_and_reports_failure(self):
        held = self.root / "cache"
        held.write_bytes(b"in use")

        def delete(directory, *, ignore_errors=False):
            if not ignore_errors:
                raise sharing_violation()
            self.note.unlink(missing_ok=True)

        with patch.object(temporary.time, "sleep", self.wait), patch.object(shutil, "rmtree", delete):
            self.assertFalse(self.profile.cleanup())
        self.assertEqual(list(self.root.iterdir()), [held])
        self.assertGreater(self.clock, 2.1)
        self.assertLess(self.clock, 6)
        self.assertTrue(self.profile.cleanup())

    def test_permanent_denial_does_not_use_extra_wait(self):
        def deny(directory, *, ignore_errors=False):
            if not ignore_errors:
                raise PermissionError(errno.EACCES, "Denied")
            self.note.unlink(missing_ok=True)

        with patch.object(temporary.time, "sleep", self.wait), patch.object(shutil, "rmtree", deny):
            self.assertFalse(self.profile.cleanup())
        self.assertLess(self.clock, 2)
        self.assertTrue(self.root.is_dir())
        self.assertFalse(self.note.exists())

    def test_extended_retry_rejects_another_directory_at_the_same_address(self):
        original = self.parent / "original"

        def replace(directory, *, ignore_errors=False):
            self.calls += 1
            if not ignore_errors:
                raise sharing_violation()
            if self.clock >= 2.1:
                directory.rename(original)
                directory.mkdir()
                self.note.write_bytes(b"other profile")

        with patch.object(temporary.time, "sleep", self.wait), patch.object(shutil, "rmtree", replace):
            self.assertFalse(self.profile.cleanup())
        self.assertEqual(self.note.read_bytes(), b"other profile")
        self.assertTrue(original.is_dir())
        self.assertFalse(os.path.samefile(original, self.root))

    def test_best_effort_does_not_assume_removal_when_status_is_unavailable(self):
        with patch.object(shutil, "rmtree"), patch.object(Path, "lstat", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                temporary._remove_available(self.root)
        self.assertTrue(self.note.exists())
