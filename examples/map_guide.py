"""Offline, keyboard-friendly field exercise built from the same six saves as the desktop lesson."""

from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from octobrowse.revision_map import RevisionMap, Track, scan  # noqa: E402
from octobrowse.revision_report import Report  # noqa: E402
from octobrowse.ridge_article import illustration  # noqa: E402
from octobrowse.ridge_lesson import FOLD, GLASS, TEMPORARY, TURN, VAULT, chapters, guides  # noqa: E402

CLUES = (
    ("Carriage", GLASS, "When did the glass carriage return?",
     "The first and last guides say the same thing. Read editions 3 and 4 to find the workshop notice."),
    ("Lanterns", TEMPORARY, "What did both ends leave out?",
     "An exhibition appeared in edition 2 and was gone by edition 5. Try the “Only between” filter."),
    ("Tickets", FOLD, "Which editions print this line twice?",
     "Look under both Field notes and The print room. An identical sentence can have two different locations."),
    ("Order", TURN, "Which exhibit comes first?",
     "The flags and clock each appear once per guide. Read editions 4 and 5 to see their order reverse."),
)

STYLE = """
*{box-sizing:border-box}
:root{color-scheme:light dark;--paper:#fbf7eb;--ink:#133630;--muted:#49635d;--panel:#fffcf5;
 --accent:#a63819;--line:#b5c6ba;--tag:#dfece3;--mark:#ffe4a5;--on:#fffcf5;--button:#15564b;
 --sky:#f2d493;--sun:#fff6cf;--range:#ccb274;--ridge:#739787;--forest:#235952;--base:#113c38;--car:#c64223}
body{margin:0;background:var(--paper);color:var(--ink);font:1rem/1.53 'Segoe UI',sans-serif}
main{width:min(74rem,93%);margin:auto;padding-block:1.25rem 3rem}
small,.tag,footer,legend,.mast{font-weight:700;font-size:.74rem;text-transform:uppercase;letter-spacing:.13em}
.mast{display:flex;justify-content:space-between;flex-wrap:wrap;gap:.2rem;color:var(--muted)}
header{display:grid;grid-template-columns:5fr 6fr;align-items:center;background:var(--sky);color:#153733;
 margin:1rem 0 1.55rem;border-radius:1.1rem;overflow:hidden}
header div{padding:clamp(1rem,3vw,2.8rem);padding-right:0}
header p{font-weight:500;line-height:1.4;max-width:26rem}
svg{width:100%;height:auto;display:block;align-self:end}
h1,h2,h3{font-family:Georgia,serif;line-height:1.12;font-weight:normal;letter-spacing:-.04em;margin:.3rem 0 .65rem}
h1{font-size:clamp(3.3rem,7.1vw,6.35rem);line-height:.95}
h2{font-size:clamp(1.7rem,2.9vw,2.6rem)}
h3{font-size:1.53rem}
p{margin:.54rem 0}
fieldset{margin:0;min-width:0;padding:0;border:none}
legend,.tag{color:var(--accent);padding:0}
legend{margin-bottom:.6rem}
.board{display:grid;grid-template-columns:1fr 1fr;gap:clamp(1.2rem,3.1vw,3.1rem)}
.board>*{min-width:0}
.pick,.rail{display:grid;gap:6px;margin-bottom:1.4rem}
.pick{grid-template-columns:repeat(4,1fr)}
.rail{grid-template-columns:repeat(6,1fr)}
label{position:relative;cursor:pointer;min-width:0;text-align:center}
input{width:100%;height:100%;opacity:0;position:absolute;inset:0;margin:0;cursor:pointer}
label span{height:100%;min-height:2.8rem;font-size:.93rem;font-weight:600;display:grid;align-items:center;
 border:1px solid var(--line);border-radius:.55rem;padding:.44rem .2rem}
input:hover+span{border-color:var(--accent)}
input:checked+span{color:var(--on);background:var(--button);border-color:var(--button);
 box-shadow:inset 0 -4px 0 var(--sun)}
input:focus-visible+span,summary:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
b{font-variant-numeric:tabular-nums}
.rail span{gap:.12rem;line-height:1.3}
.rail b{font-size:1.26rem}
.clue{margin-bottom:1.4rem}
.clue p,.note,footer{color:var(--muted)}
blockquote{margin:.94rem 0 0;border-left:3px solid var(--accent);padding:.65rem .85rem;
 background:var(--tag);font:1.1rem/1.42 Georgia,serif}
article{padding:clamp(1rem,2.3vw,2rem);background:var(--panel);border:1px solid var(--line);border-radius:1rem}
.where{margin:1.3rem 0 0;font-weight:600}
article section{padding:.7rem 0;border-bottom:1px solid var(--line)}
article section:last-child{border:none;padding-bottom:0}
article p{position:relative;padding-left:2.2rem}
article small{position:absolute;left:0;top:.2em;color:var(--muted)}
mark{background:none;color:inherit}
details{margin-top:1.4rem;border-block:1px solid var(--line);padding:.75rem 0}
summary{font-weight:650;cursor:pointer}
li+li{margin-top:.55rem}
footer{margin-top:1.5rem}
@media(prefers-color-scheme:dark){
 :root{--ink:#f4efdf;--paper:#11262a;--panel:#193538;--line:#4b6d6e;--tag:#24484a;
       --muted:#b6cdc4;--accent:#ffb68e;--button:#8bd8c7;--on:#0b272c}}
@media(max-width:54rem){
 .board{grid-template-columns:1fr}
 header{grid-template-columns:1fr 1fr}
 header div{padding-right:1rem}
 header p{margin-bottom:0}
 article{padding-inline:4vw}}
@media(max-width:40rem){
 header{grid-template-columns:1fr}
 header div{padding-bottom:0}
 .mast,small,legend,.tag,footer{font-size:.7rem}
 .rail{gap:3px}.rail b{font-size:1rem}
 .pick{grid-template-columns:repeat(2,1fr)}}
@media print{
 :root{color-scheme:light;--ink:#111;--muted:#222;--accent:#111;--panel:white;--paper:white}
 main{width:100%;padding:0}header{display:block;margin:0}header div{padding:.5rem 0}h1{font-size:2rem}
 svg,details,footer,.note{display:none}input:checked+span{color:black;outline:2px solid black}
 .board{display:block}article{padding:.6rem 1rem;margin-top:1rem}section{break-inside:avoid}}
"""


def ticks(track: Track, rows: dict[str, Track], i: int) -> tuple[str, str]:
    places = track.in_version(i)
    if track.text == TURN:
        a, b = places[0].paragraph, rows[VAULT].in_version(i)[0].paragraph
        return ("AB" if a < b else "BA"), f"Flags A at ¶{a}  ·  Clock B at ¶{b}"
    if not places:
        return "0", "No copy of that paragraph in this save"
    where = " and ".join(f"¶{p.paragraph}" for p in places)
    return str(len(places)), f"Found at {where}"


def gallery(data: RevisionMap) -> str:
    rows = {row.text: row for row in data.tracks}
    sets = {q: (f"t{k}") for k, (_, q, _, _) in enumerate(CLUES)}
    sets[VAULT] = sets[TURN]
    choices, panels, rail, pages, css = [], [], [], [], []
    for k, (title, text, question, hint) in enumerate(CLUES):
        choice = f"t{k}"
        selected = " checked" if k == 0 else ""
        choices.append(f'<label><input type="radio" name="clue" id="{choice}"{selected}>'
                       f'<span>{title}</span></label>')
        lead = f"main:has(#{choice}:checked) "
        css.append(f"{lead}.{choice}{{display:block}}")
        css.append(lead + "mark." + choice + "{display:inline;color:#17302b;background:var(--mark)}")
        quote = f"A · {text}<br>B · {VAULT}" if text == TURN else escape(text)
        panels.append(f'<div class="clue {choice}"><h2>{question}</h2><p>{hint}</p>'
                      f'<blockquote>{quote}</blockquote></div>')

    for i, version in enumerate(data.versions):
        n = i + 1
        selected = " checked" if n == 3 else ""
        css.append(f"main:has(#v{n}:checked) .v{n}{{display:block}}")
        values, where = [], []
        for _, text, _, _ in CLUES:
            value, description = ticks(rows[text], rows, i)
            values.append(f'<b class="{sets[text]}">{value}</b>')
            where.append(f'<p class="where {sets[text]}">{description}</p>')
        rail.append(f'<label><input type="radio" name="edition" id="v{n}"{selected}>'
                    f'<span>v{n}{"".join(values)}</span></label>')
        sections = []
        p = 0
        for heading, lines in chapters(n):
            p += 1  # Headings are paragraphs in a plain Saved Pages copy.
            parts = [f"<section><h3>{escape(heading)}</h3>"]
            for raw in lines:
                p += 1
                text = escape(raw)
                if raw in sets:
                    text = f'<mark class="{sets[raw]}">{text}</mark>'
                parts.append(f"<p><small>¶{p}</small>{text}</p>")
            sections.append("".join(parts) + "</section>")
        if p != version.edition.counts[0]:
            raise ValueError("The walkthrough no longer matches the saved paragraphs.")
        pages.append(f'<article class="v{n}"><div class="tag">Guide {n} of 6 · Saved text</div>'
                     f'{"".join(where)}{"".join(sections)}</article>')

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<title>Ridge Line · Six guides, four clues · OctoBrowse</title>
<style>{STYLE}
@supports selector(main:has(input:checked)){{
.clue,.where,.rail b,article{{display:none}}
{chr(10).join(css)}
}}
</style></head><body><main>
<div class="mast"><span>OctoBrowse / Field notes</span><span>Offline exercise · 01</span></div>
<header><div><small>Museum railway</small><h1>Ridge Line</h1>
<p>Six editions of one fictional guide. What changed between the first and last?</p></div>
{illustration()}</header>
<div class="board"><div>
<fieldset><legend>01 &nbsp; Pick a clue</legend><div class="pick">{"".join(choices)}</div></fieldset>
<div aria-live="polite">{"".join(panels)}</div>
<fieldset><legend>02 &nbsp; Inspect an edition</legend><div class="rail">{"".join(rail)}</div></fieldset>
<p class="note">The strip counts exact copies of the selected paragraph. For Order it shows which
exhibit comes first. Use Tab and the arrow keys to explore.</p>
<details><summary>Try it in OctoBrowse</summary><ol>
<li>Launch <b>try_map.cmd</b> or run <b>python main.py --map-demo</b> from the source folder.</li>
<li>Press <b>Next stop</b> to compare the two panes. Look for the longer map room description.</li>
<li>Choose <b>Explore six saves</b>. Search for <b>glass carriage</b> and inspect the returned paragraph.</li>
<li>Choose the order filter and inspect the flags. Compare editions 4 and 5. Check the exact lines in
each copy before drawing a conclusion.</li></ol></details>
</div><div aria-live="polite">{"".join(pages)}</div></div>
<footer>Fictional guides · Save order only · Paragraph numbers include headings</footer>
</main></body></html>
"""


def fixtures() -> dict[str, str]:
    data = scan(guides())
    index = next(i for i, t in enumerate(data.tracks) if t.text == TURN)
    turn = data.tracks[index].turns[0]
    if (turn.before, turn.after, data.tracks[turn.witness].text) != (3, 4, VAULT):
        raise ValueError("Unexpected order comparison.")
    reversal = Report(data, index, turn, identify=True, example=True)
    count = Report(data, data.select("returned", GLASS)[0], example=True)
    return {"RIDGE.html": gallery(data), "ORDER.html": reversal.html(), "RETURN.html": count.html()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Compare the included pages byte for byte.")
    mode.add_argument("--output", type=Path, help="Write three HTML files to a new folder.")
    args = parser.parse_args()
    pages = fixtures()
    if args.output:
        args.output.mkdir(exist_ok=False)
    for name, page in pages.items():
        path = (args.output or ROOT / "docs/maps") / name
        if args.output:
            with path.open("xb") as stream:
                stream.write(page.encode())
        elif path.read_bytes() != page.encode():
            raise SystemExit(f"{name} differs from the current example.")
        print(name, len(page.encode()), "bytes")


if __name__ == "__main__":
    main()
