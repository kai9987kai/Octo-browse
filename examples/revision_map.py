"""Trace exact paragraphs through a local Saved Pages backup without restoring or navigating."""

from __future__ import annotations

import argparse
import getpass
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.backup_review import load, local, prompt, save  # noqa: E402
from examples.number_trails import output  # noqa: E402
from octobrowse.number_report import validate_path  # noqa: E402
from octobrowse.reading_plan import plan  # noqa: E402
from octobrowse.reading_routes import routes  # noqa: E402
from octobrowse.revision_map import FILTERS, KINDS, RevisionMap, scan  # noqa: E402
from octobrowse.revision_report import Report  # noqa: E402
from octobrowse.ridge_lesson import GLASS, guides  # noqa: E402
from octobrowse.saved_pages import SavedPage, source_key  # noqa: E402


def sources(path: Path | None) -> tuple[tuple[SavedPage, ...], ...]:
    if path is None:
        return (guides(),)
    if not local(path) or path.resolve() != path.absolute():
        raise ValueError("Choose an ordinary local file.")
    groups: dict[str, list[SavedPage]] = {}
    for i, copy in enumerate(load(path, "Saved Pages"), 1):
        # Backups have no database row IDs. Number them by original archive position.
        key = source_key(copy.page.url)
        versions = groups.pop(key, [])
        versions.append(replace(copy, id=i))
        groups[key] = versions
    return tuple(tuple(v) for v in reversed(groups.values()))


def listing(chart: RevisionMap, mode: str, query: str, details: bool):
    rows = chart.select(mode, query)
    print(f"{len(rows):,} of {len(chart.tracks):,} exact paragraphs in {len(chart.versions)} versions")
    for i in rows:
        t = chart.tracks[i]
        reversal = "   ·   Reversal" if t.turns or t.endpoints else ""
        preview = "   ·   " + " ".join(t.text[:160].split()) if details else ""
        output(f"Row {i + 1}   ·   {KINDS[t.kind]}   ·   {len(t.places)} occurrences"
               f" in {t.present.bit_count()} saves{reversal}{preview}")


def run(arguments: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--example", action="store_true", help="Use six original Ridge Line guides.")
    mode.add_argument("--backup", type=Path, help="Choose a local .octopages or .octopagesx file.")
    cli.add_argument("--sources", action="store_true", help="List sources in most recently saved order.")
    cli.add_argument("--source", type=int, help="Choose a source by number. Defaults to 1.")
    cli.add_argument("--interval", type=int, nargs=2, metavar=("FIRST", "LAST"),
                     help="Version numbers in save order, starting at 1, both included.")
    cli.add_argument("--list", choices=tuple(FILTERS), help="List paragraph numbers for a given filter.")
    cli.add_argument("--ask", action="store_true", help="Also filter the list with a hidden text prompt.")
    cli.add_argument("--row", type=int, help="Choose a one-based paragraph number from the list.")
    cli.add_argument("--turn", type=int, help="Choose an order comparison, starting at 1. Ends are listed first.")
    cli.add_argument("--details", action="store_true", help="Include source titles or full citations in reports.")
    file = cli.add_mutually_exclusive_group()
    file.add_argument("--plan", action="store_true",
                      help="Fewest saves for a row or filtered list. Defaults to changed paragraphs. Counts only.")
    file.add_argument("--routes", nargs="*", type=int, metavar="SAVE",
                      help="Count shortest plans and include any listed saves. Use numbers within this interval.")
    file.add_argument("--html", type=Path, help="Create a new, unencrypted local report.")
    file.add_argument("--check", type=Path, help="Compare the exact bytes of an existing report.")
    args = cli.parse_args(arguments)
    planning = args.plan or args.routes is not None
    if planning and (args.sources or args.details or args.turn is not None):
        cli.error("Use --plan or --routes without --sources, --details or --turn.")
    if args.sources and any(x is not None for x in (args.source, args.interval, args.list)):
        cli.error("Use --sources separately from an interval.")
    if args.ask and not args.list:
        cli.error("Use --ask with --list.")
    if (args.sources or args.list) and any(x is not None for x in (args.row, args.turn, args.html, args.check)):
        cli.error("List and report options are separate.")
    try:
        groups = sources(args.backup)
        if args.sources:
            for i, seq in enumerate(groups, 1):
                title = f"   ·   {seq[-1].page.title}" if args.details else ""
                output(f"Source {i}   ·   {len(seq)} saves{title}")
            return 0
        source = 1 if args.source is None else args.source
        if not 1 <= source <= len(groups):
            raise ValueError("No source.")
        pages = groups[source - 1]
        first, last = args.interval or (1, len(pages))
        if not 1 <= first < last <= len(pages):
            raise ValueError("Invalid interval.")
        chart = scan(pages[first - 1:last])
        query = prompt("Filter saved text (hidden) ") if args.ask else ""
        if planning:
            rows = chart.select(args.list or "changed", query) if args.row is None else (args.row - 1,)
            if rows:
                reading = plan(chart, rows)
                if args.routes is None:
                    output(reading.text())
                else:
                    output(routes(reading, tuple(v - 1 for v in args.routes)).text())
            else:
                print("No paragraphs match this filter. Choose another list or interval.")
            return 0
        if args.list:
            listing(chart, args.list, query, args.details)
            return 0
        if args.row is None and args.example and not args.interval:
            index = chart.select("all", GLASS)[0]
        elif args.row is None:
            listing(chart, "changed", "", args.details)
            if not args.check and not args.html and args.turn is None:
                return 0
            raise ValueError("Choose --row.")
        else:
            index = args.row - 1
        if not 0 <= index < len(chart.tracks):
            raise ValueError("Invalid row.")
        t = chart.tracks[index]
        choices = tuple(dict.fromkeys(((t.endpoints,) if t.endpoints else ()) + t.turns))
        if args.turn is not None and not 1 <= args.turn <= len(choices):
            raise ValueError("Invalid reversal.")
        turn = choices[(args.turn or 1) - 1] if choices else None
        report = Report(chart, index, turn, args.details, args.example)
        if args.check:
            if not report.matches(args.check):
                print("Different report. Check the source, versions, paragraph and disclosure options.")
                return 1
            print("Exact document match. The check covers the displayed data and cannot establish authorship.")
        elif args.html:
            validate_path(args.html, existing=False)
            save(args.html, report.html())
            print("Saved a new unencrypted HTML report.")
        else:
            output(report.text())
        return 0
    except (ValueError, OSError, EOFError, getpass.GetPassWarning):
        print("Could not complete Revision Map. Check the local file, source, interval, row and order comparison. "
              "Use a new output name and an interactive terminal for protected files.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(run())
