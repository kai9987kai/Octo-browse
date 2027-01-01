"""Script-free, local history report. Only explicitly requested detailed reports contain table data."""

from __future__ import annotations

from collections import Counter
from html import escape
from typing import TYPE_CHECKING

from octobrowse.number_report import MAX_REPORT_BYTES
from octobrowse.table_match import CHANGED, EQUAL, SAME, key_label

if TYPE_CHECKING:
    from .table_history import Edition, History, Track

STYLE = """
:root{color-scheme:light;--text:#152f3d;--blue:#254a8c;--line:#c6d4d4;--sea:#096454;--muted:#425965}
*{box-sizing:border-box}
body{margin:auto;padding:clamp(16px,4vw,56px);max-width:1180px;background:#f6f6ef;color:var(--text);
font:16px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
h1,h2,h3,p{margin:0}p{max-width:74ch}header,.line,.stats{display:flex;align-items:center;flex-wrap:wrap;gap:12px}
header{justify-content:space-between;border-bottom:3px solid var(--text);padding-bottom:10px}
header b,.badge{letter-spacing:.11em;font-size:.78rem;text-transform:uppercase}
h1,h2{font:700 clamp(31px,5.5vw,67px)/1.14 Georgia,serif;letter-spacing:-.03em;margin:.38em 0 .26em}
h2{font-size:1.65rem;margin-top:1.1em}h3{font-size:1.05rem}
.stats{margin:24px 0;gap:8px;align-items:stretch}
.stats div{flex:1 1 129px;border-top:4px solid var(--hue);padding:10px 14px 12px;background:white}
.stats dt{display:flex;align-items:center;color:var(--hue);font-weight:700;font-size:.96rem}
.stats dd{font-size:2.25rem;font-weight:650;line-height:1.3;margin:0}
.Returned{--hue:var(--sea);--tint:#e2f3eb}.Different{--hue:var(--blue);--tint:#e6eefc}
.Steady{--hue:#445966;--tint:#edf1f3}.Review{--hue:#8a4511;--tint:#fcf0d9}
small{display:block;font-size:.88rem;color:var(--muted)}
.window{overflow-x:auto;margin:12px 0;border:1px solid var(--line)}
table{border-collapse:collapse;width:100%;text-align:right;background:white}
tr + tr{border-top:1px solid var(--line)}th,td{padding:.55em 1em;white-space:nowrap}
th:first-child{text-align:left}thead{color:white;background:#183e50}tbody tr:nth-child(even){background:#edf2f3}
fieldset{margin:1.5em 0 0;border:0;padding:0;min-inline-size:0}
legend{font-weight:bold;margin-bottom:6px}
label{display:inline-block;margin:4px 4px 4px 0;padding:7px 12px;border-radius:22px;cursor:pointer;
border:1px solid #80989f;background:#fff;font-size:.95rem}
input{position:absolute;opacity:0;width:1px;height:1px;margin:12px 0}
input:checked+label{background:#153d50;color:white;border-color:#153d50}
input:focus-visible+label,:focus-visible{outline:3px solid #b34a05;outline-offset:2px}
article{border:1px solid var(--line);background:white;border-radius:9px;padding:15px;margin:14px 0}
article h3{flex:1 1 14em}article h3 bdi{white-space:pre-wrap}
.badge{color:var(--hue);background:var(--tint);padding:5px 8px;border-radius:4px}
.series{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(143px,100%),1fr));gap:7px;margin-top:12px}
.edition{border-top:3px solid var(--line);padding:9px;background:#f6f8f8}
.step{font-size:.84rem;font-weight:650}.change{border-color:var(--blue)}.check{border-color:#a45616}
.edition bdi{display:block;font-size:1.07rem;font-weight:bold}
.reading+.reading{border-top:1px dashed var(--line);margin-top:8px}
.receipt{margin:10px 0;padding:12px;background:white;border-left:3px solid var(--line)}
code{font:normal .88rem system-ui,sans-serif;font-variant-numeric:normal;overflow-wrap:anywhere}
footer{margin-top:2rem;border-top:2px solid var(--text);padding:16px 0}
@media screen{
#returned:checked~section article:not(.Returned),#different:checked~section article:not(.Different),
#steady:checked~section article:not(.Steady),#review:checked~section article:not(.Review){display:none}}
@media (max-width:500px){.stats div{flex:1 1 39%}.stats dd{font-size:1.8rem}article{padding:11px}
.series{grid-template-columns:1fr}.edition{display:grid;grid-template-columns:5.4em 1fr;gap:6px}}
@media (forced-colors:active){input:checked+label{border:3px solid Highlight}}
@page{size:landscape;margin:1cm}
@media print{body{font-size:10pt;padding:0;background:white}h1{font-size:26pt}h2{font-size:16pt}
input,label,legend{display:none}.window{overflow:visible}article,.receipt,tr,.stats{break-inside:avoid}
thead{color:black;background:white}th,td{padding:.25em}.series{grid-template-columns:repeat(4,1fr)}
article{padding:8px}.edition{padding:5px}h2{break-after:avoid}.badge{border:1px solid currentColor}}
"""
KINDS = ("Returned", "Different", "Steady", "Review")


def _reading(edition: Edition, row: int) -> str:
    table, col = edition.table, edition.value
    text = table.rows[row][col]
    value = f"<bdi>{escape(text)}</bdi>" if text else "<em>Blank cell</em>"
    key = " · ".join(f"R{r+1}C{c+1}" for r, c in (table.position(row, k) for k in edition.keys))
    return (f'<div class="reading">{value}<small>{table.address(row, col)}</small>'
            f'<small>Key {key}</small></div>')


def _card(history: History, track: Track) -> str:
    changes = track.steps.count(CHANGED)
    opening = (f'<article class="{track.verdict}"><div class="line"><span class="badge">{track.verdict}</span>'
               f'<h3><bdi>{escape(key_label(track.key))}</bdi></h3>'
               f'<small>Endpoints · {track.endpoints} &nbsp; / &nbsp; Changes · {changes}</small></div>')
    parts = []
    for i, (edition, rows) in enumerate(zip(history.editions, track.rows, strict=True)):
        step = track.steps[i - 1] if i else "First"
        style = "change" if step == CHANGED else "" if step in (SAME, EQUAL, "First") else "check"
        summary = "<em>No row</em>" if not rows else f"<em>{len(rows)} rows</em>" if len(rows) > 1 else ""
        entries = "".join(_reading(edition, r) for r in rows)
        parts.append(f'<div class="edition {style}"><div class="step">{i+1:02d} · {step}</div>'
                     f'<div>{summary}{entries}</div></div>')
    return opening + '<div class="series">' + "".join(parts) + "</div></article>"


def _overview(history: History, details: bool) -> str:
    counts = history.counts()
    stats = "".join(f'<div class="{name}"><dt>{name}</dt><dd>{counts[name]}</dd></div>' for name in KINDS)
    rows = []
    for i in range(len(history.editions) - 1):
        steps = Counter(t.steps[i] for t in history.tracks)
        review = len(history.tracks) - steps[CHANGED] - steps[SAME] - steps[EQUAL]
        rows.append(f'<tr><th scope="row">{i+1:02d} → {i+2:02d}</th><td>{steps[CHANGED]}</td>'
                    f'<td>{steps[SAME]}</td><td>{steps[EQUAL]}</td><td>{review}</td></tr>')
    scope = ("Includes row keys, readings, positions and table fingerprints. Review before sharing." if details
             else "Counts only. No keys, values, headings or fingerprints are included.")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Between editions · Table Lens</title><style>{STYLE}</style></head><body>
<header><b>OctoBrowse &nbsp; / &nbsp; Table Lens</b>
<small>{counts["Editions"]} editions &nbsp; · &nbsp; {counts["Rows"]} rows &nbsp; · &nbsp; {counts["Keys"]} keys</small>
</header><main><h1>Between editions</h1>
<p>A return means a value changed in between and finished where it started.
Different means the endpoints disagree. Steady includes equivalent amounts in different units.
A gap, repeated key, blank reading or unit question puts the whole history in Review.</p>
<dl class="stats">{stats}</dl>
<p><strong>Incomplete key rows · {len(history.incomplete)}</strong> &nbsp; These rows are counted separately.
The order follows the supplied files. Only recorded observations are compared.</p>
<h2>Adjacent comparisons</h2>
<div class="window" role="region" tabindex="0" aria-label="Counts by step"><table>
<thead><tr><th scope="col">Editions</th><th scope="col">Changed</th><th scope="col">Identical</th>
<th scope="col">Same amount</th><th scope="col">Review</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
<small>Each step checks all complete keys ever seen, including keys absent on both sides.
Adjacent steps never bridge a gap.</small><p>{scope}</p>"""


def render(history: History, *, details: bool = False) -> bytes:
    if type(details) is not bool:
        raise ValueError("Select a disclosure level.")
    data = bytearray(_overview(history, details).encode())

    def add(html: str) -> None:
        data.extend(html.encode())
        if len(data) > MAX_REPORT_BYTES:
            raise ValueError("Use fewer editions or save counts only.")

    if details:
        counts = history.counts()
        add('<h2>Follow each key</h2><small>Cells count physical rows and cells, including headings. '
            'The label above a reading compares it with the previous edition. Printing includes all rows.</small>')
        if history.tracks:
            add('<fieldset><legend>Show</legend>')
            for name in ("All", *KINDS):
                count = len(history.tracks) if name == "All" else counts[name]
                if count:
                    checked = " checked" if name == "All" else ""
                    add(f'<input type="radio" name="view" id="{name.lower()}"{checked}>'
                        f'<label for="{name.lower()}">{name} · {count}</label>')
            add('<section aria-label="Complete keys">')
            for track in sorted(history.tracks, key=lambda t: KINDS.index(t.verdict)):
                add(_card(history, track))
            add('</section></fieldset>')
        if history.incomplete:
            add('<h2>Rows without a complete key</h2>')
            for i, row in history.incomplete:
                edition = history.editions[i]
                add(f'<div class="receipt"><b>Edition {i+1:02d} · <bdi>{escape(key_label(edition.key(row)))}</bdi></b>'
                    f'{_reading(edition, row)}</div>')
        add('<h2>Edition register</h2><p>Each fingerprint covers the normalized table. '
            'It cannot establish authorship.</p>')
        for i, edition in enumerate(history.editions):
            def heading(c: int, source: Edition = edition) -> str:
                return f"{c+1} · <bdi>{escape(source.table.headings[c])}</bdi>"
            fields = ", ".join(heading(k) for k in edition.keys)
            add(f'<div class="receipt"><b>Edition {i+1:02d}</b> &nbsp; Keys &nbsp; {fields}'
                f'<br>Value &nbsp; {heading(edition.value)}<br>'
                f'<code>SHA-256 &nbsp; {edition.table.fingerprint}</code></div>')
    add('</main><footer>Local comparison · Verify the row identities, file order and original cells.</footer>'
        '</body></html>\n')
    return bytes(data)
