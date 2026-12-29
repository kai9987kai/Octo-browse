"""The current code and the historical 4.1 evidence must be independently checkable."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research.cortex import evolution


class SourceLineage(unittest.TestCase):
    def test_edits_are_reversible_in_memory_across_checkouts(self):
        for now, earlier in (
            ("a\nb\nc\nd\n", "a\nc\nx\nd\n"),
            ("new file", ""), ("", "prior\n"), ("new\r\n", "old\r\n"),
            ("before\nrepeat\nrepeat\n🚋", "before\nrepeat\n改\nend"),
        ):
            record = evolution.changes(now.encode(), earlier.encode())
            result = evolution.original(now.encode(), record)
            self.assertEqual(result, earlier.replace("\r\n", "\n").encode())
            self.assertEqual(evolution.digest(result), record["previous_lf"])

    def test_changed_old_new_or_malformed_reverse_edits_are_rejected(self):
        record = evolution.changes(b"active\n", b"earlier\n")
        with self.assertRaisesRegex(ValueError, "4.2"):
            evolution.original(b"changed\n", record)
        with self.assertRaisesRegex(ValueError, "4.1"):
            evolution.original(b"active\n", dict(record, reverse=[[0, 1, "invented"]]))
        for edits in ([[1, 2, ""]], [[-1, 0, ""]], [[0, 1, 1]], [[0, 1, ""], [0, 1, ""]],
                      [[False, 1, ""]], [[0, 1.0, ""]]):
            with self.assertRaisesRegex(ValueError, "Invalid"):
                evolution.original(b"active\n", dict(record, reverse=edits))

    def test_inventory_rejects_different_counts_and_excess_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "sample.json"
            info = dict(base=evolution.BASE, version="4.2", prior_tests=706, added_tests=1)
            with patch.object(evolution, "DELTA", path):
                path.write_text(json.dumps(info))
                self.assertEqual(evolution.read(), info)
                for change in (dict(version="4.1"), dict(base="unknown"), dict(prior_tests=705),
                               dict(added_tests=0), dict(added_tests=True), dict(added_tests=10001)):
                    path.write_text(json.dumps(info | change))
                    with self.assertRaises(ValueError):
                        evolution.read()
                path.write_bytes(b" " * (evolution.MAX_BYTES + 1))
                with self.assertRaises(ValueError):
                    evolution.read()

    def test_original_application_sha256_maps_still_match(self):
        original = json.loads((evolution.PROOF / "windows.json").read_bytes())
        locked = original["application_inputs"]["application_input_sha256"]
        info = evolution.read()
        self.assertTrue(info["new_inputs"])
        self.assertTrue(info["new_test_files"])
        for name, record in info["updated"].items():
            self.assertIn(name, locked)
            data = evolution.original((evolution.ROOT / name).read_bytes(), record)
            self.assertIn(locked[name].lower(), {
                hashlib.sha256(candidate).hexdigest() for candidate in (data, data.replace(b"\n", b"\r\n"))
            })
        self.assertTrue(set(info["new_inputs"]).isdisjoint(locked))
