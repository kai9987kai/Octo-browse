"""Measure the two desktop scroll links in Chromium. See docs/maps/FOLLOWUP.md."""

from __future__ import annotations

import argparse
import faulthandler
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import PYQT_VERSION_STR, QStandardPaths, qVersion
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import qWebEngineVersion
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_map_smoke import MOVE, at, ready, settled
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import js, load, wait_until

CASES = ("equal", "intro", "heights", "gap", "swapped", "manual")
ENGLISH = ("An inlet", "Two paths", "The gate", "Hilltop", "Fruit trees", "Lake shore", "Birds", "Return")
FRENCH = ("La crique", "Deux sentiers", "La porte", "Au sommet", "Le verger", "Le lac", "Oiseaux", "Le retour")
# 'a' are heading anchors. 'u' are labelled in the test via IDs only, outside the map.
PROBES = ("a2", "u1", "u3", "u4", "u6", "a5")


def article(case, right):
    names = FRENCH if right and case in {"manual", "unrelated"} else ENGLISH
    intro = 1394 if right and case in {"intro", "manual"} else 304
    body = [f"""<!doctype html><meta charset="utf-8"><title>Walking tour</title>
    <link rel="icon" href="data:,"><style>body{{margin:0;padding:{intro}px 0 1290px}}
    h2, div{{height:44px;margin:0;padding:0;font:17px/1.2 sans-serif}}</style>"""]
    order = list(range(8))
    if case == "swapped" and right:
        order[3:5] = (4, 3)
    for i in order:
        h = (392, 450, 375, 433, 631, 482, 587, 494)[i]
        if right and case in {"heights", "manual"}:
            h = (840, 303, 908, 488, 535, 314, 763, 400)[i]
        pre = round(h * ((0.37, 0.63, 0.46)[i % 3]))
        if right and case == "heights":
            pre += (32, -28, 14)[i % 3]
        body.append(f'<h2 id="a{i}">{names[i]}</h2><div style="height:{pre - 44}px"></div>'
                    f'<div id="u{i}" style="height:{h - pre}px">◆</div>')
        if case == "gap" and right and i == 3:
            body.append('<div style="height:2019px">Exhibition</div>')
    return "".join(body)


def geometry(view, target):
    result = js(view, f"""[
        scrollY,innerHeight,innerWidth,document.scrollingElement.scrollHeight,
        document.getElementById('{target}').getBoundingClientRect().top
    ]""")
    return {k: round(v, 4) for k, v in zip(("y", "h", "w", "height", "element"), result, strict=True)}


def observe(dock, pair, source, dest, key):
    # Wait for the public scroll event, throttle and renderer handoff. Never
    # choose the best reading or stop on how close it is to the reference.
    before = js(dest, "scrollY")
    start = time.perf_counter()
    js(source, MOVE % key)
    wait_until(lambda: at(source, key), "set the independent source point")
    QTest.qWait(145)
    s = dock.session
    wait_until(lambda: not (pair.scroll.waiting or pair.scroll.timer.isActive() or s.busy or s.clock.isActive()),
               "finish both controllers")
    first = geometry(dest, key)
    QTest.qWait(48)
    last = geometry(dest, key)
    assert first == last and abs(before - last["y"]) > 2, (key, before, first, last)
    assert not s.paused
    return dict(point=key, source=geometry(source, key), target=last,
                observed_ms=round(1000 * (time.perf_counter() - start)))


def landings(browser, case, left, right):
    tabs = browser.tabs
    tabs.setCurrentWidget(left)
    for i, view in enumerate((left, right)):
        load(view, article(case, bool(i)), f"https://tour-{i}.example.test/{case}")
    pair = tabs.active_pair
    assert pair is not None
    browser.match_pane_scrolling()
    dock = browser._page_map
    ready(dock, 2)
    s = dock.session
    settled(s)
    assert all(len(o.blocks) == 8 and not o.limited for o in s.outlines)
    if case in {"manual", "unrelated"}:
        assert not s.linked and not s.path and not s.matches.pairs and not dock.sync.isEnabled()
        if case == "unrelated":
            dock.close()
            return []
        dock.only.click()
        for row in (0, 2, 5, 7):
            dock.reveal(0, row)
            dock.tie.click()
            dock.reveal(1, row)
            dock.tie.click()
        dock.sync.click()
        assert len(s.manual) == 4
    assert s.linked and s.cautious
    assert {(2, 2), (5, 5)} <= set(s.path.anchors)
    dock.pause.click()
    assert not s.cautious
    settled(s)
    results = []
    for reverse in (False, True):
        source, dest = (right, left) if reverse else (left, right)
        tabs.setCurrentWidget(source)
        pair.scroll.driver(source)
        for mode in ("fraction", "matched"):
            if mode == "fraction":
                pair.link_button.click()
            else:
                dock.sync.click()
            assert s.driver == int(reverse) and s.linked == (mode == "matched")
            assert pair.link_button.isChecked() != s.linked
            assert pair.scroll.enabled == (mode == "fraction")
            QTest.qWait(145)
            for point in PROBES:
                record = observe(dock, pair, source, dest, point)
                results.append(dict(family=case, reverse=reverse, mode=mode, **record))
    dock.close()
    assert not s.docs and not pair.scroll.enabled
    return results


def exercise(browser):
    requests = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(requests)

    readings = []
    with patch.object(browser, "_wire_browser", side_effect=isolate):
        left, right = (tab(browser, name, "<p>Local fixture</p>") for name in ("left", "right"))
        browser.tabs.setCurrentWidget(left)
        assert browser.tabs.split(left, right)
        for case in (*CASES, "unrelated"):
            results = landings(browser, case, left, right)
            print(case, len(results), flush=True)
            readings.extend(results)
    assert requests.external == 0
    return dict(schema=1, python=platform.python_version(), platform=platform.system(),
                qt=qVersion(), pyqt=PYQT_VERSION_STR, webengine=qWebEngineVersion(),
                display=QApplication.platformName(), external_requests=requests.external,
                unrelated_declined=True, readings=readings)


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, help="Write raw JSON to a new file.")
    args = ap.parse_args()
    faulthandler.dump_traceback_later(240, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-geometry-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            report = exercise(browser)
    faulthandler.cancel_dump_traceback_later()
    target = args.output
    if not target and os.environ.get("OCTO_45_SHOTS"):
        target = Path(os.environ["OCTO_45_SHOTS"]) / "renderer.json"
    if target:
        with target.open("xb") as out:
            out.write((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
    print(len(report["readings"]), "landings, both directions, zero external requests.")


if __name__ == "__main__":
    main()
