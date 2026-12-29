"""Script-free controls for the two public inspection follow-ups in the local report."""

from __future__ import annotations

import json

from .inspection_audit import validate
from .reprints import PROOF
from .two_scores import POLICIES

PANELS = {"confirmation": "Confirmation", "first": "First panel"}
CONDITIONS = {"twice": "With reprints", "once": "Single copies", "without_b": "Remove B"}
NAMES = {
    "original": "Original", "rank": "Cortex rank", "coverage": "Coverage first", "distinct": "Distinct rank",
    "a_first": "A before B", "alternating": "Alternate", "two_questions": "Two questions",
}
STYLE = """
.chase{display:none;grid-template-columns:minmax(0,1.8fr) minmax(260px,1fr);gap:24px;padding:22px 25px}
.chase .summary{border-left:1px solid var(--line);padding-left:22px}
.chase .summary p{margin-top:9px;font-size:15px}
.chase .summary strong{color:var(--sea);font-size:30px;display:block;line-height:1.2}
.chase .summary small{font-weight:400;color:var(--muted);font-size:16px}
.chase .summary strong.warn{color:var(--clay)}
.chase table{margin-top:12px}.chase th{position:static;letter-spacing:.025em}
.chase .bar{width:41%;vertical-align:middle}.chase .track{display:block;height:10px}
.chase .separate td{border-top:2px solid #adbec3}.chase .separate~tr .track b,.chase .separate .track b{
background:var(--sky)}
.chase tr:last-child td{font-weight:600;color:var(--sea)}
.chase tr:last-child .track b{background:var(--sea)}
.chase .foot{margin-top:12px}
@media(max-width:920px){.chase{grid-template-columns:1fr;gap:16px}
.chase .summary{padding:16px 0 0;border:0;border-top:1px solid var(--line)}}
@media(max-width:580px){.chase{padding:14px}.chase .bar{display:none}
.chase th{font-size:10px;letter-spacing:0}#inspect .pairchoice .controls{flex-wrap:wrap}
#inspect .pairchoice label{display:grid;align-items:center}}
@media print{.chase{display:block!important;break-inside:avoid}
.chase .summary{border:0;padding:10px 0 0}}
"""


def rules() -> str:
    styles = [STYLE]
    for panel in PANELS:
        for key in CONDITIONS:
            styles.append(f"#i-{panel}:checked~#i-{key}:checked~.study .{panel}.{key}{{display:grid}}")
    for item in (*PANELS, *CONDITIONS):
        label = f'~* label[for="i-{item}"]'
        styles.append(f"#i-{item}:checked{label}" + "{background:#103951;border-color:#103951;color:white}")
        styles.append(f"#i-{item}:focus-visible{label}" + "{outline:3px solid #c67622;outline-offset:2px}")
    return "\n".join(styles)


def read(name: str) -> dict:
    return json.loads((PROOF / (name + ".json")).read_bytes())


def inspection(data: dict, name: str, key: str) -> str:
    panel = data["panels"][name]
    total = panel["cases"]
    sample = panel[key]
    missing = key == "without_b"
    label = "A found" if missing else "Both found"
    variable = "a_hits" if missing else "both"
    rows = []
    for method in POLICIES:
        outcome = sample["policies"][method]
        count = outcome[variable]
        css = ' class="separate"' if method == "a_first" else ""
        rows.append(f"""<tr{css}><td>{NAMES[method]}</td>
        <td class="bar"><span class="track" aria-hidden="true"><b style="width:{100*count/total:.3f}%"></b></span></td>
        <td>{count}</td><td>{outcome['steps']/total:.2f}</td></tr>""")
    a = sample["policies"]["two_questions"]
    if missing:
        side = f"""<span class="k">Missing article control</span>
        <strong class="warn">{sample['b_offers']} <small>/ {sample['accepted']} still offered B</small></strong>
        <p>Remove both copies of B’s article. The chart now counts how often each method found
        A’s paragraph. Two questions kept A in {a['a_hits']} cases.</p>
        <p>The second list can contain word matches from a different article. A suggestion does not
        establish that the requested answer is present.</p>"""
    else:
        change = sample["two_minus"]["distinct"]
        low, high = change["interval"]
        side = f"""<span class="k">Two questions vs Distinct rank</span>
        <strong>+{100*change['delta']:.1f} <small>percentage points</small></strong>
        <p>Paired 95% interval {100*low:+.1f} to {100*high:+.1f} points.
        Two questions found both locations by step two in {a['both_at_two']} cases.</p>
        <p>The joint support check declined {sample['joint_abstentions']} pairs. Separate checks
        suggested at least one match for each part in {sample['both_offer']} pairs. This uses
        two extra deterministic ranking passes.</p>"""
    return f"""<div class="chase {name} {key}"><div>
      <div class="heading"><h3>{CONDITIONS[key]} · {PANELS[name]}</h3>
      <p>{total} pairs · {sample['citations']//sample['accepted']} passages</p></div>
      <table><thead><tr><th>Method</th><th class="bar">0 to {total}</th>
      <th>{label}</th><th>Avg. steps</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
      <p class="foot">The first four methods use a joint search. The last three check A and B separately.
      Average steps include early stops and abstentions.</p></div>
      <div class="summary">{side}</div></div>"""


def section() -> str:
    validate(read)
    data = read("two-results")
    first = read("reprint-results")["panels"]["confirmation"]
    repeated = first["guarded"]["rates"]["twice"]
    inputs = "".join(f'<input class="rad" type="radio" id="i-{key}" name="{group}" '
                     f'aria-label="{label}"{" checked" if i == 0 else ""}>'
                     for group, options in (("inspection-panel", PANELS), ("copies", CONDITIONS))
                     for i, (key, label) in enumerate(options.items()))

    def tabs(options):
        return "".join(f'<label for="i-{key}">{label}</label>' for key, label in options.items())

    panels = "".join(inspection(data, name, key) for name in PANELS for key in CONDITIONS)
    return f"""
<section><fieldset id="inspect"><legend>Compare inspection strategies and article availability</legend>
{inputs}
<div class="toolbar"><div><span class="k">03 / Two follow-up studies</span>
<h2>Can four inspections find both passages?</h2></div><div class="controls">{tabs(PANELS)}</div></div>
<div class="study"><div class="pairchoice">
<h3>Change the sources</h3><div class="controls">{tabs(CONDITIONS)}</div></div>
{panels}
<div class="meta"><strong>How to read this.</strong> Each pair joins two public SQuAD questions
from different articles. A reprint counts once. Two questions alternates A and B, skipping wording
groups already seen. Remove B to test the risk of a match without its target.
These are constructed tasks. Each panel has 15 disjoint groups of four articles.
Intervals use 4,000 paired resamples of whole groups, without adjustment for multiple comparisons.
<details><summary>Why check the two questions separately?</summary>
<p>An earlier test used 256 different titles. In its confirmation panel with reprints,
Cortex rank found both locations in {repeated['rank']['joint_count']} of {first['cases']} pairs.
Distinct rank found {repeated['distinct']['joint_count']} and Coverage first found
{repeated['coverage']['joint_count']}. The joint support check declined {first['twice']['abstain']}
pairs. That motivated the separate check above on 120 fresh titles. Both follow-ups are
separate from the original model decision.</p></details></div></div></fieldset></section>"""
