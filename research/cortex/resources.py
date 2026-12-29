"""Measure local ranking after extraction, graph construction and the complete worker on x64.

Uses separate fictional timings-only documents. No evaluation labels or user files.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import platform
import statistics
import sysconfig
import time
import tracemalloc
from pathlib import Path

from octobrowse.cortex.features import original, prepare
from octobrowse.cortex.inference import diagnose, predict
from octobrowse.cortex.model import FILE_BYTES, INPUTS, OUTPUTS, ModelError
from octobrowse.cortex.pins import DLL_SHA256, DLL_SIZE, MODEL_SHA256
from octobrowse.cortex.ranking import Order, Request, analyze, build_graph, rerank
from octobrowse.cortex.sources import Document, Kind, Selection, collect

QUESTION = "How many shore birds did the inlet station count in spring?"
BASE = ("The inlet station survey counted {n} shore birds in spring. "
        "The count covers the {area}, including the east edge beyond the pier. "
        "The field team logged {visits} visits before the morning tide.")
AREAS = ("dune", "higher bank", "sandy ridge", "outer rock", "meadow", "mudflat", "creek mouth", "salt marsh")


def fixture(repeats=1):
    docs = []
    for i in range(8):
        lines = []
        for j in range(8):
            words = BASE.format(n=28 + i + j * 9, area=AREAS[j], visits=1 + i)
            lines.append((" ".join([words] * repeats))[:1600])
        docs.append(Document("timing", f"s{i}", Kind.EXAMPLE, i, f"Inlet field report {i}",
                             f"https://station{i}.example.test/survey", "\n".join(lines), 1780531200))
    return Selection("timing", tuple(docs))


def summarize(samples):
    values = sorted(samples)
    return {"n": len(samples), "median_ms": round(statistics.median(values), 4),
            "p95_ms": round(values[math.ceil(len(values) * 0.95) - 1], 4), "max_ms": round(max(values), 4),
            "samples_ms": [round(s, 4) for s in samples]}


def benchmark(N, repeats, native):
    selection = fixture(repeats)
    pool, clipped = collect(selection, QUESTION)
    assert len(pool) == 64 and not clipped
    ready = prepare(QUESTION, pool)

    def b0():
        return sorted(((original(QUESTION, p, i), p) for i, p in enumerate(pool, 1)), key=lambda pair: -pair[0])

    def b1():
        return tuple(sorted(prepare(QUESTION, pool), key=lambda row: -row.simple))

    def c0():
        rows = prepare(QUESTION, pool)
        return rerank(rows, predict(tuple(r.features for r in rows)).logits)[0]

    functions = {
        "original_only": b0, "simple_with_features": b1,
        "graph_only": lambda: build_graph(QUESTION, ready),
        "complete_original": lambda: analyze(Request(0, selection, QUESTION)),
        "complete_simple": lambda: analyze(Request(0, selection, QUESTION, Order.SIMPLE)),
        "complete_pico_or_fallback": lambda: analyze(Request(0, selection, QUESTION, Order.PICO)),
    }
    if native:
        functions["native_with_features"] = c0
        functions["native_only"] = lambda: predict(tuple(r.features for r in ready))
    samples = {k: [] for k in functions}
    names = list(functions)
    for i in range(N + 2):
        # Rotate method order. The first two passes warm imports and the OS file cache.
        for name in names:
            start = time.perf_counter_ns()
            functions[name]()
            if i >= 2:
                samples[name].append((time.perf_counter_ns() - start) / 1e6)
        names = names[1:] + names[:1]
    gc.collect()
    tracemalloc.start()
    result = analyze(Request(1, selection, QUESTION, Order.PICO))
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if native and not result.scores:
        raise ModelError("Unexpected runtime fallback while timing.")
    return {"passages": len(pool), "characters": sum(len(p.quote) for p in pool),
            "input_sha256": hashlib.sha256("\n".join(p.identifier for p in pool).encode()).hexdigest(),
            "traced_worker_bytes": current, "traced_worker_peak_bytes": peak, "backend": result.backend,
            "runs": {k: summarize(v) for k, v in samples.items()}}


def measure(n):
    import psutil

    process = psutil.Process()
    gc.collect()
    rss_before = process.memory_info().rss
    start = time.perf_counter()
    probe = diagnose()
    probe_ms = (time.perf_counter() - start) * 1000
    rss_probe = process.memory_info().rss
    first = analyze(Request(1, fixture(), QUESTION, Order.PICO))
    rss_result = process.memory_info().rss
    del first
    nominal = benchmark(n, 1, probe.verified)
    stress = benchmark(max(5, n // 4), 10, probe.verified)
    gc.collect()
    return {
        "os": platform.platform(), "python": platform.python_version(), "target": sysconfig.get_platform(),
        "architecture": os.environ.get("PROCESSOR_ARCHITEW6432", os.environ.get("PROCESSOR_ARCHITECTURE")),
        "model_bytes": FILE_BYTES, "model_sha256": MODEL_SHA256, "dll_bytes": DLL_SIZE if probe.verified else None,
        "dll_sha256": DLL_SHA256 if probe.verified else None, "backend": probe.backend,
        "c_work_struct_bytes": probe.work_bytes, "ffi_io_bytes_64": 64 * (INPUTS + OUTPUTS) * 4,
        "probe_cold_in_process_ms": round(probe_ms, 4), "golden_count": probe.count, "max_error": probe.max_error,
        "rss_bytes": {"after_imports": rss_before, "after_probe": rss_probe, "with_first_result": rss_result,
                      "after_both_with_gc": process.memory_info().rss,
                      "probe_delta": rss_probe - rss_before, "first_result_delta": rss_result - rss_before},
        "nominal": nominal, "maximum_length": stress,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=int, default=40, choices=range(4, 201), metavar="N")
    cli = parser.parse_args()
    report = measure(cli.samples)
    with cli.output.open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(report, indent=2) + "\n")
    for key in ("nominal", "maximum_length"):
        print(key, {k: v["p95_ms"] for k, v in report[key]["runs"].items()})
    print(report["backend"], report["rss_bytes"])
