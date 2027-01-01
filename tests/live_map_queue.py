"""Deliver a real measurement after a later driver scroll. No sleeps to manufacture event order."""

from __future__ import annotations

import faulthandler
import json
import math
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths
from PyQt6.QtTest import QSignalSpy
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse_ui.map_session import MapSession
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_map_smoke import FIELD, MOVE, article, at, ready, settled
from tests.live_workflow_smoke import js, wait_until
from tests.live_trails_smoke import window


def quiet(session):
    wait_until(lambda: not (session.busy or session.clock.isActive() or session.dirty), "finish the map batch")
    assert session.valid() and session.linked


def delayed(session, side, row):
    """Leave one real page's measurement in transit until the next scroll signal arrives."""
    quiet(session)
    left, right = (d.view for d in session.docs)
    driver, follower = (right, left) if side else (left, right)
    page = driver.page()
    original = page.runJavaScript
    held = []
    before = js(follower, "scrollY")
    assert session.driver == side and not at(driver, row)

    def hold(program, world, receive):
        original(program, world, lambda result: held.append((receive, result)))

    quiet(session)
    with patch.object(page, "runJavaScript", side_effect=hold) as intercept:
        session._poll()
        intercept.assert_called_once()
    wait_until(lambda: bool(held), "capture the idle position")
    receive, previous = held.pop()
    assert not held and session.busy == "measure" and not session.dirty
    driven = QSignalSpy(page.scrollPositionChanged)
    followed = QSignalSpy(follower.page().scrollPositionChanged)
    js(driver, MOVE % row)
    wait_until(lambda: len(driven) and at(driver, row) and session.dirty and session.follow, "queue a newer scroll")
    assert js(follower, "scrollY") == before and session.busy == "measure"
    receive(previous)
    quiet(session)
    after = js(follower, "scrollY")
    if abs(before - after) > 2:
        # Chromium can answer scrollY before Qt dispatches the corresponding
        # signal. Finish this step before making the follower the next driver.
        wait_until(lambda: len(followed), "receive the follower's scroll notification")
        quiet(session)
        assert js(follower, "scrollY") == after
    assert at(driver, row) and not session.paused
    return dict(driver=side, row=row, stayed=abs(before - after) <= 2, arrived=at(follower, row))


def handoff(browser, views):
    """A trailing follower signal reaches the map just after the user switches panes."""
    left, right = views
    tabs = browser.tabs
    tabs.setCurrentWidget(left)
    for view, height in zip(views, (4800, 30), strict=True):
        js(view, f"document.getElementById('0').nextElementSibling.style.height='{height}px'; scrollTo(0,0)")
    held = []
    original = MapSession._scrolled
    armed = False

    def deliver(session, side, *args):
        if armed and side == 1:
            held.append((session, side, args))
        else:
            original(session, side, *args)

    with patch.object(MapSession, "_scrolled", deliver):
        browser.match_pane_scrolling()
        dock = browser._page_map
        ready(dock, 2)
        session = dock.session
        settled(session)
        session.watch.stop()
        quiet(session)
        dock.pause.click()
        quiet(session)
        assert session.driver == 0 and not session.cautious
        path = session.path
        # Put the ideal follower position between two display pixels. Rounding
        # either way would move the original by many pixels if sent back.
        i = max(range(1, len(path.anchors)), key=lambda j:
                (path.left[j + 1] - path.left[j]) / (path.right[j + 1] - path.right[j]))
        span = (path.left[i + 1] - path.left[i]) / (path.right[i + 1] - path.right[i])
        assert span > 40
        mid = (path.right[i] + path.right[i + 1]) / 2
        scale = js(right, "devicePixelRatio")
        target = (math.floor(mid * scale) + .44) / scale
        position = path.project(target, reverse=True)
        armed = True
        js(left, f"scrollTo(0,{position})")
        wait_until(lambda: held and not session.busy, "capture the follower's scroll signal")
        quiet(session)
        armed = False
        before = js(left, "scrollY")
        follower = js(right, "scrollY")
        projected = path.project(follower, reverse=True)
        assert abs(before - position) < 2 and abs(follower - target) < 2
        assert abs(projected - before) > 3
        tabs.setCurrentWidget(right)
        tabs.active_pair.scroll.driver(right)
        assert session.driver == 1
        for owner, index, args in held:
            assert owner is session
            original(owner, index, *args)
        quiet(session)
        after = js(left, "scrollY")
        js(right, "scrollBy(0,140)")
        wait_until(lambda: abs(js(left, "scrollY") - after) > 5, "follow a real movement in the other direction")
        quiet(session)
        actual = js(left, "scrollY")
        expected = path.project(js(right, "scrollY"), reverse=True)
        assert abs(actual - expected) < 2
        dock.close()
        assert not session.docs
        return dict(source=before, target=follower, reverse=projected, after_switch=after,
                    after_scroll=actual, expected=expected, notifications=len(held))


def exercise(browser):
    requests = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(requests)

    with patch.object(browser, "_wire_browser", side_effect=isolate):
        tabs = browser.tabs
        views = [tab(browser, f"shore-{i}", article(i)) for i in range(2)]
        tabs.setCurrentWidget(views[0])
        assert tabs.split(*views)
        browser.match_pane_scrolling()
        dock = browser._page_map
        ready(dock, 2)
        session = dock.session
        settled(session)
        # Trigger every idle poll ourselves. A periodic poll must not take its place.
        session.watch.stop()
        checks = []
        for side, row in ((0, 3), (1, 5), (0, 2), (1, 6)):
            driver = views[side]
            tabs.setCurrentWidget(driver)
            tabs.active_pair.scroll.driver(driver)
            checks.append(delayed(session, side, row))
        assert all(js(v, "document.querySelector('input').value") == FIELD for v in views)
        assert not requests.external
        dock.close()
        assert not session.docs
        switched = handoff(browser, views)
        assert all(js(v, "document.querySelector('input').value") == FIELD for v in views)
        assert not requests.external
    return dict(moves=checks, external_requests=requests.external, handoff=switched)


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    faulthandler.dump_traceback_later(120, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-replies-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            result = exercise(browser)
    faulthandler.cancel_dump_traceback_later()
    print(json.dumps(result, indent=2), flush=True)
    assert all(item["arrived"] and not item["stayed"] for item in result["moves"])
    assert result["handoff"]["source"] == result["handoff"]["after_switch"]


if __name__ == "__main__":
    main()
