"""Rebuild a portable, interactive case study from the original fictional ferry fixtures."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from html import escape
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.campaign_tags import revise  # noqa: E402
from octobrowse.ferry_lesson import FERRY, FIELD, PIER, SHUTTLE, notices  # noqa: E402
from octobrowse.link_basket import Basket  # noqa: E402
from octobrowse.measurements import SCALE, parse  # noqa: E402
from octobrowse.number_series import Series  # noqa: E402
from octobrowse.number_trails import Choice, Trail, scan  # noqa: E402

PAGE = ROOT / "docs/numbers/ISLAND.html"
TEMPLATE = ROOT / "examples/number_template.html"
EVENTS = (
    ("The first timetable", "Keep the unit with the number. An hour and a half is 90 minutes."),
    ("A change of notation", "The number looks different. Converting hours to minutes gives the same crossing time."),
    ("A shorter route", "The first two notices agree. This is the first change in the stated duration."),
    ("A missing field", "There is a price and a departure time here. Neither can tell us how long the crossing takes."),
    ("Two possible sailings", "Both times matter. Select either passage in the app to compare it manually."),
    ("The series resumes", "We have one clear duration again. The missing and repeated fields still break the line."),
    ("Five minutes faster", "Compare the last two clear notices. For a wider comparison, pin edition 3 in the app."),
)
LIMITS = (60, 75, 90)


def controls(group: str, labels: tuple[str, ...], default: int, rules: list[str]) -> str:
    result = []
    for i, label in enumerate(labels):
        active = " checked" if i == default else ""
        name = f"{group}{i}"
        result.append(f'<label><input type="radio" name="{group}" id="{name}"{active}>'
                      f'<span>{escape(label)}</span></label>')
        rules.append(f"main:has(#{name}:checked) .{name}{{display:block}}")
    return "".join(result)


def point(index: int, minutes: int) -> tuple[int, int]:
    return 56 + 84 * index, 25 + 4 * (90 - minutes)


def chart(history: Trail) -> str:
    """Exact minute grid for this lesson alone. No continuous line across a missing value."""
    grid, points, segments, active = [], [], [], []
    for minutes in (*reversed(LIMITS), 55):
        _, y = point(0, minutes)
        grid.append(f'<text x="31" y="{y + 5}" text-anchor="end">{minutes}</text>'
                    f'<path class="rule" d="M44 {y}H574"/>')
    for j, minutes in enumerate(LIMITS):
        _, y = point(0, minutes)
        grid.append(f'<path class="layer limit{j} threshold" d="M44 {y}H574"/>')
    last = None
    for i, row in enumerate(history.readings):
        x, _ = point(i, 55)
        grid.append(f'<text x="{x}" y="207" text-anchor="middle">{i + 1}</text>')
        if row.value is None:
            last = None
            y = 165
            points.append(f'<path class="gap" d="M{x-6} {y}h12"/>')
        else:
            minutes, remainder = divmod(row.value.amount, 60 * SCALE)
            if remainder or not 55 <= minutes <= 90:
                raise ValueError("Review the lesson scale.")
            x, y = point(i, minutes)
            if last:
                segments.append(f'<path class="series" d="M{last}L{x} {y}"/>')
            points.append(f'<circle class="dot" cx="{x}" cy="{y}" r="6"/>')
            last = f"{x} {y}"
        active.append(f'<g class="layer edition{i}"><rect x="{x-19}" y="6" width="38" height="178" rx="15"/>'
                      f'<circle cx="{x}" cy="{y}" r="12"/></g>')
    return "".join((*grid, *segments, *points, *active))


def passages(history: Trail) -> str:
    cards = []
    copies = {page.id: page for page in notices()}
    for i, (row, (label, explanation)) in enumerate(zip(history.readings, EVENTS, strict=True)):
        copy = copies[row.edition.copy_id]
        text = row.edition.verify(copy).page.text
        before, shown = 0, []
        for j in range(len(row.samples)):
            match = row.inspect(copy, j)
            shown.append(escape(text[before:match.start]) + f"<mark>{escape(match.literal)}</mark>")
            before = match.end
        shown.append(escape(text[before:]))
        cards.append(f"""<article class="layer edition{i}" data-edition="{i+1}">
        <div class="kicker">Edition {i+1} &nbsp; / &nbsp; {row.edition.stamp[8:10]} June 2026</div>
        <h3>{escape(label)}</h3><strong class="reading">{escape(row.display)}</strong>
        <div class="delta">{escape(history.at(i).description)}</div><p>{escape(explanation)}</p>
        <details><summary>Read this notice</summary><div class="quote">{''.join(shown)}</div></details></article>""")
    return "".join(cards)


def thresholds(history: Trail) -> str:
    panels = []
    for i, minutes in enumerate(LIMITS):
        limit = parse(f"{minutes} min")
        hits = history.crossings(limit)
        within = [r for r in history.readings if r.value and r.value.amount <= limit.amount]
        message = (f"Edition {hits[0]+1} crosses the limit." if hits else "No crossing between adjacent editions.")
        panels.append(f'<p class="layer limit{i}" data-limit="{minutes}"><strong>{len(within)} of 5</strong> clear '
                      f'readings at or below {minutes} min. {message}</p>')
    return "".join(panels)


def lists() -> str:
    tagged = FERRY + "?utm_source=paper"
    first, _ = Basket().collect((FERRY, SHUTTLE, tagged, PIER), "Pasted")
    updated = revise(first, (2,)).after
    copies = Counter(record.page.url for record in notices())
    selected = updated.select(i for i, entry in enumerate(updated.links) if copies[entry.address])
    panels = []
    comments = (
        "The query on the third link makes it a separate address. Nothing has been opened.",
        "Approving one tag edit groups the two identical ferry links. Check the result before keeping it.",
        "Two checked addresses have saved copies. Open Number Trails to compare their latest notices offline.",
    )
    for i, (basket, comment) in enumerate(zip((first, updated, selected), comments, strict=True)):
        rows = []
        for entry in basket.links:
            count = copies[entry.address]
            repeat = f" · ×{entry.count}" if entry.count > 1 else ""
            status = f"{count} saved" if count else "No copies"
            mark = "Included" if entry.checked else "Left out"
            rows.append(f'<li><span>{mark}</span><code>{escape(entry.address)}{repeat}</code><b>{status}</b></li>')
        panels.append(f'<div class="layer list{i}" data-list="{i}"><ul>{"".join(rows)}</ul><p>{comment}</p></div>')
    return "".join(panels)


def document() -> str:
    data = scan(notices(), FIELD)
    ferry, shuttle = data.sources
    latest = Series.select(data, None)
    if ferry.latest.url != FERRY or shuttle.latest.url != SHUTTLE or len(latest.rows) != 2:
        raise ValueError("Review the lesson order.")
    now, other = (Choice(row.reading, 0) for row in latest.rows)
    rules: list[str] = []
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        editions=controls("edition", tuple(str(i) for i in range(1, 8)), 2, rules),
        limits=controls("limit", tuple(f"{n} min" for n in LIMITS), 1, rules),
        choices=controls("list", ("Original list", "After tag review", "With saved copies"), 0, rules),
        chart=chart(ferry), passages=passages(ferry), thresholds=thresholds(ferry), lists=lists(),
        pair=escape(now.compare(other)), rules="\n".join(rules),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="Compare the included lesson with a fresh build.")
    args = cli.parse_args()
    html = document()
    if args.check:
        if PAGE.read_text(encoding="utf-8") != html:
            raise SystemExit("The interactive ferry guide needs updating.")
        print("Verified all seven editions, three upper limits and three link previews.")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(html)
