"""Build the complete offline Table Lens workshop in a new folder. No dependencies beyond Python."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples import field_guide, harbor_workspace, history_page, table_history  # noqa: E402
from examples.backup_review import local  # noqa: E402
from examples.table_guide import HARBOR  # noqa: E402

LESSON = "HarborPost/Harbor-Post.html"
TASKS = (
    ("Delivery rates", "Town carried 90% of April’s mail. What if May had used that same mix?",
     ("37%", "93%", "55%"), 1, "Use May’s rates, 100% for Town and 30% for Island. Weight them 90 to 10.",
     "90 on time in Town and 3 on Island make 93 out of 100. The actual May mix gave 37 out of 100.",
     "Open Harbor Post · Delivery rates", LESSON),
    ("Pier log", "Only count the shifts listed in both months. How much does the April total change?",
     ("+100 g", "+200 g", "+400 g"), 0, "Include both North shifts and West. Leave out East and South.",
     "West adds 400 g, North at dawn loses 300 g and North at dusk stays at 800 g. Together they add 100 g.",
     "Open Harbor Post · Pier log", LESSON),
    ("Storm watch", "At what Town share would both shifts deliver the same fraction on time?",
     ("25%", "75%", "50%"), 2, "Morning always reaches 60%. Evening reaches 80% in Town and 40% on Island.",
     "Equal shares give the evening shift an average of 60%, exactly the morning rate.",
     "Open Harbor Post · Storm watch", LESSON),
    ("The two blue bags", "Which row key identifies every bag at the North and West piers across both logs?",
     ("Pier + shift", "Pier + shift + bag", "Shift + bag"), 1, "Look for two bags at the same pier on one shift.",
     "Keep all three labels. The eight bags that can be paired stay identifiable when the columns move.",
     "Inspect the two manifests", "HarborPost/OPEN-ME.html"),
    ("Between editions", "Which bag returned to its April weight in June after a change in May?",
     ("North · Dusk · Blue", "West · Dawn · Gold", "West · Dawn · Blue"), 0,
     "A reading in hours leaves a mass unresolved. Look for three comparable weights.",
     "800 g became 950 g and then 800 g. Comparing April with June alone would miss the change.",
     "Open the three-month report", "BetweenEditions/BETWEEN.html"),
)
STYLE = """
:root{color-scheme:light dark;--paper:#f8f5e9;--card:#fffffb;--ink:#103845;--muted:#3c5d65;--line:#b9cec8;
--accent:#056451;--mint:#d8f1e7;--warm:#973f20;--sand:#ffecd6;--button:#fff;--focus:#254acc}
@media(prefers-color-scheme:dark){
:root{--paper:#0f2129;--card:#192e36;--ink:#f5f3e9;--muted:#b9d3d1;--line:#395761;
--accent:#89e0cb;--mint:#16483e;--warm:#ffc289;--sand:#513729;--button:#0d2427;--focus:#a6c7ff}}
*{box-sizing:border-box}
body{margin:auto;max-width:1120px;color:var(--ink);background:var(--paper);font:16px/1.5 system-ui,sans-serif;
padding:clamp(16px,4vw,56px);overflow-wrap:anywhere}
a{color:var(--accent);font-weight:650;text-underline-offset:4px}
header,footer,nav{display:flex;align-items:center;gap:14px;justify-content:space-between;flex-wrap:wrap}
header{border-bottom:3px solid var(--ink);padding-bottom:11px;font-size:.87rem}
header b,.kicker{letter-spacing:.1em;font-weight:bold;text-transform:uppercase;font-size:.8rem}
.mast{display:grid;grid-template-columns:1.5fr 1fr;align-items:center;gap:18px;margin:34px 0 22px}
h1,h2,h3,p,fieldset,legend{padding:0;margin:0}h1,h2{font:bold 2.4rem/1.04 Georgia,serif;letter-spacing:-.038em}
h1{font-size:clamp(40px,6vw,72px);margin:.1em 0 .25em}.kicker{color:var(--warm)}
svg{width:100%}.lead{color:var(--muted);max-width:53ch;font-size:1.08rem}
nav{border-block:1px solid var(--line);justify-content:flex-start;gap:10px 22px;padding:14px 0;font-size:.95rem}
nav a:first-child{background:var(--accent);color:var(--button);text-decoration:none;border-radius:6px;padding:9px 16px}
code{overflow-wrap:anywhere;font-size:.92em;color:var(--ink)}
.desk{margin:30px 0 17px;display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.desk p{margin-top:.5em;max-width:62ch;color:var(--muted)}
.progress{display:flex;gap:6px;list-style:none;margin:0;padding:0}
.progress li{border:1px solid var(--line);border-radius:100%;width:34px;height:34px;line-height:31px;text-align:center;
font-weight:700;font-variant-numeric:tabular-nums;background:var(--card)}
.progress li::after{display:none;content:"✓";font-size:1rem}
fieldset{min-width:0;position:relative;padding:20px;margin:12px 0;
background:var(--card);border:1px solid var(--line);border-radius:12px;break-inside:avoid}
.card{display:grid;grid-template-columns:5fr 6fr;gap:clamp(18px,3.5vw,48px);align-items:start}
legend{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
h3{font-size:1.15rem;line-height:1.32;margin:6px 0 12px}fieldset a{font-size:.91rem}
.options{display:flex;flex-wrap:wrap;gap:8px}.options label{padding:7px 13px;cursor:pointer;font-weight:600;
border-radius:8px;border:1px solid var(--line);display:flex;align-items:center;gap:8px;min-height:42px}
input{margin:0;accent-color:var(--accent);width:16px;height:16px;flex:none}
label:has(:checked){border-color:var(--accent);background:var(--mint)}
fieldset:has(input.wrong:checked) label:has(:checked){border-color:var(--warm);background:var(--sand)}
:focus-visible,label:has(:focus-visible){outline:3px solid var(--focus);outline-offset:3px}
.feedback{margin-top:11px;color:var(--muted);font-size:.94rem}.hint,.answer{display:none}
fieldset:has(input:checked) .ready{display:none}
fieldset:has(.wrong:checked) .hint{display:block;color:var(--warm)}
fieldset:has(.right:checked) .answer{display:block;color:var(--accent)}
.finish{background:var(--mint);margin-top:16px;padding:12px 16px;border-radius:8px;display:none}
footer{margin-top:24px;border-top:2px solid var(--ink);padding-top:18px;font-size:.93rem}
footer p{max-width:68ch;color:var(--muted)}
@media(max-width:750px){.card{grid-template-columns:1fr}.mast{grid-template-columns:1fr}
.mast svg{width:min(300px,87%);justify-self:center;grid-row:1}.mast{margin-top:20px}
fieldset{padding:15px}.desk{margin-top:22px}h2{font-size:2rem}}
@media(forced-colors:active){label:has(:checked){outline:2px solid Highlight}}
@media print{body{font-size:10pt;color:black;background:white;padding:0}nav,.feedback,.progress,.finish,fieldset a,
footer a,svg{display:none!important}.mast,.card{display:block}.mast,.desk{margin:8px 0}
h1{font-size:24pt}h2{font-size:16pt}
h3{margin:2px 0 5px;font-size:11pt}fieldset{padding:8px;margin:6px 0}.options label{padding:2px 5px;min-height:0}
input{width:12px;height:12px}footer{margin-top:10px;padding-top:6px}.kicker,.lead,.desk p,footer p{color:black}}
"""


def front() -> bytes:
    cards, progress, rules = [], [], []
    for i, (title, question, labels, correct, hint, answer, follow, path) in enumerate(TASKS, 1):
        group = f"q{i}"
        options = []
        for j, name in enumerate(labels):
            kind = "right" if j == correct else "wrong"
            options.append(f'<label><input type="radio" name="{group}" class="{kind}">{escape(name)}</label>')
        progress.append(f'<li id="p{i}"><span>{i}</span></li>')
        selector = f"main:has(#{group} .right:checked) #p{i}"
        rules += [selector + "{background:var(--accent);color:var(--button)}",
                  selector + " span{display:none}", selector + "::after{display:inline}"]
        cards.append(f"""<fieldset id="{group}"><legend>{escape(title)}. {escape(question)}</legend>
<div class="card"><div><div class="kicker">{i:02d} &nbsp; / &nbsp; {escape(title)}</div>
<h3>{escape(question)}</h3><a href="{path}">{escape(follow)}</a></div>
<div><div class="options">{"".join(options)}</div><div class="feedback" role="status">
<div class="ready">Choose an answer to check your reasoning.</div>
<div class="hint"><b>Try again.</b> {escape(hint)}</div>
<div class="answer"><b>Correct.</b> {escape(answer)}</div></div></div></div></fieldset>""")
    # :has selectors cannot nest. Express the final conjunction as five sibling conditions on main.
    solved = "main" + "".join(f":has(#q{i} .right:checked)" for i in range(1, 6))
    rules.append(solved + " .finish{display:block}")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Five questions at the harbor · OctoBrowse</title><style>{STYLE}{"".join(rules)}</style></head>
<body><header><b>OctoBrowse 4.6 &nbsp; / &nbsp; Table Lens</b><a href="START.html">Earlier field guide</a></header>
<main><section class="mast"><div><div class="kicker">Harbor Post &nbsp; / &nbsp; Local workshop</div>
<h1>Five questions<br>at the harbor</h1>
<p class="lead">Both routes met their deadlines more often. The district fell behind.
Use three months of fictional dispatches to check the numbers and find the missing change.</p></div>{HARBOR}</section>
<nav aria-label="Workshop"><a href="{LESSON}">Open the dispatches →</a>
<a href="HarborPost/OPEN-ME.html">Two blue bags</a><a href="BetweenEditions/BETWEEN.html">Three months</a></nav>
<div class="desk"><div><h2>Check your findings</h2>
<p>Use Back to return from each exercise. Tab between questions and use the arrow keys to choose.
Print this page for a paper worksheet.</p></div>
<ol aria-hidden="true" class="progress">{"".join(progress)}</ol></div>
{"".join(cards)}
<div class="finish" role="status"><b>All five checked.</b> Try changing the order of the logs.
Which comparisons now lead to a different conclusion?</div></main>
<footer><p>The workshop works offline in a modern browser. To inspect the files in the desktop app,
choose Data → Table Lens → Open file. Try the CSV and TSV in <code>HarborPost</code> first.</p>
<a href="START.html">Browse 13 earlier examples</a></footer></body></html>
""".encode()


def material() -> dict[str, bytes]:
    data = {"OPEN.html": front(), "START.html": field_guide.guide(portable=True)}
    data.update({path.name: path.read_bytes() for path in field_guide.PAGES.values()})
    data.update({"HarborPost/" + name: raw for name, raw in harbor_workspace.material().items()})
    data["BetweenEditions/April.csv"] = harbor_workspace.APRIL
    data["BetweenEditions/May.tsv"] = harbor_workspace.MAY
    data["BetweenEditions/June.csv"] = table_history.JUNE.encode()
    data["BetweenEditions/BETWEEN.html"] = history_page.render(table_history.example(), details=True)
    return data


def prepare(folder: Path, *, create: bool) -> dict:
    dest = folder.absolute()
    if not local(dest) or dest.resolve() != dest or not dest.parent.is_dir():
        raise ValueError("Choose a local folder.")
    files = material()
    if create:
        dest.mkdir(exist_ok=False)
        for sub in ("HarborPost", "BetweenEditions"):
            (dest / sub).mkdir(exist_ok=False)
    if not dest.is_dir():
        raise ValueError("Missing workshop.")
    digest = hashlib.sha256()
    for name, raw in sorted(files.items()):
        path = dest / name
        if path.resolve() != path or not path.is_relative_to(dest):
            raise ValueError("Workshop path changed.")
        if create:
            with path.open("xb") as stream:
                stream.write(raw)
        if not path.is_file() or path.stat().st_size != len(raw) or path.read_bytes() != raw:
            raise ValueError("A workshop file differs.")
        digest.update(name.encode() + b"\0" + hashlib.sha256(raw.replace(b"\r\n", b"\n")).digest())
    return {"files": len(files), "tree_sha256_lf": digest.hexdigest()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", type=Path, help="New local folder. Open OPEN.html after creation.")
    group.add_argument("--verify", type=Path, help="Check the generated files against the source.")
    args = cli.parse_args()
    try:
        print(json.dumps(prepare(args.output or args.verify, create=args.output is not None)))
    except (OSError, ValueError, RuntimeError):
        raise SystemExit("Check the workshop path and files. Use an unused folder for --output.") from None
