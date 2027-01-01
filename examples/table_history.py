"""Follow one column in 3–12 local tables. File order is explicit. No Qt or browser history is used."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples import harbor_workspace, history_page  # noqa: E402
from examples.backup_review import local  # noqa: E402
from octobrowse.number_report import validate_path  # noqa: E402
from octobrowse.table_files import delimited, read  # noqa: E402
from octobrowse.table_match import (  # noqa: E402
    CHANGED, EQUAL, MATCHED, REVIEW, SAME, Key, align, common,
)
from octobrowse.tables import Table  # noqa: E402

# A normalised snapshot made with a different column order. Its headings identify the fields.
JUNE = """Mass,Bag,Shift,Pier
0.8 kg,Blue,Dusk,North
300 g,Gold,Dusk,West
0.4 kg,Blue,Dusk,West
1 h,Blue,Dawn,West
700 g,Gold,Dusk,North
450 g,Gold,Dawn,West
900 g,Gold,Dawn,North
1 kg,Blue,Dawn,North
0.3 kg,Blue,Dawn,East
"""
Columns = tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Edition:
    table: Table = field(repr=False)
    keys: Columns
    value: int

    def key(self, row: int) -> Key:
        return tuple(self.table.rows[row][c] for c in self.keys)


@dataclass(frozen=True, slots=True)
class Track:
    key: Key = field(repr=False)
    rows: tuple[tuple[int, ...], ...]
    steps: tuple[str, ...]
    verdict: str
    endpoints: str


@dataclass(frozen=True, slots=True)
class History:
    editions: tuple[Edition, ...]
    tracks: tuple[Track, ...] = field(repr=False)
    incomplete: tuple[tuple[int, int], ...] = field(repr=False)

    def counts(self) -> dict[str, int]:
        counts = Counter(t.verdict for t in self.tracks)
        steps = Counter(s for t in self.tracks for s in t.steps)
        return {
            "Editions": len(self.editions), "Rows": sum(len(e.table.rows) for e in self.editions),
            "Keys": len(self.tracks), "Incomplete key rows": len(self.incomplete),
            **{k: counts[k] for k in ("Returned", "Different", "Steady", "Review")},
            "Changed steps": steps[CHANGED], "Equivalent steps": steps[EQUAL], "Identical steps": steps[SAME],
            "Unit checks": steps[REVIEW], "Missing steps": steps["Missing"],
            "Repeated steps": steps["Repeated"], "Blank steps": steps["Blank"],
        }


def resolve(tables: tuple[Table, ...], columns: Columns) -> Columns:
    """A single zero-based index means match that heading. A full list is an explicit mapping."""
    if (not isinstance(columns, tuple) or len(columns) not in (1, len(tables))
            or any(type(c) is not int or not 0 <= c < t.width for c, t in zip(columns, tables, strict=False))):
        raise ValueError("Specify one field or one field for each edition.")
    if len(columns) > 1:
        return columns
    first, = columns
    try:
        return (first, *(dict(common(tables[0], t))[first] for t in tables[1:]))
    except KeyError as exc:
        raise ValueError("A heading is missing or ambiguous. Use explicit mappings.") from exc


def edges(a: Edition, b: Edition) -> dict[Key, str]:
    """Use Table Lens for each real comparison, with blank values treated as missing evidence."""
    join = align(a.table, b.table, tuple(zip(a.keys, b.keys, strict=True)))
    result = {}
    for change in join.values((a.value, b.value)):
        link = change.link
        if not all(link.key):
            continue
        if max(link.counts) > 1:
            state = "Repeated"
        elif link.state != MATCHED:
            state = "Missing"
        elif not change.before or not change.after:
            state = "Blank"
        else:
            state = change.state
        result[link.key] = state
    return result


def trace(tables: tuple[Table, ...], keys: tuple[Columns, ...], value: Columns) -> History:
    """Respect first appearance. Preserve the evidence even when a whole series cannot be classified."""
    if (not isinstance(tables, tuple) or not 3 <= len(tables) <= 12 or any(type(t) is not Table for t in tables)
            or not isinstance(keys, tuple) or not 1 <= len(keys) <= 3):
        raise ValueError("Use 3–12 tables and one to three key fields.")
    fields = [resolve(tables, k) for k in keys]
    values = resolve(tables, value)
    editions = tuple(Edition(t, tuple(k[i] for k in fields), values[i]) for i, t in enumerate(tables))
    # Pair validation here also enforces separate, nonrepeating key and value columns in every edition.
    adjacent = [edges(editions[i - 1], editions[i]) for i in range(1, len(editions))]
    ends = edges(editions[0], editions[-1])
    indexes: list[dict[Key, list[int]]] = []
    order: dict[Key, None] = {}
    incomplete = []
    for i, edition in enumerate(editions):
        rows: dict[Key, list[int]] = defaultdict(list)
        for row in range(len(edition.table.rows)):
            key = edition.key(row)
            if all(key):
                order.setdefault(key)
                rows[key].append(row)
            else:
                incomplete.append((i, row))
        indexes.append(rows)
    tracks = []
    for key in order:
        steps = tuple(pair.get(key, "Missing") for pair in adjacent)
        endpoints = ends.get(key, "Missing")
        if any(s not in (SAME, EQUAL, CHANGED) for s in (*steps, endpoints)):
            verdict = "Review"
        elif endpoints == CHANGED:
            verdict = "Different"
        elif CHANGED in steps:
            verdict = "Returned"
        else:
            verdict = "Steady"
        positions = tuple(tuple(rows.get(key, ())) for rows in indexes)
        tracks.append(Track(key, positions, steps, verdict, endpoints))
    return History(editions, tuple(tracks), tuple(incomplete))


def example() -> History:
    tables = (delimited(harbor_workspace.APRIL, ","), delimited(harbor_workspace.MAY, "\t"),
              delimited(JUNE.encode(), ","))
    return trace(tables, ((0,), (1,), (2,)), (3,))


def mapping(text: str) -> Columns:
    if not re.fullmatch(r"[1-9][0-9]?(?::[1-9][0-9]?){0,11}", text):
        raise argparse.ArgumentTypeError("Use column 1 or mappings like 1:3:2.")
    return tuple(int(n) - 1 for n in text.split(":"))


def samples(folder: Path) -> None:
    """Make a new folder with only the three fictional comparison inputs."""
    dest = folder.absolute()
    if (not local(dest) or dest.exists() or dest.resolve() != dest or not dest.parent.is_dir()
            or dest.parent.resolve(strict=True) != dest.parent):
        raise ValueError("Choose a new local folder.")
    dest.mkdir(exist_ok=False)
    files = (("April.csv", harbor_workspace.APRIL), ("May.tsv", harbor_workspace.MAY), ("June.csv", JUNE.encode()))
    for name, data in files:
        if dest.resolve(strict=True) != dest:
            raise ValueError("The destination changed.")
        with (dest / name).open("xb") as stream:
            stream.write(data)
    tables = tuple(read(dest / name) for name, _ in files)
    if trace(tables, ((0,), (1,), (2,)), (3,)) != example():
        raise ValueError("The practice files differ.")


def action(args: argparse.Namespace) -> int:
    if args.samples and (not args.example or args.details):
        raise ValueError("Sample files require the example.")
    if args.example:
        if args.files or args.key or args.value or args.no_header:
            raise ValueError("Use the example or local files.")
        history = example()
    else:
        if not 3 <= len(args.files) <= 12 or not args.value or not 1 <= len(args.key) <= 3:
            raise ValueError("Choose files and fields.")
        tables = tuple(read(p.absolute(), header=not args.no_header) for p in args.files)
        history = trace(tables, tuple(args.key), args.value)
    if args.details and not (args.output or args.check):
        raise ValueError("Details require a report.")
    if args.samples:
        samples(args.samples)
    if args.output or args.check:
        data = history_page.render(history, details=args.details)
        path = (args.output or args.check).absolute()
        if args.output:
            validate_path(path, existing=False)
            with path.open("xb") as stream:
                stream.write(data)
        validate_path(path, existing=True)
        with path.open("rb") as stream:
            if stream.read(len(data) + 1) != data:
                print("The report differs.", file=sys.stderr)
                return 3
    counts = history.counts()
    print(json.dumps(counts, sort_keys=True))
    changed = any(counts[n] for n in ("Returned", "Different", "Review", "Incomplete key rows"))
    return int(args.fail_on_change and changed)


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("files", nargs="*", type=Path, help="Local CSV, TSV or .octotable files in order.")
    cli.add_argument("--example", action="store_true", help="Three fictional Harbor Post editions.")
    cli.add_argument("--no-header", action="store_true", help="Delimited inputs have no headings. Map each column.")
    guide = "One-based column in the first table, matched by unique heading, or all columns in order, e.g. 2:3:1."
    cli.add_argument("--key", type=mapping, action="append", default=[], help=guide + " Repeat for composite keys.")
    cli.add_argument("--value", type=mapping, help=guide)
    cli.add_argument("--fail-on-change", action="store_true", help="Exit 1 for differences, returns or uncertainty.")
    cli.add_argument("--details", action="store_true", help="Include keys, values, addresses and table fingerprints.")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--samples", type=Path, help="With --example, put the three inputs in a new local folder.")
    group.add_argument("--output", type=Path, help="Write a new local HTML report. Counts only unless --details.")
    group.add_argument("--check", type=Path, help="Compare exact report bytes. Exit 3 on mismatch.")
    try:
        return action(cli.parse_args())
    except (ValueError, OSError, RuntimeError):
        print("Check local files, headings, column choices and output limits. No file is overwritten.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
