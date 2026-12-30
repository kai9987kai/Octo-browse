"""Verify missing tabs and intact splits against a full small multiset oracle. Offline, no Qt."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import sys
from collections import Counter
from itertools import combinations, combinations_with_replacement, product
from pathlib import Path
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.workspace_plan import Present, plan  # noqa: E402
from octobrowse.workspaces import make_workspace  # noqa: E402

SEED = 4319


def uri(i):
    return f"https://test.example/page/{i}"


def run(saved, pairs, opened):
    tabs = [{"url": uri(i)} for i in saved]
    for i, j in pairs:
        tabs[i]["split"] = {"partner": j, "layout": "columns", "share": 500}
    record = make_workspace("Test", tabs, now=1)
    present = tuple(Present(i, uri(key)) for i, key in enumerate(opened))
    start = perf_counter_ns()
    result = plan(record, present)
    opening = result.choose(result.missing)
    duration = perf_counter_ns() - start
    assert not opening.extra and tuple(sorted(set(opening.indices))) == opening.indices
    assert Counter(saved[i] for i in opening.indices) == Counter(saved) - Counter(opened)
    assert opening.pairs == sum(i in opening.indices and j in opening.indices for i, j in pairs)
    return opening, duration


def control(saved, pairs, opened, singles):
    pending = list(opened)
    matched = set()
    paired = {k for pair in pairs for k in pair}
    for i in sorted(range(len(saved)), key=lambda k: singles and k in paired):
        if saved[i] in pending:
            pending.remove(saved[i])
            matched.add(i)
    return sum(i not in matched and j not in matched for i, j in pairs)


def oracle(saved, pairs, opened):
    target = Counter(saved) - Counter(opened)
    return max(sum(i in selected and j in selected for i, j in pairs)
               for selected in combinations(range(len(saved)), sum(target.values()))
               if Counter(saved[i] for i in selected) == target)


def small(digest):
    totals = Counter(cases=0, alongside=0, missing=0, avoided=0, complete=0)
    for control_name in ("first", "singles"):
        for metric in ("win", "tie", "loss", "extra_pairs"):
            totals[f"{control_name}_{metric}"] = 0
    for saved in product(range(3), repeat=6):
        for pairs in (((0, 1), (2, 3), (4, 5)), ((1, 0), (4, 2))):
            for length in range(3):
                for opened in combinations_with_replacement(range(3), length):
                    selected, _ = run(saved, pairs, opened)
                    assert selected.pairs == oracle(saved, pairs, opened)
                    totals.update(cases=1, alongside=6, missing=len(selected.indices),
                                  avoided=6 - len(selected.indices), complete=selected.pairs)
                    for name in ("first", "singles"):
                        gain = selected.pairs - control(saved, pairs, opened, name == "singles")
                        outcome = "win" if gain > 0 else "loss" if gain < 0 else "tie"
                        totals[name + "_" + outcome] += 1
                        totals[name + "_extra_pairs"] += gain
                    digest.update(json.dumps([saved, pairs, opened, selected.indices]).encode())
    assert totals["cases"] == 14580
    return dict(totals)


def full_cases():
    # Each target follows from the available occurrences at the endpoints.
    yield "loop", [(0, 0)] * 25, [0] * 25, 12
    yield "chain", [(i, i + 1) for i in range(25)], list(range(1, 25)), 13
    yield "cycle", [(i, (i + 1) % 25) for i in range(25)], list(range(25)), 12
    yield "star", [(i, 25) for i in range(25)], [25] * 15, 10
    yield "dense", list(product(range(5), range(5, 10))), list(range(10)) * 3, 10
    triangles = [(i + j, i + (j + 1) % 3) for i in range(0, 24, 3) for j in range(3)]
    yield "disconnected", triangles + [(24, 25)], list(range(24)), 9
    rng = random.Random(SEED)
    for n in range(500):
        size = rng.randint(1, 26)
        saved = [rng.randrange(size) for _ in range(50)]
        current = rng.sample(saved, rng.randint(0, 50))
        yield f"mixture-{n}", list(zip(saved[::2], saved[1::2], strict=True)), current, None


def study():
    if not __debug__:
        raise ValueError("Use normal Python with assertions enabled.")
    digest = hashlib.sha256()
    totals = small(digest)
    fixed, durations = {}, []
    for case, edges, opened, target in full_cases():
        saved = [i for edge in edges for i in edge]
        assert len(saved) == 50
        pairs = tuple((i, i + 1) for i in range(0, 50, 2))
        result, elapsed = run(saved, pairs, opened)
        durations.append(elapsed)
        if target is not None:
            assert result.pairs == target, (case, result)
            fixed[case] = result.pairs
        for singles in (False, True):
            assert result.pairs >= control(saved, pairs, opened, singles)
        digest.update(json.dumps([case, edges, opened, result.indices]).encode())
    assert len(durations) == 506
    durations.sort()
    times = {"median_ms": (durations[252] + durations[253]) / 2e6,
             "p95_ms": durations[480] / 1e6, "max_ms": durations[-1] / 1e6}
    return dict(oracle=totals, seed=SEED, full_size_cases=len(durations), known_pair_counts=fixed,
                decisions_sha256=digest.hexdigest()), times


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--output", type=Path)
    choice.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    results, timing = study()
    if args.verify and results != json.loads((ROOT / "docs/timeline/planner.json").read_bytes())["results"]:
        raise ValueError("Workspace planning decisions changed.")
    if args.output:
        receipt = dict(results=results, plan_and_choose=timing, python=platform.python_version(), os=platform.system())
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            print(json.dumps(receipt, indent=2), file=output)
    print(results, timing)
