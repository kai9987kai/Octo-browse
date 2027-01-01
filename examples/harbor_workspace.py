"""Create the local Harbor Post practice folder, including a fourth, three-field puzzle."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.backup_review import local  # noqa: E402
from examples.table_guide import CSS, HARBOR, build  # noqa: E402
from examples.table_lens import review  # noqa: E402
from octobrowse.post_lesson import EXAMPLES  # noqa: E402
from octobrowse.table_files import delimited, pack, read  # noqa: E402
from octobrowse.table_match import EQUAL, LEFT, MATCHED, RIGHT, align  # noqa: E402
from octobrowse.table_values import reconcile  # noqa: E402

FIRST, SECOND = "04-April.csv", "04-May.tsv"
KEYS = ((0, 2), (1, 4), (2, 0))
VALUE = (3, 3)
REPORT = "04-Answer.html"
CHECKSUMS = "SHA256SUMS.txt"
SNAPSHOTS = (("01-April", "01-May"), ("02-April", "02-May"), ("03-Morning", "03-Evening"))

# Two independently written manifests. The same mass appears in several units.
APRIL = b"""Pier,Shift,Bag,Mass,Journey,Remark
North,Dawn,Blue,1000 g,25 min,"Dry, sealed"
North,Dawn,Gold,900 g,25 min,Sealed
North,Dusk,Blue,800 g,30 min,Sealed
North,Dusk,Gold,700 g,30 min,Sealed
West,Dawn,Blue,600 g,90 min,Sealed
West,Dawn,Gold,500 g,90 min,Sealed
West,Dusk,Blue,400 g,90 min,Sealed
West,Dusk,Gold,300 g,90 min,Sealed
South,Dusk,Blue,200 g,15 min,Sealed
"""

MAY = b"""Bag\tJourney\tPier\tMass\tShift\tRemark
Gold\t25 min\tNorth\t0.9 kg\tDawn\tSealed
Blue\t1.5 h\tWest\t0.4 kg\tDusk\tSealed
Blue\t20 min\tEast\t0.3 kg\tDawn\tSealed
Gold\t1.5 h\tWest\t0.45 kg\tDawn\tReweighed
Blue\t25 min\tNorth\t1 kg\tDawn\tDry, sealed
Gold\t0.5 h\tNorth\t0.7 kg\tDusk\tSealed
Blue\t1.5 h\tWest\t0.6 kg\tDawn\tSealed
Gold\t1.5 h\tWest\t0.3 kg\tDusk\tSealed
Blue\t35 min\tNorth\t0.95 kg\tDusk\tSealed
"""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def instructions() -> bytes:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>The two blue bags · Table Lens</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>{CSS}
h1{{font-size:clamp(34px,5vw,57px)}}
a{{color:var(--accent);font-weight:bold}}
.mast{{gap:8px}}.mast svg{{position:static;width:26%}}
@media(max-width:540px){{.mast{{display:flex}}}}
@media print{{details{{display:block}}}}</style></head>
<body><main><header><div class="brand"><b>4.6</b>OctoBrowse / Table Lens</div>
<div class="meta">Fictional exercise</div></header>
<div class="mast"><div><div class="topic">04 · Harbor Post</div><h1>The two blue bags</h1></div>{HARBOR}</div>
<p>The clerk recorded one blue bag at dawn and another at dusk. In May the spreadsheet columns
moved, the rows were shuffled and the weights switched to kilograms. Which bags actually got heavier?</p>
<div class="panel">
<div class="card"><h3>Open both manifests</h3>
<p>Use <b>Data → Table Lens → Open file</b> in OctoBrowse 4.6.
Choose <b>{FIRST}</b> in A and <b>{SECOND}</b> in B. Keep the first row as field names.</p>
<p>Choose <b>Match rows</b>. Look for fields that identify a bag on a specific shift.
Weight, journey time and remarks can change between months.</p>
<p>Try all three key selectors. Check the repeated rows in the preview before you accept.</p></div>
<div class="card"><h3>Check the weight</h3>
<p>In <b>Changes</b>, inspect Mass and Journey.
Can the same amount appear in two different ways? Which single shift took longer?</p>
<p>In <b>Totals</b>, choose Mass in each table.
Use <b>Paired</b> to leave out arrivals and departures. Then try <b>All</b>.</p>
<div class="box">How much of May’s extra weight came from bags present in both months?</div></div>
</div>
<details><summary>Hint · Which three columns belong together?</summary>
<p>Choose Pier, Shift and Bag in each table. In A they are columns 1, 2 and 3.
In B they are 3, 5 and 1. Eight bags match. South is only in April and East only in May.</p></details>
<details><summary>Answer · Find the two weight changes</summary>
<p>The blue bag at North at dusk gained 150 g and its journey took five minutes longer.
The gold bag at West at dawn lost 50 g. Six other paired bags have equal masses in different units.</p>
<p>April’s 5,400 g becomes 5,500 g with the paired changes. Subtract 200 g for South and
add 300 g for East to reach May’s 5,600 g. The paired bags explain half the increase.</p>
<p><a href="{REPORT}">Check the changed cells and their original positions</a></p></details>
<details><summary>Try the first three puzzles with the snapshot files</summary>
<p>Open the two <b>.octotable</b> files with matching numbers in A and B. Use Route for 01 and 03.
For 02, match Pier and Shift, then choose Mail / Mass.</p>
<p><a href="Harbor-Post.html">Try all three without installing the app</a></p></details>
<footer>Local files only · All examples are fictional. Original files remain unchanged.</footer>
</main></body></html>
""".encode()


def material() -> dict[str, bytes]:
    files = {"OPEN-ME.html": instructions(), FIRST: APRIL, SECOND: MAY, "Harbor-Post.html": build()}
    for example, labels in zip(EXAMPLES, SNAPSHOTS, strict=True):
        for name, t in zip(labels, example(), strict=True):
            files[name + ".octotable"] = pack(t).encode()
    report = review(delimited(APRIL, ","), delimited(MAY, "\t"), KEYS, details=True)
    files[REPORT] = report.render(True).encode()
    files[CHECKSUMS] = "".join(f"{hashlib.sha256(raw).hexdigest().upper()}  {n}\n"
                              for n, raw in sorted(files.items())).encode("ascii")
    return files


def verify(folder: Path) -> dict:
    dest = folder.absolute()
    require(local(dest) and dest.resolve(strict=True) == dest and dest.is_dir(), "Choose a local folder.")
    expected = material()
    for name, data in expected.items():
        path = dest / name
        require(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size == len(data)
                and path.read_bytes() == data, "A practice file differs.")
    for example, labels in zip(EXAMPLES, SNAPSHOTS, strict=True):
        require(tuple(read(dest / (label + ".octotable")) for label in labels) == example(), "Different example.")
    a, b = read(dest / FIRST), read(dest / SECOND)
    require(all(align(a, b, pair).counts[MATCHED] == 0 for pair in combinations(KEYS, 2)),
            "An incomplete key unexpectedly matched.")
    join = align(a, b, KEYS)
    require(join.counts == {MATCHED: 8, LEFT: 1, RIGHT: 1}, "Incorrect row pairing.")
    values = join.values(VALUE)
    require(sum(c.state == EQUAL for c in values) == 6 and a.rows[0][-1] == b.rows[4][-1] == "Dry, sealed",
            "Unexpected unit conversion or quoting.")
    totals = reconcile(join, VALUE)
    subset = frozenset(i for i, item in enumerate(join.links) if item.state == MATCHED)
    grams = [totals.display(x, signed=False) for x in (totals.before, totals.scenario(subset), totals.after)]
    require(grams == ["5400 g", "5500 g", "5600 g"], "Unexpected mail total.")
    report = review(a, b, KEYS, details=True)
    require(report.matches(dest / REPORT, True), "Different report.")
    return {"files": len(expected), "counts": dict(report.counts), "grams": grams,
            "manifest_sha256": hashlib.sha256(expected[CHECKSUMS]).hexdigest()}


def create(folder: Path) -> dict:
    dest = folder.absolute()
    require(local(dest) and not dest.exists() and dest.resolve() == dest and dest.parent.is_dir()
            and dest.parent.resolve(strict=True) == dest.parent, "Choose a new folder inside a local directory.")
    files = material()
    dest.mkdir(exist_ok=False)
    for name, data in files.items():
        require(dest.resolve(strict=True) == dest, "Destination changed.")
        with (dest / name).open("xb") as f:
            f.write(data)
    return verify(dest)


def check() -> dict:
    with tempfile.TemporaryDirectory(prefix="octo-post-") as folder:
        target = Path(folder).resolve() / "Harbor · 港"
        info = create(target)
        try:
            create(target)
        except ValueError:
            pass
        else:
            raise ValueError("Accepted an existing directory.")
        require(verify(target) == info, "A file changed.")
        with (target / SECOND).open("ab") as f:
            f.write(b"!")
        try:
            verify(target)
        except ValueError:
            return info
        raise ValueError("Accepted a changed manifest.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path, help="Create a new local practice folder.")
    action.add_argument("--verify", type=Path, help="Check an existing practice folder without rendering HTML.")
    action.add_argument("--check", action="store_true", help="Exercise creation, replay and tamper detection.")
    args = parser.parse_args()
    result = check() if args.check else (verify(args.verify) if args.verify else create(args.output))
    print(json.dumps(result, sort_keys=True))
