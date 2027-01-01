"""Check the published 4.5 application bytes and all pre-4.6 tests without a Git checkout."""

import hashlib
import json
import runpy
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from research.cortex import evolution as e

RELEASE = "4c20eb2a3cd824f62c331165476f3602b427f661"
INPUTS = "4b2a345bdf073460d5319fbb5bf4ed9713ea4afa8ea94b1c397d77eec6901501"
BUILD = "2bf462b13adc3fc792a9e953702353173ea4ad7466319f2b8f3ae5011c7d8181"


class TableLineageTests(unittest.TestCase):
    def test_replay_every_45_application_input(self):
        delta = e.tables()
        self.assertEqual((delta["base"], delta["version"], delta["prior_tests"]), (RELEASE, "4.6", 1164))
        self.assertEqual(e.digest(e.MAPS.read_bytes()), INPUTS)
        report = (e.MAPS.parent / "windows.json").read_bytes()
        self.assertEqual(e.digest(report), BUILD)
        frozen = json.loads(report)["application_inputs"]["application_input_sha256"]
        old = {k: v.lower() for k, v in frozen.items() if k.endswith(".py") and not k.startswith("examples/")}
        self.assertEqual(len(old), 181)
        current = e.python_inputs(e.ROOT)
        self.assertEqual(set(current), old.keys() | delta["new_inputs"].keys())
        self.assertFalse(old.keys() & delta["new_inputs"].keys())
        self.assertEqual(set(delta["updated"]), {"main.py", "octobrowse/version.py"})
        for name, path in current.items():
            data = path.read_bytes()
            if name in delta["new_inputs"]:
                self.assertEqual(e.digest(data), delta["new_inputs"][name], name)
                continue
            if name in delta["updated"]:
                data = e.original(data, delta["updated"][name])
            lf = data.replace(b"\r\n", b"\n")
            crlf = hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest()
            self.assertIn(old[name], {e.digest(lf), crlf}, name)

    def test_all_published_test_files_and_cases_remain(self):
        old = json.loads((e.PROOF / "tests.json").read_bytes())["files_lf"]
        for release in (e.historical(), e.timeline(), e.numbers_release(), e.maps_release()):
            self.assertFalse(old.keys() & release["new_test_files"].keys())
            old.update(release["new_test_files"])
        self.assertEqual(len(old), 166)
        current = {n: e.digest(p.read_bytes()) for n, p in e.files(e.ROOT, "tests").items()}
        delta = e.tables()
        self.assertFalse(old.keys() & delta["new_test_files"].keys())
        self.assertEqual(current, old | delta["new_test_files"])
        cases = e.tests(e.ROOT)
        self.assertEqual(sum("tests/" + test.split(":")[0] in old for test in cases), 1164)
        self.assertEqual(len(cases), 1164 + delta["added_tests"])

    def test_each_edition_requires_its_own_intact_transition(self):
        for name, latest in e.tables()["updated"].items():
            data = (e.ROOT / name).read_bytes()
            previous = e.maps_release()["updated"][name]
            chain = e.maps()["updated"][name]
            self.assertEqual(chain["editions"], (latest, previous))
            self.assertEqual(e.original(data, chain), e.original(e.original(data, latest), previous))
            for i in range(2):
                for key in ("current_lf", "previous_lf"):
                    bad = deepcopy(chain)
                    bad["editions"][i][key] = "f" * 64
                    with self.assertRaises(ValueError):
                        e.original(data, bad)
            for pair in ([latest], [previous, latest], [chain, previous], [latest, previous, previous]):
                with self.assertRaises(ValueError):
                    e.original(data, chain | {"editions": pair})

    def test_refuse_relabelled_reference_or_non_integer_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve() / "delta.json"
            for change in ({"base": e.BASE}, {"version": "4.5"}, {"prior_tests": 1164.0}, {"added_tests": True}):
                path.write_text(json.dumps(e.tables() | change), encoding="utf-8")
                with patch.object(e, "TABLES", path), self.assertRaises(ValueError):
                    e.tables()
            with patch.object(e, "MAPS", path), self.assertRaises(ValueError):
                e.maps_release()

    def test_local_snapshots_never_belong_in_packages(self):
        profile = runpy.run_path(str(e.ROOT / "packaging/verify_frozen.py"))["profile_file"]
        validate = runpy.run_path(str(e.ROOT / "packaging/build_source.py"))["validate_path"]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "docs").mkdir()
            for name in ("docs/day.octotable", "docs/Harbor.OCTOTABLE", "docs/.octotable-pending"):
                self.assertTrue(profile(name))
                self.assertTrue(profile(name.replace("/", "\\")))
                (root / name).write_bytes(b"local")
                with self.assertRaises(ValueError):
                    validate(root, name)
        self.assertFalse(profile("octobrowse/tables.py"))
