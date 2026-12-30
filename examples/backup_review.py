"""Compare two explicitly chosen Saved Pages backups without importing either of them."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import unicodedata
import warnings
from collections import Counter
from dataclasses import dataclass, replace
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse import page_archive, protected_backup  # noqa: E402
from octobrowse.phrase_match import Phrases, TextIndex  # noqa: E402
from octobrowse.saved_pages import SavedPage, source_key  # noqa: E402

TEMPLATE = ROOT / "examples/backup_template.html"


@dataclass(frozen=True)
class Row:
    number: int  # archive position starting at 1, never a database ID
    token: int   # local to one source in this single comparison
    counts: tuple[int, ...]


@dataclass(frozen=True)
class Source:
    title: str
    left: tuple[Row, ...]
    right: tuple[Row, ...]
    shared: int
    ordered: int

    @property
    def changed(self) -> bool:
        """Rows can move between sources without changing either source's own sequence."""
        return len(self.left) != self.ordered or len(self.right) != self.ordered

    def difference(self) -> str:
        if not self.changed:
            return "Same copies in order"
        notes = []
        for side, entries in (("first", self.left), ("second", self.right)):
            if len(entries) > self.shared:
                notes.append(f"{len(entries) - self.shared} only in {side}")
        if self.ordered < self.shared:
            notes.append("Order differs")
        return " · ".join(notes)


def overlap(before: tuple[int, ...], after: tuple[int, ...]) -> tuple[int, int]:
    """Count common copies with multiplicity and the largest subset in the same order."""
    shared = sum((Counter(before) & Counter(after)).values())
    lengths = [0] * (len(after) + 1)
    for first in before:
        previous = 0
        for j, second in enumerate(after, 1):
            old = lengths[j]
            lengths[j] = previous + 1 if first == second else max(old, lengths[j - 1])
            previous = old
    return shared, lengths[-1]


def compare(before: tuple[SavedPage, ...], after: tuple[SavedPage, ...],
            phrases: Phrases | None = None, *, titles: bool = False) -> tuple[Source, ...]:
    """Condense verified archives. No text, addresses or timestamps enter the returned rows."""
    groups = {}
    for side, copies in enumerate((before, after)):
        for i, copy in enumerate(copies, 1):
            group = groups.setdefault(source_key(copy.page.url), ([], []))
            group[side].append((i, copy))

    def source(left, right):
        tokens = {}

        def rows(entries):
            for number, copy in entries:
                # Plain and protected archives both omit local IDs and transient excerpts.
                key = (copy.saved_at, replace(copy.page, excerpt=""))
                token = tokens.setdefault(key, len(tokens) + 1)
                counts = ()
                if phrases:
                    counts = TextIndex(copy.page.text, phrases).counts()[:2 if phrases.second else 1]
                yield Row(number, token, counts)

        first, second = tuple(rows(left)), tuple(rows(right))
        latest = (left or right)[-1][1]
        title = ""
        if titles:
            text = "".join(c for c in latest.page.title if not unicodedata.category(c).startswith("C"))
            title = " ".join(text.split())[:140]
        counts = overlap(tuple(r.token for r in first), tuple(r.token for r in second))
        return Source(title, first, second, *counts)

    return tuple(source(a, b) for a, b in groups.values())


def totals(sources: tuple[Source, ...]) -> tuple[int, int, int, int]:
    shared = sum(s.shared for s in sources)
    return (shared, sum(len(s.left) for s in sources) - shared, sum(len(s.right) for s in sources) - shared,
            sum(s.ordered for s in sources))


def summary(sources: tuple[Source, ...], *, differences: bool = False) -> str:
    shared, missing, extra, ordered = totals(sources)
    lines = [f"{shared} shared   {missing} only in first   {extra} only in second   {ordered} shared in order"]
    if differences:
        lines.append(f"Changed sources only   {sum(s.changed for s in sources)} of {len(sources)}")
    for i, source in enumerate(sources, 1):
        if differences and not source.changed:
            continue
        lines.append(f"Source {i}   {len(source.left)} to {len(source.right)} copies   "
                     f"{source.shared} shared   {source.ordered} shared in order   {source.difference()}")
        for name, group in (("First", source.left), ("Second", source.right)):
            values = []
            for row in group:
                matches = " " + "/".join(map(str, row.counts)) if row.counts else ""
                values.append(f"#{row.number}=C{row.token}{matches}")
            lines.append(f"  {name}   " + ("   ".join(values) or "No copies"))
    lines.append("# is the row in that backup. C labels repeat only for equal records within one source.")
    if any(row.counts for s in sources for row in (*s.left, *s.right)):
        lines.append("Numbers after the label are match counts for A and, if entered, B.")
    return "\n".join(lines)


def render(sources: tuple[Source, ...], *, example: bool = False, differences: bool = False) -> str:
    def side(name: str, group: tuple[Row, ...], other: tuple[Row, ...]) -> str:
        here = Counter(r.token for r in group)
        there = Counter(r.token for r in other)
        values = []
        for r in group:
            available, total = there[r.token], here[r.token]
            if not available:
                note, kind = "Only here", "missing"
            elif available < total:
                note, kind = f"{available} of {total} identical copies shared", "partial"
            else:
                note, kind = "Shared", "shared"
            counts = "".join(f'<span class="hit">{label} {n}</span>' for label, n in zip("AB", r.counts, strict=False))
            values.append(f'<li class="{kind}"><span class="token">C{r.token}</span><span>Row {r.number}</span>'
                          f'<strong>{note}</strong>{counts}</li>')
        content = "<ol>" + "".join(values) + "</ol>" if values else "<p>No copies of this source</p>"
        return f"<section><h3>{name} backup</h3>{content}</section>"

    labels = ("Shared copies", "Only in first", "Only in second", "Shared in order")
    tiles = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in zip(labels, totals(sources), strict=True))
    sections = []
    for i, source in enumerate(sources, 1):
        title = f"Source {i}"
        if source.title:
            title += f" · <bdi>{escape(source.title)}</bdi>"
        message = f"{source.shared} shared · {source.ordered} in order · {source.difference()}"
        state = "changed" if source.changed else "same"
        sections.append(f'<details class="{state}" open><summary>{title}<span>{message}</span></summary>'
                        '<div class="pair">'
                        + side("First", source.left, source.right) + side("Second", source.right, source.left)
                        + "</div></details>")
    count = sum(s.changed for s in sources)
    checked = " checked" if differences else ""
    filters = (f'<input type="checkbox" id="changes" autocomplete="off"{checked}>'
               f'<label for="changes">Only changed sources <span>{count} of {len(sources)}</span></label>')
    if not count:
        filters = ('<p class="match">All sources have the same copies in the same order.</p>'
                   if sources else "<p>No saved copies in either backup.</p>")
    text = "Fictional tram transfer" if example else "Two Saved Pages backups"
    if example:
        text += " · A counts 23:40 · B counts 23:15"
    elif any(r.counts for s in sources for r in (*s.left, *s.right)):
        text += " · Letters show the counts for each phrase."
    template = TEMPLATE.read_text("utf-8")
    return (template.replace("{{caption}}", text).replace("{{tiles}}", tiles)
            .replace("{{filters}}", filters).replace("{{sections}}", "".join(sections)))


def example() -> tuple[Source, ...]:
    from octobrowse.trail_lesson import lesson
    from octobrowse.trail_pack import plan
    from octobrowse.trails import trace
    from octobrowse.transfer_review import review

    library, pages = lesson()
    scan = trace(library.boards.current, library.notes, pages)
    selection = plan(scan).selected
    chosen = set(selection) | set(review(scan, selection).for_limit(2).added)
    return compare(pages, tuple(p for i, p in enumerate(pages) if i in chosen), Phrases("23:40", "23:15"),
                   titles=True)


def prompt(label: str) -> str:
    if not sys.stdin.isatty():
        raise ValueError("Interactive terminal required.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(label)


def local(path: Path) -> bool:
    """Do not use a device, alternate stream or network share as an archive or an output on Windows."""
    if os.name == "nt":
        if path.drive.startswith("\\\\") or ":" in str(path)[len(path.drive):]:
            return False
        reserved = os.path.isreserved(path) if hasattr(os.path, "isreserved") else path.is_reserved()
        if reserved:
            return False
    return not path.is_symlink()


def load(path: Path, side: str) -> tuple[SavedPage, ...]:
    suffix = path.suffix.lower()
    if suffix not in {page_archive.SUFFIX, protected_backup.SUFFIX} or not local(path) or not path.is_file():
        raise ValueError("Select a regular backup file.")
    password = prompt(f"{side} backup password (hidden) ") if suffix == protected_backup.SUFFIX else None
    return page_archive.read_backup(path, password=password)


def save(output: Path, document: str) -> None:
    if output.suffix.lower() != ".html" or not local(output):
        raise ValueError("Choose a new HTML file.")
    with open(output, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
        stream.write(document.encode("utf-8"))


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("backups", type=Path, nargs="*", help="First and second .octopages or .octopagesx files")
    cli.add_argument("--example", action="store_true", help="Compare six fictional copies to a four-copy transfer.")
    cli.add_argument("--phrases", action="store_true", help="Prompt for A and optional B. Only counts are shown.")
    cli.add_argument("--html", type=Path, help="Write a new unencrypted offline comparison. Never overwrite.")
    cli.add_argument("--titles", action="store_true", help="Include one source title per group in the HTML.")
    cli.add_argument("--differences", action="store_true",
                     help="Only list changed sources. The HTML filter can be toggled to show all sources.")
    args = cli.parse_args()
    if args.example:
        if args.backups or args.phrases or args.titles:
            cli.error("The example supplies its own backups, phrases and titles.")
        data = example()
    else:
        if len(args.backups) != 2 or (args.titles and not args.html):
            cli.error("Choose two backup files. Optional --titles requires --html.")
        try:
            left, right = load(args.backups[0], "First"), load(args.backups[1], "Second")
        except (OSError, ValueError, EOFError, getpass.GetPassWarning):
            print("Could not verify both backups. Check files, passwords and protected backup support. "
                  "Protected files require an interactive terminal.", file=sys.stderr)
            return 1
        try:
            query = None
            if args.phrases:
                query = Phrases(prompt("Phrase A (hidden) "), prompt("Phrase B (hidden, optional) "))
            data = compare(left, right, query, titles=args.titles)
        except (ValueError, EOFError, OSError, getpass.GetPassWarning):
            print("Use a terminal and one or two distinct phrases of up to 256 characters.", file=sys.stderr)
            return 1
    if args.html:
        try:
            save(args.html, render(data, example=args.example, differences=args.differences))
        except (OSError, ValueError):
            print("Could not save. Choose a new writable .html file.", file=sys.stderr)
            return 1
    print(summary(data, differences=args.differences))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
