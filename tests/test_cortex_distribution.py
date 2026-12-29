"""Distribution guards and numeric conformance, without any training dependencies."""

from __future__ import annotations

import hashlib
import json
import math
import runpy
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from octobrowse.cortex.budget import Budget, Cancelled
from octobrowse.cortex.inspection import Trail, offers
from octobrowse.cortex.pins import DLL_SHA256, MODEL_SHA256
from octobrowse.cortex.ranking import Request, analyze
from octobrowse.cortex.tutorial import QUESTION, tutorial
from octobrowse_ui.cortex import advisor
from research.cortex.lock import verify
from research.cortex.selector import expected, read

ROOT = Path(__file__).resolve().parents[1]
FROZEN = runpy.run_path(str(ROOT / "packaging/verify_frozen.py"))
SOURCE = runpy.run_path(str(ROOT / "packaging/build_source.py"))


class DistributionTests(unittest.TestCase):
    def test_pinned_cortex_payload_without_backend_is_supported(self):
        with tempfile.TemporaryDirectory() as temp, patch("octobrowse.cortex.inference.library_path",
                                                          return_value=Path(temp) / "missing.dll"):
            receipt = FROZEN["cortex_inputs"]()
        self.assertEqual(receipt["lock"], verify())
        self.assertEqual(receipt["model_sha256"], MODEL_SHA256)
        self.assertIsNone(receipt["adapter_sha256"])
        self.assertEqual(receipt["selector_sha256"], advisor.SHA256)
        self.assertLessEqual(receipt["model_bytes"], 16384)

    def test_only_reviewed_cortex_files_in_desktop_inputs(self):
        modules, assets = FROZEN["project_inputs"]()
        self.assertIn("octobrowse_ui.cortex.advisor", modules)
        self.assertIn("octobrowse.cortex.feedback", modules)
        self.assertIn("octobrowse_ui.cortex.demo", modules)
        self.assertIn("octobrowse_ui.cortex.lab", modules)
        self.assertFalse(any(k.startswith("research.") for k in modules))
        self.assertEqual(set(FROZEN["CORTEX_ASSETS"]), SOURCE["RESEARCH_ASSETS"])
        for name in SOURCE["RESEARCH_ASSETS"]:
            self.assertEqual(SOURCE["validate_path"](ROOT, name), assets[name])
        for name in SOURCE["RESEARCH_FILES"]:
            self.assertTrue(SOURCE["validate_path"](ROOT, name).is_file())
        self.assertTrue(SOURCE["validate_path"](ROOT, ".gitattributes").is_file())

    def test_unreviewed_native_code_and_profile_files_cannot_enter_build(self):
        with self.assertRaises(ValueError):
            FROZEN["verify_adapter"](bytes(107520))
        self.assertEqual(len(DLL_SHA256), 64)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for name in ("docs/cortex-preferences-v1.json", "docs/OctoBrowse-Cortex-diagnostics-12.json",
                         "docs/train-v1.1.json", "dev-v1.1.json", "docs/.cortex-user", "x/cortex-preferences-v1.lock",
                         "research/cortex/weights/unknown.json", "native/cortex/upstream/extra.c",
                         "octobrowse/cortex/data/other.pico", "native/cortex/octo_pico.dll", "research/.github/x.py"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
                with self.assertRaises(ValueError, msg=name):
                    SOURCE["validate_path"](root, name)
                if name.startswith(("docs/", "x/", "dev-")):
                    self.assertTrue(FROZEN["profile_file"](name))


class AdvisorTests(unittest.TestCase):
    def setUp(self):
        self.result = analyze(Request(1, tutorial("fixture"), QUESTION))
        self.options = offers(self.result.graph, self.result.ranked, Trail())

    def test_all_four_lesson_decisions_use_only_the_frozen_signals(self):
        weights = read()
        self.assertEqual(advisor.coefficients(), weights)
        trail = Trail()
        for _ in range(4):
            choices = offers(self.result.graph, self.result.ranked, trail)
            task = advisor.Trial(1, choices)
            self.assertNotIn("harbor", repr(task))
            pick = advisor.choose(task)
            self.assertEqual(pick.offer, max(choices, key=lambda item: expected(item, weights)))
            trail = trail.visit(self.result.graph, pick.offer.index)
        self.assertEqual(len(set(trail.visited)), 4)

    def test_invalid_input_and_cancel_never_choose_a_passage(self):
        option = self.options[0]
        for invalid in ((), (option,) * 65, (replace(option, index=-1),), (replace(option, index=64),),
                        (replace(option, features=(math.inf,) * 26),), (replace(option, features=(1.0,) * 25),)):
            with self.assertRaises(ValueError):
                advisor.choose(advisor.Trial(1, invalid))
        stopped = Budget.start()
        stopped.stop.set()
        with self.assertRaises(Cancelled):
            advisor.choose(advisor.Trial(1, self.options), stopped.check)

    def test_guard_checks_schema_after_digest_and_refuses_unexpected_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp).resolve() / "trial.json"
            data = json.loads(advisor.PATH.read_bytes())
            with patch.object(advisor, "PATH", file):
                with self.assertRaises(OSError):
                    advisor.coefficients()
                file.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    advisor.coefficients()
                file.write_bytes(b"\x00" * 4096)
                with self.assertRaises(ValueError):
                    advisor.coefficients()
                for key, value in (("signals", []), ("version", 3), ("weights", [math.nan] * 26),
                                   ("weights", [0.0] * 25), ("weights", [33.0] * 26), ("weights", [False] * 26)):
                    raw = json.dumps({**data, key: value}).encode()
                    file.write_bytes(raw)
                    with patch.object(advisor, "SHA256", hashlib.sha256(raw).hexdigest()):
                        with self.assertRaisesRegex(ValueError, "Unsupported"):
                            advisor.coefficients()
