"""Interleave the locked ranking benchmark on identical sources with and without the verified adapter.

Diagnostic follow-up to the initial independent timings. Fixed four AB/BA
pairs. Only the optional DLL differs between the two temporary source trees.
Uses eight fresh interpreters. Does not fit, score relevance or replace any run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from octobrowse.cortex.inference import FALLBACK, NATIVE, library_path
from octobrowse.cortex.pins import DLL_SHA256, DLL_SIZE, MODEL_SHA256
from .lock import ROOT, verify

ORDERS = (("native", "fallback"), ("fallback", "native")) * 2
CASES = ("nominal", "maximum_length")
MEASURES = ("original_only", "simple_with_features", "complete_simple", "complete_pico_or_fallback")
CHILD = (
    "import sys,json,pathlib; root=pathlib.Path.cwd(); sys.path.insert(0,str(root)); "
    "from research.cortex.resources import measure; from octobrowse.cortex.inference import library_path; "
    "assert library_path().is_relative_to(root); print(json.dumps(measure(40)))"
)


def content(file: Path) -> bytes:
    if file.resolve(strict=True) != file or not file.is_file():
        raise ValueError("Unexpected staging path.")
    return file.read_bytes()


def stage(folder: Path) -> str:
    dll = library_path()
    if dll.stat().st_size != DLL_SIZE or hashlib.sha256(content(dll)).hexdigest() != DLL_SHA256:
        raise ValueError("Build the approved x64 adapter before running paired timings.")
    sources = list((ROOT / "octobrowse").rglob("*.py"))
    sources += [ROOT / p for p in ("research/__init__.py", "research/cortex/__init__.py",
                                    "research/cortex/resources.py", "octobrowse/cortex/data/browser.pico",
                                    "octobrowse/cortex/data/golden.json")]
    h = hashlib.sha256()
    for source in sorted(sources):
        key = source.relative_to(ROOT)
        data = content(source)
        h.update(key.as_posix().encode() + b"\0" + hashlib.sha256(data).digest())
        for name in ORDERS[0]:
            dest = folder / name / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                f.write(data)
            if content(dest) != data:
                raise ValueError("Different staged source.")
    target = folder / "native" / dll.relative_to(ROOT)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as f:
        f.write(content(dll))
    return h.hexdigest()


def summarize(pairs: list[dict]) -> dict:
    if len(pairs) != len(ORDERS):
        raise ValueError("Incomplete sequence.")
    reference = pairs[0]["native"]
    for pair, order in zip(pairs, ORDERS, strict=True):
        if tuple(pair["order"]) != order:
            raise ValueError("Wrong process order.")
        for key, backend in (("native", NATIVE), ("fallback", FALLBACK)):
            run = pair[key]
            if (run["model_sha256"] != MODEL_SHA256 or run["backend"] != backend
                    or run["dll_sha256"] != (DLL_SHA256 if key == "native" else None)
                    or any(run[k] != reference[k] for k in ("python", "os", "target", "architecture"))):
                raise ValueError("Unexpected runtime.")
            for case, count in zip(CASES, (40, 10), strict=True):
                t = run[case]
                if (t["input_sha256"] != reference[case]["input_sha256"] or t["passages"] != 64
                        or any(len(r["samples_ms"]) != count or r["n"] != count for r in t["runs"].values())):
                    raise ValueError("Timing workload changed.")
                for measured in t["runs"].values():
                    samples = sorted(measured["samples_ms"])
                    if (not all(math.isfinite(v) and v > 0 for v in samples)
                            or samples[math.ceil(count * 0.95) - 1] != measured["p95_ms"]
                            or samples[-1] != measured["max_ms"]
                            or abs(statistics.median(samples) - measured["median_ms"]) > 0.00011):
                        raise ValueError("Summary does not match the timing samples.")
                if ("native_with_features" in t["runs"]) != (key == "native"):
                    raise ValueError("Native measurement missing or unexpected.")
    by_case = {}
    for case in CASES:
        medians = {}
        for method in (*MEASURES, "native_with_features"):
            values = {}
            for mode in ORDERS[0]:
                if mode == "fallback" and method == "native_with_features":
                    continue
                samples = [p[mode][case]["runs"][method]["p95_ms"] for p in pairs]
                values[mode] = {
                    "p95_ms": samples,
                    "median_p95_ms": round(statistics.median(samples), 4),
                    "below_100_ms": sum(x < 100 for x in samples),
                }
            if "fallback" in values:
                delta = [a - b for a, b in zip(values["native"]["p95_ms"], values["fallback"]["p95_ms"], strict=True)]
                values["paired_median_native_minus_fallback_ms"] = round(statistics.median(delta), 4)
            medians[method] = values
        by_case[case] = medians
    return by_case


def benchmark() -> dict:
    lock = verify()
    if sys.flags.optimize:
        raise RuntimeError("Enable assertions.")
    pairs = []
    with tempfile.TemporaryDirectory(prefix="octo-runtimes-") as tmp:
        folder = Path(tmp).resolve(strict=True)
        fingerprint = stage(folder)
        for i, order in enumerate(ORDERS, 1):
            pair = {"order": list(order)}
            for mode in order:
                result = subprocess.run([sys.executable, "-I", "-B", "-c", CHILD], cwd=folder / mode,
                                        capture_output=True, timeout=240)
                if result.returncode:
                    raise RuntimeError(result.stderr[-1200:].decode("utf-8", "replace"))
                pair[mode] = json.loads(result.stdout)
                print("Pair", i, mode, pair[mode]["backend"], flush=True)
            pairs.append(pair)
    return {"lock": lock, "common_files_digest": fingerprint, "pairs": pairs, "summary": summarize(pairs)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    opts = parser.parse_args()
    if opts.output.exists():
        parser.error("Choose a new report path.")
    payload = benchmark()
    with opts.output.open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(payload, indent=2) + "\n")
