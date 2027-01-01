"""How much of a common distribution would have to move for two rates to tie?"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.backup_review import local  # noqa: E402
from examples.table_lens import columns  # noqa: E402
from octobrowse.mix_check import Breakdown, compare_rates, percent  # noqa: E402
from octobrowse.number_report import validate_path  # noqa: E402
from octobrowse.table_files import delimited, read  # noqa: E402
from octobrowse.table_match import Join, Pair, align  # noqa: E402

A = b"Route,On time,Sent\nTown,96,120\nIsland,36,60\nRidge,18,20\n"
B = b"Sent\tRoute\tOn time\n20\tRidge\t10\n80\tTown\t72\n100\tIsland\t65\n"
MAPPING = (((0, 1),), (1, 2), (2, 0))
ZERO = Fraction(0)
ONE = Fraction(1)
Shares = tuple[Fraction, ...]


@dataclass(frozen=True, slots=True)
class Scenario:
    weights: Shares = field(repr=False)
    moved: Fraction
    a: Fraction
    b: Fraction

    @property
    def gap(self) -> Fraction:
        return self.b - self.a

    @property
    def higher(self) -> str:
        return "A" if self.a > self.b else "B" if self.b > self.a else "Tie"


@dataclass(frozen=True, slots=True)
class Range:
    start: Scenario
    low: Scenario
    high: Scenario
    tie: Scenario | None
    limit: Fraction
    blend: Fraction

    @property
    def verdict(self) -> str:
        if self.start.gap == 0:
            return "Starts tied"
        if self.low.gap < 0 < self.high.gap:
            return "The lead can switch"
        if self.low.gap == 0 or self.high.gap == 0:
            return "Reachable tie, no switch"
        return f"{self.start.higher} stays higher"

    @property
    def minimum_input(self) -> Fraction | None:
        """Smallest budget expressible by the CLI that includes an exact tie."""
        if self.tie is None:
            return None
        moved = self.tie.moved
        return Fraction(-(-10_000 * moved.numerator // moved.denominator), 10_000)

    def summary(self) -> dict:
        return {"groups": len(self.start.weights), "blend": percent(self.blend), "limit": percent(self.limit),
                "start": percent(self.start.gap, points=True), "low": percent(self.low.gap, points=True),
                "high": percent(self.high.gap, points=True), "verdict": self.verdict,
                "nearest_tie": percent(self.tie.moved) if self.tie else None,
                "minimum_input": percent(self.minimum_input) if self.tie else None,
                "tie_within_limit": self.tie is not None and self.tie.moved <= self.limit}


def evaluate(rates: Breakdown, blend: Fraction, limit: Fraction) -> Range:
    """Exact extremes in a total variation ball. Zero final weights are allowed."""
    if any(not isinstance(f, Fraction) or not 0 <= f <= 1 for f in (blend, limit)):
        raise ValueError("Choose percentages from 0 to 100.")
    groups = rates.groups
    base = tuple((1 - blend) * g.weight_a + blend * g.weight_b for g in groups)
    gaps = tuple(g.change for g in groups)

    def measure(weights: Shares) -> Scenario:
        moved = sum((abs(s - t) for s, t in zip(base, weights, strict=True)), ZERO) / 2
        pairs = tuple(zip(groups, weights, strict=True))
        return Scenario(weights, moved, sum((w * g.a.rate for g, w in pairs), ZERO),
                        sum((w * g.b.rate for g, w in pairs), ZERO))

    start = measure(base)

    def move(direction: int, *, stop_at_tie: bool = False) -> Scenario | None:
        # Send to one best recipient. A donor with smaller signed gap always gives
        # at least as much improvement per unit as any later donor in this order.
        order = sorted(range(len(base)), key=lambda i: direction * gaps[i])
        target = order[-1]
        shares = list(base)
        remaining = ONE if stop_at_tie else limit
        margin = direction * start.gap
        for donor in order:
            gain = direction * (gaps[target] - gaps[donor])
            if not gain or not remaining or (stop_at_tie and not margin):
                break
            amount = min(shares[donor], remaining)
            if stop_at_tie:
                amount = min(amount, -margin / gain)
            shares[donor] -= amount
            shares[target] += amount
            remaining -= amount
            margin += amount * gain
        if stop_at_tie and margin:
            return None
        return measure(tuple(shares))

    low, high = move(-1), move(1)
    if low is None or high is None:
        raise ValueError("Missing bounded comparison.")
    tie = start if not start.gap else move(-1 if start.gap > 0 else 1, stop_at_tie=True)
    return Range(start, low, high, tie, limit, blend)


@dataclass(frozen=True, slots=True)
class Analysis:
    joined: Join
    hits: Pair
    totals: Pair
    rates: Breakdown
    result: Range


def analyze(joined: Join, hits: Pair, totals: Pair, blend: Fraction, limit: Fraction) -> Analysis:
    rates = compare_rates(joined, hits, totals)
    return Analysis(joined, hits, totals, rates, evaluate(rates, blend, limit))


def example(blend: Fraction = Fraction(1, 2), limit: Fraction = Fraction(7, 100)) -> Analysis:
    keys, hits, totals = MAPPING
    return analyze(align(delimited(A, ","), delimited(B, "\t"), keys), hits, totals, blend, limit)


def percentage(value: str) -> Fraction:
    if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,2})?", value) and Fraction(value) <= 100:
        return Fraction(value) / 100
    raise argparse.ArgumentTypeError("Choose 0 through 100 with at most two decimal places.")


def samples(folder: Path) -> None:
    path = folder.absolute()
    if not local(path) or path.exists() or path.resolve() != path or not path.parent.is_dir():
        raise ValueError("Choose a new local folder.")
    path.mkdir()
    for name, data in (("Before.csv", A), ("After.tsv", B)):
        if path.resolve(strict=True) != path:
            raise ValueError("The destination changed.")
        with (path / name).open("xb") as stream:
            stream.write(data)
    inputs = read(path / "Before.csv"), read(path / "After.tsv")
    if align(*inputs, MAPPING[0]) != example().joined:
        raise ValueError("Practice files differ.")


def action(args: argparse.Namespace) -> int:
    if args.example:
        if args.files or args.key or args.hits or args.total or args.no_header:
            raise ValueError("Choose the example or a complete file pair.")
        study = example(args.blend, args.move)
    else:
        if (len(args.files) != 2 or not args.key or len(args.key) > 3
                or not args.hits or not args.total or args.samples):
            raise ValueError("Provide all mappings for two files.")
        tables = tuple(read(p.absolute(), header=not args.no_header) for p in args.files)
        study = analyze(align(*tables, tuple(args.key)), args.hits, args.total, args.blend, args.move)
    if args.details and not (args.output or args.check):
        raise ValueError("Details require an HTML comparison.")
    if args.samples:
        samples(args.samples)
    if args.output or args.check:
        from examples.shift_page import render

        path = (args.output or args.check).absolute()
        validate_path(path, existing=bool(args.check))
        data = render(study, args.details)
        if args.output:
            with path.open("xb") as stream:
                stream.write(data)
        validate_path(path, existing=True)
        with path.open("rb") as stream:
            if stream.read(len(data) + 1) != data:
                print("Different report.", file=sys.stderr)
                return 3
    print(json.dumps(study.result.summary(), sort_keys=True))
    return int(args.fail_on_tie and study.result.summary()["tie_within_limit"])


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("files", nargs="*", type=Path, help="Two local CSV, TSV or .octotable files.")
    cli.add_argument("--key", type=columns, action="append", help="One-based A:B columns. Use up to three keys.")
    cli.add_argument("--hits", type=columns, help="Numerator columns A:B.")
    cli.add_argument("--total", type=columns, help="Denominator columns A:B.")
    cli.add_argument("--blend", type=percentage, default=Fraction(1, 2), help="Percent of B's mix. Default 50.")
    cli.add_argument("--move", type=percentage, default=Fraction(7, 100), help="Percent that may move. Default 7.")
    cli.add_argument("--no-header", action="store_true", help="Treat CSV and TSV headings as data.")
    cli.add_argument("--details", action="store_true", help="Print keys, input counts and cell addresses in the HTML.")
    cli.add_argument("--example", action="store_true", help="Use fictional Harbor Post data.")
    cli.add_argument("--fail-on-tie", action="store_true", help="Exit 1 when equality is attainable within the budget.")
    actions = cli.add_mutually_exclusive_group()
    actions.add_argument("--samples", type=Path, help="Write the two example files to a fresh folder.")
    actions.add_argument("--output", type=Path, help="New HTML report with aggregate rates and margins.")
    actions.add_argument("--check", type=Path, help="Match report bytes without opening it. Exit 3 for a mismatch.")
    try:
        return action(cli.parse_args())
    except (ValueError, OSError, RuntimeError):
        print("Check file limits, paths and mappings. Use one row per group and valid whole counts.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
