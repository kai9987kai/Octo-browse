"""Post-study implementation receipts. No dependency on a live Qt or C99 backend."""

from __future__ import annotations

import difflib
import hashlib
import math
import statistics

from octobrowse.cortex.inference import FALLBACK, NATIVE
from octobrowse.cortex.sources import collect
from .lock import ROOT, verify
from .resources import QUESTION, summarize
from .serving import MODULE, check
from .serving_cost import TRIALS, WORKLOADS, workload


def require(condition, report):
    if not condition:
        raise ValueError(report)


def digest(path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def validate(read) -> dict:
    check()
    fingerprint = verify()
    report = read("serving-decision")
    # Retain each recorded version of the queue, including the one timed
    # before separate checks and the one before read-only comparisons.
    change = read("serving-dispatch")
    before, after = (hashlib.sha256("".join(difflib.restore(change["ndiff"], n)).encode()).hexdigest()
                     for n in (1, 2))
    require(before == change["lf_before"] and after == change["lf_after"], "Different dispatch delta.")
    later = read("review-dispatch")
    start, end = (hashlib.sha256("".join(difflib.restore(later["ndiff"], n)).encode()).hexdigest()
                  for n in (1, 2))
    require(start == after == later["lf_before"]
            and end == later["lf_after"] == digest(ROOT / "octobrowse_ui/cortex/tasks.py"),
            "Different ranking dispatch delta.")
    inputs = [MODULE, ROOT / "tests/test_cortex_serving.py",
              ROOT / "docs/cortex/serving-v2-decision.md", ROOT / "tests/test_cortex_scans.py",
              *(ROOT / "research/cortex" / name for name in ("serving.py", "serving_cost.py", "serving_checks.py"))]
    require({p.name: digest(p) for p in inputs} | {"tasks.py": before} == report["lf"], "Different serving inputs.")
    old = read("serving-first")
    saved = old["decision"]["lf"]
    require(saved["serving-decision.md"] == digest(ROOT / "docs/cortex/serving-first.md")
            and all(saved[k] == report["lf"][k] for k in ("serving_cost.py", "serving_checks.py", "tasks.py")),
            "Serving comparison changed.")
    first = _measure(lambda key: old[key], fingerprint, saved["cortex_serving.py"], False)
    latest = _measure(read, fingerprint, digest(MODULE), True)
    require(first == latest, "Changes in measurement coverage.")
    return latest


def _measure(read, fingerprint: str, worker_hash: str, mixed_gate: bool) -> dict:
    methods = {"simple", "worker_pico_or_fallback", "worker_simple"}
    rows = 0
    labels = {"native": NATIVE, "fallback": FALLBACK}
    checks = {}
    trial_count = 0
    for mode, backend in labels.items():
        data = read("serving-" + mode)
        checks[mode] = data
        times = read("serving-cost-" + mode)
        for item in (data, times):
            require(item["module_sha256"] == worker_hash and item["lock"] == fingerprint and item["backend"] == backend,
                    "Different serving code or backend.")
        require(data["tokenizer_pairs"] == 22674 and data["worker"]["complete_requests"] == 36
                and data["worker"]["observations"] == 2304 and data["worker"]["cancelled_pairs"] == 9,
                "Incomplete desktop parity.")
        require(times["pairs_per_method"] == TRIALS == 40 and times["warmup_pairs"] == 2
                and set(times["workloads"]) == set(WORKLOADS), "Unexpected timing sequence.")
        for label, sample in times["workloads"].items():
            parts, clipped = collect(workload(label), QUESTION)
            h = hashlib.sha256("\n".join(p.identifier for p in parts).encode()).hexdigest()
            require(not clipped and sample["passages"] == len(parts) == 64 and h == sample["input_sha256"]
                    and sample["characters"] == sum(len(p.quote) for p in parts),
                    "Unexpected serving workload.")
            expected = methods | ({"pico"} if mode == "native" else set())
            require(set(sample["runs"]) == expected, "Incomplete serving timings.")
            allocations = sample["traced_worker_bytes"]
            for entry in (allocations["reference"], allocations["desktop"]):
                require(entry["rows"] == 64 and 0 < entry["current"] <= entry["peak"], "Invalid allocation record.")
            require(allocations["desktop"]["peak"] <= 1.1 * allocations["reference"]["peak"],
                    "Traced peak allocation gate missed.")
            for name, entry in sample["runs"].items():
                pairs = []
                for impl in ("reference", "desktop"):
                    series = entry[impl]
                    samples = series["samples_ms"]
                    require(len(samples) == TRIALS and all(math.isfinite(x) and x > 0 for x in samples),
                            "Incomplete paired samples.")
                    actual = summarize(samples)
                    require(series["n"] == TRIALS and series["p95_ms"] == actual["p95_ms"]
                            and series["max_ms"] == actual["max_ms"]
                            and abs(series["median_ms"] - actual["median_ms"]) <= 0.00011,
                            "Inconsistent serving timings.")
                    pairs.append(samples)
                deltas = [b - a for a, b in zip(*pairs, strict=True)]
                effect = statistics.median(deltas)
                require(abs(effect - entry["median_delta_ms"]) < 0.00011
                        and sum(x < -0.0001 for x in deltas) <= entry["faster_pairs"]
                        <= sum(x < 0.0001 for x in deltas), "Inconsistent matched differences.")
                if label == "mixed":
                    require(effect <= 0.05 * entry["reference"]["median_ms"], "Mixed-script gate missed.")
                if name in ("simple", "pico") and (label != "mixed" or mixed_gate):
                    require(effect < 0, "Paired median gate missed.")
                trial_count += len(deltas)
    for group, splits in (("fixtures", {"train": 512, "development": 96, "test": 256, "confirmation": 256}),
                          ("public", {"test": 512, "confirmation": 384})):
        left = checks["native"][group]
        require(left == checks["fallback"][group] and left.keys() == splits.keys(), "Different parity panels.")
        for label, count in splits.items():
            panel = left[label]
            rejected = 8 if group == "public" and label == "test" else 0
            require(panel["questions"] == count and panel["accepted"] == count - rejected
                    and panel.get("rejected_at_source", 0) == rejected
                    and len(bytes.fromhex(panel["row_sha256"])) == 32, "Incomplete parity panel.")
            rows += panel["rows"]
    require(rows == 73448 and checks["native"]["worker"] == checks["fallback"]["worker"],
            "Different desktop parity coverage.")
    return {"rows_per_backend": rows, "paired_times": trial_count}
