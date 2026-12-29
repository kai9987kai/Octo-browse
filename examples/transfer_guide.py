"""Generate an offline day-by-day comparison from the fixed 4.2 transfer experiment."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.trail_changes import changes  # noqa: E402
from octobrowse.trail_pack import plan  # noqa: E402
from tests.benchmark_changes import cases, scan, study  # noqa: E402

GUIDE = ROOT / "docs/trails/TRANSFERS.html"
TEMPLATE = Path(__file__).with_name("transfer_template.html")
METHODS = {"changes": "Keep changes", "compact": "Match quotes", "current": "Latest", "all": "All copies"}
RATES = (5, 20, 50, 90)
SYMBOLS = {
    "exact": ("●", "Exact match"), "normalized": ("≈", "Different spacing"),
    "ambiguous": ("?", "Repeated"), "missing": ("−", "Missing"),
}
FIELDS = {"versions": "Copies kept", "strongest": "Best matches", "paired": "Changes kept",
          "equal_histories": "Full sequences"}
GUIDANCE = {
    "changes": "Take the first and last edition and both sides of every change in quote status.",
    "compact": "Carry the best available match for each quote. A later correction can be left behind.",
    "current": "Take the most recent saved notice. Earlier wording can disappear from the transfer.",
    "all": "Keep each edition, including edits outside the four quotations.",
}


def options(group, items):
    return "".join(
        f'<label><input type="radio" name="{group}" id="{key}"{" checked" if i == 0 else ""}>'
        f'<span>{label}</span></label>' for i, (key, label) in enumerate(items.items())
    )


def tile(status):
    mark, text = SYMBOLS[status]
    return f'<span class="{status}" role="img" title="{text}" aria-label="{text}">{mark}</span>'


def calendar(expected, choices, quotes):
    parts = []
    for first in (0, 15):
        rows = []
        for line in range(-1, 4):
            label = "Day" if line == -1 else f"Line {line}"
            cells = []
            for day in range(first, first + 15):
                classes = " ".join(k for k in METHODS if day in choices[k])
                value = str(day + 1) if line == -1 else tile(expected[day][line])
                if line == -1:
                    cells.append(f'<th scope="col" class="{classes}">{value}</th>')
                else:
                    cells.append(f'<td class="{classes}">{value}</td>')
            text = html.escape(quotes[line], quote=True) if line >= 0 else "Day"
            header = f'<th scope="row" title="{text}" aria-label="{text}">{label}</th>'
            rows.append(f'<tr>{header}{"".join(cells)}</tr>')
        parts.append(f'<table aria-label="Days {first + 1} to {first + 15}">{"".join(rows)}</table>')
    return "".join(parts)


def bar(name, value, maximum):
    return (f'<div class="value"><small>{FIELDS[name]}</small><b>{value:,}</b> / {maximum:,}'
            f'<div class="track"><i style="width:{100 * value / maximum:.4f}%"></i></div></div>')


def panel(rate, example, totals, records):
    quotes, pages, expected = example
    result = scan(pages, quotes)
    choices = dict(current=result.latest, compact=plan(result).selected,
                   changes=changes(result).retained, all=result.related)
    cards, rows = [], []
    sample = records[0]
    if len(records) != 16 or sample["repeat"] != 0:
        raise ValueError("The first route and its comparison group are required.")
    for key, title in METHODS.items():
        numbers = sample["methods"][key]
        days = sorted(choices[key])
        if len(days) != numbers["versions"]:
            raise ValueError("The highlighted copies do not match the saved experiment.")
        dates = ", ".join(str(d + 1) for d in days)
        cards.append(
            f'<div class="choice for-{key}"><h3>{title}</h3><p>{GUIDANCE[key]}</p>'
            f'<div class="score"><div><strong>{len(days)}</strong> / 30 days</div>'
            f'<div><strong>{numbers["paired"]}</strong> / {sample["events"]} changes</div></div>'
            f'<details><summary>Read the selected dates</summary><p>{dates}</p></details></div>'
        )
        metrics = "".join(bar(field, totals[key][field], totals["all"][field]) for field in FIELDS)
        rows.append(f'<div class="method for-{key}"><h3>{title}</h3>{metrics}</div>')
    legend = "".join(f'<li>{tile(k)} {word}</li>' for k, (_, word) in SYMBOLS.items())
    return f"""
<section class="route r{rate}" aria-label="{rate}% chance of change">
  <div class="example">
    <div class="calendar">
      <div class="title"><h2>One route, 30 nights</h2><b>{rate}% chance of change</b></div>
      <p>Each line follows one quote. The filled cells show which days travel with the board.</p>
      {calendar(expected, choices, quotes)}
      <ul>{legend}</ul>
    </div>
    <aside>{"".join(cards)}</aside>
  </div>
  <div class="group">
    <h2>Across all 16 routes at {rate}%</h2>
    <p>Each route has 30 editions and four quotations. A change counts only when both adjacent
       editions travel together.</p>
    <div class="stats">{"".join(rows)}</div>
  </div>
</section>"""


def render():
    measured = study()
    if measured != json.loads((GUIDE.parent / "changes.json").read_bytes()):
        raise ValueError("The experiment no longer matches the fixed results.")
    content = []
    for rate, repeat, *example in cases():
        if repeat == 0:
            records = [r for r in measured["samples"] if r["rate"] == rate]
            content.append(panel(round(rate * 100), example, measured["totals"][str(rate)], records))
    rules = [f"main:has(#rate{n}:checked) .r{n}{{display:block}}" for n in RATES]
    for key in METHODS:
        source = f"main:has(#{key}:checked)"
        rules.extend([
            f"{source} .choice.for-{key}{{display:block}}",
            f"{source} .method.for-{key}{{background:#e3f5ee;box-shadow:inset 4px 0 #006c58}}",
            f"{source} td.{key} span{{background:var(--tone);color:white;border:1px solid var(--tone)}}",
            f"{source} th.{key}{{color:#005846;font-weight:800}}",
        ])
    template = TEMPLATE.read_text(encoding="utf-8")
    return (template.replace("{{RATES}}", options("rate", {f"rate{n}": f"{n}%" for n in RATES}))
            .replace("{{METHODS}}", options("method", METHODS)).replace("{{RULES}}", "\n".join(rules))
            .replace("{{PANELS}}", "".join(content))).rstrip() + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the committed output without writing it.")
    args = parser.parse_args()
    result = render()
    if GUIDE.resolve() != GUIDE or "{{" in result:
        raise SystemExit("Unexpected output path or template markers.")
    if args.check:
        if GUIDE.read_text(encoding="utf-8") != result:
            raise SystemExit("Rebuild the transfer guide after reviewing the differences.")
        print("Transfer guide matches all 64 histories and the first example in every group.")
    else:
        GUIDE.write_text(result, encoding="utf-8", newline="\n")
