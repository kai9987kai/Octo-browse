"""Compare both split links and the default pause rule on the same offline articles."""

from __future__ import annotations

import argparse
import faulthandler
import json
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
from tests.live_map_benchmark import CASES, PROBES, article, geometry
from tests.live_map_smoke import MOVE, at, ready, settled
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import js, load, wait_until


def quiet(pair, session):
    QTest.qWait(145)
    wait_until(lambda: not (pair.scroll.waiting or pair.scroll.timer.isActive()
                            or session.busy or session.clock.isActive()), "settle the scroll controllers")
    assert session.docs and session.samples


def sweep(dock, pair, origin, destination, mode):
    s = dock.session
    if mode == "fraction":
        pair.link_button.click()
    elif mode == "matched":
        dock.sync.click()
        dock.pause.click()
    elif not s.cautious:
        dock.pause.click()  # restore the default before the reverse sweep
    quiet(pair, s)
    assert pair.scroll.enabled == (mode == "fraction") and s.linked != pair.scroll.enabled
    assert s.cautious == dock.pause.isChecked() == (mode != "matched")
    for name in PROBES:
        before = js(destination, "scrollY")
        started = time.monotonic()
        js(origin, MOVE % name)
        wait_until(lambda name=name: at(origin, name), "move to the source point")
        quiet(pair, s)
        first = geometry(destination, name)
        QTest.qWait(48)
        target = geometry(destination, name)
        assert first == target, (mode, name, first, target)
        source = geometry(origin, name)
        assert abs(s.samples[s.driver].top - source["y"]) < 2
        yield dict(mode=mode, point=name, source=source, target=target, before=before, paused=s.paused,
                   observed_ms=round((time.monotonic() - started) * 1000))


def compare(browser, family, left, right):
    tabs = browser.tabs
    tabs.setCurrentWidget(left)
    for i, view in enumerate((left, right)):
        load(view, article(family, bool(i)), f"https://tour-{i}.example.test/{family}")
    browser.match_pane_scrolling()
    dock, pair = browser._page_map, tabs.active_pair
    ready(dock, 2)
    s = dock.session
    settled(s)
    assert s.cautious and dock.pause.isChecked()
    assert all(len(o.blocks) == 8 and not o.limited for o in s.outlines)
    if family in ("manual", "unrelated"):
        assert not s.linked and not s.path and not s.matches.pairs and not dock.sync.isEnabled()
        if family == "unrelated":
            dock.close()
            return []
        dock.only.click()
        for row in (0, 2, 5, 7):
            for side in (0, 1):
                dock.reveal(side, row)
                dock.tie.click()
        dock.sync.click()
        assert len(s.manual) == 4
    assert s.linked and s.cautious and {(2, 2), (5, 5)} <= set(s.path.anchors)
    readings = []
    for reverse in (False, True):
        origin, dest = (right, left) if reverse else (left, right)
        tabs.setCurrentWidget(origin)
        pair.scroll.driver(origin)
        for mode in ("default", "fraction", "matched"):
            for row in sweep(dock, pair, origin, dest, mode):
                assert s.driver == int(reverse)
                readings.append(dict(family=family, reverse=reverse, **row))
    dock.close()
    assert not s.docs and not pair.scroll.enabled
    return readings


def exercise(browser):
    offline = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(offline)

    readings = []
    with patch.object(browser, "_wire_browser", side_effect=isolate):
        left, right = (tab(browser, name, "<p>Local fixture</p>") for name in ("west", "east"))
        browser.tabs.setCurrentWidget(left)
        assert browser.tabs.split(left, right)
        for family in (*CASES, "unrelated"):
            rows = compare(browser, family, left, right)
            print(family, len(rows), flush=True)
            readings.extend(rows)
    assert offline.external == 0
    return dict(schema=1, python=platform.python_version(), platform=platform.system(),
                qt=qVersion(), pyqt=PYQT_VERSION_STR, webengine=qWebEngineVersion(),
                display=QApplication.platformName(), external_requests=offline.external,
                unrelated_declined=True, readings=readings)


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", required=True, type=Path, help="New JSON file for all observations.")
    args = cli.parse_args()
    path = args.output.absolute()
    if path.suffix.lower() != ".json" or path.resolve() != path or path.exists() or not path.parent.is_dir():
        cli.error("Choose a new .json file in an existing directory.")
    faulthandler.dump_traceback_later(300, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-gaps-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            data = exercise(browser)
    faulthandler.cancel_dump_traceback_later()
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(data, out, indent=2, allow_nan=False)
        out.write("\n")
    print(len(data["readings"]), "observations with no external requests. Check the output with pause_report.py.")


if __name__ == "__main__":
    main()
