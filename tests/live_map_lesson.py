"""The actual offline lesson, duplicate stops, keyboard controls and visual states."""

from __future__ import annotations

import argparse
import faulthandler
import sys
import tempfile
import time
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, Qt, QUrl
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QScrollArea

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.ridge_article import article
from octobrowse.ridge_lesson import CAR, HEADING, RIDGE
from octobrowse_ui.map_demo import start
from tests.live_map_smoke import settled, shot
from tests.live_revision_smoke import TITLE, ready, select
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import inspect_modal, js, wait_until


def exercise(browser, *, stall=False):
    start(browser)
    lesson = browser._map_demo
    left, right = lesson.views
    try:
        wait_until(lesson.go.isEnabled, "build split lesson", 15)
    except AssertionError:
        print("Lesson loading", lesson.timer.isActive(), lesson.generations, lesson.network.blocked)
        for view in lesson.views:
            print(view.url(), view.property("loading"), view.property("load_ok"),
                  view.property("document_generation"), view.isVisible())
        if d := getattr(browser, "_page_map", None):
            s = d.session
            print(d.status.text(), len(s.outlines), s.busy, getattr(lesson, "stable", None))
            print("settle", lesson.settle.isActive(), "valid", s.valid(),
                  "original", lesson.original_pages(s.docs), "stops", getattr(lesson, "stops", None))
            for doc, sample in zip(s.docs, s.samples, strict=False):
                print(doc.view.size(), doc.view.zoomFactor(), sample.layout.viewport, sample.revision, flush=True)
        raise
    dock = browser._page_map
    session = dock.session
    assert len(lesson.stops) == 8 and session.matches.repeated and session.linked
    assert left.url().toString() == RIDGE + "/1" and right.url().toString() == RIDGE + "/6"
    settled(session)
    shot(browser, "ridge")
    dock.help.click()
    assert dock.tips.isVisible()
    dock.help.click()
    assert not dock.tips.isVisible()
    for i in range(8):
        QTest.keyClick(lesson.go, Qt.Key.Key_Space)
        wait_until(lambda i=i: len(session.past[0]) == i + 1, "jump via lesson")
        assert dock.selection[0] == lesson.stops[i]
        if i in (2, 6):
            assert dock.detail.toPlainText() == HEADING
        if i == 1:
            assert dock.detail.toPlainText() == CAR
            wait_until(lambda: js(right, "Math.abs(document.querySelectorAll('h2')[1]"
                                  ".getBoundingClientRect().top - 0.18 * innerHeight)") < 2, "matched stop")
            shot(browser, "stop")
    assert lesson.index == 0 and lesson.go.text().startswith("First")
    browser.set_theme("dark", persist=False)
    dock.reveal(0, lesson.stops[1])
    dock.back.click()
    wait_until(lambda: dock.forward.isEnabled(), "dark theme state")
    shot(browser, "night")
    browser.resize(950, 631)
    settled(session)
    shot(browser, "small")
    area = dock.findChild(QScrollArea)
    assert area and not area.horizontalScrollBar().maximum(), "Narrow docks must reflow"
    print("Dock viewport", area.viewport().size(), "excess width", area.horizontalScrollBar().maximum())
    browser.resize(1320, 866)

    def example(d):
        wait_until(lambda: d.job or d.data, "start example")
        ready(d)
        if stall:
            wait_until(lambda: not session.busy, "settle the split behind the example")
            session._measure(idle=True)
            assert session.busy == "measure"
            # Block only this disposable GUI, with the two renderer processes still running.
            # Both the reply and its deadline can be queued by the time Qt dispatches events.
            time.sleep(5.3)
            wait_until(lambda: not session.busy, "process replies after GUI stall")
            assert lesson.go.isEnabled() and session.valid(), dock.status.text()
            print("Measurement survived a 5.3 second GUI stall.")
        select(d, "returned")
        assert d.detail.strip.counts == (1, 1, 0, 0, 1, 1)
        QTest.keyClick(d.detail.strip, Qt.Key.Key_End)
        assert d.detail.page.id == 6
        shot(d, "return")
        d.reject()

    inspect_modal(lesson.saves.click, TITLE, example, timeout=30)
    assert lesson.go.isEnabled() and session.valid(), dock.status.text()
    assert not browser.saved_pages.usage().copies
    generation = left.property("document_generation")
    left.setHtml(article(1), QUrl(RIDGE + "/1"))
    wait_until(lambda: left.property("document_generation") > generation and not left.property("loading")
               and left.property("load_ok") and not lesson.go.isEnabled(), "invalidate on same URL replacement")
    session.read(True)
    wait_until(lambda: session.samples and session.valid(), "replacement still maps on request")
    settled(session)
    assert not lesson.go.isEnabled() and not lesson.settle.isActive()
    dock.close()
    assert not lesson.go.isEnabled()
    assert not lesson.network.blocked


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stall", action="store_true", help="Simulate a 5.3 second GUI stall in the modal dialog.")
    args = parser.parse_args()
    faulthandler.dump_traceback_later(100, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-ridge-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            exercise(browser, stall=args.stall)
    faulthandler.cancel_dump_traceback_later()
    print("Ridge Line, both guides, eight stops and six versions passed. Zero external requests.")


if __name__ == "__main__":
    main()
