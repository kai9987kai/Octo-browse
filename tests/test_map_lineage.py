"""Verify the complete 4.4 source boundary and every reverse step through the 4.1 release."""

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from research.cortex import evolution as e

RELEASE = "a1e8366e4abc8c21ad9f997d15996b29b6a00011"
INPUTS = "b0a9ccfb88e1c83172d77c040e13d0effe823944cda0b58e2fa9b09f70064b9d"
BUILD = "533ee3a4fb25cfbe358b7fd83ec36dabb798300008ffc0b2d46d612e7e7802c5"


class InputLineageTests(unittest.TestCase):
    def test_all_44_python_inputs_recoverable(self):
        step = e.maps()
        self.assertEqual((step["base"], step["version"], step["prior_tests"]), (RELEASE, "4.5", 1015))
        self.assertEqual(e.digest(e.CURRENT.read_bytes()), INPUTS)
        report = (e.CURRENT.parent / "windows.json").read_bytes()
        self.assertEqual(e.digest(report), BUILD)
        hashes = json.loads(report)["application_inputs"]["application_input_sha256"]
        locked = {k: v.lower() for k, v in hashes.items() if k.endswith(".py") and not k.startswith("examples/")}
        self.assertEqual(len(locked), 155)
        current = e.python_inputs(e.ROOT)
        self.assertEqual(current.keys(), locked.keys() | step["new_inputs"].keys())
        self.assertFalse(locked.keys() & step["new_inputs"].keys())
        self.assertLessEqual(step["updated"].keys(), locked.keys())
        for name, path in current.items():
            data = path.read_bytes()
            if name not in locked:
                self.assertEqual(e.digest(data), step["new_inputs"][name], name)
                continue
            if name in step["updated"]:
                data = e.original(data, step["updated"][name])
            lf = data.replace(b"\r\n", b"\n")
            crlf = hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest()
            self.assertIn(locked[name], {e.digest(lf), crlf}, name)

    def test_every_prior_test_file_unchanged_and_no_disabled_tests(self):
        legacy = json.loads((e.PROOF / "tests.json").read_bytes())["files_lf"]
        for release in (e.historical(), e.timeline(), e.numbers_release()):
            self.assertFalse(legacy.keys() & release["new_test_files"].keys())
            legacy.update(release["new_test_files"])
        self.assertEqual(len(legacy), 135)
        delta = e.maps()
        self.assertFalse(legacy.keys() & delta["new_test_files"].keys())
        current = {n: e.digest(p.read_bytes()) for n, p in e.files(e.ROOT, "tests").items()}
        self.assertEqual(current, legacy | delta["new_test_files"])
        cases = e.tests(e.ROOT)
        self.assertEqual(sum("tests/" + test.split(":")[0] in legacy for test in cases), 1015)
        self.assertEqual(len(cases), 1015 + delta["added_tests"])

    def test_four_individually_verified_edits_and_the_compatibility_reader(self):
        self.assertEqual(e.numbers_release()["added_tests"], 90)
        self.assertEqual(e.numbers()["through"], "4.5")
        self.assertEqual(e.since_timeline()["version"], "4.5")
        self.assertEqual(e.read()["version"], "4.5")
        current = (e.ROOT / "main.py").read_bytes()
        chain = e.read()["updated"]["main.py"]
        first, older, oldest = chain["steps"]
        self.assertEqual(len(first["steps"]), 2)
        self.assertEqual(first["steps"][0], e.maps()["updated"]["main.py"])
        self.assertEqual(first["steps"][1], e.numbers_release()["updated"]["main.py"])
        self.assertEqual(older, e.timeline()["updated"]["main.py"])
        self.assertEqual(oldest, e.historical()["updated"]["main.py"])
        snapshots = [current]
        for record in (*first["steps"], older, oldest):
            snapshots.append(e.original(snapshots[-1], record))
        for i, accessor in enumerate((e.maps, e.since_timeline, e.step, e.read), 1):
            self.assertEqual(e.original(current, accessor()["updated"]["main.py"]), snapshots[i])
        for i in range(2):
            bad = deepcopy(chain)
            bad["steps"][0]["steps"][i]["previous_lf"] = "0" * 64
            with self.assertRaises(ValueError):
                e.original(current, bad)
        recursive = deepcopy(chain)
        recursive["steps"][0]["steps"][0]["steps"] = recursive["steps"]
        with self.assertRaises(ValueError):
            e.original(current, recursive)

    def test_refuse_relabelled_delta_or_unpinned_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "delta.json"
            for change in ({"base": e.BASE}, {"prior_tests": 1015.0}, {"version": "4.4"}, {"added_tests": False}):
                path.write_text(json.dumps(e.maps() | change))
                with patch.object(e, "MAPS", path), self.assertRaises(ValueError):
                    e.maps()
            path.write_text(json.dumps(e.numbers_release() | {"added_tests": 91}))
            with patch.object(e, "CURRENT", path), self.assertRaises(ValueError):
                e.numbers_release()
