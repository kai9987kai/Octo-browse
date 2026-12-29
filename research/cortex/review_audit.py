"""Check ranking comparison and shared-scan evidence against this source tree."""

from __future__ import annotations

import hashlib
import json

from .review_checks import SEED, STRESS
from .review_cost import CASES, METHODS, PROTOCOL, QUERY, TRIALS, WORKLOADS, fixture, hashes, verdict
from .two_questions import lock


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def validate(read) -> dict:
    before = read("review-plan")
    results = read("review-cost")
    identity = lock()
    require(before["protocol_sha256"] == results["protocol"] == PROTOCOL
            and hashes() == before["lf"] == results["inputs_lf"] and results["two"] == identity,
            "Review implementation changed.")
    require(results["names_for_gate"] == list(WORKLOADS) and results["query"] == QUERY and results["warmups"] == 2
            and results["trials"] == TRIALS and set(results["workloads"]) == set(CASES), "Review cases changed.")
    for name in ("native", "fallback"):
        bundle = read("review-" + name)
        public, synthetic = bundle["public"], bundle["stress"]
        key = "ready" if name == "native" else "unavailable"
        require(bundle["lock"] == identity and bundle["native"] == (name == "native")
                and bundle["seed"] == SEED and bundle["cancellations"] >= 3
                and public["archived"] == public["cases"] == public["plans"] == 540
                and public["positions"] == 3 * public["passages"] == 77760
                and public["declined"] + public[key] == public["cases"]
                and synthetic["cases"] + synthetic["blocked_before_ranking"] == STRESS
                and synthetic["plans"] + synthetic["both_declined_split"] == synthetic["cases"]
                and synthetic["declined"] + synthetic[key] == synthetic["cases"]
                and synthetic["positions"] == 3 * synthetic["passages"], "Different review parity panel.")
        checksum = hashlib.sha256((json.dumps(bundle, indent=2) + "\n").encode()).hexdigest()
        require(checksum == before["compared"][name], "Review parity receipts changed.")
    for name, row in results["workloads"].items():
        sizes = [len(line.strip()) for d in fixture(name).documents for line in d.text.splitlines()]
        require(len(sizes) == row["passages"] == 64 and sum(sizes) == row["characters"]
                and set(row["times"]) == set(row["peak_traced_bytes"]) == set(METHODS), "Different review workload.")
        samples = {k: row["times"][k]["samples_ms"] for k in METHODS}
        summary = verdict(samples, row["peak_traced_bytes"])
        require(all(row[k] == value for k, value in summary.items()), "Review timings disagree.")
        require(name not in WORKLOADS or row["passes_cost_gate"], "Review cost gate failed.")
    return {"confirmed_cases_per_backend": 540, "rank_positions_per_backend": 77760,
            "cost_gates": len(WORKLOADS), "study": identity}
