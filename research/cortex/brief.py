"""Build an offline, script-free view of the frozen matched research panels."""

from __future__ import annotations

import argparse
import math
from html import escape
from pathlib import Path

from . import inspection_brief
from .reproduce import ARCHIVED, check

OUTPUT = ARCHIVED.parents[1] / "REPORT.html"
PANELS = {
    "public-confirmation": "Public confirmation", "public-test": "Public test",
    "field-confirmation": "Fictional confirmation", "field-test": "Fictional test",
}
ORDERS = {"B0": "Original", "B1": "Cortex", "C0": "PICO"}
PAIRS = (("B1", "B0"), ("C0", "B1"))

STYLE = """
*{box-sizing:border-box}
:root{color-scheme:light;--sea:#007865;--clay:#a44816;--night:#0e2a40;--muted:#496172;
--line:#dce5e7;--sky:#245898;--faded:#e8eef0;--slate:#617788;--pico:#6356b2}
body{margin:0;background:#f3f6f5;color:var(--night);font:16px/1.5 "Segoe UI",Arial,sans-serif;
font-variant-numeric:tabular-nums}
main,header>div,footer{width:min(1110px,93%);margin:auto}
header{background:var(--night);color:white;border-bottom:4px solid #e7b35a}
.mast{display:flex;justify-content:space-between;border-bottom:1px solid #40596b;
padding:19px 0;align-items:center;gap:8px;flex-wrap:wrap}
.small,.k,th{font:600 12px/1.5 Consolas,monospace;letter-spacing:.09em;text-transform:uppercase}
.mast .small,.eyebrow{color:#a9dfd4}
.mast b{letter-spacing:.11em;font-size:14px}
.mast b span{color:#ffc671;margin-right:8px}
.hero{display:grid;grid-template-columns:minmax(0,1fr) 275px;gap:35px;padding:28px 0 33px;align-items:center}
h1,h2,h3,p{margin:0}
h1{font:normal clamp(34px,4vw,49px)/1.08 Georgia,serif;letter-spacing:-.025em}
.hero p{margin-top:15px;font-size:16px;color:#d8e4e9;max-width:715px}
.hero aside{border-left:1px solid #557080;padding:4px 0 6px 26px}
.hero strong{display:block;color:#ffca76;font-size:26px;line-height:1.6;font-weight:600}
.hero small{color:#f3f7f8;font-size:14px}
section{margin-top:26px}
h2{font-size:22px;line-height:1.3;letter-spacing:-.02em}
h3{font-size:18px}
p{color:var(--muted)}
.k{color:var(--sea);display:block;margin-bottom:5px}
.toolbar,.controls,.chipline{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.toolbar{justify-content:space-between;gap:18px;margin-bottom:17px}
.toolbar p{font-size:14px}
fieldset{border:0;min-width:0;margin:0;padding:0}
legend,.rad{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.controls label{cursor:pointer;color:#27465b;font-weight:600;font-size:14px;background:white;
border:1px solid #bfced3;border-radius:7px;padding:7px 14px;line-height:1.5}
.controls label:hover{background:#e4efef}
.card,.study{background:#fff;border:1px solid #d5e0e2;border-radius:13px;min-width:0}
.study{overflow:hidden}
.sheet,.effect{display:none}
.sheet{padding:22px 25px 0}
.heading{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.heading p{font-size:14px}
.scoregrid{display:grid;grid-template-columns:120px minmax(85px,1fr) 78px repeat(2,90px);
align-items:center;gap:13px;margin:17px 0 23px}
.scoregrid .small,.detail{color:var(--muted)}
.track{height:13px;background:#edf2f3;border-radius:4px;overflow:hidden;position:relative}
.track b{display:block;height:100%;border-radius:4px;background:var(--slate)}
.track .B1{background:var(--sea)}
.track .C0{background:var(--pico)}
.scoregrid .num{text-align:right}
.scoregrid strong{font-size:17px}
.scoregrid .order{font-weight:600}
.order small{color:#597180;font:12px Consolas,monospace;margin-left:5px}
.pairchoice{padding:16px 24px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);
background:#f7f9f9;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.pairchoice label{padding:5px 11px}
.effect{padding:22px 25px;grid-template-columns:245px minmax(0,1fr);gap:30px}
.effect h3{font-size:16px}
.effect .value{font-size:35px;letter-spacing:-.04em;font-weight:600;line-height:1.5}
.pos{color:var(--sea)}
.neg{color:var(--clay)}
.effect p,.meta,.foot{font-size:14px}
.value small{font-size:13px;color:var(--muted);font-weight:400;letter-spacing:0}
.interval{font-size:15px;display:block}
.distribution{align-self:center;min-width:0}
.counts{display:flex;gap:8px 22px;font-size:14px;flex-wrap:wrap;justify-content:space-between;
align-items:baseline;margin-bottom:6px}
.counts strong{font-size:16px}
.chart{display:block;width:100%;height:94px;overflow:visible}
.distribution p{margin-top:4px}
details{margin-top:12px;border-top:1px solid var(--line);padding-top:10px}
summary{cursor:pointer;font-size:14px;color:#245898;font-weight:600}
summary:focus-visible{outline:3px solid #bf782a;outline-offset:3px}
.scroll{max-height:265px;overflow:auto;overscroll-behavior:contain;margin-top:6px}
table{border-collapse:collapse;width:100%;font-size:14px}
th{background:#f5f8f8;color:var(--muted);font-size:11px;position:sticky;top:0}
td,th{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right}
td:first-child,th:first-child{text-align:left}
code{font:12px/1.6 Consolas,monospace;overflow-wrap:anywhere}
.meta{background:#f5faf8;padding:15px 25px;border-top:1px solid var(--line)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.card{padding:22px 24px}
.card p{font-size:15px;margin:10px 0 4px}
.card table{margin-top:14px}
.card .foot{font-size:14px}
.warning{border-left:4px solid #c98329}
footer{padding:24px 0 44px}
footer p{font-size:14px;margin:9px 0}
.print{display:none}
@media(max-width:870px){
.hero{grid-template-columns:1fr;gap:18px}.hero aside{display:none}
.effect{grid-template-columns:1fr;gap:18px}
.grid{grid-template-columns:1fr}.scoregrid{grid-template-columns:100px minmax(64px,1fr) 64px 78px 72px}
}
@media(max-width:650px){
.hero{padding:21px 0 24px}.card,.effect,.sheet{padding:16px}.sheet{padding-bottom:0}
.toolbar .controls{display:grid;grid-template-columns:1fr 1fr;width:100%}
.controls label{padding:7px 6px;font-size:13px;text-align:center}
.pairchoice{padding:12px 16px}.pairchoice .controls{display:flex;align-items:stretch;width:100%}
.pairchoice label{flex:1}
.scoregrid{grid-template-columns:minmax(68px,1fr) 50px 61px 51px;gap:9px}
.scoregrid .track,.scoregrid .scale,.order small{display:none}
.scoregrid strong,.scoregrid span{font-size:14px}
.scoregrid .small{font-size:10px;letter-spacing:0}
.meta{padding:14px 16px}.counts{gap:5px 12px}.grid{gap:13px}
td,th{padding:6px 4px}table{font-size:13px}
}
@media print{
body{background:#fff}header{background:white}header *{color:#0e2a40!important}
.hero{grid-template-columns:1fr}.hero aside,.controls,.pairchoice,.rad,details{display:none}
.sheet,.effect,.card{display:block!important;break-inside:avoid;page-break-inside:avoid}
.study{overflow:visible}.sheet{padding-bottom:0}.effect{border-top:1px solid var(--line)}
.print{display:inline}.effect .distribution{margin-top:10px}*{print-color-adjust:exact}
}
"""


def selector_rules() -> str:
    rules = []
    for number in range(len(PANELS)):
        key = f"#s{number}"
        rules.append(f"{key}:checked~.study .s{number}.sheet{{display:block}}")
        for index in range(2):
            selector = f"{key}:checked~#p{index}:checked~.study .s{number}.p{index}"
            rules.append(selector + "{display:grid}")
    for key in ("s0", "s1", "s2", "s3", "p0", "p1"):
        target = '~* label[for="' + key + '"]'
        rules.append(f"#{key}:checked" + target + "{background:#103951;border-color:#103951;color:white}")
        rules.append(f"#{key}:focus-visible" + target + "{outline:3px solid #c67622;outline-offset:2px}")
    return "\n".join(rules)


def number(value: float) -> str:
    return f"{value:+.4f}".replace("-", "−") if abs(value) > 1e-12 else "0.0000"


def score_panel(data: dict, title: str, index: int) -> str:
    ranking = data["ranking"]
    rows = []
    count = data.get("supported_labels", data["queries"])
    for key, name in ORDERS.items():
        row = ranking["mean"][key]
        score = row["ndcg10"]
        rows.append(f"""
        <span class="order">{name}<small>{key}</small></span>
        <span class="track" aria-hidden="true"><b class="{key}" style="width:{100*score:.3f}%"></b></span>
        <strong class="num">{score:.4f}</strong>
        <span class="num">{row["recall5"]:.1%}</span><span class="num">{row["first_useful_at_10"]:.2f}</span>""")
    return f"""
    <div class="sheet s{index}">
      <div class="heading"><h3>{title}</h3>
       <p>{count} supported questions · {ranking["families"]} source families</p></div>
      <div class="scoregrid">
        <span class="small">Order</span><span class="small scale">Ranking quality, 0 to 1</span>
        <span class="small num">nDCG@10</span><span class="small num">Recall@5</span>
        <span class="small num">First</span>{''.join(rows)}
      </div>
    </div>"""


def sign(value: float) -> int:
    return 1 if value > 1e-12 else -1 if value < -1e-12 else 0


def effects(data: dict, title: str, index: int, contrast: int) -> str:
    new, old = PAIRS[contrast]
    ranking = data["ranking"]
    effect = ranking["comparisons"][f"{new} minus {old}"]["ndcg10"]
    points = sorted((v[new] - v[old], family, v) for family, v in ranking["paired_primary"].items())
    delta = effect["mean_delta"]
    if (not math.isclose(sum(p[0] for p in points) / len(points), delta, abs_tol=1e-10)
            or [sum(sign(p[0]) == direction for p in points) for direction in (1, 0, -1)]
            != [effect[k] for k in ("won", "tied", "lost")]):
        raise ValueError("Inconsistent family comparison.")
    bars, rows = [], []
    bound = max(0.05, math.ceil(max(abs(d) for d, _, _ in points) * 20) / 20)
    for i, (d, family, v) in enumerate(points):
        key = escape(family[:14])
        color = {-1: "#ad521b", 0: "#8b9aa8", 1: "#00836e"}[sign(d)]
        top = -42 * d / bound
        bars.append(f'<rect x="{i*10+1}" y="{min(44, 44+top):.3f}" width="8" height="{max(1,abs(top)):.3f}" '
                    f'fill="{color}"><title>{key} · {number(d)}</title></rect>')
        rows.append(f'<tr><td><code>{key}</code></td><td>{v[old]:.4f}</td>'
                    f'<td>{v[new]:.4f}</td><td>{number(d)}</td></tr>')
    a, b = ORDERS[new], ORDERS[old]
    label = f"{a} versus {b}"
    scale = f"±{bound:.2f}"
    return f"""
    <div class="effect s{index} p{contrast}">
      <div><h3><span class="print">{title} · </span>{label}</h3>
        <div class="value {'pos' if delta > 0 else 'neg'}">{number(delta)} <small>nDCG@10</small></div>
        <strong class="interval">{number(effect["lower95"])} to {number(effect["upper95"])}</strong>
        <p>Paired 95% interval</p>
      </div>
      <div class="distribution">
        <div class="counts">
          <span class="pos"><strong>{effect["won"]}</strong> improved</span>
          <span><strong>{effect["tied"]}</strong> tied</span>
          <span class="neg"><strong>{effect["lost"]}</strong> declined</span>
          <span class="small">Scale {scale}</span></div>
        <svg class="chart" role="img" aria-label="{label}, ordered changes in mean score by family. "
             viewBox="0 0 {10*len(points)} 88" preserveAspectRatio="none">
          <path d="M0 44H{10*len(points)}" stroke="#91a4af"/>{''.join(bars)}
        </svg>
        <p>Each bar is one source family. Gains rise above zero. Scale varies by comparison.</p>
        <details><summary>Inspect all {len(points)} paired scores</summary>
          <div class="scroll" tabindex="0" role="region" aria-label="Family scores">
          <table><thead><tr><th>Family ID</th><th>{b}</th><th>{a}</th><th>Change</th></tr></thead>
          <tbody>{''.join(rows)}</tbody></table></div></details>
      </div>
    </div>"""


def secondary(data: dict) -> str:
    evidence = data["disagreements"]["any"]
    fields = data["field-confirmation"]
    inspection = fields["inspection"]["mean"]
    strategies = {"coverage": "Coverage first", "greedy": "Greedy", "C1": "C1 trial",
                  "no_inspection_state": "No inspection state"}
    options = "".join(f'<tr><td>{label}</td><td>{inspection[key]["distinct_facets"]:.3f}</td>'
                      f'<td>{inspection[key]["repeated_inspections"]:.3f}</td></tr>'
                      for key, label in strategies.items())
    streams = data["feedback-confirmation"]
    labels = {"immediate": "Immediate", "delayed": "Delayed", "reordered": "Reordered", "omitted": "Omitted",
              "bursts": "Wrong in bursts", "change": "Preference shift"}
    outcomes = []
    for key, title in labels.items():
        stream = streams[key]["mean"]
        simple, learned = (stream[k]["regret"] for k in ("simple", "lantern"))
        outcomes.append(f'<tr><td>{title}</td><td>{simple:.4f}</td><td>{learned:.4f}</td></tr>')
    citations = sum(data[name]["citations_verified"] for name in PANELS)
    misses = sum(data[name]["citation_failures"] for name in PANELS)
    return f"""
    <section class="grid">
    <article class="card">
      <span class="k">Evidence · fictional confirmation</span>
      <h2>Four inspections, different trade-offs</h2>
      <p>More distinct facts recovered is better. Repeated wording consumes part of the four-step budget.</p>
      <table><thead><tr><th>Strategy</th><th>Facts</th><th>Repeats</th></tr></thead><tbody>{options}</tbody></table>
      <p class="foot">C1 recovered more than greedy. Removing inspection state recovered still more,
      with substantially more repetition. Coverage first is the initial choice.</p>
    </article>
    <article class="card">
      <span class="k">Learning · simulated confirmation</span>
      <h2>Feedback timing changed the winner</h2>
      <p>Regret measures lost utility against the simulated preference. Lower is better.</p>
      <table><thead><tr><th>Stream</th><th>Simple</th><th>LANTERN</th></tr></thead>
      <tbody>{''.join(outcomes)}</tbody></table>
      <p class="foot">Both rules are optional. Learning starts off. No browsing behavior trained these policies.</p>
    </article></section>
    <section class="grid">
    <article class="card warning">
      <span class="k">Review limit</span><h2>Check the quoted wording</h2>
      <p>In {evidence['n']} labeled pairs, the detector flagged {evidence['tp']} true differences and
      {evidence['fp']} false alarms. It missed {evidence['fn']} differences. A flagged change in dates,
      numbers or negation can have an innocent explanation.</p>
      <p>The fictional confirmation set also had {fields['abstain_is_positive']['fp']} abstentions among
      {fields['supported_labels']} supported questions. You can pair passages yourself in Compare.</p>
    </article>
    <article class="card">
      <span class="k">Reproducibility</span><h2>{citations:,} exact citation checks</h2>
      <p>{misses} mismatches across all four panels, including repeated checks of the same text. This checks
      source identity, revision and offsets. It cannot verify the accuracy of a claim.</p>
      <p>Two runs matched on every non-timing field. Both used the same machine and frozen inputs.
      Independent field validation is still needed.</p>
    </article></section>"""


def render() -> str:
    data, _ = check(ARCHIVED)
    study = data["study"]
    titles = ["Cortex vs Original", "PICO vs Cortex"]
    controls = "".join(f'<input class="rad" type="radio" id="{name}{i}" name="{name}" '
                       f'aria-label="{title}"{" checked" if i == 0 else ""}>'
                       for name, group in (("s", list(PANELS.values())), ("p", titles))
                       for i, title in enumerate(group))
    datasets = "".join(f'<label for="s{i}">{label}</label>' for i, label in enumerate(PANELS.values()))
    methods = "".join(f'<label for="p{i}">{label}</label>' for i, label in enumerate(titles))
    panels = "".join(score_panel(data[key], label, i) for i, (key, label) in enumerate(PANELS.items()))
    comparisons = "".join(effects(data[key], label, i, j) for i, (key, label) in enumerate(PANELS.items())
                          for j in range(len(PAIRS)))
    votes = sum(bool(data[key]["ranking"]["passes_effect_gate"]) for key in PANELS)
    if votes != 2 or any(data[key]["ranking"]["passes_effect_gate"] for key in PANELS if key.startswith("public")):
        raise ValueError("Panel decisions differ from the 4.1 study.")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>OctoBrowse 4.1 · Which passages came first?</title>
<style>{STYLE}{selector_rules()}{inspection_brief.rules()}</style></head><body>
<header><div>
<div class="mast"><b><span>◎</span> OCTOBROWSE 4.1</b><div class="small">OCTO-CORTEX / Offline study</div></div>
<div class="hero"><div><h1>Which passages came first?</h1>
<p>The deterministic Cortex order led on both public panels. PICO led on the fictional reports.
Switch panels to see how the same methods performed on different source families.</p></div>
<aside><span class="small eyebrow">Learned ranking</span><strong>Experimental</strong>
<small>{votes} of 4 effect gates met. Original remains the default.</small></aside></div>
</div></header>
<main><section><fieldset id="retrieve"><legend>Select a study panel and a comparison</legend>
{controls}
<div class="toolbar"><div><span class="k">01 / Retrieval</span><h2>Compare the orders</h2></div>
<div class="controls">{datasets}</div></div>
<div class="study">
{panels}
<div class="pairchoice"><h3>Change by source family</h3><div class="controls">{methods}</div></div>
{comparisons}
<div class="meta"><strong>Reading the chart.</strong> Higher nDCG@10 places relevant text earlier.
Recall@5 is the share of labeled evidence found in the first five results.
First counts inspections to reach a useful passage, charging 11 for a miss in the first ten. Lower is better.
All three orders see the same candidates. The interval uses {study['paired_resamples']:,} paired family resamples.</div>
</div></fieldset></section>
<section class="grid">
<article class="card"><span class="k">02 / Interpretation</span><h2>Why the trained model stays optional</h2>
<p>The promotion rule required PICO to gain at least 0.03 nDCG@10 over the strongest simple order
with a positive lower confidence bound on each required panel, as well as the engineering checks.
It trailed deterministic Cortex on both public panels.</p></article>
<article class="card"><span class="k">Source scope</span><h2>One dataset, two public panels</h2>
<p>Public panels use held-out SQuAD 1.1 questions about Wikipedia passages. Fictional reports use
original survey examples. The study measured simulated inspections and passage retrieval.
It cannot establish human reading speed or truth.</p></article>
</section>
{secondary(data)}
{inspection_brief.section()}
</main><footer>
<span class="k">Study 1 and follow-ups · Results frozen before display</span>
<p>OctoBrowse 4.1 local candidate. SQuAD v1.1 by Rajpurkar and colleagues, 2016, CC BY-SA 4.0.
The source archive includes credits, measures and limitations in docs/cortex.
Recreate this page with <code>python -m research.cortex.brief --check</code>.
The controls work without scripts, storage or network access.</p>
<p>Input lock <code>{study["lock"]}</code></p>
</footer></body></html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, default=OUTPUT, help="New destination file.")
    group.add_argument("--check", action="store_true", help="Check the archived page in place without modifying it.")
    options = parser.parse_args()
    page = render()
    if options.check:
        if OUTPUT.read_text(encoding="utf-8") != page:
            raise SystemExit("The results page does not match the frozen study.")
        print("All four original panels, eight contrasts and six additional inspection views match the records.")
    else:
        with options.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(page)
