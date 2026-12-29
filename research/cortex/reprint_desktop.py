"""Replay the Distinct rank implementation and optionally describe the native PICO + C1 composition.

The sealed reprint protocol is unchanged. The native check is exploratory and follows the first run.
Neither the articles nor the questions are written to the receipt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from octobrowse.cortex.inference import NATIVE
from octobrowse.cortex.inspection import Trail
from octobrowse.cortex.ranking import Order, Request, Result
from octobrowse.cortex_distinct import distinct_rank
from octobrowse.cortex_serving import analyze
from .lock import ROOT
from .reprint_scores import PANELS, score
from .reprints import CONDITIONS, PAIRS, PROOF, articles, hashed, prepare_group, question, select, store, validate

IMPLEMENTATION = ("octobrowse/cortex_distinct.py", "research/cortex/reprint_desktop.py")


def check(value: object) -> None:
    if not value:
        raise ValueError("Desktop and recorded inspection inputs or decisions disagree.")


def follow(result: Result, slots: dict, counts: Counter) -> list[int]:
    """Check the user-visible rank and access to every skipped match, including at the limit."""
    graph = result.graph
    indices = {row.part.identifier: i for i, row in enumerate(graph.rows)}
    order = [indices[r.part.identifier] for r in result.ranked]
    locations = []
    for row in graph.rows:
        part = row.part
        location, quote = slots[part.source.key, part.start]
        check(result.request.selection.resolves(part) and part.quote == quote)
        locations.append(location)
    counts["citations"] += len(locations)
    trail = Trail(limit=4)
    while True:
        plan = distinct_rank(result, trail)
        counts["states"] += 1
        first: dict[int, int] = {}
        for i in trail.visited:
            first.setdefault(graph.groups[i], i)
        prior, remaining = [], []
        if not result.insufficient:
            for rank, i in enumerate(order, 1):
                if not graph.rows[i].matched or i in trail.visited:
                    continue
                group = graph.groups[i]
                if group in first:
                    prior.append((first[group], i, rank))
                else:
                    remaining.append((i, rank))
        check([(m.inspected, m.other, m.rank) for m in plan.grouped] == prior)
        counts["grouped_pairs"] += len(prior)
        if not remaining or len(trail.visited) == trail.limit:
            check(plan.offer is None and plan.rank == 0)
            break
        check(plan.offer is not None and (plan.offer.index, plan.rank) == remaining[0])
        trail = trail.visit(graph, plan.offer.index)
    counts["sequences"] += 1
    counts["steps"] += len(trail.visited)
    return [locations[i] for i in trail.visited]


def replay(folder: Path, native: bool) -> dict:
    traces = json.loads((PROOF / "reprint-traces.json").read_bytes())
    receipt = json.loads((PROOF / "reprint-results.json").read_bytes())
    validate(traces, receipt)
    data, _ = articles(folder)
    out = {"schema": 1, "trace_sha256": receipt["trace_sha256"],
           "implementation_lf": {p: hashlib.sha256((ROOT / p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                                 for p in IMPLEMENTATION}}
    checks: Counter[str] = Counter()
    extra: Counter[str] = Counter()
    native_summary = {}
    for pi, panel in enumerate(PANELS):
        metrics: dict[str, Counter] = {name: Counter() for name in CONDITIONS}
        for gi, group in enumerate(traces["panels"][panel]):
            number = pi * 32 + gi
            entries = data[number * 4:number * 4 + 4]
            selections, slots, choices, clipped = prepare_group(number, entries)
            check(group["titles"] == [hashed(a["title"]) for a in entries] and clipped == group["clipped"])
            for index, (pair, case) in enumerate(zip(PAIRS, group["cases"], strict=True)):
                text, expected = question(number, index, pair, choices)
                if not selections:
                    expected["blocked"] = "source"
                check(expected == {k: v for k, v in case.items() if k not in CONDITIONS})
                if "blocked" in expected:
                    checks["blocked"] += 1
                    continue
                for name in CONDITIONS:
                    selection, logged = selections[name], case[name]
                    result = analyze(Request(1, selection, text, Order.SIMPLE))
                    check(result.insufficient == logged["abstain"])
                    check(follow(result, slots, checks) == logged["guarded"]["distinct"])
                    if not native:
                        continue
                    experiment = analyze(Request(1, selection, text, Order.PICO))
                    check(experiment.insufficient == result.insufficient and experiment.graph == result.graph)
                    if not experiment.insufficient:
                        check(experiment.backend == NATIVE and experiment.scores)
                    counter = metrics[name]
                    counter["abstained"] += int(experiment.insufficient)
                    counter["scored"] += int(bool(experiment.scores))
                    picked = follow(experiment, slots, extra)
                    for method in ("rank", "distinct", "coverage", "selector"):
                        visited, fallback = select(experiment, method, True)
                        parts = (experiment.graph.rows[i].part for i in visited)
                        path = [slots[p.source.key, p.start][0] for p in parts]
                        if method == "distinct":
                            check(path == picked)
                        counter[f"both_{method}"] += score(path, set(case["targets"]))[0]
                        counter["selector_fallbacks"] += fallback
        if native:
            native_summary[panel] = {"cases": receipt["panels"][panel]["cases"], **metrics}
        print("Verified", panel, flush=True)
    out["deterministic"] = dict(checks)
    if native:
        out["exploratory_native"] = {"backend": NATIVE, "paths": dict(extra), "panels": native_summary}
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, required=True)
    parser.add_argument("--native", action="store_true", help="Require native PICO for supported questions.")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path, help="Write a new JSON file.")
    action.add_argument("--verify", action="store_true", help="Compare with the bundled desktop receipt.")
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error("Enable assertions.")
    actual = replay(args.public, args.native)
    if args.verify:
        archived = json.loads((PROOF / "reprint-desktop.json").read_bytes())
        if not args.native:
            del archived["exploratory_native"]
        check(archived == actual)
        print("Desktop checks agree with the archived receipt.")
    else:
        store(args.output, actual)
        print("Saved desktop checks.")
