"""File-level password protection, strict validation, and atomicity."""

import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse import protected_backup
from octobrowse.page_archive import read_backup, write_backup
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages

PASSPHRASE = "  Autumn in 東京 🌎 2026 "
PAGE = ReadablePage("Seabird survey in October.", "Field journal", "https://field.test/day-one")


class ProtectedArchiveTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = SavedPages(self.root / "book.sqlite")
        self.addCleanup(self.store.close)
        self.store.save(PAGE, private=False, now=5)
        self.store.save(replace(PAGE, text="New count!"), private=False, now=9)
        self.file = self.root / "東京.octopagesx"

    def test_protected_roundtrip_preserves_versions_and_requires_authentication(self):
        expected = self.store.snapshot()
        with patch("octobrowse.page_archive.os.replace", wraps=os.replace) as replace_file:
            self.assertEqual(write_backup(self.store, self.file, password=PASSPHRASE), 2)
            replace_file.assert_called_once()
        data = self.file.read_bytes()
        self.assertTrue(data.startswith(protected_backup.MAGIC))
        for text in (PAGE.title, PAGE.url, PAGE.text, PASSPHRASE, "sha256"):
            self.assertNotIn(text.encode(), data)
        self.assertEqual(
            read_backup(self.file, password=PASSPHRASE), tuple(replace(copy, id=0) for copy in expected)
        )
        with self.assertRaisesRegex(ValueError, "password"):
            read_backup(self.file)
        with patch("octobrowse.page_archive._object", side_effect=AssertionError("parsed unauthenticated input")):
            with self.assertRaisesRegex(ValueError, "password"):
                read_backup(self.file, password=PASSPHRASE.strip())
            for broken in (data[:-1], data[:-8] + bytes([data[-8] ^ 1]) + data[-7:], data + b"!"):
                with self.assertRaisesRegex(ValueError, "password"):
                    protected_backup.unlock(broken, PASSPHRASE)
        self.assertEqual(self.store.snapshot(), expected)

    def test_protection_cannot_silently_fall_back_to_plain_text(self):
        plain = self.root / "copies.octopages"
        write_backup(self.store, plain)
        original = plain.read_bytes()
        with self.assertRaises(ValueError):
            write_backup(self.store, plain, password=PASSPHRASE)
        self.assertEqual(plain.read_bytes(), original)
        self.file.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            read_backup(self.file, password=PASSPHRASE)
        with self.assertRaises(ValueError):
            write_backup(self.store, self.file)
        for password in ("", " " * 100, "short", "x" * 1025):
            with self.assertRaises(ValueError):
                write_backup(self.store, self.file, password=password)
        self.assertEqual(self.file.read_bytes(), original)
        self.assertFalse(list(self.root.glob(".octopages-*")))

    def test_fixed_format_and_size_checked_before_expensive_work(self):
        with patch("octobrowse.protected_backup._cipher", side_effect=AssertionError("unexpected key work")):
            for data in (b"", protected_backup.MAGIC, protected_backup.MAGIC + b"\xff" * 100):
                self.file.write_bytes(data)
                with self.assertRaisesRegex(ValueError, "unsupported"):
                    read_backup(self.file, password=PASSPHRASE)
            with patch("octobrowse.page_archive.MAX_BYTES", 1), self.assertRaisesRegex(ValueError, "64 MiB"):
                read_backup(self.file, password=PASSPHRASE)

    def test_distinct_files_and_inner_validation_even_for_authenticated_content(self):
        a, b = (protected_backup.seal(b"invalid\n", PASSPHRASE) for _ in range(2))
        self.assertNotEqual(a, b)
        self.assertNotEqual(a[11:27], b[11:27])
        self.assertNotEqual(a[27:39], b[27:39])
        self.file.write_bytes(a)
        with self.assertRaisesRegex(ValueError, "JSON"):
            read_backup(self.file, password=PASSPHRASE)

    def test_cancel_after_derivation_or_memory_failure_keeps_prior_backup(self):
        self.file.write_bytes(b"previous")
        calls = 0

        def cancel():
            nonlocal calls
            calls += 1
            if calls == 4:  # two records, then before and after key derivation
                raise InterruptedError()

        with self.assertRaises(InterruptedError):
            write_backup(self.store, self.file, password=PASSPHRASE, check=cancel)
        with patch("cryptography.hazmat.primitives.kdf.scrypt.Scrypt", side_effect=MemoryError), \
                self.assertRaises(ValueError):
            write_backup(self.store, self.file, password=PASSPHRASE)
        self.assertEqual(self.file.read_bytes(), b"previous")
        self.assertFalse(list(self.root.glob(".octopages-*")))

    def test_plain_backups_survive_an_unavailable_optional_backend(self):
        with patch.dict("sys.modules", {"cryptography.hazmat.primitives.ciphers.aead": None}):
            plain = self.root / "copies.octopages"
            write_backup(self.store, plain)
            self.assertEqual(len(read_backup(plain)), 2)
            with self.assertRaisesRegex(ValueError, "cryptography"):
                write_backup(self.store, self.file, password=PASSPHRASE)
            self.assertFalse(self.file.exists())

    def test_archive_support_is_lazy_about_encryption(self):
        script = (
            "import sys\n"
            "from octobrowse import page_archive\n"
            "assert 'cryptography.hazmat.primitives.ciphers.aead' not in sys.modules\n"
            "assert 'cryptography.hazmat.primitives.kdf.scrypt' not in sys.modules\n"
        )
        subprocess.run([sys.executable, "-c", script], check=True, cwd=Path(__file__).resolve().parents[1], timeout=30)
