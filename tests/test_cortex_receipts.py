"""Keep shipped teaching material, research receipts and displayed results in agreement."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import QRect

import main
from octobrowse.cortex.tutorial import REPORT_A, REPORT_B
from octobrowse_ui.cortex.benchmarks import MEASUREMENTS, PANELS
from octobrowse_ui.cortex.demo import article, start
from research.cortex.reproduce import ARCHIVED, PARTS, check, compare


class ReceiptTests(unittest.TestCase):
    def test_displayed_panels_and_replay_match_frozen_results(self):
        reports, details = check(ARCHIVED)
        replay = json.loads((ARCHIVED.parent / "replay.json").read_bytes())
        self.assertEqual(details, replay["first"])
        self.assertTrue(replay["equal_non_timing_fields"])
        self.assertEqual(details["citations"], 355976)
        self.assertEqual(details["decisions"], 53992)
        self.assertFalse(reports["study"]["all_effect_gates"])
        mismatches = 0
        for name, _, scores, _ in PANELS:
            raw = reports[name.lower().replace(" ", "-").replace("synthetic", "field")]
            values = raw["ranking"]["mean"]
            self.assertEqual(tuple(round(values[k]["ndcg10"] * 1000) for k in ("B0", "B1", "C0")), scores)
            self.assertEqual(raw["citation_failures"], 0)
            self.assertEqual(raw["parity"]["native_packed_different"], 0)
            mismatches += raw["parity"]["float_packed_different"]
        self.assertEqual(mismatches, 118)
        self.assertIn(f"{mismatches} times", MEASUREMENTS)
        self.assertEqual(reports["disagreements"]["any"]["fp"], 2)
        resource = json.loads((ARCHIVED.parent / "resources.json").read_bytes())
        for group in ("nominal", "maximum_length"):
            for stage in ("native_with_features", "complete_pico_or_fallback"):
                self.assertIn(f"{resource[group]['runs'][stage]['p95_ms']:.1f}", MEASUREMENTS)

    def test_receipts_reject_missing_files_altered_metrics_and_wrong_lock(self):
        self.assertTrue(compare(ARCHIVED, ARCHIVED)["equal_non_timing_fields"])
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            with self.assertRaises(ValueError):
                check(folder)
            for part in (*PARTS, "study"):
                (folder / f"{part}.json").write_bytes((ARCHIVED / f"{part}.json").read_bytes())
            document = folder / "study.json"
            data = json.loads(document.read_bytes())
            data["panels"]["field-confirmation"]["mean_ndcg10"]["C0"] = 1
            document.write_text(json.dumps(data), encoding="ascii")
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                check(folder)
            data["lock"] = "0" * 64
            document.write_text(json.dumps(data), encoding="ascii")
            with self.assertRaisesRegex(ValueError, "mismatch"):
                check(folder)

    def test_harbor_article_has_no_active_controls_or_remote_dependencies(self):
        page = article()
        self.assertIn(REPORT_A, page)
        self.assertIn(REPORT_B, page)
        self.assertIn("default-src 'none'", page)
        self.assertEqual(re.findall(r"url\((.*?)\)", page.lower()), ["#sea", "#grid"])
        self.assertEqual(re.findall(r'href="(.*?)"', page.lower()), ["#coast"])
        for token in ("<script", "<form", "<input", "<iframe", "<img", "onclick", "@import", 'src="'):
            self.assertNotIn(token, page.lower())
        with patch.object(Path, "read_text", return_value="<html>"):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                article()

    def test_lesson_declines_normal_or_nonempty_store(self):
        browser = Mock(notes=[])
        browser.saved_pages.usage.return_value.copies = 0
        with self.assertRaisesRegex(ValueError, "temporary"):
            start(browser)
        with tempfile.TemporaryDirectory() as folder:
            browser.store = main.IsolatedSettingsStore(folder)
            (Path(folder) / "cortex-preferences-v1.json").write_bytes(b"untouched")
            with self.assertRaisesRegex(ValueError, "empty"):
                start(browser)
        browser.add_tab.assert_not_called()
        browser.open_cortex.assert_not_called()

    def test_explicit_launcher_is_temporary_and_handles_smoke_exit_codes(self):
        app, window = Mock(), Mock()
        app.exec.return_value = 0
        window.screen.return_value.availableGeometry.return_value = QRect(0, 0, 1440, 900)
        window.rect.return_value = QRect(0, 0, 1320, 830)
        for control, passed, status in (("--cortex-demo", False, 0), ("--cortex-smoke", True, 0),
                                        ("--cortex-smoke", False, 1)):
            with (
                patch.object(sys, "argv", ["OctoBrowse.exe", control]),
                patch("main.QApplication", return_value=app) as create,
                patch("main.OctoBrowse", return_value=window) as launch,
                patch("main.QStandardPaths.setTestModeEnabled"),
                patch("main.QCoreApplication.sendPostedEvents"),
                patch("main.resource_path", return_value=Path("__no_demo_icon__")),
                patch("main.SettingsStore.__init__", side_effect=AssertionError("regular profile")),
                patch("octobrowse_ui.cortex.demo.start") as seed,
                patch("octobrowse_ui.cortex.demo.DemoProbe", return_value=Mock(passed=passed)) as probe,
            ):
                self.assertEqual(main.main(), status)
                seed.assert_called_once_with(window)
                self.assertEqual(probe.called, control == "--cortex-smoke")
                create.assert_called_once_with(["OctoBrowse.exe"])
                store = launch.call_args.kwargs["settings_store"]
                self.assertIsInstance(store, main.IsolatedSettingsStore)
                self.assertFalse(store.directory.exists())
