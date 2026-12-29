"""Measure the extra two-question worker after the original result is already available."""

from __future__ import annotations

import argparse
import gc
import platform
import statistics
import tracemalloc
from pathlib import Path

from octobrowse.cortex.budget import Budget
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex_pair import PairRequest, plan_pair
from octobrowse.cortex_serving import analyze
from .reprints import store
from .resources import QUESTION, summarize
from .serving_cost import TRIALS, WORKLOADS, measured, workload
from .two_questions import lock

QUERY = QUESTION + " || Which edge did the field team visit before the morning tide?"


def run(name: str) -> dict:
    data = workload(name)
    first = analyze(Request(91, data, QUERY, Order.SIMPLE))
    if len(first.ranked) != 64:
        raise ValueError("Unexpected timing candidate count.")
    request = PairRequest(91, first)
    expected = plan_pair(request)
    times = []
    for _ in range(TRIALS):
        elapsed, plan = measured(plan_pair, request, Budget.start().check)
        if plan != expected:
            raise ValueError("Split results changed during timing.")
        times.append(elapsed)
    gc.collect()
    tracemalloc.start()
    try:
        retained = plan_pair(request, Budget.start().check)
        now, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if retained != expected:
        raise ValueError("Split results changed during allocation tracing.")
    return {"passages": len(first.ranked), "characters": sum(len(r.part.quote) for r in first.ranked),
            "offers": [len(expected.a), len(expected.b)], "extra_ms": summarize(times),
            "mean_of_both_passes_ms": round(statistics.mean(times), 4),
            "traced_bytes_after": now, "peak_traced_bytes": peak}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    receipt = {"lock": lock(), "python": platform.python_version(), "machine": platform.machine(),
               "scope": "Additional local plan after initial analysis, two rankings, no UI, no I/O.",
               "trials": TRIALS, "query": QUERY, "workloads": {}}
    for name in WORKLOADS:
        row = run(name)
        receipt["workloads"][name] = row
        print(name, row["characters"], "median ms", row["extra_ms"]["median_ms"],
              "p95 ms", row["extra_ms"]["p95_ms"], "peak traced bytes", row["peak_traced_bytes"], flush=True)
    store(args.output, receipt)
