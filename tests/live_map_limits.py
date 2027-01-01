"""Exercise full-sized maps and observe Qt event turns during a 12M-character negative search."""

from __future__ import annotations

import faulthandler
import json
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.revision_map import scan
from octobrowse_ui.revision_index import Index
from tests.benchmark_maps import SEARCH, copies
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_map_smoke import ready, settled
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import js, wait_until


def timed(callback):
    start = time.perf_counter()
    callback()
    return round((time.perf_counter() - start) * 1000, 3)


def filtering(browser):
    data = scan(copies(100, 200, 598))
    index = Index(browser.colors)
    index.setParent(browser)
    index.show_map(data)
    index.mode.setCurrentIndex(index.mode.findData("all"))
    assert len(index.model.ids) == 20_000 and data.characters == 11_999_800
    heartbeat = QTimer(index)
    readings = []
    heartbeat.timeout.connect(lambda: readings.append(time.perf_counter()))
    index.search.setText("øx-missing")
    index.focus_first()
    assert index.pending is not None
    index.search.setText(SEARCH.upper())
    assert index.pending is None and not index.slice.isActive()
    index.focus_first()
    wait_until(lambda: index.pending is None, "filter for the new query", 40)
    assert index.model.ids == (19_999,)
    index.search.setText("øx-missing")
    heartbeat.start(4)
    start = time.perf_counter()
    readings.append(start)
    index.focus_first()
    wait_until(lambda: index.pending is None, "complete a full miss", 40)
    readings.append(time.perf_counter())
    heartbeat.stop()
    assert not index.model.ids and len(readings) > 3
    index.search.setText("Ü林")
    index.focus_first()
    index.show_map(None)
    QTest.qWait(80)
    assert not index.pending and not index.slice.isActive() and index.model.chart is None
    return dict(characters=data.characters, rows=len(data.tracks), ticks=len(readings) - 2,
                total_ms=round(1000 * (readings[-1] - start), 2),
                max_gap_ms=round(1000 * max(y - x for x, y in zip(readings, readings[1:], strict=False)), 2))


def exercise(browser):
    guard = Offline(browser)
    wire = browser._wire_browser

    def offline(view):
        wire(view)
        view.page().setUrlRequestInterceptor(guard)

    with patch.object(browser, "_wire_browser", side_effect=offline):
        html = ('<!doctype html><meta charset="utf-8"><title>Book</title><link rel=icon href="data:,">'
                '<style>h2{height:62px;font:17px sans-serif;margin:0}body{padding:290px 0 1000px}</style>')
        body = "".join(f'<h2 id="p{i}">{"Stop " + str(i).zfill(4) + " · " + "é" * 131}</h2>' for i in range(800))
        left, right = (tab(browser, name, html + body) for name in ("upper", "lower"))
        browser.tabs.setCurrentWidget(left)
        assert browser.tabs.split(left, right)
        browser.tabs.setCurrentWidget(left)
        begin = time.perf_counter()
        browser.match_pane_scrolling()
        d = browser._page_map
        ready(d, 2)
        end = time.perf_counter()
        s = d.session
        settled(s)
        assert s.linked and not any(o.limited for o in s.outlines) and len(s.path.anchors) == 800
        paint = [timed(d.ribbon.grab) for _ in range(12)]
        search = []
        for value in ("Stop 0570", "", "Stop 03", "", "é", ""):
            search.append(timed(lambda value=value: d.search.setText(value)))
        d.reveal(0, 750)
        d.go.click()
        target = ("document.getElementById('p750').getBoundingClientRect().top - "
                  ".18 * document.scrollingElement.clientHeight")
        wait_until(lambda: abs(js(right, target)) < 2, "full map jump")
        js(right, "document.querySelector('h2').remove()")
        wait_until(lambda: not s.outlines, "evict full map")
        d.close()
        assert not guard.external
    return dict(display=QApplication.platformName(), landmarks=800, read_ms=round((end - begin) * 1000, 2),
                warm_and_cold_grab_ms=paint, filter_ms=search, revisions=filtering(browser))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python without optimization.")
    faulthandler.dump_traceback_later(180, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-limits-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            result = exercise(browser)
    faulthandler.cancel_dump_traceback_later()
    print(json.dumps(result))
