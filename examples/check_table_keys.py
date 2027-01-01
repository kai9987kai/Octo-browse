"""Compare the Table Lens key picker with its initial exhaustive implementation."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import statistics
import sys
import time
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from octobrowse.table_match import Tip, _keys, common, suggestions  # noqa: E402
from octobrowse.tables import Table  # noqa: E402

ORDER = ("reference", "picker") * 6
RECORD = ROOT / "docs/tables/keys.json"


def reference(a: Table, b: Table) -> tuple[Tip, ...]:
    """Inspect at most 12 shared names, then pairs. Recommendations always require review."""
    pairs = common(a, b)[:12]
    if min(a.width, b.width) < 2 or not pairs:
        return ()
    results = []
    singles = {}
    for size in range(1, min(3, a.width, b.width)):
        for cols in combinations(pairs, size):
            x = Counter(_keys(a, tuple(i for i, _ in cols)))
            y = Counter(_keys(b, tuple(i for _, i in cols)))
            count = sum(1 for key in x if all(key) and x[key] == y[key] == 1)
            if size == 1:
                singles[cols[0]] = count
            if not count or (size > 1 and any(singles[p] >= count for p in cols)):
                continue
            issues = sum(x[key] + y[key] for key in x.keys() | y.keys()
                         if not all(key) or max(x[key], y[key]) > 1)
            results.append(Tip(cols, count, issues))
    return tuple(sorted(results, key=lambda t: (-t.paired, t.unresolved, len(t.columns), t.columns)))


def inputs():
    names = [str(i) for i in range(16)]
    first = [[str(j + i * 1000) for i in range(16)] for j in range(511)]
    distinct = Table.flat([names, *first])
    repeated = [[str(j % (17 + i)) for i in range(16)] for j in range(511)]
    yield "unique", distinct, distinct
    yield "duplicates", Table.flat([names, *repeated]), Table.flat([names, *reversed(repeated)])
    partial = [row if j % 9 == 0 else ["outside"] * 16 for j, row in enumerate(first)]
    yield "sparse", distinct, Table.flat([names, *reversed(partial)])
    mixed = [["" if (i + j) % 11 == 0 else str(j % (47 + i)) for i in range(16)] for j in range(511)]
    yield "gaps", Table.flat([names, *mixed]), Table.flat([names, *mixed[8:], *mixed[:5]])


def check(a, b):
    expected = reference(a, b)
    if suggestions(a, b) != expected:
        raise ValueError("Different recommendations.")
    rows = [[v.columns, v.paired, v.unresolved] for v in expected]
    content = json.dumps([a.fingerprint, b.fingerprint, rows], separators=(",", ":")).encode()
    return {"recommendations": len(rows), "sha256": hashlib.sha256(content).hexdigest()}


def stats(rounds):
    if len(rounds) != len(ORDER) or [row["first"] for row in rounds] != list(ORDER):
        raise ValueError("Keep all paired rounds in the original order.")
    result = {}
    for name in ORDER[:2]:
        values = [row[name] for row in rounds]
        if any(type(x) not in (float, int) or not 0 < x < 60000 for x in values):
            raise ValueError("Invalid timing sample.")
        result[name] = {"median_ms": round(statistics.median(values), 4),
                        "p95_ms": sorted(values)[math.ceil(.95 * len(values)) - 1]}
    return result


def run():
    suites = {}
    for name, a, b in inputs():
        proof = check(a, b)  # Warm each implementation once.
        rounds = []
        for first in ORDER:
            row = {"first": first}
            values = {}
            for mode in (first, "picker" if first == "reference" else "reference"):
                fn = reference if mode == "reference" else suggestions
                start = time.perf_counter_ns()
                values[mode] = fn(a, b)
                row[mode] = round((time.perf_counter_ns() - start) / 1e6, 4)
            if values["reference"] != values["picker"]:
                raise ValueError("Different recommendation order.")
            rounds.append(row)
        suites[name] = dict(proof=proof, rounds=rounds, stats=stats(rounds))
    return {"python": platform.python_version(), "system": platform.system(), "cases": suites}


def verify(data: dict) -> None:
    cases = data["cases"]
    if not data["python"] or not data["system"] or set(cases) != {name for name, _, _ in inputs()}:
        raise ValueError("Incomplete key performance record.")
    for name, a, b in inputs():
        case = cases[name]
        if case["proof"] != check(a, b) or case["stats"] != stats(case["rounds"]):
            raise ValueError("Different recommendation or timing summary.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", type=Path)
    group.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    results = json.loads(RECORD.read_bytes()) if args.verify else run()
    verify(results)
    if args.output:
        if args.output.suffix.lower() != ".json" or args.output.resolve() != args.output.absolute():
            cli.error("Choose a new local JSON file.")
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(results, indent=2) + "\n")
    print(json.dumps({k: v["stats"] for k, v in results["cases"].items()}, indent=2))
