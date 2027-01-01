"""Independent grid reference, feasibility checks and hostile-file controls for Share shifts."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from fractions import Fraction as F
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples import share_shifts as shifts, shift_page  # noqa: E402
from octobrowse.mix_check import compare_rates  # noqa: E402
from octobrowse.table_files import pack  # noqa: E402
from octobrowse.table_match import align  # noqa: E402
from octobrowse.tables import Table  # noqa: E402

PLAN = ROOT / "docs/tables/SHIFTS-PLAN.md"
PAGE = ROOT / "docs/tables/SHIFTS.html"
FIELDS = ["Name", "Hits", "Total"]


def grid(n: int, at_least: int):
    for a in range(at_least, n + 1):
        for b in range(at_least, n - a + 1):
            if n - a - b >= at_least:
                yield a, b, n - a - b


def cost(point, start, scale=1):
    return sum(max(0, w - n * scale) for w, n in zip(point, start, strict=True))


def panel() -> dict:
    """Use integers for the grid optimum. Check the returned allocations separately."""
    if not __debug__:
        raise RuntimeError("Use Python without optimization.")
    assert hashlib.sha256(PLAN.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == (
        "4891bc4a123a967f4612f7ed1792c3da9ca6d70635b511b93443175f3395d49b")
    tally = Counter()
    proof = hashlib.sha256()
    nearest = 0
    coarse, fine = tuple(grid(6, 0)), tuple(grid(72, 0))
    for d in product(range(-2, 3), repeat=3):
        def score(p, delta=d):
            return p[0] * delta[0] + p[1] * delta[1] + p[2] * delta[2]

        equal = [p for p in fine if score(p) == 0]
        for weights in grid(6, 1):
            best = min((cost(p, weights, 12) for p in equal), default=None)
            distance = F(best, 72) if best is not None else None
            nearest += 1
            left, right = [], []
            for i, (n, delta) in enumerate(zip(weights, d, strict=True)):
                left.append([str(i), str(n * max(0, -delta)), str(2 * n)])
                right.append([str(i), str(n * max(0, delta)), str(2 * n)])
            original = tuple(F(n, 6) for n in weights)
            choices = [(cost(p, weights), score(p)) for p in coarse]
            for reverse in (False, True):
                a = Table.flat([FIELDS, *(left[::-1] if reverse else left)])
                b = Table.flat([FIELDS, *(right if reverse else right[::-1])])
                rates = compare_rates(align(a, b, ((0, 0),)), (1, 1), (2, 2))
                for budget in range(7):
                    outcomes = [value for moved, value in choices if moved <= budget]
                    low, high = min(outcomes), max(outcomes)
                    bound = F(budget, 6)
                    result = shifts.evaluate(rates, F(1, 2), bound)
                    expected = (F(score(weights), 12), F(low, 12), F(high, 12), distance)
                    actual = (result.start.gap, result.low.gap, result.high.gap,
                              result.tie.moved if result.tie else None)
                    assert actual == expected, (d, weights, budget, reverse)
                    if distance is not None:
                        assert result.minimum_input - F(1, 10_000) < distance <= result.minimum_input
                    else:
                        assert result.minimum_input is None
                    for state in (result.start, result.low, result.high, result.tie):
                        if state is None:
                            continue
                        shares = state.weights[::-1] if reverse else state.weights
                        assert len(shares) == 3 and min(shares) >= 0 and sum(shares) == 1
                        assert sum(abs(x - y) for x, y in zip(shares, original, strict=True)) / 2 == state.moved
                        assert state.a == sum(w * max(0, -t) / 2 for w, t in zip(shares, d, strict=True))
                        assert state.b == sum(w * max(0, t) / 2 for w, t in zip(shares, d, strict=True))
                        assert state.gap == 0 if state is result.tie else state.moved <= bound
                    expected_label = ("Starts tied" if not score(weights) else "The lead can switch" if low < 0 < high
                                      else "Reachable tie, no switch" if not low or not high
                                      else "B stays higher" if low > 0 else "A stays higher")
                    assert result.verdict == expected_label
                    if not reverse:
                        proof.update(f"{d}|{weights}|{budget}|{low}|{high}|{best}\n".encode("ascii"))
                        tally[expected_label] += 1
    assert nearest == 1250 and sum(tally.values()) == 8750
    return dict(budgets=sum(tally.values()), orderings=2, distances=nearest, classes=dict(sorted(tally.items())),
                extreme_grid=len(coarse), tie_grid=len(fine), sha256=proof.hexdigest())


def edges() -> dict:
    study = shifts.example()
    r = study.result
    a = study.rates
    assert a.tie is None and (a.b_at_a - a.a.rate, a.b.rate - a.a_at_b) == (F(7, 200), F(5, 200))
    assert r.start.weights == (F(1, 2), F(2, 5), F(1, 10))
    assert (r.start.a, r.start.b, r.low.gap, r.high.gap) == (F(73, 100), F(19, 25), F(-1, 200), F(13, 200))
    assert r.tie.moved == F(3, 50) and r.tie.weights == (F(11, 25), F(2, 5), F(4, 25))
    assert r.tie.a == r.tie.b == F(92, 125)
    assert shifts.example(limit=F(599, 10000)).result.verdict == "B stays higher"
    assert shifts.example(limit=F(6, 100)).result.verdict == "Reachable tie, no switch"
    assert shifts.example(limit=F(601, 10000)).result.verdict == "The lead can switch"
    for i in range(101):
        result = shifts.evaluate(a, F(i, 100), F(0))
        assert (result.start.a, result.start.b) == a.standardize(F(i, 100))
        assert result.start == result.low == result.high
    for bad, other in ((F(-1), F(1)), (F(1), F(2)), (0.1, F(1)), (F(0), True)):
        try:
            shifts.evaluate(a, bad, other)
        except ValueError:
            continue
        raise AssertionError("Invalid fraction accepted.")
    label = '<img src=x onerror="1">猫 & <script>never()</script>'
    inputs = Table.flat([FIELDS, [label, "1", "2"], ["Two", "2", "3"]])
    study = shifts.analyze(align(inputs, inputs, ((0, 0),)), (1, 1), (2, 2), F(0), F(1))
    aggregate, detail = (shift_page.render(study, value) for value in (False, True))
    assert all(needle not in aggregate for needle in (b"never()", b"onerror", inputs.fingerprint.encode(), b"Two"))
    assert b"&lt;script&gt;never()" in detail and inputs.fingerprint.encode() in detail
    assert b"<script" not in detail and b"<img" not in detail and b"<iframe" not in detail
    assert b"default-src 'none'" in detail
    first = Table.flat([FIELDS, *[[str(i), "1", str(i+1)] for i in range(511)]])
    last = Table.flat([FIELDS, *[[str(i), "2", str(i+2)] for i in reversed(range(511))]])
    big = shifts.analyze(align(first, last, ((0, 0),)), (1, 1), (2, 2), F(1, 2), F(1))
    assert big.result.low.gap == 0 and big.result.tie.moved == 1 - big.result.start.weights[0]
    assert len(big.result.start.weights) == 511 and len(shift_page.render(big, True)) < 8 * 1024 * 1024
    yes = Table.flat([FIELDS, ["A", "1", "1"], ["B", "1", "1"]])
    no = Table.flat([FIELDS, ["A", "0", "1"], ["B", "0", "1"]])
    fixed = shifts.analyze(align(yes, no, ((0, 0),)), (1, 1), (2, 2), F(9, 10), F(1))
    assert fixed.result.tie is None and b"Nearest tie" not in shift_page.render(fixed, True)
    return {"blends": 101, "boundary": 511, "summary": r.summary(), "private_keys_omitted": True}


def commands() -> list[int]:
    exits = []
    with tempfile.TemporaryDirectory(prefix="octo-mix-") as folder:
        root = Path(folder).resolve()

        def run(expected: int, *args: str) -> dict:
            cmd = [sys.executable, "-I", "-S", "-B", ROOT / "examples/share_shifts.py", *args]
            p = subprocess.run(cmd, cwd=root, capture_output=True, timeout=45)
            assert p.returncode == expected, (args, p.stderr[-220:])
            assert b"Ridge" not in p.stdout + p.stderr and b"Private" not in p.stdout + p.stderr
            assert b"Traceback" not in p.stderr
            exits.append(p.returncode)
            return json.loads(p.stdout) if p.stdout else {}

        run(0, "--example", "--samples", "sample")
        run(2, "--example", "--samples", "sample")
        pair = ["sample/Before.csv", "sample/After.tsv", "--key", "1:2", "--hits", "2:3", "--total", "3:1"]
        assert run(0, *pair, "--details", "--output", "one.html") == shifts.example().result.summary()
        run(2, *pair, "--details", "--output", "one.html")
        run(0, "--example", "--details", "--check", "one.html")
        run(3, "--example", "--check", "one.html")
        run(3, *pair, "--details", "--move", "2", "--check", "one.html")
        run(1, *pair, "--fail-on-tie", "--move", "6")
        run(0, *pair, "--fail-on-tie", "--move", "5.99")
        run(2, *pair, "--move", "100.01")
        run(2, *pair, "--blend", "1e4")
        run(2, *pair, "--key", "1:2")
        run(2, *pair, "--hits", "3:1")
        run(2, "--example", "--key", "1:2")
        run(2, "--example", "--output", "one.py")
        (root / "one.html").write_bytes(b"<html><script>Private()</script>")
        run(3, *pair, "--check", "one.html")
        for data in (b"Town,0,1\nTown,1,1", b"Town,2,1", b"Town,-1,1", b"Town,0,0", b"Town,0.5,1", b",1,2"):
            (root / "sample/Before.csv").write_bytes(b"Private,h,t\n" + data + b"\nRidge,1,1\nIsland,2,2\n")
            run(2, *pair)
        (root / "sample/Before.csv").write_bytes(shifts.A.split(b"\n", 1)[1])
        (root / "sample/After.tsv").write_bytes(shifts.B.split(b"\n", 1)[1])
        assert run(0, *pair, "--no-header") == shifts.example().result.summary()
        study = shifts.example()
        for example, name in ((study.joined.first, "a.octotable"), (study.joined.second, "b.octotable")):
            (root / name).write_bytes(pack(example).encode())
        run(0, "a.octotable", "b.octotable", *pair[2:], "--output", "two.html")
        run(0, "--example", "--check", "two.html")
    return exits


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--panel", action="store_true", help="Also run all grid comparisons.")
    args = cli.parse_args()
    example = shift_page.render(shifts.example(), True)
    assert PAGE.read_bytes() == example
    results = dict(edges=edges(), exits=commands(), example_sha256=hashlib.sha256(example).hexdigest())
    if args.panel:
        results["panel"] = panel()
    print(json.dumps(results, sort_keys=True))
