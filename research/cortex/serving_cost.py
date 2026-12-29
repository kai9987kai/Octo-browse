"""Paired CPU timings for the desktop worker and the locked study code.

All observations are retained. Run on an otherwise idle test host. There is
no training, no new efficacy test and no page or profile access. Compare
four columns separately. Only the rank-only columns have a 100 ms target.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import platform
import statistics
import sys
import time
import tracemalloc
from dataclasses import replace
from pathlib import Path

from octobrowse import cortex_serving as serving
from octobrowse.cortex import ranking
from octobrowse.cortex.inference import NATIVE, diagnose, predict
from octobrowse.cortex.ranking import Order, Request, rerank
from octobrowse.cortex.sources import Selection, collect
from .lock import verify
from .resources import QUESTION, fixture, summarize
from .serving import MODULE, check

MODES = ("reference", "desktop")
IMPLEMENTATIONS = {"reference": ranking, "desktop": serving}
WORKLOADS = ("standard", "long", "mixed")
TRIALS = 40


def workload(name: str) -> Selection:
    if name == "standard":
        return fixture(1)
    if name == "long":
        return fixture(10)
    if name != "mixed":
        raise ValueError("Unknown fixture.")
    # Same lengths, with an apostrophe, accents, CJK and compatibility
    # characters in every passage. Exercise both tokenizer slow paths.
    data = fixture(10)
    source = "Māori 海岸 zählen café Ａ１ isn't O’Brien. "
    docs = []
    for document in data.documents:
        lines = [source + s[len(source):] for s in document.text.splitlines()]
        docs.append(replace(document, text="\n".join(lines)))
    return replace(data, documents=tuple(docs))


def measured(f, *args):
    start = time.perf_counter_ns()
    value = f(*args)
    return (time.perf_counter_ns() - start) / 1e6, value


def rank(engine, pool, native):
    rows = engine.prepare(QUESTION, pool)
    if native:
        return rerank(rows, predict(tuple(r.features for r in rows)).logits)
    return tuple(sorted(rows, key=lambda row: -row.simple))


def peak(engine, request):
    gc.collect()
    tracemalloc.start()
    try:
        result = engine.analyze(request)
        live, high = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return {"current": live, "peak": high, "rows": len(result.ranked)}


def paired(data: Selection, native: bool) -> dict:
    pool, clipped = collect(data, QUESTION)
    if len(pool) != 64 or clipped:
        raise ValueError("Unexpected timing pool.")
    request = Request(11, data, QUESTION, Order.PICO)
    methods = {
        "simple": lambda engine: rank(engine, pool, False),
        "worker_simple": lambda engine: engine.analyze(replace(request, order=Order.SIMPLE)),
        "worker_pico_or_fallback": lambda engine: engine.analyze(request),
    }
    if native:
        methods["pico"] = lambda engine: rank(engine, pool, True)
    times = {name: {mode: [] for mode in MODES} for name in methods}
    names = list(methods)
    for step in range(TRIALS + 2):
        for name in names:
            answers = {}
            order = MODES[::-1] if (step + list(methods).index(name)) % 2 else MODES
            for mode in order:
                ms, answers[mode] = measured(methods[name], IMPLEMENTATIONS[mode])
                if step >= 2:
                    times[name][mode].append(ms)
            if answers["reference"] != answers["desktop"]:
                raise ValueError("A matched pair gave different results.")
            if name == "worker_pico_or_fallback" and bool(answers["desktop"].scores) != native:
                raise ValueError("Unexpected backend.")
        names = names[1:] + names[:1]
    rows = {}
    for name, pair in times.items():
        delta = [d - r for d, r in zip(pair["desktop"], pair["reference"], strict=True)]
        rows[name] = {**{k: summarize(t) for k, t in pair.items()},
                      "median_delta_ms": round(statistics.median(delta), 4),
                      "faster_pairs": sum(d < 0 for d in delta)}
    return {"input_sha256": hashlib.sha256("\n".join(p.identifier for p in pool).encode()).hexdigest(),
            "passages": len(pool), "characters": sum(len(p.quote) for p in pool), "runs": rows,
            "traced_worker_bytes": {mode: peak(impl, request) for mode, impl in IMPLEMENTATIONS.items()}}


def experiment(require_native: bool) -> dict:
    check()
    probe = diagnose()
    native = probe.backend == NATIVE
    if require_native and not native:
        raise RuntimeError("Requested native inference was unavailable.")
    results = {}
    for name in WORKLOADS:
        entry = paired(workload(name), native)
        results[name] = entry
        for key, data in entry["runs"].items():
            print(name, key, "p95", data["reference"]["p95_ms"], data["desktop"]["p95_ms"],
                  "median paired delta", data["median_delta_ms"], flush=True)
    return {"lock": verify(), "module_sha256": hashlib.sha256(MODULE.read_text(encoding="utf-8").encode()).hexdigest(),
            "platform": platform.system(), "machine": platform.machine(), "python": platform.python_version(),
            "backend": probe.backend, "pairs_per_method": TRIALS, "warmup_pairs": 2, "workloads": results}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--require-native", action="store_true")
    opts = p.parse_args()
    if sys.flags.optimize or opts.output.exists():
        p.error("Use a fresh destination with assertions enabled.")
    receipt = experiment(opts.require_native)
    with opts.output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
