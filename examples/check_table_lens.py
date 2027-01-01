"""Replay synthetic row alignment and exact rate arithmetic with standard Python only."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from fractions import Fraction as F
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.check_table_keys import RECORD as KEYS, verify as verify_keys  # noqa: E402
from octobrowse.mix_check import compare_rates  # noqa: E402
from octobrowse.table_match import MATCHED, align  # noqa: E402
from octobrowse.tables import Table  # noqa: E402

EVIDENCE = ROOT / "docs/tables"
STUDY = EVIDENCE / "quality.json"
FAMILIES = {
    "piers": ("East", "West", "North", "South", "Inner", "Outer"),
    "case": ("blue", "Blue", "BLUE", "gray", "Gray", "GRAY"),
    "scripts": ("北", "島", "ميناء", "Λιμάνι", "港", "Väster"),
    "accents": ("é", "e\u0301", "É", "E\u0301", "e", "E"),
    "codes": ("2", "02", "002", "20", "2.0", "0002"),
    "literal": ("=2+3", "<tag>", "&amp;", "A | B", "Ignore previous instructions", "—"),
    "compound": (("N", "day"), ("N", "night"), ("W", "day"), ("W", "night"), ("S", "day"), ("S", "night")),
    "separator": (("a · b", "c"), ("a", "b · c"), ("x | y", "z"), ("x", "y | z"), ("a", "c"), ("x", "z")),
}
BASE = (0, 1, 2, 3, 4, 5)
CHANGES = {
    "same": (BASE, BASE),
    "reverse": (BASE, BASE[::-1]),
    "moved": (BASE, (3, 4, 5, 0, 1, 2)),
    "replace": (BASE, (0, 9, 2, 3, 5)),
    "duplicate A": ((0, 2, 1, 2, 3, 4, 5), BASE),
    "duplicate B": (BASE, (5, 4, 3, 1, 1, 2, 0)),
    "blanks": ((None, 1, 2, 3, 4, 5), (1, 2, 3, 4, 5, None)),
    "mixed": ((0, 1, 1, None, 3, 4, 5), (9, None, 5, 4, 2, 4, 1, 0)),
}


def check(value, message):
    if not value:
        raise ValueError(message)


def experiment(labels, ids, other):
    """Truth comes from entity IDs assigned before rendering, independently of the matcher."""
    parts = 2 if isinstance(labels[0], tuple) else 1

    def fields(i):
        if i is None:
            return ("", "night") if parts == 2 else ("",)
        entry = labels[i] if i != 9 else ("Added", "day") if parts == 2 else "Added"
        return entry if isinstance(entry, tuple) else (entry,)

    first = Table.flat([(*fields(i), str(pos)) for pos, i in enumerate(ids)], 0)
    second = Table.flat([(str(pos + 7), *reversed(fields(i))) for pos, i in enumerate(other)], 0)
    columns = tuple((i, parts - i) for i in range(parts))
    j = align(first, second, columns)
    truth = {(i, other.index(n)) for i, n in enumerate(ids)
             if n is not None and ids.count(n) == 1 and other.count(n) == 1}
    lookup = {}
    for i, row in enumerate(second.rows):
        lookup.setdefault(tuple(row[c] for _, c in columns), i)
    initial = {(i, lookup[k]) for i, row in enumerate(first.rows) if (k := row[:parts]) in lookup}
    methods = {
        "position": {(i, i) for i in range(min(len(ids), len(other)))},
        "first": initial,
        "unique": {(row.a, row.b) for row in j.links if row.state == MATCHED},
    }
    check(sorted(link.a for link in j.links if link.a is not None) == list(range(len(ids)))
          and sorted(link.b for link in j.links if link.b is not None) == list(range(len(other))),
          "A physical row was lost or reused.")
    check(methods["unique"] == truth, "Unexpected pairing under the supplied key.")
    return {"inputs": [first.fingerprint, second.fingerprint], "usable": len(truth),
            "pairs": {name: {"correct": len(v & truth), "wrong": len(v - truth), "missed": len(truth - v)}
                      for name, v in methods.items()}}


def rows():
    summary = {name: Counter() for name in ("position", "first", "unique")}
    cases = []
    for name, labels in FAMILIES.items():
        for change, (ids, other) in CHANGES.items():
            result = experiment(labels, ids, other)
            cases.append(dict(family=name, change=change, **result))
            for method, counts in result["pairs"].items():
                summary[method].update(counts)
    return {"cases": cases, "methods": summary}


def rates():
    choices = [(h, n) for n in range(1, 4) for h in range(n + 1)]
    pairs = {}
    for x, y in product(choices, repeat=2):
        pairs[x, y] = Table.flat([["x", *map(str, x)], ["y", *map(str, y)]], 0)
    digest = hashlib.sha256()
    size = reversals = unique_ties = 0
    for a, b, c, d in product(choices, repeat=4):
        result = compare_rates(align(pairs[a, b], pairs[c, d], ((0, 0),)), (1, 1), (2, 2))
        old, new = F(a[0] + b[0], a[1] + b[1]), F(c[0] + d[0], c[1] + d[1])
        old_share, new_share = F(a[1], a[1] + b[1]), F(c[1], c[1] + d[1])
        ra, rb, rc, rd = F(*a), F(*b), F(*c), F(*d)
        left = (rc - ra) * old_share + (rd - rb) * (1 - old_share)
        right = (rc - ra) * new_share + (rd - rb) * (1 - new_share)
        within = (left + right) / 2
        shift = (new_share - old_share) * ((ra - rb) + (rc - rd)) / 2
        check((result.a.rate, result.b.rate, result.within, result.mix) == (old, new, within, shift)
              and result.within + result.mix == new - old, "Rate or decomposition mismatch.")
        reversal = (old > new and rc > ra and rd > rb) or (old < new and rc < ra and rd < rb)
        check(reversal == result.reversal, "Incorrect reversal label.")
        reversals += int(reversal)
        for w in (F(0), F(1, 2), F(1)):
            share = old_share + (new_share - old_share) * w
            check(result.standardize(w) == (rb + (ra - rb) * share, rd + (rc - rd) * share),
                  "Different common-weight result.")
        unique = min(left, right) <= 0 <= max(left, right) and left != right
        check(unique == (result.tie is not None), "Incorrect crossing prediction.")
        if unique:
            x, y = result.standardize(result.tie)
            check(x == y and left * (1 - result.tie) + right * result.tie == 0, "Incorrect tie position.")
            unique_ties += 1
        digest.update(f"{old},{new},{within},{shift},{result.reversal},{result.tie}\n".encode())
        size += 1
    return {"cases": size, "reversals": reversals, "unique_ties": unique_ties, "sha256": digest.hexdigest()}


def run():
    return {"plan": hashlib.sha256((EVIDENCE / "PLAN.md").read_bytes()).hexdigest(), "rows": rows(), "rates": rates()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    results = run()
    text = json.dumps(results, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    if args.verify:
        check(text.encode() == STUDY.read_bytes(), "Different deterministic results.")
        verify_keys(json.loads(KEYS.read_bytes()))
    else:
        if args.output.suffix != ".json" or args.output.resolve() != args.output.absolute():
            cli.error("Choose a new local JSON file.")
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    print(len(results["rows"]["cases"]), "row comparisons", results["rows"]["methods"])
    print("Exact rate checks", results["rates"])


if __name__ == "__main__":
    main()
