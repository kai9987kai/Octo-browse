"""Build an offline, script-free Table Lens exercise from the same immutable examples as the app."""

from __future__ import annotations

import argparse
import hashlib
import sys
from fractions import Fraction
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from octobrowse.mix_check import Breakdown, compare_rates, percent  # noqa: E402
from octobrowse.post_lesson import cargo, crossing, rates, render  # noqa: E402
from octobrowse.table_match import align  # noqa: E402
from octobrowse.table_values import reconcile  # noqa: E402
from octobrowse.tables import Table  # noqa: E402

GUIDE = ROOT / "docs/tables/START.html"
TITLES = ("Delivery rates", "Pier log", "Storm watch")
NAMES = (("April", "May"), ("Morning", "Evening"))

# Original drawing of the mail ferry. No fonts, remote resources or scripts.
HARBOR = """<svg aria-hidden="true" viewBox="0 0 330 130" fill="none" xmlns="http://www.w3.org/2000/svg">
<g stroke-linejoin="round" stroke-linecap="round" stroke-width="3">
<circle cx="223" cy="58" r="43" fill="#ffba61"/>
<path d="M8 98Q34 52 78 74Q114 41 164 81Q212 79 254 63Q296 58 326 99" fill="#88c1af"/>
<path d="M15 92Q45 75 88 87T182 95Q222 78 282 76L325 99Z" fill="#44988f"/>
<g stroke="#103845"><path d="M46 88L53 30H72L80 89Z" fill="#fff6de"/>
<path d="M52 39H73L75 58H50Z" fill="#e57146" stroke="none"/>
<path d="M50 30H75V17H50ZM46 17L62 6L79 17Z" fill="#ffce78"/>
<path d="M46 30H79M61 88V77H66V88" fill="#103845"/>
<path d="M98 26q7 -4 13 4q5 -10 13 -8M133 48q6 -1 9 5q5 -7 10 -5M292 40q5 -5 10 2q6 -8 11 -5"/>
<path d="M191 95V29L165 34L191 41Z" fill="#e57146"/>
<path d="M160 94V69H181V55H217L226 73H247V96Z" fill="#fff7de"/>
<path d="M185 62H195V70H185ZM202 62H213L216 70H202Z" fill="#103845"/>
<path d="M120 86H223L231 80H265L239 109H136Z" fill="#e57146"/>
<path d="M134 96H244" stroke="#fff7de"/>
<path d="M21 99H123M258 99H317M94 110H271M51 110H71M283 110h20M107 120H148M182 120H230"/>
</g></g></svg>"""

CSS = """
:root{color-scheme:light dark;--bg:#f6f4ec;--paper:#fffefa;--ink:#103845;--quiet:#49636a;
 --accent:#006b60;--soft:#dbefe8;--line:#cbd8d1;--other:#a74720;--peach:#ffebd7;
 --chart:#116f69;--day:#b75024;--on:#fff;--focus:#3262d9}
@media(prefers-color-scheme:dark){
:root{--bg:#0d1e26;--paper:#162d35;--ink:#edf5f3;--quiet:#b1caca;--accent:#8ee0c8;--soft:#193f3d;
--line:#36535b;--other:#ffc389;--peach:#4e3426;--chart:#78c9bb;--day:#f3a768;--on:#0b272f;--focus:#9bbcff}}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--bg);font:16px/1.5 system-ui,sans-serif;
 font-variant-numeric:tabular-nums}
main{max-width:1130px;margin:auto;padding:0 clamp(14px,4vw,48px) 36px}
h1,h2,h3,p,fieldset,legend{margin:0;padding:0}
fieldset{border:none;min-width:0}
header,footer,.between{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{padding:17px 0;border-bottom:1px solid var(--line)}
.brand{font-size:17px;font-weight:730;letter-spacing:-.025em}
.brand b{background:var(--ink);color:var(--bg);border-radius:6px;padding:3px 7px;font-size:14px;margin-right:7px}
.brand i{font-weight:400;font-style:normal;color:var(--quiet)}
.meta,.topic{font-size:12px;font-weight:730;text-transform:uppercase;letter-spacing:.11em;color:var(--accent)}
.meta{text-align:right;color:var(--quiet);letter-spacing:.07em}
.mast{display:flex;align-items:center;justify-content:space-between;gap:1em;padding:24px 0 22px}
.mast svg{width:30%;max-width:300px;flex:none}
h1,h2,.num{font-family:Georgia,Cambria,serif;letter-spacing:-.035em;line-height:1.08}
h1{font-size:clamp(42px,6.2vw,72px);margin-bottom:5px}
p{color:var(--quiet);max-width:66ch}
label,summary,input{cursor:pointer;touch-action:manipulation}
label{position:relative}
.hide,.pick input,.switch input{position:absolute;width:1px;height:1px;overflow:hidden;margin:0;clip-path:inset(50%)}
.pick,.switch{display:grid;gap:5px}
.switch{grid-template-columns:repeat(3,1fr);padding:5px;border:1px solid var(--line);
 border-radius:13px;background:var(--paper)}
.switch span,.pick span{display:flex;gap:.55em;align-items:center;justify-content:center;
 border-radius:8px;min-height:44px;text-align:center;font-weight:660;line-height:1.25;padding:7px;color:var(--quiet)}
.switch i{font-size:12px;font-style:normal;letter-spacing:.05em}
label:hover span,.entry:hover{background:var(--soft)}
input:checked+span{background:var(--ink);color:var(--bg)}
input:focus-visible+span,summary:focus-visible,input[type=checkbox]:focus-visible{
 outline:3px solid var(--focus);outline-offset:2px}
section{margin-top:28px}
h2{font-size:clamp(29px,3.6vw,41px);max-width:36ch;margin:6px 0 10px}
h3,legend{font-size:18px;line-height:1.35;font-weight:690;letter-spacing:-.012em}
.panel{display:grid;gap:20px;grid-template-columns:1.16fr 1fr;margin:21px 0;align-items:start}
.panel>*{min-width:0}
.card{border-radius:18px;border:1px solid var(--line);background:var(--paper);padding:clamp(16px,2.5vw,28px)}
.small,small{font-size:14px;color:var(--quiet)}
.card p{margin-top:7px}
.pick{grid-template-columns:repeat(5,minmax(0,1fr));margin:15px 0}
.pick span{font-size:15px;background:var(--bg);padding:5px 2px;border:1px solid var(--line)}
.pick input:checked+span{background:var(--accent);border-color:var(--accent);color:var(--on)}
.box{background:var(--soft);padding:14px 16px;border-radius:10px;margin-top:20px;color:var(--accent)}
.box b{font-size:21px;line-height:1.2}
.box p{color:inherit;font-size:14px;margin-top:4px}
.pair{font-size:14px;color:var(--quiet);margin:0 0 14px}
.meter{height:15px;border-radius:5px;background:var(--bg);margin-top:5px;overflow:hidden}
.meter i{display:block;height:100%;width:var(--level);background:var(--chart);border-radius:4px}
.second .meter i{background:var(--day)}
.num{font-size:29px;font-weight:700;color:var(--accent)}
.second .num{color:var(--other)}
.score+.score{margin-top:13px}
.score .between{align-items:baseline}
.log{border-collapse:collapse;width:100%;font-size:15px;margin:10px 0 14px}
td,th{border-bottom:1px solid var(--line);text-align:right;padding:10px 4px}
th{font-size:14px;color:var(--quiet);font-weight:620}
td:first-child,th:first-child{text-align:left;padding-left:0}
.log tr:last-child{font-weight:700}
.rate{font-size:14px;display:block;color:var(--quiet)}
.strip{display:flex;align-items:stretch;gap:5px;margin:7px 0 16px}
.strip div{flex:1;padding:10px 9px;background:var(--soft);color:var(--accent);border-radius:8px;line-height:1.3}
.strip b{display:block;font-size:20px;margin-top:4px}
.strip .warm{background:var(--peach);color:var(--other)}
.entry{display:grid;grid-template-columns:26px 1fr auto;align-items:center;column-gap:7px;
 padding:10px 0;border-bottom:1px solid var(--line)}
.entry input{width:19px;height:19px;accent-color:var(--accent)}
.entry small{display:block}
.entry strong{color:var(--accent);font-variant-numeric:tabular-nums}
.entry.minus strong{color:var(--other)}
details{margin:12px 0;border-top:1px solid var(--line)}
summary{padding:14px 0 3px;color:var(--accent);font-weight:670}
details p{margin:8px 0}
.data{display:grid;grid-template-columns:1fr 1fr;gap:25px}
.data table{border-collapse:collapse;width:100%;font-size:15px}
caption{text-align:left;font-weight:700;margin:12px 0 0}
.data th,.data td{border:1px solid var(--line);padding:7px}
.data th{background:var(--soft);color:var(--ink)}
footer{margin-top:23px;border-top:1px solid var(--line);padding-top:15px;
 color:var(--quiet);font-size:13px;flex-wrap:wrap}
kbd{display:inline-block;font:inherit;font-size:90%;border:1px solid var(--line);border-radius:5px;padding:0 5px}
@media(max-width:820px){
.panel,.data{grid-template-columns:1fr;gap:14px}
main{max-width:650px}
.mast svg{width:31%}
.mast{gap:4px;padding:18px 0}
.mast p{font-size:14px}
}
@media(max-width:540px){
.mast{position:relative;display:block}
.mast svg{position:absolute;right:0;top:14px;width:25%}
.mast p{margin-top:10px}
.brand{font-size:15px}
.brand i,.switch i{display:none}
.meta{font-size:10px}
.switch span{font-size:14px;padding:4px}
.switch{padding:3px;gap:1px}
section{margin-top:20px}
h1{font-size:clamp(32px,9.15vw,44px)}
h2{font-size:29px}
.panel{margin:15px 0}
.strip{font-size:14px}
.strip b{font-size:18px}
.pick span{font-size:13px;padding:0}
.pick{gap:3px}
.data table,.data th{font-size:13px}
.data td,.data th{padding:6px 3px}
.entry{column-gap:4px;font-size:15px}
.box{margin-top:15px;padding:12px}
.small,small{font-size:13px}
}
@media(forced-colors:active){
input:checked+span{border:3px solid Highlight}
.meter i{background:Highlight;forced-color-adjust:none}
}
@media print{
*{color:#142f36!important;background:#fff!important}
label:has(input:checked) span{border:2px solid}
main{max-width:none;padding:0}body{font-size:11pt}
.switch,details,.mast svg,.meter,footer{display:none}
.mast{padding:10px 0}h1{font-size:28pt}
h2{font-size:22pt}
section+section{break-before:page}
.panel{grid-template-columns:1fr 1fr;gap:14px}
.card{padding:12px} .pick span{font-size:12px}
}
"""


def radio(name: str, i: int, label: str, default: int) -> str:
    flag = " checked" if i == default else ""
    return (f'<label><input type="radio" name="{name}" id="{name}{i}"{flag}>'
            f'<span>{label}</span></label>')


def panel_rule(choice: str, panel: str, *, screen: bool = False) -> str:
    # All panels remain readable in older browsers without :has support.
    rule = f"main:not(:has(#{choice}:checked)) #{panel}{{display:none}}"
    return f"@media screen{{{rule}}}\n" if screen else rule + "\n"


def score(name: str, amount: Fraction, second: bool) -> str:
    label = percent(amount)
    cls = "score second" if second else "score"
    return (f'<div class="{cls}"><div class="between">{name}<span class="num">{label}</span></div>'
            f'<div aria-hidden="true" class="meter"><i style="--level:{label}"></i></div></div>')


def sources(pair: tuple[Table, Table], how: str) -> str:
    return f"""<details><summary>Inspect both source tables</summary>
<div class="data">{render(pair[0])}{render(pair[1])}</div></details>
<details><summary>Try this in OctoBrowse 4.6</summary>
<p>Open <b>Data → Table Lens</b> or search for Table Lens with <kbd>Ctrl+K</kbd>. {how}</p>
<p>To work with two public pages, split them with <kbd>Ctrl+Shift+E</kbd> and choose
<b>View → Compare Pane Tables</b>. Verify the keys, headings and units before drawing conclusions.</p>
</details>"""


def log(info: Breakdown, names: tuple[str, str]) -> str:
    rows = ""
    for label, a, b in (("Town", info.groups[0].a, info.groups[0].b),
                        ("Island", info.groups[1].a, info.groups[1].b), ("District", info.a, info.b)):
        cells = "".join(f'<td>{c.hits} / {c.total}<span class="rate">{percent(c.rate)}</span></td>'
                        for c in (a, b))
        rows += f'<tr><th scope="row">{label}</th>{cells}</tr>'
    return f"""<h3>What happened</h3><p class="small">On time / sent · observed rates</p>
<table class="log"><thead><tr><th>Route</th><th>{names[0]}</th><th>{names[1]}</th></tr></thead>
<tbody>{rows}</tbody></table>"""


def experiment(storm: bool, rules: list[str]) -> str:
    pair = crossing() if storm else rates()
    names = NAMES[int(storm)]
    info = compare_rates(align(*pair, ((0, 0),)), (1, 1 if storm else 3), (2, 2 if storm else 1))
    group = info.groups[0]
    topic = "storm" if storm else "post"
    radios = states = ""
    for i in range(5):
        portion = Fraction(i, 4)
        town = (1 - portion) * group.weight_a + portion * group.weight_b
        a, b = info.standardize(portion)
        radios += radio(topic, i, percent(town), 0 if storm else 2)
        rules.append(panel_rule(f"{topic}{i}", f"{topic}result{i}"))
        if a == b:
            call = "The shifts tie"
        else:
            call = f"{names[int(b > a)]} leads by {percent(abs(b - a), points=True).removeprefix('+')}"
        states += f"""<div id="{topic}result{i}" class="answer">
<div class="pair">{percent(town)} Town &nbsp;·&nbsp; {percent(1 - town)} Island</div>
{score(names[0], a, False)}{score(names[1], b, True)}
<div class="box"><b>{call}</b><p>Both rates use the same route shares.</p></div></div>"""
    observations = log(info, names)
    if storm:
        heading = "Which shift handled the storm better?"
        intro = ("Morning had the higher overall rate. Try giving both shifts the same mix of routes. "
                 "Find the point where neither shift leads.")
        reading = """<p>Morning delivered 60% on time on each route. Evening had the better Town rate
and the lower Island rate. Giving Town more weight favours Evening.</p>
<p>The shifts tie when each route carries half the deliveries. A tie at one mix does not mean the routes agree.</p>"""
        instruction = ("Choose <b>Find a tie</b>. In <b>Mix Check</b>, select the tie. "
                       "The slider blends both shifts’ route shares. The buttons here show Town’s share directly.")
    else:
        heading = "Both routes improved. Why did the total fall?"
        intro = ("Each route delivered more reliably in May. Yet the district’s on-time rate fell from 83% "
                 "to 37%. Try holding the share of Town deliveries steady.")
        reading = f"""<div class="strip"><div>Within routes<b>{percent(info.within, points=True)}</b></div>
<div class="warm">Route mix<b>{percent(info.mix, points=True)}</b></div></div>
<p>May sent nine in ten deliveries to the slower Island route. In April it was one in ten.
The shift in workload outweighed the gains on both routes.</p>"""
        instruction = ("Choose <b>Try Mix Check</b>. Open <b>Mix Check</b> and use the arrow keys on the chart. "
                       "Its slider blends April’s and May’s route shares. The midpoint gives Town half the deliveries.")
    return f"""<div class="topic">{"03 · Storm watch" if storm else "01 · Delivery rates"}</div>
<h2>{heading}</h2><p>{intro}</p><div class="panel">
<div class="card"><fieldset><legend>Share going to Town</legend>
<p class="small">Choose the same share for both {("shifts" if storm else "months")}.</p>
<div class="pick">{radios}</div></fieldset><div aria-live="polite" aria-atomic="true">{states}</div></div>
<aside class="card">{observations}{reading}</aside></div>
<p class="small">pp means percentage points. This comparison describes the arithmetic. It cannot establish a cause.</p>
{sources(pair, instruction)}"""


def manifest(rules: list[str]) -> str:
    pair = cargo()
    join = align(*pair, ((0, 0), (1, 1)))
    result = reconcile(join, (2, 2))
    entries = states = ""
    size = len(join.links)
    for i, link in enumerate(join.links):
        before = pair[0].rows[link.a][2] if link.a is not None else "absent"
        after = pair[1].rows[link.b][2] if link.b is not None else "absent"
        cls = "entry minus" if result.changes[i] < 0 else "entry"
        check = " checked" if link.a is not None and link.b is not None else ""
        entries += f"""<label class="{cls}"><input type="checkbox" id="e{i}"{check}>
<div>{escape(link.label)}<small>{escape(before)} → {escape(after)}</small></div>
<strong>{result.display(result.changes[i])}</strong></label>"""
    for bits in range(1 << size):
        checked = frozenset(i for i in range(size) if bits & (1 << i))
        selector = "".join(f":has(#e{i}{':checked' if i in checked else ':not(:checked)'})" for i in range(size))
        rules.append(f"main{selector} #sum{bits}{{display:block}}\n")
        total = result.scenario(checked)
        states += f"""<div class="out" id="sum{bits}">
<b>{result.display(total, signed=False)}</b> trial total
<p>{result.display(total - result.before)} vs April &nbsp;·&nbsp; {len(checked)} of {size} selected</p></div>"""
    how = ("Choose <b>Reconcile mail totals</b>. Compare the Mail / Mass column using Pier and Shift together. "
           "In <b>Totals</b>, press Space in the first column to include or exclude a change. "
           "In <b>Groups</b>, inspect the two original North rows.")
    return f"""<div class="topic">02 · Pier log</div>
<h2>Where did the extra 200 grams come from?</h2>
<p>North has two shifts. Matching by pier alone would mix them up. Use both pier and shift,
then try adding each change to April’s 4,200 g.</p>
<div class="panel">
<div class="card"><fieldset><legend>Include changes</legend>
<p class="small">Start with just the three shifts in both months.</p>
{entries}</fieldset><div class="box" aria-live="polite" aria-atomic="true">{states}</div></div>
<aside class="card"><h3>All shifts together</h3>
<table class="log"><tbody>
<tr><th>April</th><td>{result.display(result.before, signed=False)}</td></tr>
<tr><th>Paired shifts</th><td>{result.display(result.paired)}</td></tr>
<tr><th>South dropped out</th><td>{result.display(result.removed)}</td></tr>
<tr><th>East joined</th><td>{result.display(result.added)}</td></tr>
<tr><th>May</th><td>{result.display(result.after, signed=False)}</td></tr>
</tbody></table>
<p>The three paired shifts account for half the increase. East carried 100 g more than South.</p>
<p>Try clearing North at dusk. Its units changed, but 800 g and 0.8 kg weigh the same.</p></aside></div>
<p class="small">The trial only changes the arithmetic on this page. Both original tables stay intact.</p>
{sources(pair, how)}"""


def build() -> bytes:
    rules = [panel_rule(f"story{i}", f"chapter{i}", screen=True) for i in range(3)]
    rules.append(".out{display:none}\n")
    stories = (experiment(False, rules), manifest(rules), experiment(True, rules))
    choices = "".join(radio("story", i, f"<i>0{i+1}</i> {title}", 0) for i, title in enumerate(TITLES))
    contents = "\n".join(f'<section id="chapter{i}">{body}</section>' for i, body in enumerate(stories))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Harbor Post · Table Lens · OctoBrowse 4.6</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<style>{CSS}
@supports selector(:has(*)){{
{"".join(rules)}}}
@supports not selector(:has(*)){{.out{{display:none}}#sum7{{display:block}}.pick,.entry,.switch{{display:none}}}}
</style>
</head>
<body>
<main>
<header><div class="brand"><b>4.6</b>OctoBrowse <i>&nbsp;/&nbsp; Table Lens</i></div>
<div class="meta">Offline exercise</div></header>
<div class="mast"><div><h1>Harbor Post</h1>
<p>Three puzzles from a fictional mail service. Try one, then check the source tables.</p></div>{HARBOR}</div>
<fieldset class="switch"><legend class="hide">Choose a puzzle</legend>{choices}</fieldset>
{contents}
<footer><span>Tab to a choice. Use the arrow keys or Space to change it.</span>
<span>Local examples &nbsp;·&nbsp; No scripts or uploads</span></footer>
</main></body>
</html>
""".encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="Write a new HTML file.")
    mode.add_argument("--check", action="store_true", help="Regenerate the included example and compare its bytes.")
    args = parser.parse_args()
    content = build()
    if args.output:
        path = args.output.absolute()
        if path.suffix.lower() != ".html" or path.resolve() != path:
            parser.error("Choose a new local HTML file.")
        with path.open("xb") as f:
            f.write(content)
    elif (GUIDE.resolve(strict=True) != GUIDE or GUIDE.stat().st_size > 150_000
          or GUIDE.read_bytes().replace(b"\r\n", b"\n") != content):
        raise ValueError("The offline exercise differs from the desktop examples.")
    print(hashlib.sha256(content).hexdigest())


if __name__ == "__main__":
    main()
