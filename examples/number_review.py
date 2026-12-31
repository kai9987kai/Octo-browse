"""Compare one field in two Saved Pages backups. Only count steps in a verified continuation."""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from dataclasses import dataclass, replace
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.backup_review import Source, compare, load, local, prompt, save  # noqa: E402
from examples.number_trails import output  # noqa: E402
from octobrowse.ferry_lesson import FIELD, notices  # noqa: E402
from octobrowse.measurements import Quantity, parse  # noqa: E402
from octobrowse.number_report import MAX_REPORT_BYTES, validate_path  # noqa: E402
from octobrowse.number_trails import Reading, Trail, scan  # noqa: E402
from octobrowse.saved_pages import MAX_COPIES, SavedPage  # noqa: E402

TEMPLATE = ROOT / "examples/number_review.html"
CONTINUES = "B continues A"


def relation(source: Source) -> str:
    """Record tokens are local to a source and shared only for equal archive records."""
    if not source.left:
        return "Only in B"
    if not source.right:
        return "Only in A"
    a = tuple(row.token for row in source.left)
    b = tuple(row.token for row in source.right)
    if a == b:
        return "Same history"
    if b[:len(a)] == a:
        return CONTINUES
    if a[:len(b)] == b:
        return "B ends earlier in A"
    if len(a) == len(b) == source.shared:
        return "Reordered copies"
    return "Different histories"


@dataclass(frozen=True, slots=True)
class Endpoint:
    position: int
    reading: str

    @classmethod
    def of(cls, row: Reading) -> Endpoint:
        return cls(row.edition.copy_id, row.display)


@dataclass(frozen=True, slots=True)
class Step:
    start: Endpoint
    end: Endpoint
    description: str
    comparable: bool
    changed: bool
    limit: str


@dataclass(frozen=True, slots=True)
class Comparison:
    condition: str
    first: Endpoint | None
    second: Endpoint | None
    steps: tuple[Step, ...]
    returned: bool

    @property
    def changes(self) -> int:
        return sum(step.changed for step in self.steps)

    @property
    def withheld(self) -> int:
        return sum(not step.comparable for step in self.steps)

    @property
    def crossings(self) -> int:
        return sum(step.limit == "Crossed" for step in self.steps)

    def summary(self) -> str:
        if not self.steps:
            return "No new steps established"
        result = f"Changes {self.changes} · Withheld {self.withheld}"
        if any(step.limit for step in self.steps):
            eligible = sum(step.limit in ("Crossed", "Same side") for step in self.steps)
            result += (f" · Limit crossings {self.crossings} of {eligible} checked"
                       if eligible else " · Limit unavailable")
        return result + (" · Returned to the starting value" if self.returned else "")


def _steps(rows: tuple[Reading, ...], threshold: Quantity | None) -> tuple[Step, ...]:
    # Rows include the final common copy. Never bridge an omitted or repeated field.
    trail = Trail(rows)
    hits = set(trail.crossings(threshold)) if threshold else set()
    result = []
    for index, row in enumerate(rows[1:], 1):
        edge = trail.at(index)
        status = ""
        if threshold:
            status = "Unavailable"
            if edge.delta and edge.delta.kind == threshold.kind:
                status = "Crossed" if index in hits else "Same side"
        result.append(Step(Endpoint.of(rows[index - 1]), Endpoint.of(row), edge.description,
                           edge.delta is not None, edge.changed, status))
    return tuple(result)


def review(a: tuple[SavedPage, ...], b: tuple[SavedPage, ...], label: str,
           threshold: Quantity | None = None) -> tuple[Comparison, ...]:
    """Use the archive positions for joins. Do not expose addresses, metadata or unmatched text."""
    def index(rows: tuple[SavedPage, ...]) -> dict[int, Reading]:
        if len(rows) > MAX_COPIES:
            raise ValueError("Too many saved copies.")
        sources = scan((replace(p, id=i) for i, p in enumerate(rows, 1)), label).sources
        return {row.edition.copy_id: row for source in sources for row in source.readings}

    left, right = index(a), index(b)
    result = []
    for source in compare(a, b):
        condition = relation(source)
        first = left[source.left[-1].number] if source.left else None
        last = right[source.right[-1].number] if source.right else None
        steps = ()
        returned = False
        if condition == CONTINUES:
            suffix = tuple(right[item.number] for item in source.right[len(source.left) - 1:])
            steps = _steps(suffix, threshold)
            returned = bool(first and last and first.value == last.value and all(s.comparable for s in steps)
                            and any(s.changed for s in steps))
        result.append(Comparison(condition, Endpoint.of(first) if first else None,
                                 Endpoint.of(last) if last else None, steps, returned))
    return tuple(result)


def point(name: str, value: Endpoint | None) -> str:
    return f"{name} #{value.position} · {value.reading}" if value else f"{name} · No copy"


def lines(rows: tuple[Comparison, ...]) -> str:
    result = []
    for i, row in enumerate(rows, 1):
        result.append(f"Source {i} · {row.condition}")
        result.append(f"  {point('A', row.first)}    {point('B', row.second)}")
        result.append("  " + row.summary())
        for step in row.steps:
            suffix = f" · {step.limit}" if step.limit else ""
            result.append(f"    {point('B', step.start)} → {point('B', step.end)} · {step.description}{suffix}")
    return "\n".join(result) if rows else "No saved copies in either backup."


def _card(index: int, row: Comparison) -> str:
    parts = [f'<section><h2>Source {index:02d}</h2><p class="state">{escape(row.condition)}</p>']
    for side, item in (("A", row.first), ("B", row.second)):
        position = f" · #{item.position}" if item else ""
        value = escape(item.reading) if item else "No copy"
        parts.append(f'<div class="value"><small>{side}{position}</small><strong>{value}</strong></div>')
    parts.append(f'<p class="summary">{escape(row.summary())}</p>')
    if row.steps:
        parts.append('<details open><summary>Inspect steps in B</summary><ol>')
        for item in row.steps:
            kind = "change" if item.changed else "steady" if item.comparable else "gap"
            value = escape(item.description)
            extra = f" · {escape(item.limit)}" if item.limit else ""
            parts.append(f'<li class="{kind}"><span>{escape(point("B", item.start))}</span>'
                         f'<span>→ {escape(point("B", item.end))}</span><b>{value}{extra}</b></li>')
        parts.append('</ol></details>')
    parts.append("</section>")
    return "".join(parts)


def render(rows: tuple[Comparison, ...], label: str, threshold: Quantity | None = None) -> str:
    context = {
        "label": escape(label),
        "limit": escape("Upper limit · " + threshold.display()) if threshold else "No upper limit",
        "sources": str(len(rows)),
        "continued": str(sum(bool(row.steps) for row in rows)),
        "changes": str(sum(row.changes for row in rows)),
        "withheld": str(sum(row.withheld for row in rows)),
        "cards": "".join(_card(i, row) for i, row in enumerate(rows, 1)) or "<p>Both backups are empty.</p>",
    }
    # Only substitute slots in the trusted template. A label may itself contain a slot name.
    template = TEMPLATE.read_text(encoding="utf-8")
    document = re.sub(r"{{(\w+)}}", lambda m: context[m[1]], template)
    if len(document.encode("utf-8")) > MAX_REPORT_BYTES:
        raise ValueError("Report exceeds the size limit.")
    return document


def matches(path: Path, document: str) -> bool:
    validate_path(path, existing=True)
    expected = document.encode("utf-8")
    if path.stat().st_size != len(expected):
        return False
    with path.open("rb") as stream:
        return stream.read(len(expected) + 1) == expected


def archive(path: Path, side: str) -> tuple[SavedPage, ...]:
    if not local(path) or path.resolve(strict=True) != path.absolute():
        raise ValueError("Use a regular local archive.")
    return load(path, side)


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backups", type=Path, nargs="*", help="Two local backups in A, B order.")
    parser.add_argument("--example", action="store_true", help="Compare the first four notices with all nine.")
    parser.add_argument("--ask-limit", action="store_true", help="Prompt privately for an upper limit and unit.")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--html", type=Path, help="Write a new unencrypted local HTML document.")
    choice.add_argument("--check", type=Path, help="Check a report byte for byte without loading it as a web page.")
    args = parser.parse_args(argv)
    if len(args.backups) != (0 if args.example else 2):
        parser.error("Choose two backups or use --example by itself.")
    try:
        if args.example:
            b = notices()
            a, label = b[:4], FIELD
        else:
            a, b = (archive(path, side) for path, side in zip(args.backups, "AB", strict=True))
            label = prompt("Field name (hidden) ").strip()
        threshold = parse(prompt("Upper limit and unit (hidden) ").strip()) if args.ask_limit else None
        if args.ask_limit and threshold is None:
            raise ValueError("Unknown limit.")
        rows = review(a, b, label, threshold)
        if args.html or args.check:
            document = render(rows, label, threshold)
            if args.check:
                if not matches(args.check, document):
                    print("Different report. Check file order, field and limit.")
                    return 1
                print("Exact displayed report match. This cannot establish authorship or completeness.")
            else:
                validate_path(args.html, existing=False)
                save(args.html, document)
                print("Saved the unencrypted comparison.")
        else:
            output(lines(rows))
        return 0
    except (ValueError, OSError, EOFError, getpass.GetPassWarning):
        print("Could not compare. Check local files, hidden prompts, field and limit. "
              "Choose a new filename to save.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(run())
