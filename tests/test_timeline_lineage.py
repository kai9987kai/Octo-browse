"""Both historical input inventories must be independently recoverable from the local preview."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from research.cortex import evolution


class TimelineLineage(unittest.TestCase):
    def test_every_42_python_input_and_test_file_is_recoverable(self):
        step = evolution.step()
        self.assertEqual(step["base"], "e613b7e69ada838a673bcc2e53610017af14bef3")
        self.assertEqual(step["prior_tests"], 839)
        baseline = json.loads((evolution.TRAILS / "windows.json").read_bytes())["application_inputs"]
        locked = {n: h.lower() for n, h in baseline["application_input_sha256"].items()
                  if n.endswith(".py") and not n.startswith("examples/")}
        paths = evolution.python_inputs(evolution.ROOT)
        self.assertEqual(set(paths), locked.keys() | step["new_inputs"].keys())
        self.assertFalse(locked.keys() & step["new_inputs"].keys())
        self.assertTrue(step["updated"].keys() <= locked.keys())
        for name, path in paths.items():
            data = path.read_bytes()
            if name in step["new_inputs"]:
                self.assertEqual(evolution.digest(data), step["new_inputs"][name])
            else:
                if name in step["updated"]:
                    data = evolution.original(data, step["updated"][name])
                lf = data.replace(b"\r\n", b"\n")
                self.assertIn(locked[name], {hashlib.sha256(s).hexdigest() for s in (lf, lf.replace(b"\n", b"\r\n"))})
        legacy = json.loads((evolution.PROOF / "tests.json").read_bytes())["files_lf"]
        combined = legacy | evolution.historical()["new_test_files"]
        self.assertEqual(len(combined), 106)
        self.assertFalse(combined.keys() & step["new_test_files"].keys())
        current = {n: evolution.digest(p.read_bytes()) for n, p in evolution.files(evolution.ROOT, "tests").items()}
        self.assertEqual(current, combined | step["new_test_files"])

    def test_reject_intermediate_digest_and_overlapping_additions(self):
        first = evolution.historical()
        second = evolution.step()
        for name in ("main.py", "octobrowse_ui/trail_exchange.py"):
            damaged = deepcopy(second)
            damaged["updated"][name]["previous_lf"] = "0" * 64
            with self.assertRaises(ValueError):
                evolution.compose(first, damaged)
        for group in ("new_inputs", "new_test_files"):
            damaged = deepcopy(second)
            damaged[group].update(first[group])
            with self.assertRaises(ValueError):
                evolution.compose(first, damaged)
        with self.assertRaises(ValueError):
            evolution.compose(first, second | {"prior_tests": 838})

    def test_release_step_cannot_be_relabelled_or_replaced(self):
        info = evolution.step()
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory).resolve() / "trial.json"
            for change in ({"version": "4.2"}, {"base": "other"}, {"prior_tests": 839.0}, {"added_tests": True}):
                file.write_text(json.dumps(info | change), encoding="utf-8")
                with patch.object(evolution, "DELTA", file), self.assertRaises(ValueError):
                    evolution.step()
            with patch.object(evolution, "PREVIOUS", file), self.assertRaises(ValueError):
                evolution.historical()
            file.write_text("[]", encoding="utf-8")
            with patch.object(evolution, "DELTA", file), self.assertRaises(ValueError):
                evolution.read()
