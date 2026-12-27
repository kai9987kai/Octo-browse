"""Source distribution checks use tiny fixtures and never package a real profile."""

from __future__ import annotations

import hashlib
import io
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from octobrowse.version import __version__

BUILDER = Path(__file__).resolve().parents[1] / "packaging" / "build_source.py"


def library(entries):
    data = io.BytesIO()
    with ZipFile(data, "w") as z:
        for name, content in entries:
            z.writestr(name, content)
    return data.getvalue()


class RuntimeComparisonTests(unittest.TestCase):
    """Exercise inventory and byte checks without requiring PyInstaller in CI."""

    @classmethod
    def setUpClass(cls):
        cls.verify = staticmethod(runpy.run_path(str(BUILDER.with_name("verify_frozen.py")))["compare_runtime"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        internal = self.directory / "_internal"
        (internal / "pkg").mkdir(parents=True)
        (internal / "pkg" / "data.bin").write_bytes(b"0123")
        self.entries = [("first.pyc", b"one"), ("second.pyc", b"two")]
        (internal / "base_library.zip").write_bytes(library(self.entries))
        self.app = {"main": b"code"}
        self.single = {**self.app, "pkg\\data.bin": b"0123", "base_library.zip": library(reversed(self.entries))}

    def compare(self):
        def fake_archive(path):
            files = self.app if path.endswith("app.exe") else self.single
            return SimpleNamespace(
                toc={k: (0, len(v), len(v), 0, "s" if k == "main" else "b") for k, v in files.items()},
                extract=files.__getitem__,
            )

        readers = SimpleNamespace(CArchiveReader=fake_archive)
        with patch.dict(sys.modules, {"PyInstaller.archive.readers": readers}):
            return self.verify(self.directory / "app.exe", self.directory / "portable.exe")

    def test_reordered_python_library_matches_by_name_and_contents(self):
        result = self.compare()
        self.assertEqual(result["embedded_entries"], 1)
        self.assertEqual(result["internal_files"], 2)
        self.assertEqual(result["internal_bytes"], 4 + len(library(self.entries)))
        self.assertEqual(result["base_library_members"], 2)

    def test_missing_or_unexpected_runtime_files_are_rejected(self):
        self.single["extra.dll"] = b"unwanted"
        with self.assertRaisesRegex(ValueError, "inventories"):
            self.compare()
        del self.single["extra.dll"], self.single["pkg\\data.bin"]
        with self.assertRaisesRegex(ValueError, "inventories"):
            self.compare()

    def test_different_embedded_code_and_same_size_file_are_detected(self):
        self.single["main"] = b"xxxx"
        with self.assertRaisesRegex(ValueError, "Embedded archive entry"):
            self.compare()
        self.single["main"] = self.app["main"]
        self.single["pkg\\data.bin"] = b"0124"
        with self.assertRaisesRegex(ValueError, "Runtime file differs"):
            self.compare()

    def test_changed_or_incomplete_python_library_is_rejected(self):
        self.single["base_library.zip"] = library([self.entries[0], ("second.pyc", b"bad")])
        with self.assertRaisesRegex(ValueError, "Base library member"):
            self.compare()
        self.single["base_library.zip"] = library(self.entries[:1])
        with self.assertRaisesRegex(ValueError, "base_library.zip members"):
            self.compare()


class SourcePackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = runpy.run_path(str(BUILDER))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.archive = self.root / "output.zip"
        self.manifest = self.root / "report.json"
        self.source = self.root / "main.py"
        self.source.write_bytes(b"print('fixture')\n")
        self.readme = self.root / "README.md"
        self.readme.write_bytes("Read me — test".encode())
        self.files = {"main.py": self.source, "README.md": self.readme}
        self.hashes = {"main.py": hashlib.sha256(self.source.read_bytes()).hexdigest()}
        self.write_manifest()

    def write_manifest(self):
        self.manifest.write_text(json.dumps({
            "version": __version__, "application_inputs": {"application_input_sha256": self.hashes},
        }), encoding="utf-8")

    def test_archive_bytes_deterministic_across_mtime_and_enumeration_order(self):
        build = self.tools["build"]
        digest = build(self.files, self.archive, self.manifest)
        data = self.archive.read_bytes()
        self.readme.touch()
        self.assertEqual(build(dict(reversed(self.files.items())), self.archive), digest)
        self.assertEqual(data, self.archive.read_bytes())
        self.assertEqual(digest, hashlib.sha256(data).hexdigest().upper())
        self.assertEqual(self.tools["verify"](self.files, self.archive, self.manifest), digest)
        self.assertIn(digest, self.archive.with_suffix(".zip.sha256").read_text("ascii"))
        with ZipFile(self.archive) as archive:
            for name, path in self.files.items():
                self.assertEqual(archive.read(f"OctoBrowse-{__version__}/{name}"), path.read_bytes())
        self.archive.with_suffix(".zip.sha256").write_text("incorrect", encoding="ascii")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.tools["verify"](self.files, self.archive, self.manifest)
        self.readme.write_bytes(b"A change")
        with self.assertRaisesRegex(ValueError, "size"):
            self.tools["verify"](self.files, self.archive, self.manifest)
        self.assertEqual(self.archive.read_bytes(), data)

    def test_mismatched_or_incomplete_manifest_keeps_the_previous_zip(self):
        build = self.tools["build"]
        self.archive.write_bytes(b"previous")
        self.source.write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "differs"):
            build(self.files, self.archive, self.manifest)
        self.hashes.clear()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "input list"):
            build(self.files, self.archive, self.manifest)
        self.assertEqual(self.archive.read_bytes(), b"previous")

    def test_profile_build_and_relative_paths_rejected(self):
        check = self.tools["validate_path"]
        self.assertEqual(check(self.root, "main.py"), self.source)
        for name in (
            ".env", "docs/private.octopages", "docs/.octopages-temp", "docs/settings.json", "build/test.py",
            "tests/x.sqlite", "tests/__pycache__/data.py", "examples/credentials.json", "docs/.hidden.md",
        ):
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(b"test")
            with self.assertRaises(ValueError):
                check(self.root, name)
        for name in ("../main.py", "/main.py", "D:/main.py", "tests/../main.py", "docs\\..\\main.py"):
            with self.assertRaises(ValueError):
                check(self.root, name)
