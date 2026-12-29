"""Check both additional inspection studies against the numeric traces, without downloading a corpus."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
from functools import lru_cache

from .lock import ROOT
from .reprint_desktop import IMPLEMENTATION
from .reprint_scores import summarize as reprint_results
from .reprints import CONDITIONS, validate_lock
from .resources import summarize
from .serving_cost import TRIALS, WORKLOADS, workload
from .two_cost import QUERY
from .two_questions import lock
from .two_scores import summarize as two_results


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


@lru_cache(maxsize=2)
def rescore(name: str, numeric_traces: bytes) -> dict:
    # Negative controls repeat the same matched bootstrap. Cache only public,
    # numeric traces, keyed by every input byte. Never called by the browser.
    return (reprint_results if name == "reprint" else two_results)(json.loads(numeric_traces))


def validate(read) -> dict:
    first, second = read("reprint-traces"), read("two-traces")
    current = lock()
    require(first["inputs"] == validate_lock() and second["inputs"] == current, "Different inspection inputs.")
    names: set[str] = set()
    for name, data, message in (("reprint", first, "Reprint scores differ."),
                                ("two", second, "Two-question scores differ.")):
        result = rescore(name, json.dumps(data, separators=(",", ":")).encode())
        require(result == read(name + "-results"), message)
        titles = {t for blocks in data["panels"].values() for block in blocks for t in block["titles"]}
        require(not names.intersection(titles), "Shared inspection source family.")
        names.update(titles)
    require(len(names) == 376, "Inspection source count changed.")
    checks = read("reprint-desktop")
    files = {p: hashlib.sha256((ROOT / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in IMPLEMENTATION}
    cases = [c for blocks in first["panels"].values() for g in blocks for c in g["cases"]]
    samples = [case[k] for case in cases if "blocked" not in case for k in CONDITIONS]
    steps = sum(len(s["guarded"]["distinct"]) for s in samples)
    values = checks["deterministic"]
    require(checks["implementation_lf"] == files and checks["trace_sha256"] == read("reprint-results")["trace_sha256"]
            and values["sequences"] == len(samples) and values["citations"] == sum(s["citations"] for s in samples)
            and values["steps"] == steps and values["states"] == steps + len(samples)
            and values["blocked"] == sum("blocked" in c for c in cases)
            and values["grouped_pairs"] > 0, "Unverified desktop decisions.")
    timing = read("two-cost")
    require(timing["lock"] == current and timing["query"] == QUERY and timing["trials"] == TRIALS
            and set(timing["workloads"]) == set(WORKLOADS), "Different separate-check inputs.")
    for name, row in timing["workloads"].items():
        # Passage offsets exclude surrounding whitespace even in a clipped paragraph.
        sizes = [len(line.strip()) for d in workload(name).documents for line in d.text.splitlines()]
        cost = row["extra_ms"]
        samples_ms = cost["samples_ms"]
        require(row["passages"] == len(sizes) == 64 and sum(sizes) == row["characters"]
                and 0 < row["traced_bytes_after"] <= row["peak_traced_bytes"]
                and len(samples_ms) == cost["n"] == TRIALS and all(0 < x < math.inf for x in samples_ms),
                "Invalid separate-check samples.")
        again = summarize(samples_ms)
        require(again["p95_ms"] == cost["p95_ms"] and again["max_ms"] == cost["max_ms"]
                and abs(again["median_ms"] - cost["median_ms"]) <= 0.00011
                and abs(statistics.mean(samples_ms) - row["mean_of_both_passes_ms"]) <= 0.00011,
                "Different separate-check timings.")
    return {"disjoint_titles": len(names), "reprint": checks["trace_sha256"],
            "two_questions": read("two-results")["trace_sha256"]}
