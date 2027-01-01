"""Inert, printable group-share scenarios. All untrusted text stays in escaped text nodes."""

from __future__ import annotations

from fractions import Fraction
from html import escape
from typing import TYPE_CHECKING

from octobrowse.mix_check import percent
from octobrowse.number_report import MAX_REPORT_BYTES

if TYPE_CHECKING:
    from .share_shifts import Analysis, Range, Scenario

STYLE = """
:root{--ink:#112e38;--muted:#435962;--line:#c5d4d0;--jade:#006953;--a:#a33e29;--gold:#ffd166;--air:#e3f4e9}
*{box-sizing:border-box}
body{font:16px/1.48 system-ui,sans-serif;font-variant-numeric:tabular-nums;margin:auto;background:#f7f6ef;
color:var(--ink);padding:clamp(14px,4vw,54px);max-width:1180px;overflow-wrap:anywhere}
p,h1,h2,h3,fieldset{margin:0}
header,.line{display:flex;align-items:baseline;justify-content:space-between;gap:.3em 1em;flex-wrap:wrap}
header,.label{font-weight:750;letter-spacing:.11em;font-size:.8rem;text-transform:uppercase}
header{border-bottom:3px solid var(--ink);padding-bottom:.65rem;gap:.4em}
header span:last-child{color:var(--jade)}
h1,h2{font-family:Georgia,serif;letter-spacing:-.035em;line-height:1.03;text-wrap:balance}
h1{font-size:clamp(2.4rem,5vw,4.1rem);margin:.28em 0 .21em}
h2{font-size:clamp(1.8rem,4vw,2.4rem);margin:.7em 0 .3em}
p{max-width:76ch}small,.quiet,footer{color:var(--muted);font-size:.93rem}
.hero{display:grid;grid-template-columns:2fr 3fr;background:var(--ink);color:#fff;gap:1.4rem 2.2rem;
padding:clamp(18px,3.4vw,28px);border-radius:16px;margin:1rem 0}
.big{font:700 clamp(2.3rem,5vw,4.1rem)/1.2 Georgia,serif;display:block;color:var(--gold)}
.range{align-self:center;min-width:0}
.scale{height:5px;background:#607a7e;position:relative;margin:1.9rem 9px 1.55rem}
.band,.dot,.zero,.place{position:absolute;top:50%;transform:translateY(-50%);background:#73e0c0}
.band{height:9px}.dot,.place{height:16px;width:16px;border-radius:50%;margin-left:-8px}
.zero{width:2px;margin-left:-1px;height:36px;background:white}
.place{background:var(--gold);border-radius:2px;transform:translateY(-50%) rotate(45deg);border:2px solid var(--ink)}
.metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.55em}
.metrics b{display:block;font-size:clamp(1.1rem,2vw,1.55rem);line-height:1.35}
.start{color:var(--gold)}
fieldset{padding:0;border:0;min-width:0;margin:1rem 0}legend{padding:0;margin-bottom:.6rem}
input{position:absolute;opacity:0;width:1px;height:1px}
label{display:inline-block;padding:.55em 1.05em;border:1px solid #657c7b;border-radius:22px;
background:white;cursor:pointer;font-weight:650;margin:0 .3em .5em 0}
label:hover{background:var(--air)}
input:focus-visible+label{outline:3px solid #ab4700;outline-offset:3px}
input:checked+label{background:var(--jade);border-color:var(--jade);color:white}
article{display:none;border:1px solid var(--line);background:white;padding:clamp(14px,2vw,24px);border-radius:14px}
article .metrics{background:#f1f5f4;padding:.8rem 1rem;border-radius:8px;margin:.75em 0}
.views{margin:.2rem 0 .75rem}h3{font-size:1.15rem}
.group,.entry{display:grid;gap:.5rem 1rem;align-items:center;border-top:1px solid var(--line);padding:.75em 0}
.group{grid-template-columns:minmax(8ch,1fr) minmax(10ch,2fr) 9rem 7rem}
.group>span:last-child{text-align:right;font-weight:700}
.plus{color:var(--jade)}.minus{color:var(--a)}
.track{position:relative;height:13px;background:#e5ecea;display:block;border-radius:3px;margin:0 3px}
.track i{position:absolute;background:var(--jade);height:100%;border-radius:3px}
.track em{position:absolute;height:21px;width:4px;background:var(--ink);top:-4px;margin-left:-2px}
.entry{grid-template-columns:1fr 1fr 1fr}.entry small{display:block}
.note{border-left:4px solid var(--jade);padding-left:1em;margin:1em 0}
code{font:.88rem/1.6 system-ui,sans-serif;font-variant-numeric:normal;display:block;overflow-wrap:anywhere}
footer{margin-top:1.6rem;padding-top:.7rem;border-top:2px solid var(--ink)}
@media(max-width:800px){.hero{grid-template-columns:1fr}.group{grid-template-columns:1fr 1fr}
.track{grid-column:1/-1;grid-row:2}.group>span:last-child{grid-column:2;grid-row:1}
.group>span:nth-child(3){grid-column:1/-1;grid-row:3}}
@media(max-width:540px){.metrics{grid-template-columns:1fr}.metrics span{display:flex;flex-wrap:wrap;
justify-content:space-between;align-items:baseline;gap:.2em}.entry{grid-template-columns:1fr}
label{font-size:.93rem;padding:.45em .7em}.hero{gap:.85rem}.big{margin:.1em 0}}
@media(forced-colors:active){input:checked+label{border:3px solid Highlight}.track,.scale{border:1px solid CanvasText}}
@page{size:A4;margin:12mm}
@media print{body{padding:0;background:white;font-size:10pt}
label,input,legend,.track,.scale,.chart-key{display:none!important}
article{display:block!important;padding:.75em;margin-bottom:1em}.hero,article,.entry,.group{break-inside:avoid}
.hero,.hero .big,.start{background:white;color:black}.hero{border:1px solid;padding:12px;grid-template-columns:2fr 3fr}
.group,.metrics,.entry{grid-template-columns:1fr 1fr 1fr}
.group>span{grid-column:auto!important;grid-row:auto!important}.group,.entry{padding:.42em 0}
article .metrics{padding:.35em .5em;margin:.3em 0}.metrics b{font-size:13pt}
h1{font-size:24pt}h2{font-size:18pt}h2,h3{break-after:avoid}footer{margin-top:1em}}
"""


def width(value: Fraction) -> str:
    """A bounded CSS number. The report's text is independent of diagram precision."""
    return f"{float(value) * 100:.5f}%"


def metrics(items: tuple[tuple[str, str], ...], *, mark: bool = False) -> str:
    cells = []
    for i, (label, value) in enumerate(items):
        name = ' class="start"' if mark and i == 1 else ""
        cells.append(f'<span{name}>{label}<b>{escape(value)}</b></span>')
    return '<div class="metrics">' + "".join(cells) + "</div>"


def overview(r: Range, study: Analysis, details: bool) -> str:
    gap = r.start.gap
    left, right = min(0, r.low.gap), max(0, r.high.gap)

    def x(n: Fraction) -> Fraction:
        return (n - left) / (right - left) if left != right else Fraction(1, 2)

    lo, hi = x(r.low.gap), x(r.high.gap)
    summary = metrics(tuple((key, percent(value, points=True)) for key, value in (
        ("Lowest", r.low.gap), ("Start", gap), ("Highest", r.high.gap),
    )), mark=True)
    chart = f"""<div class="scale" aria-hidden="true">
<span class="band" style="left:{width(lo)};width:{width(hi-lo)}"></span>
<i class="dot" style="left:{width(lo)}"></i><i class="dot" style="left:{width(hi)}"></i>
<span class="zero" style="left:{width(x(Fraction()))}"></span>
<span class="place" style="left:{width(x(gap))}"></span></div>"""
    if r.tie:
        distance = percent(r.tie.moved)
        text = ("The starting rates are equal." if not gap else
                "This transfer fits the limit." if r.tie.moved <= r.limit else "This transfer exceeds the limit.")
        if details and r.tie.moved:
            moves = [(end - start, link.label) for link, start, end in
                     zip(study.joined.links, r.start.weights, r.tie.weights, strict=True) if start != end]
            if len(moves) == 2 and all(len(name) <= 32 for _, name in moves):
                source, dest = (escape(name) for _, name in sorted(moves))
                text = f"From <bdi>{source}</bdi> to <bdi>{dest}</bdi>. " + text
        if r.minimum_input != r.tie.moved:
            text += f" The smallest two-decimal budget that reaches a tie is {escape(percent(r.minimum_input))}."
    else:
        distance, text = "No tie", "Every group favours the same side."
    return (f'<section class="hero"><div><p class="label">Least share to move for a tie</p>'
            f'<strong class="big">{escape(distance)}</strong><p>{text}</p></div>'
            f'<div class="range"><h3>{r.verdict}</h3>{chart}{summary}</div></section>')


def witness(study: Analysis, s: Scenario, title: str, details: bool) -> str:
    start = study.result.start
    stat = metrics((("Rate A", percent(s.a)), ("Rate B", percent(s.b)), ("B − A", percent(s.gap, points=True))))
    state = f"{s.higher} higher" if s.gap else "Exact tie"
    warning = " · Outside the limit" if s.moved > study.result.limit else ""
    out = [f'<div class="line"><h3>{title} · {state}</h3><span>Moved {escape(percent(s.moved))}{warning}</span></div>',
           stat]
    if details:
        out.append('<p class="quiet chart-key">Marker for starting share · Bar for selected share</p>')
        for link, before, after in zip(study.joined.links, start.weights, s.weights, strict=True):
            change = after - before
            color = "plus" if change > 0 else "minus" if change < 0 else ""
            out.append(f"""<div class="group"><bdi>{escape(link.label)}</bdi>
<span class="track" aria-hidden="true"><i style="width:{width(after)}"></i><em style="left:{width(before)}"></em></span>
<span>{escape(percent(before))} → {escape(percent(after))}</span>
<span class="{color}">{escape(percent(change, points=True))}</span></div>""")
    return "".join(out)


def sources(study: Analysis) -> str:
    j = study.joined
    out = ['<section><h2>Check the source cells</h2><p>Each rate uses the recorded count divided by its total. '
           'The addresses count physical rows and cells, including the header.</p>']
    for link, group in zip(j.links, study.rates.groups, strict=True):
        out.append(f'<div class="entry"><bdi>{escape(link.label)}</bdi>')
        for i, (label, t, row, count) in enumerate((("A", j.first, link.a, group.a), ("B", j.second, link.b, group.b))):
            if row is None:
                raise ValueError("Unmatched group.")
            cells = [t.address(row, c) for c in (study.hits[i], study.totals[i])]
            keys = ", ".join(t.address(row, pair[i]) for pair in j.keys)
            out.append(f'<div><b>{label}</b> &nbsp; {count.hits:,} / {count.total:,} · {escape(percent(count.rate))}'
                       f'<small>{escape(cells[0])} / {escape(cells[1])} · Key {escape(keys)}</small></div>')
        out.append("</div>")
    for label, table in (("A", j.first), ("B", j.second)):
        out.append(f'<code>{label} · SHA-256 {table.fingerprint}</code>')
    return "".join(out) + "</section>"


def render(study: Analysis, details: bool) -> bytes:
    if type(details) is not bool:
        raise ValueError("Choose the disclosure level.")
    r = study.result
    items = [("Start", r.start), ("Lowest B − A", r.low)]
    if r.tie is not None:
        items.append(("Nearest tie", r.tie))
    items.append(("Highest B − A", r.high))
    css = "".join(f"#s{i}:checked~.views #p{i}{{display:block}}" for i in range(len(items)))
    out = [f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>How far from a tie? · Table Lens</title><style>{STYLE}{css}</style></head><body>
<header><span>OctoBrowse &nbsp; / &nbsp; Table Lens</span>
<span>{len(r.start.weights)} groups · Share shifts</span></header>
<main><h1>How far from a tie?</h1>
<p>Move up to <b>{escape(percent(r.limit))}</b> of the total between groups. Use the new shares on both sides.
The rate inside each group stays fixed. A positive gap means B is higher. A negative gap means A is higher.</p>
{overview(r, study, details)}
<p class="quiet chart-key">The line shows the range of possible gaps in percentage points (pp).
The diamond marks the starting gap. The vertical tick marks zero.</p>
<h2>Compare the scenarios</h2>
<p>The starting shares use {escape(percent(1-r.blend))} of A’s mix and {escape(percent(r.blend))} of B’s.
Originally, with separate shares, A was {escape(percent(study.rates.a.rate))}
and B was {escape(percent(study.rates.b.rate))}.</p>
<fieldset><legend>Choose a common mix. Use the arrow keys to switch.</legend>"""]
    for i, (label, _) in enumerate(items):
        active = " checked" if i == 0 else ""
        out.append(f'<input id="s{i}" type="radio" name="mix"{active}><label for="s{i}">{label}</label>')
    out.append('<div class="views" aria-live="polite">')
    for i, (title, s) in enumerate(items):
        out.append(f'<article id="p{i}">{witness(study, s, title, details)}</article>')
    out.append('</div></fieldset><p class="note">Gaps use percentage points (pp). A transfer counts once. '
               'Some shares can fall to zero. Each scenario gives one possible allocation. '
               'Rounding affects the displayed numbers. The decision uses exact fractions.</p>')
    out.append(sources(study) if details else '<p>Aggregate rates only. Group labels and source cells omitted.</p>')
    out.append('</main><footer>Local calculation · Confirm that the groups do not overlap and the counts mean the same '
               'thing. These scenarios describe arithmetic and cannot establish cause.</footer></body></html>\n')
    data = "".join(out).encode()
    if len(data) > MAX_REPORT_BYTES:
        raise ValueError("The report exceeds the local limit.")
    return data
