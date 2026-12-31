"""Reproduce each published input without using a release checkout or executing a patch."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from research.cortex import evolution as e

REFERENCE = "30fb06c5616f21e774218cd444bdce6aa32583f7"
BUILD = "1e24434a0f4ee876337e6355d297f08a6d9b45674b0dfa0080dbaea1b5482186"


class NumberLineage(unittest.TestCase):
    def test_every_43_python_input_is_recoverable(self):
        step = e.numbers()
        self.assertEqual((step["base"], step["version"], step["prior_tests"]), (REFERENCE, "4.4", 925))
        previous = (e.DELTA.parent / "windows.json").read_bytes()
        self.assertEqual(e.digest(previous), BUILD)
        manifest = json.loads(previous)["application_inputs"]["application_input_sha256"]
        locked = {n: h.lower() for n, h in manifest.items() if n.endswith(".py") and not n.startswith("examples/")}
        self.assertEqual(len(locked), 136)
        current = e.python_inputs(e.ROOT)
        self.assertEqual(set(current), locked.keys() | step["new_inputs"].keys())
        self.assertFalse(locked.keys() & step["new_inputs"].keys())
        self.assertLessEqual(step["updated"].keys(), locked.keys())
        for name, path in current.items():
            data = path.read_bytes()
            if name in locked:
                if name in step["updated"]:
                    data = e.original(data, step["updated"][name])
                lf = data.replace(b"\r\n", b"\n")
                crlf = hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest()
                self.assertIn(locked[name], {e.digest(lf), crlf}, name)
            else:
                self.assertEqual(e.digest(data), step["new_inputs"][name], name)

    def test_all_122_test_files_unchanged_no_removed_or_disabled_tests(self):
        legacy = json.loads((e.PROOF / "tests.json").read_bytes())["files_lf"]
        prior = legacy | e.historical()["new_test_files"] | e.timeline()["new_test_files"]
        self.assertEqual(len(prior), 122)
        step = e.numbers()
        self.assertFalse(prior.keys() & step["new_test_files"].keys())
        actual = {n: e.digest(p.read_bytes()) for n, p in e.files(e.ROOT, "tests").items()}
        self.assertEqual(prior | step["new_test_files"], actual)
        tests = e.tests(e.ROOT)
        self.assertEqual(sum("tests/" + name.split(":")[0] in prior for name in tests), 925)
        self.assertEqual(len(tests), 925 + step["added_tests"])

    def test_three_step_replay_checks_every_intermediate_digest(self):
        chain = e.read()["updated"]["main.py"]
        data = (e.ROOT / "main.py").read_bytes()
        self.assertEqual(len(chain["steps"]), 3)
        for i in range(3):
            bad = deepcopy(chain)
            bad["steps"][i]["previous_lf"] = "0" * 64
            with self.assertRaises(ValueError):
                e.original(data, bad)
        for bad in ({"steps": chain["steps"] * 2}, {"steps": ()}, {"previous_lf": "f" * 64}):
            with self.assertRaises(ValueError):
                e.original(data, chain | bad)
        for name in ("main.py", "octobrowse/phrase_timeline.py", "octobrowse_ui/workspace_open.py"):
            bad_step = deepcopy(e.numbers())
            bad_step["updated"][name]["previous_lf"] = "0" * 64
            with self.assertRaises(ValueError):
                e.compose(e.timeline(), bad_step)

    def test_cannot_substitute_a_different_release(self):
        info = e.numbers()
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory).resolve() / "inventory.json"
            for invalid in ({"base": e.RELEASE}, {"version": "4.3"}, {"prior_tests": 925.0}, {"added_tests": False}):
                file.write_text(json.dumps(info | invalid), encoding="utf-8")
                with patch.object(e, "CURRENT", file), self.assertRaises(ValueError):
                    e.numbers()
            with patch.object(e, "DELTA", file), self.assertRaises(ValueError):
                e.timeline()
        with self.assertRaises(ValueError):
            e.inventory(e.ROOT)
