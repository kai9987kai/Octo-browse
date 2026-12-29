"""Matched costs of two question checks and read-only rank comparison on original fixtures."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import platform
import statistics
import tracemalloc
from dataclasses import replace
from pathlib import Path

from octobrowse.cortex.budget import Budget
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex_pair import PairRequest, plan_pair as reference
from octobrowse.cortex_positions import Comparison, compare
from octobrowse.cortex_rescore import plan_pair
from octobrowse.cortex_serving import analyze
from .lock import ROOT
from .reprints import store
from .resources import summarize
from .serving_cost import TRIALS, WORKLOADS, measured, workload
from .two_cost import QUERY
from .two_questions import lock

PROTOCOL = "a2866124d06ab40fe8d7e76e52c7f0c740b3568beda98bcf53bd51ce845b36ea"
FILES = ("octobrowse/cortex_positions.py", "octobrowse/cortex_rescore.py",
         "research/cortex/review_checks.py", "research/cortex/review_cost.py", "docs/cortex/REVIEW_PROTOCOL.md")
CASES = (*WORKLOADS, "tied")
METHODS = ("reference", "shared", "analysis", "comparison")


def hashes() -> dict:
    result = {name: hashlib.sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for name in FILES}
    if result[FILES[-1]] != PROTOCOL:
        raise ValueError("The review protocol changed.")
    return result


def fixture(name: str):
    if name in WORKLOADS:
        return workload(name)
    if name != "tied":
        raise ValueError("Unknown workload.")
    selection = workload("long")
    # All quotes match and have identical simple scores. Original breaks
    # ties using the source title and URL, then stable order.
    line = selection.documents[0].text.splitlines()[0]
    docs = tuple(replace(d, text="\n".join([line] * 8), title="shore birds" if i % 2 else "field note")
                 for i, d in enumerate(selection.documents))
    return replace(selection, documents=docs)


def lesson(name: str):
    return analyze(Request(91, fixture(name), QUERY))


def trace(call, expected) -> int:
    gc.collect()
    tracemalloc.start()
    try:
        answer = call()
        _, high = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if answer != expected:
        raise ValueError("Results changed under tracing.")
    return high


def verdict(samples, peaks) -> dict:
    for method in METHODS:
        if not (len(samples[method]) == TRIALS and all(0 < x < math.inf for x in samples[method])
                and type(peaks[method]) is int and peaks[method] > 0):
            raise ValueError("Incomplete comparison samples.")
    data = {name: summarize(samples[name]) for name in METHODS}
    for before, after in (("reference", "shared"), ("analysis", "comparison")):
        differences = [b - a for a, b in zip(samples[before], samples[after], strict=True)]
        data[after]["paired_delta_ms"] = round(statistics.median(differences), 4)
        data[after]["faster"] = sum(d < 0 for d in differences)
    gate = (data["shared"]["paired_delta_ms"] <= -0.2 * data["reference"]["median_ms"]
            and data["shared"]["p95_ms"] < data["reference"]["p95_ms"]
            and peaks["shared"] <= 1.1 * peaks["reference"])
    return {"times": data, "peak_traced_bytes": peaks, "passes_cost_gate": gate}


def run(name: str) -> dict:
    result = lesson(name)
    pair = PairRequest(91, result)
    alt = replace(result.request, order=Order.SIMPLE)
    review = Comparison(result)
    calls = {"reference": lambda: reference(pair, Budget.start().check),
             "shared": lambda: plan_pair(pair, Budget.start().check),
             "analysis": lambda: analyze(alt, Budget.start().check),
             "comparison": lambda: compare(review, Budget.start().check)}
    samples: dict[str, list] = {name: [] for name in METHODS}
    for i in range(2 + TRIALS):
        answers = {}
        for method in METHODS[::-1] if i % 2 else METHODS:
            ms, answers[method] = measured(calls[method])
            if i >= 2:
                samples[method].append(round(ms, 4))
        order = answers["comparison"].cortex
        if (len(order) != 64 or answers["reference"] != answers["shared"]
                or tuple(answers["analysis"].ranked[k - 1] for k in order) != result.original):
            raise ValueError("Timed outputs differ.")
    peaks = {m: trace(calls[m], answers[m]) for m in METHODS}
    return {"characters": sum(len(r.part.quote) for r in result.original), "passages": len(result.original),
            "offers": [len(answers["reference"].a), len(answers["reference"].b)], **verdict(samples, peaks)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = {"protocol": PROTOCOL, "inputs_lf": hashes(), "two": lock(), "trials": TRIALS,
            "python": platform.python_version(), "machine": platform.machine(),
            "query": QUERY, "warmups": 2, "names_for_gate": WORKLOADS, "workloads": {}}
    for name in CASES:
        item = run(name)
        data["workloads"][name] = item
        print(name, item["passes_cost_gate"], [item["times"][m]["p95_ms"] for m in METHODS],
              item["peak_traced_bytes"], flush=True)
    store(args.output, data)
    print(json.dumps({"cost_gates": all(data["workloads"][k]["passes_cost_gate"] for k in WORKLOADS)}))
