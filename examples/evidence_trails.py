"""Trace five supported quotations in six fictional copies. Use --check for a smoke test."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.trail_lesson import DEPARTURE, TITLE, lesson  # noqa: E402
from octobrowse.trail_pack import coverage, plan  # noqa: E402
from octobrowse.trail_transfer import prepare  # noqa: E402
from octobrowse.trail_wording import possible_edit  # noqa: E402
from octobrowse.trails import CATEGORIES, LABELS  # noqa: E402


def demonstrate() -> str:
    library, pages = lesson()
    selected = prepare(library.boards.current, library, pages)
    scan = selected.scan
    copies = plan(scan)
    latest, compact = (coverage(scan, which) for which in (scan.latest, copies.selected))
    row = next(i for i, track in enumerate(scan.tracks) if track.item.quote == DEPARTURE)
    positions = scan.tracks[row].positions
    match = scan.detail(row, positions[0])
    current = pages[positions[-1]]
    change = possible_edit(DEPARTURE, current.page.text)
    if (len(scan.tracks) != 6 or scan.partial or not copies.minimum or len(copies.selected) != 2
            or scan.detail(row, positions[-1]).status != "missing" or match.matched_text != DEPARTURE
            or not change or not change.different_numbers or "23:15" not in change.text
            or current.page.text[change.start:change.end] != change.text
            or latest.located != 2 or compact.strongest != 5
            or selected.select({n["id"] for n in library.notes}, set(copies.selected)).library != library):
        raise ValueError("Unexpected evidence or transfer selection.")
    lines = [TITLE, "Fictional sources, oldest to newest", ""]
    for track in scan.tracks:
        states = " -> ".join(LABELS[track.status(i)] for i in track.positions)
        lines.append(f"{track.item.title} ({CATEGORIES[track.category]})")
        if states:
            lines.append("  " + states)
    lines += [
        "", f"Original [{match.start}, {match.end})   {DEPARTURE}",
        f"Possible edit [{change.start}, {change.end})   {change.text}",
        "The original wording is absent from the latest copy. Check the source before relying on either time.",
        "", f"Latest copies locate {latest.located} of {latest.quotes} quotations.",
        f"Match quotes locates {compact.strongest} in {compact.copies} earlier copies.",
        *(f"  {pages[i].page.title}" for i in copies.selected),
        "Choose All copies to keep the revision history. No files were written.",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    result = demonstrate()
    print("Evidence Trails lesson passed." if "--check" in sys.argv else result)
