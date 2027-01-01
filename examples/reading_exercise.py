"""Render a script-free Reading Plan exercise from the original six Ridge Line saves."""

from __future__ import annotations

import argparse
import itertools
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse import ridge_lesson as ridge  # noqa: E402
from octobrowse.reading_plan import plan  # noqa: E402
from octobrowse.revision_map import scan  # noqa: E402
from octobrowse.ridge_article import illustration  # noqa: E402

EXERCISE = ROOT / "docs/maps/STOPS.html"
# Only this authored fixture can be rendered. Each row is one check that
# the two endpoints do not already cover. Equal windows share a row.
LABELS = {
    (2, 3): ("Two ticket notices", "The print room repeats the ticket line."),
    (4, 5): ("Back to one notice", "The extra line disappears before returning in guide 6."),
    (3, 4): ("Carriage in the workshop", "The Sunday service notice is missing."),
    (2, 4): ("Lantern exhibition", "The exhibition is absent at both ends."),
    (4, 4): ("Flags before the clock", "The last guide before the change in order."),
    (5, 5): ("Clock before the flags", "The first guide after the change in order."),
}
SCOPES = {
    "all": ("All changes", (), "Cover all nine changed paragraphs",
            "Some passages change only once. The first and last guides cover those. "
            "The two sides of the exhibition swap require 4 and 5. The double ticket still needs 2 or 3."),
    "glass": ("Carriage", (ridge.GLASS,), "When did Sunday service disappear?",
              "The service appears in the first and last guides. Either 3 or 4 shows its absence. "
              "You need a guide from that stretch even though both endpoints agree."),
    "ticket": ("Ticket", (ridge.FOLD,), "How often was the ticket line printed?",
               "The counts run 1, 2, 2, 1, 1, 2. Read one guide from each uninterrupted stretch. "
               "Seeing both counts at the endpoints still misses two stretches in the middle."),
    "order": ("Flags & clock", (ridge.TURN, ridge.VAULT), "Where did the exhibits trade places?",
              "Both paragraphs appear once in every guide. Guides 4 and 5 are the adjacent pair "
              "that pinpoints the reversal. A more distant comparison cannot locate it exactly."),
}
MIDDLE = (2, 3, 4, 5)
ROUTES = tuple((1, *(n for n in MIDDLE if mask & (1 << (n - 2))), 6) for mask in range(16))


@dataclass(frozen=True)
class Challenge:
    name: str
    tests: tuple[tuple[int, int], ...]
    suggested: tuple[int, ...]

    def missed(self, route):
        return tuple((a, b) for a, b in self.tests if not any(a <= n <= b for n in route))

    def shortest(self):
        good = sorted((r for r in ROUTES if not self.missed(r)), key=lambda r: (len(r), r))
        return [r for r in good if len(r) == len(good[0])]

    def advice(self, route):
        """Make a single edit the reader can try. Never choose an edition for them."""
        if missing := self.missed(route):
            start, end = missing[0]
            where = f"guide {start}" if start == end else f"one guide from {start} to {end}"
            return f"Try {where} for “{LABELS[start, end][0]}”."
        shorter = [n for n in route[1:-1] if not self.missed(tuple(v for v in route if v != n))]
        if shorter:
            return f"Try dropping guide {shorter[0]}. Its checks are covered by other stops."
        if route in self.shortest():
            return "Compare your stops with the plans below."
        return "Swap guides to combine more checks at one stop."


def challenges() -> tuple[Challenge, ...]:
    """Derive the interior count runs and order witnesses directly from the printed chapters."""
    copies = ridge.guides()
    chart = scan(copies)
    words = [tuple(page.page.text.split("\n\n")) for page in copies]
    result = []
    for key, (_, focus, _, _) in SCOPES.items():
        rows = (tuple(i for i, track in enumerate(chart.tracks) if track.text in focus)
                if focus else chart.select("changed"))
        assert len(rows) == (len(focus) or 9)
        required = set()
        for row in rows:
            text = chart.tracks[row].text
            start = 1
            for _, run in itertools.groupby(edition.count(text) for edition in words):
                end = start + sum(1 for _ in run) - 1
                if start > 1 and end < 6:
                    required.add((start, end))
                start = end + 1
            for i, (first, last) in enumerate(itertools.pairwise(words), 1):
                if first.count(text) != 1 or last.count(text) != 1:
                    continue
                for other in set(first) & set(last):
                    if first.count(other) != 1 or last.count(other) != 1:
                        continue
                    if (first.index(other) < first.index(text)) != (last.index(other) < last.index(text)):
                        required.update((n, n) for n in (i, i + 1) if n in MIDDLE)
        assert required and required <= LABELS.keys()
        choices = plan(chart, rows)
        challenge = Challenge(key, tuple(t for t in LABELS if t in required), tuple(n + 1 for n in choices.stops))
        assert challenge.suggested in challenge.shortest()
        assert len(challenge.shortest()) == {"all": 2, "glass": 2, "ticket": 4, "order": 1}[key]
        for i in range(len(choices.stops)):
            alternatives = {r[i] for r in challenge.shortest() if r[:i] == challenge.suggested[:i]
                            and r[i+1:] == challenge.suggested[i+1:]}
            assert {n + 1 for n in choices.options(i)} == alternatives
        result.append(challenge)
    assert set(result[0].tests) == LABELS.keys()
    return tuple(result)


STYLE = """
*{box-sizing:border-box}
:root{color-scheme:light dark;--paper:#fffdf7;--sheet:#f2efe6;--ink:#143e3c;--muted:#486562;--line:#bbcdc3;
 --wash:#e5eee8;--green:#116450;--on:#fff;--orange:#a43d16;--tan:#f8e8d8;--focus:#175dbe}
body{margin:0;color:var(--ink);background:var(--sheet);font:16px/1.45 "Segoe UI",sans-serif}
main{--side:clamp(1rem,3vw,2.2rem);max-width:1060px;margin:0 auto;padding:25px 26px 44px}
header{border-radius:18px 18px 0 0;background:#123d3b;color:#fffae9;display:grid;align-items:center;
 grid-template-columns:1fr 32%;gap:24px;padding:23px var(--side)}
header svg{width:100%;display:block;border-radius:80px 80px 9px 9px;background:#ffdf9f;
 --sun:#fff6cf;--range:#d4a968;--ridge:#739787;--forest:#235952;--base:#0a302d;--ink:#091e23;--car:#ee5926}
h1,h2,h3,p,fieldset{margin:0}
.stamp,legend,.status,.caption{font-weight:700;font-size:.74rem;text-transform:uppercase;letter-spacing:.12em}
.stamp{color:#ffdd97;letter-spacing:.14em}
h1{font:600 clamp(1.9rem,3.4vw,2.79rem)/1.1 Georgia,serif;margin:.22em 0;letter-spacing:-.027em}
.intro{max-width:57ch;color:#e1ece4}
.board{background:var(--paper);padding:20px var(--side) 24px;border-radius:0 0 18px 18px}
fieldset{border:0;padding:0;min-width:0}
legend{padding:0;color:var(--muted);margin:0 0 6px}
.topics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}
label{position:relative;cursor:pointer;display:block}
input{opacity:0;position:absolute;left:50%;top:50%;width:1px;height:1px;margin:0}
input:focus-visible+span,summary:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.topics span{display:grid;place-content:center;border:1px solid var(--line);border-radius:9px;
 height:100%;padding:9px 5px;text-align:center;font-weight:600;font-size:.93rem}
label:hover span{border-color:var(--green);box-shadow:inset 0 0 0 1px var(--green)}
input:checked+span{background:var(--green);color:var(--on);border-color:var(--green)}
.pick{margin-top:19px}
.rail{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;position:relative}
.rail::before{content:"";position:absolute;top:35%;left:3%;right:3%;height:4px;border-block:2px solid var(--line)}
.rail span{display:block;position:relative;background:var(--paper);border-radius:10px;
 text-align:center;padding:7px 0;line-height:1.12;border:1px solid var(--line)}
.rail b{font:600 1.65rem/1.1 Georgia,serif}
.rail small{font-weight:600;font-size:.78rem;line-height:1.5;display:block}
span.fixed{color:var(--ink);background:var(--wash);border:1px dashed var(--muted)}
.rail .included,input:checked+span .skipped{display:none}
input:checked+span .included{display:block}
.panel,.answer,.found,.hint{display:none}
.panel{margin-top:24px;border-top:1px dashed var(--line);padding-top:21px}
h2{font:600 1.48rem/1.12 Georgia,serif;letter-spacing:-.012em}
.answer{margin:13px 0 10px;background:var(--tan);color:var(--orange);border-radius:11px;padding:12px 18px;
 grid-template-columns:minmax(0,1fr) auto;gap:4px 15px;align-items:center}
.answer.done{background:var(--wash);color:var(--green)}
.answer strong{font-size:1.08rem}
.meter{height:7px;display:flex;align-self:center;gap:3px;min-width:150px}
.meter b{background:var(--paper);box-shadow:inset 0 0 0 1px currentColor;flex:1;border-radius:2px}
.meter b.lit{background:currentColor}
.caption{letter-spacing:.04em;font-size:.75rem;text-align:right}
.answer p{font-size:.93rem;color:var(--ink)}
.legend,.explain p,footer{font-size:.9rem;color:var(--muted)}
.legend{margin:12px 0 6px}
.hint{margin-top:0;font-size:.91rem}
.hint p{margin:6px 0;color:var(--muted);font-size:.94rem}
.challenge{display:grid;align-items:center;gap:14px;grid-template-columns:minmax(0,1fr) 13.6rem 5rem;
 border-bottom:1px solid var(--line);padding:10px 0;break-inside:avoid}
h3{font-weight:650;font-size:1rem}
.challenge p{font-size:.9rem;color:var(--muted)}
.stops{display:grid;grid-template-columns:repeat(4,1fr);gap:5px;font-variant-numeric:tabular-nums}
.stops b,.stops i{font-size:1rem;font-weight:650;text-align:center;font-style:normal;
 color:var(--green);padding:4px 0;border-radius:8px}
.stops b{display:block;box-shadow:inset 0 0 0 1px var(--green)}
.stops label:hover b{outline:2px solid var(--green);outline-offset:1px}
.stops i{color:var(--line)}
.status{font-size:.69rem;letter-spacing:.06em;text-align:right}
.found{color:var(--green)}
.missing{color:var(--orange)}
details{margin-top:16px}
summary{font-weight:650;cursor:pointer;color:var(--green)}
.explain p{margin:8px 0 0;max-width:80ch}
ol.routes{list-style:none;margin:12px 0;padding:0}
.routes li{display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin-bottom:6px}
.routes span{font-weight:700;letter-spacing:.08em;font-variant-numeric:tabular-nums}
.routes small{color:var(--muted);font-weight:600}
footer{padding:15px 3px}
@supports selector(:has(input:checked)){
 .fallback{display:none}
 SELECTORS
}
@supports not selector(:has(input:checked)){
 fieldset{display:none}
 .panel:first-child{display:block}
}
@media(prefers-color-scheme:dark){
 :root{--sheet:#0d2121;--paper:#152e2f;--ink:#faf4df;--muted:#bad4cd;--line:#43605d;
 --wash:#203f3c;--green:#99e7cc;--on:#102827;--orange:#ffc190;--tan:#44342c;--focus:#ffdb86}
}
@media(max-width:800px){
 main{padding:14px}
 header{grid-template-columns:1fr 28%;gap:12px}
 .challenge{grid-template-columns:minmax(0,1fr) 10rem 4.7rem;gap:10px}
 .intro{font-size:.95rem}
}
@media(max-width:660px){
 main{padding:10px;--side:16px}
 header{display:block;padding:18px var(--side)}
 header svg{display:none}
 .stamp,legend{font-size:.66rem}
 .topics{grid-template-columns:1fr 1fr}
 .rail{gap:5px}
 .rail b{font-size:1.35rem}
 .rail small{font-size:.72rem}
 .answer{grid-template-columns:1fr;padding:12px;gap:6px}
 .answer .meter{grid-row:4}
 .caption{text-align:left}
 .challenge{grid-template-columns:1fr auto;gap:8px}
 .challenge div:first-child{grid-column:1/-1}
 .stops{max-width:210px}
 .panel{margin-top:18px;padding-top:17px}
 .routes li{gap:5px 12px}
}
@media(forced-colors:active){
 input:checked+span{outline:3px solid Highlight;outline-offset:-4px}
 .stops b{outline:1px solid}
}
@media print{
 :root{color-scheme:light;--sheet:white;--paper:white;--ink:#111;--muted:#222;--line:#777;
 --wash:#ddd;--green:#111;--on:white;--orange:#111;--tan:white}
 main{padding:0}
 header,header *{background:none;color:#111;padding:0}
 header{display:block}
 fieldset,details,header svg,.intro,.stamp,footer,.meter{display:none}
 .board{padding:0}
 .panel{border:0}
 .answer{border:1px solid;display:none}
 .answer .caption{display:block}
 .hint{display:none!important}
 .stops b{border:1px solid;color:#111!important;background:none!important}
 .tap{display:none}
 .challenge{padding:6px 0}
}
"""


def switches():
    yield from (f"main:has(#{k}:checked) .panel.{k}{{display:block}}" for k in SCOPES)
    for mask, route in enumerate(ROUTES):
        rule = "".join(f":has(#s{n}:checked)" if n in route else f":not(:has(#s{n}:checked))" for n in MIDDLE)
        yield f"main{rule} .answer.route{mask}{{display:grid}}main{rule} .hint.route{mask}{{display:block}}"
    for n in MIDDLE:
        scope = f"main:has(#s{n}:checked)"
        yield f"{scope} .stop{n}{{background:var(--green);color:var(--on);text-decoration:underline}}"
        yield f"{scope} .uses{n} .found{{display:block}}"
        yield f"{scope} .uses{n} .missing{{display:none}}"


def question(key, title):
    checked = " checked" if key == "all" else ""
    return (f'<label><input type="radio" name="focus" id="{key}"{checked}>'
            f'<span>{escape(title)}</span></label>')


def station(n):
    if n in (1, 6):
        return f'<span class="fixed"><b>{n}</b><small>Fixed</small></span>'
    return (f'<label><input type="checkbox" id="s{n}" aria-label="Read guide {n}">'
            f'<span><b>{n}</b><small class="skipped">Add</small><small class="included">In</small></span></label>')


def score(challenge, mask, route):
    missing = len(challenge.missed(route))
    total = len(challenge.tests)
    covered = total - missing
    if missing:
        headline = f"{missing} more check{'s' if missing > 1 else ''} to cover"
    elif len(route) == len(challenge.suggested):
        headline = "You found a shortest route"
    else:
        headline = "All checks covered. Can you use fewer stops?"
    bars = "".join('<b class="lit"></b>' if i < covered else "<b></b>" for i in range(total))
    hint = escape(challenge.advice(route))
    caption = f"{len(route)} guides · {covered} of {total} covered"
    note = f"Your stops · {' → '.join(map(str, route))}"
    return f"""<section class="answer route{mask}{'' if missing else ' done'}" data-mask="{mask}">
<strong>{headline}</strong><span class="caption">{caption}</span>
<p>{note}</p><span class="meter" aria-hidden="true">{bars}</span></section>
<details class="hint route{mask}"><summary>Give me one clue</summary><p>{hint}</p></details>"""


def check_row(pair):
    a, b = pair
    row = range(a, b + 1)
    label, note = LABELS[pair]
    tags = " ".join(f"uses{n}" for n in row)
    cells = "".join(
        f'<label for="s{n}" title="Toggle guide {n} across all checks"><b class="stop{n}">{n}</b></label>'
        if n in row else '<i aria-hidden="true">·</i>' for n in MIDDLE
    )
    return f"""<div class="challenge {tags}">
<div><h3>{escape(label)}</h3><p>{escape(note)}</p></div>
<div class="stops">{cells}</div><div class="status"><span class="found">Covered</span>
<span class="missing">Missing</span></div></div>"""


def solutions(challenge):
    for route in challenge.shortest():
        note = "Desktop suggestion" if route == challenge.suggested else "Another shortest plan"
        yield f'<li><span>{" › ".join(map(str, route))}</span><small>{note}</small></li>'


def panel(challenge):
    key = challenge.name
    _, _, heading, answer = SCOPES[key]
    scores = "\n".join(score(challenge, i, route) for i, route in enumerate(ROUTES))
    tests = "\n".join(check_row(t) for t in challenge.tests)
    return f"""<article class="panel {key}" id="task-{key}">
<h2>{escape(heading)}</h2>
<div class="summary" aria-live="polite" aria-atomic="true">{scores}</div>
<p class="legend">Each row needs one of the guides shown. An underlined number is in your plan.
<span class="tap">Select any number to update all rows.</span></p>
{tests}
<details class="explain"><summary>See the shortest plans</summary>
<ol class="routes">{"".join(solutions(challenge))}</ol><p>{escape(answer)}</p></details>
</article>"""


def guide() -> str:
    if not __debug__:
        raise ValueError("Rebuild with Python checks enabled.")
    topics = "".join(question(key, parts[0]) for key, parts in SCOPES.items())
    prompt = "Pick your stops · Select again to remove"
    route = "".join(station(n) for n in range(1, 7))
    panels = "\n".join(panel(challenge) for challenge in challenges())
    style = STYLE.replace("SELECTORS", "\n".join(switches()))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<title>Ridge Line · Reading plan exercise · OctoBrowse 4.5</title>
<style>{style}</style></head>
<body><main>
<header><div><div class="stamp">Ridge Line &nbsp; / &nbsp; Reading plan</div>
<h1>Which guides can you skip?</h1>
<p class="intro">Six editions of one railway guide. Read as few as possible while covering each change.
The first and last stops are fixed.</p></div>{illustration()}</header>
<div class="board">
<fieldset><legend>Choose a question</legend><div class="topics">{topics}</div></fieldset>
<fieldset class="pick"><legend>{prompt}</legend><div class="rail">{route}</div></fieldset>
<p class="fallback">For the interactive exercise, open this file in a browser with CSS :has support.
The solutions below also work on paper.</p>
<div class="panels">{panels}</div>
<details class="explain"><summary>How does this match OctoBrowse?</summary>
<p>In Revision Map choose <b>Try Ridge Line</b>, set the filter to <b>All changes</b> and
open <b>Reading plan</b>. For the carriage or ticket, select its sentence first, then use
<b>This paragraph only</b>. For the flags and clock choose <b>Order reversed</b>.</p>
<p>Read at least one guide from every uninterrupted run of the same paragraph count,
including zero. When two unique paragraphs switch places, read both adjacent guides.
The table combines checks needing the same stops and leaves out those already covered by the endpoints.</p>
<p>The plan covers these particular checks. Other wording, illustrations and unsaved changes can still be missed.</p>
</details></div>
<footer>OctoBrowse 4.5 · Fictional exercise · Use Tab to move, arrow keys to change question and Space
to toggle a stop. Printing keeps the current plan.</footer>
</main></body></html>
"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    target = cli.add_mutually_exclusive_group(required=True)
    target.add_argument("--check", action="store_true", help="Check the included HTML against the six saves.")
    target.add_argument("--output", type=Path, help="Write to a new local HTML file.")
    args = cli.parse_args()
    html = guide().encode("utf-8")
    if args.check:
        if EXERCISE.resolve(strict=True) != EXERCISE or EXERCISE.read_bytes() != html:
            raise ValueError("The included exercise differs from its source.")
    else:
        if args.output.absolute() != args.output.resolve() or args.output.suffix.lower() != ".html":
            cli.error("Choose a new local .html file.")
        with args.output.open("xb") as stream:
            stream.write(html)
    print("Four questions, 64 plans and nine shortest solutions verified.")


if __name__ == "__main__":
    main()
