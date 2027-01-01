"""Exhaustive second panel for the strict group-rate reversal test."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from octobrowse.mix_check import compare_rates  # noqa: E402
from octobrowse.table_match import align  # noqa: E402
from octobrowse.tables import Table  # noqa: E402

DOC = ROOT / "docs/tables"


def run(*, full: bool) -> dict:
    choices = [(h, n) for n in range(1, 6) for h in range(n + 1)]
    tables = {(a, b): Table.flat([["1", *map(str, a)], ["2", *map(str, b)]], 0)
              for a, b in product(choices, repeat=2)}
    counts, witness = Counter(), {}
    digest = hashlib.sha256()
    for a, b, c, d in product(choices, repeat=4):
        first = c[0] * a[1] - a[0] * c[1]
        second = d[0] * b[1] - b[0] * d[1]
        net = (c[0] + d[0]) * (a[1] + b[1]) - (a[0] + b[0]) * (c[1] + d[1])
        code = 1 if min(first, second) > 0 > net else 2 if max(first, second) < 0 < net else 0
        if full or code:
            join = align(tables[a, b], tables[c, d], ((0, 0),))
            comparison = compare_rates(join, (1, 1), (2, 2))
            if comparison.reversal != bool(code):
                raise ValueError("Wrong reversal flag.")
        label = ("other", "both_up", "both_down")[code]
        if code and label not in witness:
            witness[label] = [a, b, c, d]
        counts[label] += 1
        digest.update(bytes((code,)))
    return {"plan": hashlib.sha256((DOC / "FOLLOWUP.md").read_bytes()).hexdigest(),
            "comparisons": sum(counts.values()), "counts": counts, "witness": witness, "sha256": digest.hexdigest()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="Run the full panel and create a JSON record.")
    mode.add_argument("--full", action="store_true", help="Repeat every comparison and verify the record.")
    mode.add_argument("--verify", action="store_true", help="Replay all expected classes and actual positives.")
    args = cli.parse_args()
    value = run(full=not args.verify)
    raw = json.dumps(value, indent=2, sort_keys=True) + "\n"
    if args.output:
        if args.output.suffix != ".json" or args.output.resolve() != args.output.absolute():
            cli.error("Use a new local JSON file.")
        with args.output.open("x", encoding="utf-8", newline="\n") as out:
            out.write(raw)
    elif (DOC / "reversals.json").read_bytes() != raw.encode():
        cli.error("Different reversal result.")
    print(value["comparisons"], value["counts"], value["sha256"])
