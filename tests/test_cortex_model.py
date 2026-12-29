"""ABI, corruption, fallback and optional native conformance for the passage policy."""

from __future__ import annotations

import hashlib
import json
import math
import random
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from octobrowse.cortex import inference, model
from octobrowse.cortex.budget import MAX_CANDIDATES, MAX_MODEL, Budget, Cancelled
from octobrowse.cortex.inference import Prediction, diagnose, predict
from octobrowse.cortex.model import (
    FILE_BYTES, HIDDEN, INPUTS, LAYOUT, PREFIX, ModelError, Reference, check_input, installed, utility, validate,
)
from octobrowse.cortex.pins import DLL_SHA256, DLL_SIZE, GOLDEN_SHA256, MODEL_SHA256
from octobrowse.cortex.ranking import Order, Request, analyze, combined, rerank
from octobrowse.cortex.tutorial import QUESTION, tutorial
from research.cortex.fixtures import SPLITS, cases, manifest

ZERO = (0.0,) * INPUTS
ONE = (1.0,) * INPUTS


def resigned(blob: bytes, pos: int, replace: bytes) -> bytes:
    current = bytearray(blob[:-32])
    current[pos:pos + len(replace)] = replace
    return bytes(current) + hashlib.sha256(current).digest()


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        # A previous ranking test can leave a verified DLL resident. These
        # checks need to exercise admission of a new library on a cold cache.
        inference._adapter.cache_clear()
        self.addCleanup(inference._adapter.cache_clear)

    def test_unrecognized_same_length_adapter_never_loads(self):
        with tempfile.TemporaryDirectory() as name:
            file = Path(name).resolve() / "octo_pico.dll"
            file.write_bytes(b"MZ" + bytes(DLL_SIZE - 2))
            with (patch.object(inference, "library_path", return_value=file),
                  patch.object(inference.ctypes, "CDLL") as load):
                with self.assertRaises(ModelError):
                    predict((ZERO,))
                load.assert_not_called()

    def test_pinned_exact_layout_and_reference(self):
        raw = installed()
        self.assertEqual(len(raw), FILE_BYTES)
        self.assertEqual(len(raw), 3756)
        self.assertLessEqual(len(raw), MAX_MODEL)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), MODEL_SHA256)
        self.assertEqual(hashlib.sha256(raw[:-32]).digest(), raw[-32:])
        self.assertEqual(struct.unpack("<4sHH", raw[:8]), (b"PICO", 1, 0))
        reference = Reference.unpack(raw)
        golden = model.MODEL_FILE.with_name("golden.json").read_bytes()
        self.assertEqual(hashlib.sha256(golden).hexdigest(), GOLDEN_SHA256)
        vectors = json.loads(golden)
        self.assertEqual(len(vectors), 12)
        for vector in vectors:
            logits = reference.predict(tuple(vector["input"]))
            self.assertEqual(logits.index(max(logits)), vector["decision"])
            self.assertEqual(vector["decision"], vector["float_decision"])
            self.assertLess(max(abs(a - b) for a, b in zip(logits, vector["packed"], strict=True)), 1e-7)
            self.assertTrue(0 <= utility(logits) <= 1)

    def test_corrupt_or_oversized_artifact_never_reaches_backend(self):
        raw = installed()
        invalid = [b"", raw[:8], raw[:-32], raw + b"\0", raw[:-1] + bytes([raw[-1] ^ 1]), b"x" * (MAX_MODEL + 1)]
        for blob in invalid:
            with self.assertRaises(ModelError):
                validate(blob)
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "browser.pico"
            with patch.object(model, "MODEL_FILE", path), patch.object(inference, "_adapter") as loader:
                for blob in [None, *invalid, resigned(raw, len(PREFIX) + HIDDEN * INPUTS, b"\x11")]:
                    if blob is not None:
                        path.write_bytes(blob)
                    with self.assertRaises(ModelError):
                        predict((ZERO,))
                    self.assertFalse(diagnose().verified)
                loader.assert_not_called()

    def test_valid_checksum_does_not_allow_incompatible_schema(self):
        raw = installed()
        for pos, token in ((0, b"X"), (4, b"\x02"), (6, b"\x01"), (8, b"\xff\xff\xff\xff"),
                           (raw.index(b'"i8"'), b'"u8"'), (raw.index(b'"hidden":12'), b'"hidden":13'),
                           (raw.index(b"[36,55]"), b"[36,56]"), (raw.index(b'"offset":0'), b'"offset":9'),
                           (raw.index(b'"feature_sha256"'), b'"feature_sha257"')):
            with self.assertRaises(ModelError):
                validate(resigned(raw, pos, token))

    def test_nonfinite_scales_weights_and_state_rejected_even_when_rehashed(self):
        raw = installed()
        pos = len(PREFIX)
        for name, rows, cols, dtype in LAYOUT:
            if dtype == "i8":
                with self.assertRaises(ModelError):
                    validate(resigned(raw, pos, b"\x80"))
                if name in ("w_ih", "w_hh"):
                    with self.assertRaises(ModelError):
                        validate(resigned(raw, pos, b"\x01"))
                pos += rows * cols
                for bad in (0.0, -1.0, 2.0, math.inf, math.nan):
                    with self.assertRaises(ModelError):
                        validate(resigned(raw, pos, struct.pack("<e", bad)))
                pos += rows * 2
            else:
                for bad in (-100.0, math.inf, math.nan):
                    with self.assertRaises(ModelError):
                        validate(resigned(raw, pos, struct.pack("<f", bad)))
                pos += cols * 4
        self.assertEqual(pos, len(raw) - 32)

    def test_deterministic_mutation_corpus(self):
        rng = random.Random(4017)
        raw = installed()
        for _ in range(512):
            blob = bytearray(raw)
            blob[rng.randrange(len(blob))] ^= 1 << rng.randrange(8)
            with self.assertRaises(ModelError):
                validate(bytes(blob))
            with self.assertRaises(ModelError):
                validate(rng.randbytes(rng.randrange(MAX_MODEL + 1)))

    def test_reject_invalid_inputs_outputs_and_cancellation(self):
        for feature in (-0.1, 1.1, math.nan, math.inf, True, "x"):
            with self.assertRaises(ModelError):
                check_input((*ZERO[:-1], feature))
        for batch in ((), (ZERO,) * (MAX_CANDIDATES + 1), ((1.0,),)):
            with self.assertRaises(ModelError):
                predict(batch)
        for output in ((0.0,), (1.0, 2.0, 3.0, math.nan), (0.0, -1.0, 5000.0, 1.0)):
            with self.assertRaises(ModelError):
                utility(output)
        with self.assertRaises(Cancelled):
            predict((ZERO,), Budget.start(0).check)
        self.assertEqual(utility((0.0,) * 4), 0.5)

    def test_wrong_binary_unsupported_host_and_path_rejected(self):
        with patch.object(sys, "platform", "other"), self.assertRaises(ModelError):
            predict((ZERO,))
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "missing.dll"
            with patch.object(inference, "library_path", return_value=file):
                with self.assertRaises((ModelError, OSError)):
                    inference.checked_binary()
                file.write_bytes(b"MZ-bad")
                with self.assertRaises(ModelError):
                    inference.checked_binary()
        self.assertLessEqual(DLL_SIZE, inference.MAX_BINARY)
        self.assertEqual(len(DLL_SHA256), 64)


class InferenceTests(unittest.TestCase):
    def test_runtime_conformance_when_present_and_fallback_when_absent(self):
        result = diagnose()
        self.assertTrue(result.reference_ok)
        self.assertEqual(result.checksum, MODEL_SHA256)
        self.assertEqual(result.count, 12)
        if inference.library_path().exists() and sys.platform == "win32":
            self.assertTrue(result.verified, result)
            self.assertGreater(result.work_bytes, 0)
            self.assertLess(result.max_error, 1e-4)
            first = predict((ZERO, ONE, ZERO)).logits
            self.assertEqual(first[0], first[-1])
            self.assertEqual(first[1:], predict((ONE, ZERO)).logits)
        else:
            self.assertEqual(result.backend, inference.FALLBACK)
            self.assertFalse(result.verified)

    def test_broken_backend_abstains_without_losing_results(self):
        docs = tutorial("sample")
        expected = analyze(Request(3, docs, QUESTION, Order.SIMPLE))
        with patch.object(inference, "_adapter", side_effect=OSError("fixture")):
            result = analyze(Request(4, docs, QUESTION, Order.PICO))
            self.assertEqual(result.ranked, expected.ranked)
            self.assertEqual(result.original, expected.original)
            self.assertEqual(result.backend, inference.FALLBACK)
            self.assertFalse(result.scores)
            self.assertFalse(diagnose().verified)
        with patch.object(inference, "predict") as runner:
            result = analyze(Request(5, docs, "outer planet quasar", Order.PICO))
            self.assertIn("abstained", result.backend)
            self.assertTrue(result.insufficient)
            runner.assert_not_called()

    def test_rerank_same_candidates_and_explicit_explanation(self):
        docs = tutorial("sample")
        original = analyze(Request(3, docs, QUESTION))
        self.assertIn("Original score", original.explanation(original.ranked[0]))
        weights = Reference.unpack(installed())
        logits = tuple(weights.predict(r.features) for r in original.original)
        with patch.object(inference, "predict", return_value=Prediction(logits, 0)):
            result = analyze(Request(4, docs, QUESTION, Order.PICO))
            self.assertIn("PICO relevance", result.explanation(result.ranked[0]))
            self.assertEqual(set(original.original), set(result.ranked))
            self.assertEqual(result.original, original.original)
            self.assertEqual((result.ranked, result.scores), rerank(result.original, logits))
            for r in result.original:
                self.assertLessEqual(combined(r, 1), 1)
            with self.assertRaises(ModelError):
                rerank(result.original, logits[1:])

    def test_candidate_and_data_manifests_are_reproducible(self):
        path = Path(__file__).resolve().parents[1] / "research/cortex/fixtures.json"
        self.assertEqual(manifest(), json.loads(path.read_text(encoding="utf-8")))
        seen = set()
        for split, count in SPLITS.items():
            group = {c.family for c in cases(split)}
            self.assertEqual(len(group), count)
            self.assertFalse(seen.intersection(group))
            seen.update(group)
