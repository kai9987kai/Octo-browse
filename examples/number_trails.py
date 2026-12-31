"""Create or recheck a Number Trails report directly from a local backup, without restoring it."""

from __future__ import annotations

import argparse
import getpass
import sys
import unicodedata
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.backup_review import load, prompt, save  # noqa: E402
from octobrowse.ferry_lesson import FIELD, notices  # noqa: E402
from octobrowse.measurements import parse  # noqa: E402
from octobrowse.number_report import Report, validate_path  # noqa: E402
from octobrowse.number_series import Series  # noqa: E402
from octobrowse.number_trails import discover, scan  # noqa: E402


def output(text: str) -> None:
    # Source titles in imported documents can contain terminal controls.
    line = "".join(c if c == "\n" or not unicodedata.category(c).startswith("C") else "�" for c in text)
    print(line)


def run(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    scope = cli.add_mutually_exclusive_group(required=True)
    scope.add_argument("--example", action="store_true", help="Use nine fictional harbour notices.")
    scope.add_argument("--backup", type=Path, help="Use a local .octopages or .octopagesx file.")
    view = cli.add_mutually_exclusive_group()
    view.add_argument("--source", type=int, help="One-based source number in most recently saved order.")
    view.add_argument("--latest", action="store_true", help="Show the last edition of each source.")
    cli.add_argument("--names", action="store_true", help="List candidate field labels instead of reading values.")
    cli.add_argument("--details", action="store_true", help="Include source details and exact fields.")
    cli.add_argument("--ask-limit", action="store_true", help="Enter an optional upper limit at a hidden prompt.")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--html", type=Path, help="Save to a new unencrypted .html file.")
    action.add_argument("--check", type=Path, help="Compare all bytes with a previously generated report.")
    args = cli.parse_args(argv)
    if args.names and (args.source is not None or args.latest or args.details or args.ask_limit or args.check
                       or args.html):
        cli.error("Use --names separately from report options.")
    try:
        # Archives intentionally omit database row IDs. Use local ordinals in
        # archive order, without restoring or changing a Saved Pages database.
        pages = notices() if args.example else tuple(
            replace(page, id=i) for i, page in enumerate(load(args.backup, "Saved Pages"), 1)
        )
        if args.names:
            result = discover(pages)
            for label in result.labels:
                output(f"{label.name}   ·   {label.editions} editions   ·   {label.sources} sources"
                       f"   ·   {label.changes} changed of {label.comparisons} pairs   ·   {label.equivalent} rewrites")
            if result.limited:
                print("Label list limited. You can still enter another field name.")
            return 0
        label = FIELD if args.example else prompt("Field name (hidden) ")
        limit = parse(prompt("Upper limit with unit (hidden) ").strip()) if args.ask_limit else None
        if args.ask_limit and not limit:
            raise ValueError("Invalid limit.")
        data = scan(pages, label)
        index = (args.source if args.source is not None else 1) - 1
        if not 0 <= index < len(data.sources):
            raise ValueError("Invalid source.")
        series = Series.select(data, None if args.latest else data.sources[index], limit)
        report = Report(series, args.details, args.example)
        if args.check:
            if not report.matches(args.check):
                print("Different report. Check the copies, field, limit, source and disclosure options.")
                return 1
            print("Exact document match. This checks the displayed data only and cannot establish authorship.")
        elif args.html:
            validate_path(args.html, existing=False)
            save(args.html, report.html())
            print("Saved the unencrypted report.")
        else:
            output(report.text())
        return 0
    except (ValueError, OSError, EOFError, getpass.GetPassWarning):
        print("Could not complete the report. Check the file, field, limit and source number. "
              "Use an interactive terminal for hidden prompts and a new filename for export.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(run())
