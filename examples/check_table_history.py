"""Check Between editions against an independent finite panel, file handling and the real command."""

from __future__ import annotations

import hashlib
import itertools
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples import harbor_workspace as harbor, history_page as page, table_history as program  # noqa: E402
from octobrowse.table_files import pack  # noqa: E402
from octobrowse.tables import Cell, Table  # noqa: E402

# The oracle uses symbols only. No application parsers, joins, or arithmetic feed the expected results.
READINGS = ("", "", "", "1 kg", "1000 g", "2 kg", "1 h", "label")
TRUTH = (None, None, None, ("mass", 1), ("mass", 1), ("mass", 2), ("time", 1), ("literal", 1))
TARGET = ("target",)


def step(a: int, b: int) -> str:
    if 1 in (a, b):
        return "Repeated"
    if 0 in (a, b):
        return "Missing"
    if 2 in (a, b):
        return "Blank"
    if a == b:
        return "Same"
    if TRUTH[a][0] != TRUTH[b][0]:
        return "Check units"
    return "Same amount" if TRUTH[a] == TRUTH[b] else "Changed"


def oracle(symbols: tuple[int, ...]) -> str:
    values = [TRUTH[n] for n in symbols]
    if not any(symbols):
        return "Absent"
    if None in values or len({v[0] for v in values}) != 1:
        return "Review"
    if values[0] != values[-1]:
        return "Different"
    return "Returned" if len(set(values)) > 1 else "Steady"


def fixture(n: int) -> Table:
    rows = [("Key", "Reading"), ("anchor", "17")]
    if n == 1:
        rows += [("target", "1 kg"), ("target", "1 kg")]
    elif n:
        rows.append(("target", READINGS[n]))
    return Table.flat(rows)


def panel() -> dict:
    options = tuple(map(fixture, range(8)))
    totals = Counter()
    summary = hashlib.sha256()
    for length in (3, 4):
        for symbols in itertools.product(range(8), repeat=length):
            truth = oracle(symbols)
            tables = tuple(options[i] for i in symbols)
            record = program.trace(tables, ((0,),), (1,))
            assert record.tracks[0].key == ("anchor",) and record.tracks[0].verdict == "Steady"
            target = record.tracks[1:]
            expected = tuple(step(symbols[i - 1], symbols[i]) for i in range(1, length))
            endpoints = step(symbols[0], symbols[-1])
            if not target:
                assert truth == "Absent"
            else:
                track, = target
                assert track.key == TARGET and track.steps == expected and track.endpoints == endpoints, symbols
                assert track.verdict == truth, (symbols, track.verdict, truth)
                assert tuple(map(len, track.rows)) == tuple(0 if n == 0 else 2 if n == 1 else 1 for n in symbols)
                totals["steps"] += len(expected)
                if endpoints in ("Same", "Same amount"):
                    totals["equal_endpoints"] += 1
                    totals["endpoint_only_misses"] += truth == "Returned"
                    totals["equal_but_unresolved"] += truth == "Review"
                totals["false_returns"] += track.verdict == "Returned" and truth != "Returned"
            totals[truth] += 1
            summary.update(f"{symbols} {truth} {endpoints} {expected}\n".encode("ascii"))
    return dict(sorted(totals.items()), cases=8**3 + 8**4, sha256=summary.hexdigest())


def controls() -> dict:
    history = program.example()
    assert [e.keys for e in history.editions] == [(0, 1, 2), (2, 4, 0), (3, 2, 1)]
    assert [e.value for e in history.editions] == [3, 3, 0]
    north, = [t for t in history.tracks if t.verdict == "Returned"]
    assert north.key == ("North", "Dusk", "Blue") and north.rows == ((2,), (8,), (0,))
    assert north.endpoints == "Same amount" and north.steps == ("Changed", "Changed")
    assert [t.key for t in history.tracks if t.verdict == "Different"] == [("West", "Dawn", "Gold")]
    assert [t.key for t in history.tracks if "Check units" in t.steps] == [("West", "Dawn", "Blue")]
    assert [history.counts()[k] for k in page.KINDS] == [1, 1, 5, 3]
    demo = page.render(history, details=True)
    assert b"row 4, cell 4" in demo and b"row 10, cell 4" in demo and b"row 2, cell 1" in demo
    assert all(e.table.fingerprint.encode() in demo for e in history.editions)
    plain = page.render(history)
    assert not any(item in plain for item in [b"North", b"Blue", b"950 g", b"Mass", b"<article",
                                               *(e.table.fingerprint.encode() for e in history.editions)])

    # Exact physical addresses with a merged key and a two-level heading.
    combined = Table("One", 2, ((Cell("Area", 2), Cell("Shift", 2), Cell("Post")),
                                (Cell("Mass"),), (Cell("Δ", 2), Cell("午前"), Cell("1 kg")),
                                (Cell("午後"), Cell("2 kg"))))
    middle = Table("Two", 2, ((Cell("Post"), Cell("Area", 2), Cell("Shift", 2)), (Cell("Mass"),),
                              (Cell("1 kg"), Cell("Δ"), Cell("午後")), (Cell("1 kg"), Cell("Δ"), Cell("午前"))))
    trip = program.trace((combined, middle, combined), ((0,), (1,)), (2,))
    assert trip.tracks[1].verdict == "Returned"
    assert "row 4, cell 2</small><small>Key R3C1 · R4C1" in page.render(trip, details=True).decode()
    renamed = Table.flat((("Area", "Shift", "Other"), ("Δ", "午前", "1 kg"), ("Δ", "午後", "1 kg")))
    manual = program.trace((combined, renamed, combined), ((0,), (1,)), (2, 2, 2))
    assert manual.counts() == trip.counts()

    hostile = Table.flat((("Label", "Value"), ("<script>", "</style><img src=x>"),
                          ("", "missing label"), ("<script>", "mailto:invalid")))
    result = program.trace((hostile,) * 3, ((0,),), (1,))
    assert result.incomplete == ((0, 1), (1, 1), (2, 1)) and result.tracks[0].steps == ("Repeated", "Repeated")
    detail = page.render(result, details=True)
    assert not any(tag in detail for tag in (b"<script", b"<img", b"<form", b"href=", b" onclick="))
    assert b"&lt;script&gt;" in detail and detail.count(b"missing label") == 3
    assert detail.count(b"mailto:invalid") == 3 and b"missing label" not in page.render(result)
    alternate = program.trace(tuple(map(fixture, (3, 5, 4, 5, 0, 5, 3, 4))), ((0,),), (1,))
    assert alternate.tracks[1].verdict == "Review" and alternate.counts()["Changed steps"] == 4
    assert alternate.tracks[1].steps[3:5] == ("Missing", "Missing")
    large = Table.flat([("Key", "Value"), *((str(i), '"' * 230) for i in range(511))])
    batch = program.trace((large,) * 12, ((0,),), (1,))
    assert batch.counts()["Steady"] == 511 and page.render(batch)
    try:
        page.render(batch, details=True)
    except ValueError as exc:
        assert "counts only" in str(exc)
    else:
        raise AssertionError("Oversized HTML accepted")
    ambiguous = Table.flat((("Name", "Name", "Amount"), ("X", "Y", "10")))
    good = (combined,) * 3
    assert len(program.trace((combined,) * 12, ((0,), (1,)), (2,)).editions) == 12
    negatives = [(good[:2], ((0,),), (1,)), ((combined,) * 13, ((0,),), (1,)),
                 (good, ((0,),), (0,)), (good, ((0,), (0,)), (2,)), (good, (), (2,)),
                 (good, ((0,),), (2, 2)), (good, ((False,),), (1,)), (good, ((-1,),), (2,)),
                 (good, ((0, 0, 3),), (2,)), ((ambiguous,) * 3, ((0,),), (2,)),
                 ((combined, renamed, combined), ((0,), (1,)), (2,)), (good, ((1,),) * 4, (2,))]
    for tables, keys, column in negatives:
        try:
            program.trace(tables, keys, column)
        except ValueError:
            continue
        raise AssertionError("Invalid mapping accepted")
    return {"case": history.counts(), "rejected": len(negatives), "sha256": hashlib.sha256(demo).hexdigest(),
            "oversize_detail_blocked": True}


def commands(folder: Path) -> dict:
    names = ("First_April.csv", "Second_May.tsv", "Third_June.octotable")
    third = program.example().editions[2].table
    for name, data in zip(names, (harbor.APRIL, harbor.MAY, pack(third).encode()), strict=True):
        (folder / name).write_bytes(data)
    args = (*names, "--key", "1", "--key", "2", "--key", "3", "--value", "4")
    explicit = (*names, "--key", "1:3:4", "--key", "2:5:3", "--key", "3:1:2", "--value", "4:4:1")
    exits = []

    def run(*parts: str, code: int = 0):
        result = subprocess.run([sys.executable, "-I", "-B", "-S", ROOT / "examples/table_history.py", *parts],
                                capture_output=True, cwd=folder, timeout=35)
        assert result.returncode == code, (len(exits), result.returncode, result.stderr[:200])
        assert all(s.encode() not in result.stdout + result.stderr for s in (*names, "North", "Mass", "Δ", "0.9 kg"))
        exits.append(code)
        if code in (0, 1):
            assert json.loads(result.stdout) == program.example().counts()
        else:
            assert not result.stdout

    run(*args, "--output", "counts.html")
    run(*args, "--fail-on-change", code=1)
    run("--example", "--check", "counts.html")
    run(*explicit, "--details", "--output", "report.html")
    run(*args, "--details", "--check", "report.html")
    run("--example", "--details", "--check", "report.html")
    run(*args, "--check", "report.html", code=3)
    run(*args, "--output", "report.html", code=2)
    run(*args, "--output", names[0], code=2)
    run(*args, "--details", code=2)
    run(*args, "--no-header", code=2)
    run(*names, "--key", "1:1", "--value", "2", code=2)
    run(*args, "--key", "4", code=2)
    run(*args, "--example", code=2)
    run("--example", "--output", "x.tsv", code=2)
    run("--example", "--samples", "example")
    run("--example", "--samples", "example", code=2)
    run(*args, "--samples", "no", code=2)
    assert not (folder / "no").exists()
    run("example/April.csv", "example/May.tsv", "example/June.csv", *args[3:], "--details", "--check", "report.html")
    report = (folder / "report.html").read_bytes()
    assert all(s.encode() not in report for s in names)
    assert report == page.render(program.example(), details=True)
    assert (folder / "counts.html").read_bytes() == page.render(program.example())
    (folder / names[0]).write_bytes(harbor.APRIL.replace(b"Sealed", b"CLOSED"))
    run(*args, "--details", "--check", "report.html", code=3)
    run(*args, "--check", "counts.html")
    (folder / names[0]).write_bytes(b"\xff\xfe")
    run(*args, code=2)
    (folder / names[0]).write_bytes(b" " * 1_500_001)
    run(*args, code=2)
    assert (folder / "report.html").read_bytes() == report
    return {"commands": len(exits), "exits": exits}


def check() -> dict:
    if not __debug__:
        raise SystemExit("Run without optimization.")
    with tempfile.TemporaryDirectory(prefix="octo-between-") as d:
        return dict(controls(), panel=panel(), cli=commands(Path(d).resolve()))


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, ensure_ascii=True))
