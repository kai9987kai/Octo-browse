"""Measure the return to a physical table cell on two original, offline Chromium pages."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from octobrowse.table_match import CHANGED, EQUAL, MATCHED, align  # noqa: E402

STUDY = ROOT / "docs/tables"
SIZES = (24, 180, 510)
FIELDS = (0, 2, 5)


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def port(rows: int, side: int) -> str:
    """Independent optical targets. A mark names a physical cell, not a flattened slot."""
    body = []
    for index in range(rows):
        identity = index if side == 0 else rows - 1 - index
        dock, shift = divmod(identity, 2)
        amount = (f"{1000 * (identity + 1)} g" if side == 0
                  else f"{identity + 1 + int(identity % 7 == 0)} kg")
        cells = (f"港 {dock}", ("AM", "PM")[shift], amount, "Bag", str(identity), f"Dock {dock}")
        row = ['<tr>']
        for col, value in enumerate(cells):
            if col == 0 and index % 2:
                continue
            span = ' rowspan="2"' if col == 0 else ""
            row.append(f'<td id="mark-{index}-{col}"{span}>{value}</td>')
        body.append("".join(row) + "</tr>")
    return f"""<!doctype html>
<meta charset="utf-8"><title>Pier dispatches {side + 1}</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<style>body{{margin:0;padding:1100px 0}}table{{width:98%;table-layout:fixed;border-collapse:collapse}}
td,th{{text-align:center;border:1px solid #849c9e;height:32px;
font:12px/1.1 sans-serif;overflow-wrap:anywhere}}</style>
<table><thead><tr><th>Pier</th><th>Shift</th><th>Mass</th><th>Type</th><th>Index</th><th>Dock</th></tr></thead>
<tbody>{"".join(body)}</tbody></table>"""


def targets(rows: int):
    middle = 2 * (rows // 4)
    for side in (0, 1):
        for row in (0, 1, middle, middle + 1, rows - 2, rows - 1):
            for col in FIELDS:
                original = row - row % 2 if col == 0 else row
                yield side, row, col, f"mark-{original}-{col}"


def trial(size: int, views, session, events: list):
    from tests.live_workflow_smoke import js, load, wait_until

    for side, view in enumerate(views):
        load(view, port(size, side), f"https://pier{side}.example.test/log/{size}")
    wait_until(lambda: all(v.isVisible() for v in views), "both visible")
    before = [(v.url(), v.history().count(), v.property("document_generation")) for v in views]
    t = time.perf_counter()
    session.read(True)
    wait_until(lambda: not session.busy, "capture two tables")
    capture = round(1000 * (time.perf_counter() - t), 4)
    require(len(session.scans) == 2 and all(len(s.items) == 1 and not s.skipped and not s.limited
                                           for s in session.scans), f"Incomplete capture of {size} rows.")
    items = [s.items[0] for s in session.scans]
    pair = tuple(item.table for item in items)
    identity = [t.fingerprint for t in pair]
    match = align(*pair, ((0, 0), (1, 1)))
    require(match.counts == {MATCHED: size}, "A key was lost.")
    changed = 0
    for i, result in enumerate(match.values((2, 2))):
        require(result.link.a == i and result.link.b == size - 1 - i, "Wrong pair.")
        require(result.state == (CHANGED if i % 7 == 0 else EQUAL), "Incorrect mass comparison.")
        changed += result.state == CHANGED
    readings = []
    for side, row, col, mark in targets(size):
        other = views[1 - side]
        y = js(other, "scrollY")
        count = len(events)
        t = time.perf_counter()
        session.show_cell(side, items[side], row, col)
        wait_until(lambda: not session.busy, "cell return")
        latency = round(1000 * (time.perf_counter() - t), 4)
        require(events[count:] == [side], f"Return refused for {size}, {side}, {row}, {col}.")
        receipt = js(views[side], f"""(() => {{
            const r=document.getElementById('{mark}').getBoundingClientRect();
            const x=r.left+r.width/2,y=r.top+r.height/2;
            return [document.elementFromPoint(x,y)?.id || '', Math.abs(y-innerHeight/2),
                    r.top>=0 && r.bottom<=innerHeight, r.left>=0 && r.right<=innerWidth];
        }})()""")
        require(receipt[0] == mark and receipt[1] <= 2 and all(receipt[2:]),
                f"Wrong optical target for {size}, {side}, {mark}: {receipt}.")
        shift = abs(js(other, "scrollY") - y)
        require(shift == 0, "The other pane moved.")
        readings.append([side, row, col, *receipt, shift, latency])

    require(all(v.url() == url and v.history().count() == count and v.property("document_generation") == generation
                for v, (url, count, generation) in zip(views, before, strict=True)), "Unexpected navigation.")
    require(identity == [t.fingerprint for t in pair], "Changed capture.")
    count = len(events)
    start = js(views[1], "scrollY")
    js(views[1], "(() => {const el=document.getElementById('mark-0-2');el.replaceWith(el.cloneNode(true))})()")
    session.show_cell(1, items[1], 0, 2)
    wait_until(lambda: not session.busy, "refuse replacement")
    require(len(events) == count and not session.docs and start == js(views[1], "scrollY"),
            "Accepted a replaced cell.")
    require(all(not js(v, "!!globalThis.__octoTables") for v in views), "Retained the page session.")
    return {"rows": size, "sha256": identity, "changed": changed, "paired": len(match.links), "read_ms": capture,
            "returns": readings, "refused_clone": True, "navigated": False}


def run() -> dict:
    from PyQt6.QtCore import QStandardPaths, qVersion
    from PyQt6.QtWidgets import QApplication

    from octobrowse_ui.table_session import TableSession
    from tests.live_39_smoke import tab
    from tests.live_cortex_smoke import Offline
    from tests.live_trails_smoke import window

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["TableReturnCheck"])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-returns-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            guard = Offline(browser)
            wire = browser._wire_browser

            def isolate(view):
                wire(view)
                view.page().setUrlRequestInterceptor(guard)

            with patch.object(browser, "_wire_browser", side_effect=isolate):
                views = [tab(browser, "port" + str(i), "<title>Standby</title>") for i in (0, 1)]
                browser.tabs.setCurrentWidget(views[0])
                require(browser.tabs.split(*views), "Cannot split.")
                browser.tabs.setCurrentWidget(views[0])
                session = TableSession(browser, browser)
                events = []
                session.located.connect(events.append)
                trials = [trial(n, views, session, events) for n in SIZES]
                require(guard.external == 0, "Unexpected request.")
                return {"plan": plan(), "qt": qVersion(), "display": app.platformName(),
                        "trials": trials, "external": guard.external}


def plan() -> str:
    return hashlib.sha256((STUDY / "RETURNS.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def expected(size: int, side: int) -> str:
    """Construct the expected physical grid separately from the HTML and script reader."""
    from octobrowse.tables import Cell, Table

    names = ("Pier", "Shift", "Mass", "Type", "Index", "Dock")
    grid = [tuple(Cell(v) for v in names)]
    docks = list(range(size // 2))
    for dock in reversed(docks) if side else docks:
        for i in ((1, 0) if side else (0, 1)):
            n = dock * 2 + i
            kg = n + (2 if side and not n % 7 else 1)
            mass = f"{kg} kg" if side else f"{kg * 1000} g"
            cells = [Cell(x) for x in ("PM" if i else "AM", mass, "Bag", str(n), "Dock " + str(dock))]
            if i == side:
                cells.insert(0, Cell("港 " + str(dock), 2))
            grid.append(tuple(cells))
    return Table("", 1, tuple(grid)).fingerprint


def verify(record: dict, mode: str) -> dict:
    require(record["display"] == mode and mode in ("offscreen", "windows") and record["plan"] == plan()
            and record["external"] == 0 and type(record["external"]) is int, "Wrong display, plan or request count.")
    require([t["rows"] for t in record["trials"]] == list(SIZES), "Missing table size.")
    summary = {}
    for t in record["trials"]:
        n = t["rows"]
        require(t["sha256"] == [expected(n, 0), expected(n, 1)] and t["paired"] == n and t["changed"] == (n + 6) // 7
                and t["refused_clone"] is True and t["navigated"] is False, "Changed source or result.")
        times = []
        for result, target in zip(t["returns"], targets(n), strict=True):
            *key, error, vertical, horizontal, shift, ms = result
            require(key == list(target) and vertical is True and horizontal is True and shift == 0 and 0 <= error <= 2,
                    "Missing, displaced or wrong target.")
            times.append(ms)
        require(len(times) == 36 and all(type(x) in (float, int) and 0 < x < 4500 and math.isfinite(x)
                                        for x in (t["read_ms"], *times)), "Invalid number or time of returns.")
        summary[str(n)] = {"count": len(times), "median_ms": round(statistics.median(times), 4),
                           "p95_ms": sorted(times)[math.ceil(.95 * len(times)) - 1], "read_ms": t["read_ms"]}
    return summary


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization.")
    cli = argparse.ArgumentParser(description=__doc__)
    flags = cli.add_mutually_exclusive_group(required=True)
    flags.add_argument("--output", type=Path, help="Measure the current Qt platform and create a JSON file.")
    flags.add_argument("--verify", action="store_true", help="Validate both saved records without importing Qt.")
    args = cli.parse_args()
    if args.verify:
        for backend in ("windows", "offscreen"):
            data = json.loads((STUDY / f"returns-{backend}.json").read_bytes())
            print(backend, json.dumps(verify(data, backend)))
    else:
        path = args.output.absolute()
        if path.suffix != ".json" or path.resolve() != path or path.exists():
            cli.error("Choose a new JSON file.")
        data = run()
        summary = verify(data, data["display"])
        with path.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        print(data["display"], json.dumps(summary))
