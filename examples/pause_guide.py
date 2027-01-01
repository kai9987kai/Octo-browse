"""Generate a self-contained field guide from real, paired scroll observations."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.pause_report import CASES, DISPLAYS, DOCS, MODES, check, error, read, report  # noqa: E402

SCENES = {
    "equal": ("Identical", "Two identical walking guides",
              "Nothing moves within the document. Compare the headings with the checkpoints inside each section."),
    "intro": ("Long intro", "An extra introduction",
              "The second guide adds 1,090 pixels before the first heading. The later sections keep their spacing."),
    "heights": ("New spacing", "The same headings with different spacing",
                "Several sections stretch or shrink. A shared heading can line up even when the text below it moves."),
    "gap": ("Large gap", "An exhibition between two sections",
            "The second guide adds 2,019 pixels after Hilltop. Look at the point inside that section."),
    "swapped": ("Order swap", "Hilltop and Fruit trees trade places",
                "The guides disagree about which section comes first. A link that preserves order cannot follow both."),
    "manual": ("Manual pairs", "Four pairs between two languages",
               "The headings are in English and French. A reader paired four. The text between them still moves."),
}
NAMES = ("An inlet", "Two paths", "The gate", "Hilltop", "Fruit trees", "Lake shore", "Birds", "Return")
FRENCH = ("La crique", "Deux sentiers", "La porte", "Au sommet", "Le verger", "Le lac", "Oiseaux", "Le retour")
METHOD = {"default": "Pause at gaps", "fraction": "Proportional", "matched": "Matched"}
SHEETS = {"windows": "Windows", "offscreen": "Offscreen"}
DIRECTIONS = ("First to second", "Second to first")

STYLE = """
*{box-sizing:border-box}
:root{color-scheme:light dark;--page:#f6f4eb;--paper:#fffef9;--ink:#153732;--soft:#48615e;
 --line:#cbd8cf;--quiet:#e6ebe3;--deep:#123f38;--tea:#e2eee2;--match:#b24922;--accent:#156959;
 --regular:#466182;--hold:#66597a;--ring:#1260bc;--hard:#fff}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.45 "Segoe UI",sans-serif}
main{max-width:1152px;margin:0 auto;padding:28px 36px 48px}
h1,h2,h3,p{margin:0}
header{position:relative;display:grid;grid-template-columns:1fr 210px;align-items:center;gap:20px;
 background:var(--deep);color:#fffef4;padding:24px 34px 28px;border-radius:20px}
header svg{display:block;width:100%;height:auto}
.kicker,legend,.meta,.kind,.tag{font-size:.75rem;letter-spacing:.1em;text-transform:uppercase;font-weight:700}
.kicker{color:#ffdb91;letter-spacing:.17em}
h1{font:600 clamp(1.88rem,3.25vw,2.85rem)/1.12 Georgia,serif;letter-spacing:-.025em;margin:.27em 0 .26em}
header p{max-width:68ch;font-size:.99rem;color:#e2eee2}
.deck{margin:20px 0 18px;display:grid;grid-template-columns:1fr auto;gap:10px 16px;align-items:end}
fieldset{border:none;min-width:0;padding:0;margin:0}
fieldset:first-child{grid-column:1/-1}
legend{color:var(--soft);padding:0;margin-bottom:6px}
.tabs{display:flex;flex-wrap:wrap;gap:5px}
label{position:relative;display:flex;flex:1 0 auto;cursor:pointer}
input{position:absolute;opacity:0;width:1px;height:1px;margin:0}
label span{flex:1 1 auto;border:1px solid var(--line);border-radius:9px;background:var(--paper);
 padding:8px 14px;font-size:.9rem;text-align:center;font-weight:600}
label:hover span{border-color:var(--accent)}
input:checked+span{background:var(--accent);border-color:var(--accent);color:var(--hard)}
input:focus-visible+span,summary:focus-visible{outline:3px solid var(--ring);outline-offset:2px}
.charts{margin-top:20px}
article{background:var(--paper);border:1px solid var(--line);border-radius:17px;
 margin-bottom:18px;padding:21px 26px;break-inside:avoid}
.lead{display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px 18px}
.meta{color:var(--soft);font-size:.7rem}
h2{font:600 1.52rem/1.2 Georgia,serif;margin:.2em 0 .25em}
.lead p,.note{font-size:.93rem;color:var(--soft)}
.tag{color:var(--accent);background:var(--tea);border-radius:8px;padding:8px 13px;letter-spacing:.04em}
table{width:100%;border-collapse:collapse;table-layout:fixed;margin:10px 0 12px;
 text-align:left;font-variant-numeric:tabular-nums}
th,td{vertical-align:middle;padding:9px 8px;border-bottom:1px solid var(--line)}
tr>*:first-child{padding-left:0;width:22%}
tr>*:last-child{padding-right:0}
thead th{font-weight:600;font-size:.91rem}
tbody th{font-weight:600;font-size:.97rem}
.kind{letter-spacing:.045em;color:var(--soft);font-size:.7rem;display:block;font-weight:500}
.fraction{color:var(--regular)}
.matched{color:var(--match)}
.default{color:var(--accent)}
.cell{display:grid;grid-template-columns:1fr 5.4rem;gap:.6em;align-items:center;min-height:25px}
.num{text-align:right;font-weight:650;font-size:.94rem}
.track{display:block;position:relative;height:9px;background:var(--quiet);border-radius:2px}
.fill{border-radius:2px;display:block;width:var(--size);height:100%;background:currentColor}
.held{color:var(--hold)}
.held .track{background:repeating-linear-gradient(115deg,transparent,transparent 4px,currentColor 5px,transparent 6px)}
.note b{color:var(--ink)}
details{border-bottom:1px solid var(--line);padding:8px 2px 12px}
details p{max-width:82ch;margin:10px 0}
summary{font-weight:650;color:var(--accent);cursor:pointer}
footer{font-size:.88rem;color:var(--soft);margin-top:16px}
@supports selector(:has(input:checked)){
 article{display:none}
 SELECTORS{display:block}
}
@media(max-width:940px){
 main{padding:20px}
 header{grid-template-columns:1fr 148px;padding:22px}
 article{padding:18px}
 .cell{display:flex;flex-direction:column-reverse;align-items:stretch;gap:4px}
 .num{text-align:left}
 .track{height:6px}
 th,td{padding:8px 6px}
}
@media(max-width:660px){
 main{padding:12px}
 header{display:block;border-radius:14px;padding:18px}
 header svg{display:none}
 h1{font-size:1.84rem}
 .deck{display:block;margin:16px 0}
 fieldset+fieldset{margin-top:10px}
 .tabs{display:grid;grid-template-columns:1fr 1fr}
 fieldset:first-child .tabs{grid-template-columns:repeat(3,minmax(0,1fr))}
 label span{padding:8px 3px;font-size:.85rem}
 .lead{display:block}
 .tag{display:inline-block;margin-top:8px;font-size:.69rem}
 article{padding:14px 12px;border-radius:12px}
 h2{font-size:1.34rem}
 thead th,tbody th,.num{font-size:.82rem;line-height:1.25}
 th,td{padding:8px 4px}
 .kind{font-size:.62rem}
 .note,.lead p{font-size:.88rem}
}
@media(max-width:450px){
 .charts{margin-top:14px}
 fieldset:first-child .tabs{grid-template-columns:repeat(2,minmax(0,1fr))}
 table,tbody,tbody tr,tbody th,tbody td{display:block}
 thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
 tbody tr{border-bottom:1px solid var(--line);padding:8px 0 10px}
 tbody tr>*:first-child{width:100%}
 .kind{display:inline-block;margin-left:.75em}
 tbody th{font-size:.98rem;padding:3px 0 6px;border:0}
 tbody td{display:grid;grid-template-columns:6.35rem 1fr;gap:5px;align-items:center;border:0;padding:3px 0}
 td::before{content:attr(data-name);font-size:.84rem;font-weight:600}
 .cell{display:grid;grid-template-columns:1fr 4.7rem;gap:.3rem;min-height:18px;align-items:center}
 .num{text-align:right;font-size:.83rem}
}
@media(prefers-color-scheme:dark){
 :root{--page:#10231f;--ink:#fcf9ed;--paper:#172f2b;--soft:#c2d6ce;--line:#47665f;--quiet:#324b44;
 --regular:#abcdf4;--match:#ffb28a;--accent:#95e5c7;--tea:#213f39;--hold:#ddc2fa;--hard:#0e3028;--ring:#f7cd7b}
}
@media(forced-colors:active){
 input:checked+span{outline:3px solid Highlight;outline-offset:-4px}
 .track,.fill{border:1px solid}
}
@media print{
 :root{color-scheme:light;--page:white;--paper:white;--ink:#111;--soft:#333;--accent:#111;--regular:#111;
 --match:#111;--hold:#111;--line:#bbb}
 main{padding:0}
 .deck,header svg,header p,details,.kicker{display:none}
 header{display:block;padding:0;background:none;color:var(--ink)}
 .charts{margin:12px 0}
 article{padding:12px;border-radius:0}
 .tag{padding:0}
}
"""

ART = """<svg viewBox="0 0 206 130" aria-hidden="true">
<g fill="none" stroke="#467368" stroke-width="1.3">
 <rect x="2" y="5" width="71" height="120" rx="8"/>
 <rect x="133" y="5" width="71" height="120" rx="8"/>
 <path d="M15 29h45M15 35h32M15 64h45M15 70h30M15 102h45M15 108h20
          M146 29h40M146 35h34M146 64h32M146 70h45M146 102h28M146 108h36"/>
</g>
<g fill="none" stroke-width="6" stroke-linecap="round">
 <path stroke="#ffdd99" d="M17 19h32M148 19h32"/>
 <path stroke="#fd986c" d="M17 54h26M148 92h26"/>
 <path stroke="#8ce3c4" d="M17 92h38M148 54h38"/>
</g>
<g stroke-width="2" fill="none" stroke-linecap="round">
 <path stroke="#ffdd99" d="M72 19H134"/>
 <path stroke="#fd986c" d="M72 54C97 54 108 92 134 92"/>
 <path stroke="#8ce3c4" d="M72 92C97 92 108 54 134 54"/>
</g>
<circle fill="#fff8de" stroke="#123f38" stroke-width="3" cx="103" cy="73" r="14"/>
<path d="M99.5 67v12M106.5 67v12" stroke="#123f38" stroke-width="3"/></svg>"""


def tabs(name, legend, values, initial):
    options = []
    for key, text in values.items():
        checked = " checked" if key == initial else ""
        options.append(f'<label><input type="radio" id="{key}" name="{name}"{checked}><span>{text}</span></label>')
    return f'<fieldset><legend>{legend}</legend><div class="tabs">{"".join(options)}</div></fieldset>'


def cell(method, row, limit):
    text = METHOD[method]
    held = row["paused"]
    value = error(row["target"])
    size = f"{100 * value / limit:.5f}%" if not held else "0%"
    label = f"{value:,.1f} px" if not held else "Held"
    reason = ("The other pane kept its previous position." if held else
              f"{value:,.4f} CSS pixels from the intended line.")
    return (f'<td data-name="{text}" class="{method}{" held" if held else ""}" title="{reason}">'
            f'<div class="cell"><span class="track" aria-hidden="true">'
            f'<span class="fill" style="--size:{size}"></span></span>'
            f'<span class="num">{label}</span></div></td>')


def caption(panel, key, reverse):
    section = int(key[1:])
    name = (FRENCH if panel == "manual" and reverse else NAMES)[section]
    what = "Heading" if key[0] == "a" else "Inside"
    return f'<th scope="row">{name}<span class="kind">{what}</span></th>'


def chart(items, surface, family, reverse, limit):
    points = [(key, r) for (pair, way, key), r in items.items() if pair == family and way == reverse]
    points.sort(key=lambda x: x[1]["default"]["source"]["y"])
    n = sum(triple["default"]["paused"] for _, triple in points)
    columns = ("fraction", "matched", "default")
    headers = "".join(f'<th scope="col" class="{k}">{METHOD[k]}</th>' for k in columns)
    lines = []
    for key, triple in points:
        cells = "".join(cell(mode, triple[mode], limit) for mode in columns)
        lines.append(f'<tr data-key="{key}">{caption(family, key, reverse)}{cells}</tr>')
    _, title, description = SCENES[family]
    identifier = f"{surface}-{family}-way{int(reverse)}"
    result = f"{6 - n} moved · {n} held"
    return f"""<article id="plot-{identifier}" aria-labelledby="title-{identifier}">
<div class="lead"><div>
<div class="meta">{SHEETS[surface]} · {DIRECTIONS[reverse]}</div>
<h2 id="title-{identifier}">{title}</h2><p>{description}</p>
</div><div class="tag">{result}</div></div>
<table aria-label="Distance from intended line in CSS pixels">
<thead><tr><th scope="col">Starting point</th>{headers}</tr></thead>
<tbody>{"".join(lines)}</tbody></table>
<p class="note"><b>Shorter bars are closer.</b> All bars run from 0 to {limit:,} CSS pixels.
<b>Held</b> means the destination stayed put. It has no landing score.</p>
</article>"""


def guide():
    if report() != read(DOCS / "pauses.json"):
        raise ValueError("Verify both measurements before generating the guide.")
    panels = {mode: check(read(DOCS / f"pauses-{mode}.json")) for mode in DISPLAYS}
    greatest = max(error(group[m]["target"]) for items in panels.values() for group in items.values()
                   for m in MODES if not group[m]["paused"])
    limit = max(1, math.ceil(greatest / 500)) * 500
    plots, selectors = [], []
    for surface, items in panels.items():
        for family in CASES:
            for way in (0, 1):
                plots.append(chart(items, surface, family, bool(way), limit))
                selectors.append(f"main:has(#{surface}:checked):has(#{family}:checked):has(#way{way}:checked) "
                                 f"#plot-{surface}-{family}-way{way}")
    style = STYLE.replace("SELECTORS", ",\n".join(selectors))
    scenes = tabs("layout", "Layout", {k: v[0] for k, v in SCENES.items()}, "swapped")
    turns = tabs("direction", "Scroll direction", dict(way0=DIRECTIONS[0], way1=DIRECTIONS[1]), "way0")
    systems = tabs("system", "Qt display", SHEETS, "windows")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<title>When should the other pane wait? · OctoBrowse</title>
<style>{style}</style></head>
<body><main>
<header><div><div class="kicker">OctoBrowse 4.5 &nbsp; / &nbsp; Split reading</div>
<h1>When should the other pane wait?</h1>
<p>Two guides. Six starting points. See how far the same passage landed from the reading line in the other pane.</p>
</div>{ART}</header>
<div class="deck">{scenes}{turns}{systems}</div>
<div class="charts" aria-live="polite">{"".join(plots)}</div>
<details><summary>How to use these three controls</summary>
<p>Split two related pages in a standard window. The split toolbar’s link keeps them at the same
fraction of their scroll ranges. That is the <b>Proportional</b> column.</p>
<p>Choose <b>View → Match Pane Scrolling</b>. The map lines up common passages and estimates where
to land between them. With <b>Pause at gaps</b> on, the other pane can wait through a gap.
Turn it off to get the <b>Matched</b> column. Use <b>Review pairs</b> to inspect a crossing or
choose your own pair. Scrolling a live page may load more of that page.</p></details>
<details><summary>What was measured?</summary>
<p>Each row is a real movement in a local QtWebEngine test of two fictional walking guides.
The reading line is 18% below the top of the pane. Two headings help align the pages.
The four points marked <b>Inside</b> are independent checkpoints hidden from the matcher.</p>
<p>Changing direction sorts the rows into the order of the new starting guide.
Both displays ran on Windows. Offscreen used software rendering. The observations cover six
controlled layouts. They cannot measure comprehension or predict a result on another page.</p>
<p>The first offscreen run exposed a missed movement. The table shows the corrected build.
The source folder includes the original failure in <b>stalled-offscreen.json</b>, both new
measurements and the checks in <b>PAUSES.md</b>.</p></details>
<footer>Offline field guide · 432 observations · Use Tab and the arrow keys to switch views.
Printing keeps the current selection.</footer>
</main></body></html>
"""


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="Verify the included HTML byte for byte.")
    group.add_argument("--output", type=Path, help="Write a new HTML file.")
    args = parser.parse_args()
    html = guide().encode()
    if args.check:
        if html != (DOCS / "PAUSES.html").read_bytes():
            raise SystemExit("The included guide differs from the checked measurements.")
    else:
        if args.output.suffix.lower() != ".html" or args.output.absolute() != args.output.resolve():
            parser.error("Use a new local .html path.")
        with args.output.open("xb") as stream:
            stream.write(html)
    print("24 views of 432 measurements.", len(html), "bytes.")


if __name__ == "__main__":
    main()
