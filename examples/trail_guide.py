"""Build or verify the self-contained guide from the same fictional board as the app."""

from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.trail_changes import changes  # noqa: E402
from octobrowse.trail_lesson import DEPARTURE, TITLE, lesson  # noqa: E402
from octobrowse.trail_pack import coverage, plan  # noqa: E402
from octobrowse.trail_wording import possible_edit  # noqa: E402
from octobrowse.trails import LABELS, Trails, trace  # noqa: E402

GUIDE = ROOT / "docs/trails/TRAM.html"
TEMPLATE = Path(__file__).with_name("trail_template.html")
PROMPTS = {
    "match": ("Match quotes", "Keep the strongest wording",
              "Both older reports support the most quotations. The corrected departure is missing. "
              "A recipient could mistake an old timetable for the latest one."),
    "changes": ("Keep changes", "Retain the turning points",
                "The first and last copies travel with both sides of each change in match status. "
                "Every copy matters here. On quieter sources this can omit intermediate versions."),
    "latest": ("Latest", "Take one copy per source",
               "The latest timetable has the correction and the ticket rule. The bridge notice appears twice. "
               "Without more context, neither occurrence can be uniquely identified."),
    "all": ("All copies", "Carry the full history",
            "All related versions travel, even those with identical match outcomes. "
            "The covered walkway still has no saved source. None of the choices can fill that gap."),
}


def status(scan: Trails, row: int, selected: set[int]) -> str:
    track = scan.tracks[row]
    marks = []
    for version, pos in enumerate(track.positions, 1):
        kept = pos in selected
        kind = track.status(pos) if kept else "omitted"
        name = LABELS.get(kind, "Omitted")
        short = {"exact": "Exact", "normalized": "Space", "missing": "Miss", "ambiguous": "Many"}.get(kind, "–")
        title = f"Version {version}, {name.lower()}"
        marks.append(f'<span class="mark {kind}" title="{title}"><i>V{version}</i>{short}</span>')
    return "".join(marks) or '<span class="empty">No saved copy</span>'


def panel(scan: Trails, mode: str, selected: tuple[int, ...]) -> str:
    ids = set(selected)
    counts = coverage(scan, ids)
    pairs = changes(scan)
    both = sum(t.rows().bit_count() for t in pairs.pairs if t.before in ids and t.after in ids)
    copies = []
    cards = []
    for i, page in enumerate(scan.pages):
        keep = i in ids
        included = "Included" if keep else "Omitted"
        copies.append(
            f'<li class="{"in" if keep else "out"}"><time>{page.timestamp[8:10]} Jan</time>'
            f'<strong>{escape(page.page.title)}</strong><span>{included}</span></li>'
        )
    for i, t in enumerate(scan.tracks):
        cards.append(
            f'<li><span class="name">{escape(t.item.title)}</span>'
            f'<span class="marks">{status(scan, i, ids)}</span></li>'
        )
    numbers = [(counts.copies, len(scan.pages), "Saved copies"),
               (counts.located, counts.quotes, "Quotes located"), (both, pairs.count(), "Changes with both copies")]
    metrics = "".join(f'<div><b>{a}<small> / {b}</small></b>{escape(text)}</div>' for a, b, text in numbers)
    return f"""<section class="panel" id="result-{mode}" aria-label="{PROMPTS[mode][0]} results">
    <div class="metrics">{metrics}</div>
    <p class="lesson">{PROMPTS[mode][2]}</p>
    <div class="panels">
      <div><h3>Copies to take</h3><ul class="files">{"".join(copies)}</ul></div>
      <div><h3>Quotation history</h3><ul class="cards">{"".join(cards)}</ul></div>
    </div>
    </section>"""


def render() -> str:
    library, pages = lesson()
    scan = trace(library.boards.current, library.notes, pages)
    pair = changes(scan).pairs[0]
    old, new = pages[pair.before], pages[pair.after]
    suggestion = possible_edit(DEPARTURE, new.page.text)
    if (not suggestion or "23:15" not in suggestion.text or DEPARTURE not in old.page.text
            or new.page.text[suggestion.start:suggestion.end] != suggestion.text):
        raise ValueError("The lesson timetable changed.")
    choices = {"match": plan(scan).selected, "changes": changes(scan).retained,
               "latest": scan.latest, "all": scan.related}
    buttons, panels = [], []
    for key, (title, hint, _) in PROMPTS.items():
        checked = " checked" if key == "match" else ""
        buttons.append(f'<input type="radio" name="mode" id="{key}" aria-controls="result-{key}"{checked}>'
                       f'<label for="{key}">{title}<small>{hint}</small></label>')
        panels.append(panel(scan, key, choices[key]))
    library_text = "".join(
        f'<details><summary>{page.timestamp[8:10]} January 2027 · {escape(page.page.title)}</summary>'
        f'<p>{escape(page.page.url)}</p><blockquote>{escape(page.page.text)}</blockquote></details>'
        for page in scan.pages
    )
    fields = {
        "TITLE": escape(TITLE), "BEFORE": escape(DEPARTURE.split()[-1].strip(".")),
        "AFTER": escape(suggestion.text.split()[-1].strip(".")),
        "CONTROLS": "\n".join(buttons), "PANELS": "\n".join(panels), "ARCHIVE": library_text,
    }
    text = TEMPLATE.read_text(encoding="utf-8")
    for key, value in fields.items():
        if ("{{" + key + "}}") not in text:
            raise ValueError(f"Missing template field {key}.")
        text = text.replace("{{" + key + "}}", value)
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the bundled example without writing.")
    args = parser.parse_args()
    result = render()
    if args.check:
        if GUIDE.read_text(encoding="utf-8") != result:
            raise SystemExit("The offline walkthrough differs from the current lesson.")
        print("The offline walkthrough matches all four selections.")
    else:
        # Pipe to a separate file for local inspection. Never replace a file implicitly.
        sys.stdout.buffer.write(result.encode("utf-8"))
