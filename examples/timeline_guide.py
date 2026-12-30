"""Generate a script-free, self-contained lesson using only the six fictional tram copies."""

from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.phrase_match import Phrases  # noqa: E402
from octobrowse.phrase_report import Report  # noqa: E402
from octobrowse.phrase_timeline import scan  # noqa: E402
from octobrowse.trail_lesson import NIGHT, lesson  # noqa: E402
from octobrowse.trail_pack import plan  # noqa: E402
from octobrowse.trails import trace  # noqa: E402
from octobrowse.transfer_review import omissions, review  # noqa: E402
from octobrowse.workspace_plan import Present, plan as workspace_plan  # noqa: E402
from octobrowse.workspaces import make_workspace  # noqa: E402

GUIDE = ROOT / "docs/timeline/TIMELINE.html"
SAMPLE = GUIDE.with_name("REPORT.html")
TEMPLATE = ROOT / "examples/timeline_template.html"
TITLES = ("Friday service", "Revised timetable", "Engineering update", "Weekend schedule")
COMMENTS = (
    "The first notice lists a departure at 23:40 and accepts day tickets until midnight.",
    "The new departure is 25 minutes earlier. The day ticket line has also disappeared.",
    "The time stays the same. The bicycle rule disappears and a night bus is listed.",
    "The day ticket sentence returns after two versions without it. The tram still leaves at 23:15.",
)
BOARD = ("Tram", "Tram", "Station", "Tram", "Station", "Tram")
SETUPS = (("Map + museum", "AC", False), ("Map only", "A", False), ("Map + extra copy", "A", True),
          ("All open", "ABAC", False))


def options(key, names, default, panels, rules):
    buttons = []
    for i, name in enumerate(names):
        identifier = f"{key}{i}"
        checked = " checked" if default == i else ""
        buttons.append(f'<label><input type="radio" name="{key}" id="{identifier}"{checked}>'
                       f'<span>{escape(name)}</span></label>')
        rules.append(f".{key}:has(#{identifier}:checked) .{identifier} {{ display: block }}")
    content = "".join(f'<div class="page {key}{i}" data-index="{i}">{panel}</div>' for i, panel in enumerate(panels))
    return "".join(buttons), content


def timetable(pages):
    query = Phrases("23:40", "23:15")
    copies = [p for p in pages if p.page.url == NIGHT]
    history, = scan(copies, query).sources
    return query, copies, history


def sample_report():
    query, _, history = timetable(lesson()[1])
    return Report.create(history, query, identify=False, example=True).html()


def editions(pages):
    query, copies, history = timetable(pages)
    tickets, = scan(copies, Phrases("Day tickets")).sources
    if history.positions("switch") != (1,) or tickets.positions("returned") != (3,):
        raise ValueError("Inspect the changed lesson before presenting the example.")
    panels = []
    for i, (v, copy) in enumerate(zip(history.editions, copies, strict=True)):
        which = 1 if v.counts[1] else 0
        match = v.locate(copy, query, which)
        text = copy.page.text
        if v.title != TITLES[i] or match is None:
            raise ValueError("Unrecognized timetable.")
        start, end = match.start, match.end
        departure = text[start:end]
        marked = (escape(text[text.index("\n\n") + 2:start]) + "<mark>" + escape(departure)
                  + "</mark>" + escape(text[end:]))
        counts = "".join(
            f'<li><b>{name}</b><span>{count}</span></li>' for name, count in
            (("23:40", v.counts[0]), ("23:15", v.counts[1]), ("Day tickets", tickets.editions[i].counts[0]))
        )
        panels.append(
            f'<div class="ticket"><div class="cap"><b>{escape(v.title)}</b><time>{v.stamp[:10]}</time></div>'
            f'<div class="departure"><strong>{escape(departure)}</strong><span>Last tram<br>Alder Square</span></div>'
            f'<p class="quote">{marked}</p></div><ul class="counts" aria-label="Phrase counts">{counts}</ul>'
            f'<p class="take">{escape(COMMENTS[i])}</p>'
            f'<details><summary>Check the citation</summary><p>{escape(v.url)}</p>'
            f'<p>Copy #{v.copy_id} · Characters [{start}, {end}) · UTC {v.stamp[:16]}</p>'
            f'<p>Text SHA-256</p><code>{v.text_sha256}</code></details>')
    return panels


def choices(library, pages):
    trails = trace(library.boards.current, library.notes, pages)
    book = review(trails, plan(trails).selected)
    panels = []
    for option in book.options:
        kept = book.fixed | set(option.added)
        gaps = omissions(trails, book.events, kept)
        lines = []
        for i, page in enumerate(pages):
            kind = "base" if i in book.fixed else "added" if i in kept else "out"
            state = {"base": "Original", "added": "Add", "out": "Left out"}[kind]
            lines.append(f'<li class="{kind}" data-copy="{page.id}"><small>{BOARD[i]}</small>'
                         f'<span>{escape(page.page.title)}</span><b>{state}</b></li>')
        panels.append(
            f'<div class="meter"><div class="score"><strong>{gaps.included}</strong><span>/ 6 changes</span></div>'
            f'<span class="latest">{option.latest} of 2 latest copies</span></div>'
            f'<progress aria-label="Quote changes included" value="{gaps.included}" max="6"></progress>'
            f'<ol class="manifest">{"".join(lines)}</ol>'
            f'<p class="footnote"><b>{len(kept)} copies</b> · {option.characters} extra characters</p>')
    return panels


def layouts():
    urls = {k: f"https://day-out.example/{k}" for k in "ABC"}
    titles = {"A": "Line map", "B": "Timetable", "C": "Museum"}
    tabs = [dict(url=urls[k], title=titles[k]) for k in "ABAC"]
    for i in (0, 2):
        tabs[i]["split"] = {"partner": i + 1, "layout": "columns", "share": 500}
    workspace = make_workspace("Saturday", tabs, now=0)
    panels = []
    for _, opened, extra in SETUPS:
        present = [Present(i, urls[k]) for i, k in enumerate(opened)]
        result = workspace_plan(workspace, present)
        selection = result.choose(result.missing, complete_pairs=extra)
        sides = []
        for i, place in enumerate(result.places):
            status = ("Extra copy" if i in selection.extra else "Open new" if place.missing else
                      f"Already in tab {place.present.position + 1}")
            kind = "fresh" if i in selection.indices else "stay"
            sides.append(f'<div class="{kind}"><b>{escape(place.title)}</b><span>{status}</span></div>')
        pairs = "".join(f'<div class="split">{sides[i]}{sides[i + 1]}</div>' for i in (0, 2))
        label = "split" if selection.pairs == 1 else "splits"
        panels.append(f'<div class="outcome"><div class="pairlist">{pairs}</div>'
                      f'<div class="adds"><strong>{len(selection.indices)}</strong> new tabs · '
                      f'<b>{selection.pairs}</b> complete new {label}</div></div>')
    return panels


def render():
    library, pages = lesson()
    rules = []
    template = TEMPLATE.read_text(encoding="utf-8")
    for name, labels, default, content in (
        ("edition", ["v1", "v2", "v3", "v4"], 1, editions(pages)),
        ("budget", [f"+{i}" for i in range(5)], 2, choices(library, pages)),
        ("window", [v[0] for v in SETUPS], 0, layouts()),
    ):
        if len(content) != len(labels):
            raise ValueError("Missing choices in the lesson.")
        controls, panels = options(name, labels, default, content, rules)
        template = template.replace("{{" + name + "-controls}}", controls).replace("{{" + name + "-panels}}", panels)
    return template.replace("{{rules}}", "\n".join(rules)).rstrip() + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for target, result in ((GUIDE, render()), (SAMPLE, sample_report())):
        if target.resolve() != target or "{{" in result or "<script" in result.casefold():
            raise SystemExit("Check output path and template.")
        if args.check:
            if target.read_text(encoding="utf-8") != result:
                raise SystemExit(f"Review changes before regenerating {target.name}.")
        else:
            target.write_text(result, encoding="utf-8", newline="\n")
    if args.check:
        print("All 13 panels and the offline report match the fictional tram lesson and workspace.")
