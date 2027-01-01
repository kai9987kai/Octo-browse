"""Compare two local tables by explicit row keys, without Qt, a browser profile or a network."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from octobrowse.number_report import validate_path  # noqa: E402
from octobrowse.post_lesson import cargo, crossing, rates  # noqa: E402
from octobrowse.table_audit import Audit, Field, audit  # noqa: E402
from octobrowse.table_files import read  # noqa: E402
from octobrowse.table_match import (  # noqa: E402
    CHANGED, EMPTY, EQUAL, LEFT, MATCHED, REPEATED, REVIEW, RIGHT, SAME, Keys, Pair, align,
)
from octobrowse.table_report import Report  # noqa: E402
from octobrowse.tables import Table  # noqa: E402

EXAMPLES = {"deliveries": rates, "mail": cargo, "storm": crossing}
ISSUES = ("Only A", "Only B", "Repeated keys", "Incomplete keys", "Unpaired fields", "Changed", "Check units")
HEADERS = ("State", "Key", "Field", "A", "B", "Cell in A", "Cell in B")


def columns(pair: str) -> Pair:
    if not re.fullmatch(r"[1-9][0-9]?:[1-9][0-9]?", pair):
        raise argparse.ArgumentTypeError("Use a column number for each table, e.g. 1:2.")
    a, b = pair.split(":")
    return int(a) - 1, int(b) - 1


def review(a: Table, b: Table, keys: Keys, *, value: Pair | None = None, details: bool = False) -> Report:
    """List unpaired rows once each. Match value fields by unique heading, never by their position."""
    join = align(a, b, keys)
    counts = join.counts
    title = "Table Lens change review"
    scope = "Only shared fields with unique headings are compared."
    if value is None:
        facts = audit(join)
    else:
        selected = Counter(c.state for c in join.values(value))
        field = Field(*value, selected[CHANGED], selected[REVIEW], selected[EQUAL], selected[SAME])
        facts = Audit((field,), counts[MATCHED], field.units, field.changed, field.units + field.changed)
        title = "Table Lens single field review"
        scope = (f"Only A column {value[0]+1} ({a.headings[value[0]]}) and "
                 f"B column {value[1]+1} ({b.headings[value[1]]}) are compared.")
    shared = sum(f.complete for f in facts.fields)
    if not facts.fields:
        raise ValueError("Include at least one field outside the key.")
    summary = (
        ("Rows in A", len(a.rows)), ("Rows in B", len(b.rows)), ("Paired", counts[MATCHED]),
        ("Only A", counts[LEFT]), ("Only B", counts[RIGHT]), ("Repeated keys", counts[REPEATED]),
        ("Incomplete keys", counts[EMPTY]), ("Shared fields", shared), ("Unpaired fields", len(facts.fields) - shared),
        ("Changed", facts.differences), ("Check units", facts.reviewed), ("Affected pairs", facts.affected),
        ("Same amount", sum(f.equivalent for f in facts.fields)), ("Identical", sum(f.unchanged for f in facts.fields)),
    )
    if not details:
        return Report(title, summary, (), (), (), ())

    def address(t: Table, r: int | None, cols: tuple[int, ...]) -> str:
        return " / ".join(t.address(r, col) for col in cols) if r is not None else "—"

    left, right = zip(*keys, strict=True)
    notes = (
        "Key columns (A to B)  ·  " + ", ".join(f"{i + 1} → {j + 1}" for i, j in keys),
        "Cells count physical rows and cells, including headings. An unpaired row lists its key cells.",
        "Repeated and incomplete counts are row occurrences. Unpaired fields need manual review.",
        scope + " Identical cells are omitted.",
    )
    rows = []
    for link in join.links:
        if link.state != MATCHED:
            rows.append((link.state, link.label, "Row", "", "",
                         address(a, link.a, left), address(b, link.b, right)))
    for f in facts.fields:
        if f.a is None or f.b is None:
            rows.append(("Unpaired field", "", "Heading",
                         "" if f.a is None else f"{f.a + 1} · {a.headings[f.a]}",
                         "" if f.b is None else f"{f.b + 1} · {b.headings[f.b]}", "", ""))
            continue
        for change in join.values((f.a, f.b)):
            if change.link.state == MATCHED and change.state != SAME:
                rows.append((change.state, change.link.label, a.headings[f.a], change.before or "", change.after or "",
                             address(a, change.link.a, (f.a,)), address(b, change.link.b, (f.b,))))
    return Report(title, summary, (a, b), notes, HEADERS, tuple(rows))


def action(args: argparse.Namespace) -> int:
    if args.example:
        if args.files or args.key or args.no_header:
            raise ValueError("Use either a built-in example or a file pair with explicit keys.")
        a, b = EXAMPLES[args.example]()
        keys = ((0, 0), (1, 1)) if args.example == "mail" else ((0, 0),)
    else:
        if len(args.files) != 2 or not args.key or len(args.key) > 3:
            raise ValueError("Choose two tables and one to three --key A:B pairs.")
        a, b = (read(p.absolute(), header=not args.no_header) for p in args.files)
        keys = tuple(args.key)
    if args.details and not (args.output or args.check):
        raise ValueError("Use --details only with a file destination or a report to verify.")
    if args.no_header and args.value is None:
        raise ValueError("Specify --value A:B for headerless files.")
    report = review(a, b, keys, value=args.value, details=args.details)
    if args.output:
        path = args.output.absolute()
        validate_path(path, existing=False)
        encoded = report.render(args.details).encode()
        with path.open("xb") as stream:
            stream.write(encoded)
        if not report.matches(path, args.details):
            raise ValueError("The new report did not match the comparison.")
    if args.check and not report.matches(args.check.absolute(), args.details):
        print("Report differs from the current comparison.", file=sys.stderr)
        return 3
    stats = dict(report.counts)
    print(json.dumps(stats, sort_keys=True))
    return int(args.fail_on_change and any(stats[k] for k in ISSUES))


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("files", type=Path, nargs="*", help="A B, UTF-8 CSV, TSV or .octotable.")
    cli.add_argument("--key", type=columns, action="append", help="One-based key columns A:B. Repeat up to 3 times.")
    cli.add_argument("--value", type=columns, help="Compare just these two columns A:B, regardless of their headings.")
    cli.add_argument("--no-header", action="store_true", help="Read CSV/TSV without headings. Requires --value.")
    cli.add_argument("--example", choices=EXAMPLES, help="Try a fictional Harbor Post comparison.")
    cli.add_argument("--details", action="store_true", help="Include names, fingerprints and cell values in HTML.")
    cli.add_argument("--fail-on-change", action="store_true", help="Exit 1 on differences or unresolved matches.")
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--output", type=Path, help="Create a new offline HTML report. Counts only by default.")
    output.add_argument("--check", type=Path, help="Compare report bytes without opening the page. Exit 3 on mismatch.")
    try:
        return action(cli.parse_args())
    except (ValueError, OSError, RuntimeError):
        # No path, file contents, broken text or parser exceptions on shared runners.
        print("Could not compare. Check file format, limits, paths, permissions and key columns.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
