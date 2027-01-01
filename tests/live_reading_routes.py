"""Follow a plan through chosen dates in a real, isolated offline window, including a full library."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QPoint, QStandardPaths, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.readability import ReadablePage
from octobrowse.ridge_lesson import RIDGE
from tests.live_cortex_smoke import Offline
from tests.live_map_smoke import shot
from tests.live_reading_plan import compact
from tests.live_revision_smoke import TITLE, ready
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import inspect_modal

PASSES = ("Red line", "Blue line", "Green line")
WIDE = 3 ** 82 * 2


def reflow(dialog, name):
    vp = dialog.scroll.viewport()

    def visible(widget):
        clip = vp if vp.isAncestorOf(widget) else dialog
        bounds = widget.rect().translated(widget.mapTo(clip, QPoint()))
        assert widget.visibleRegion().boundingRect() == widget.rect(), (name, dialog.size(), widget.text(), bounds)
        assert clip.rect().contains(bounds), (name, dialog.size(), widget.text(), bounds, clip.rect())

    for width in (480, 645, 744, 787, 940, 1200, 880):
        dialog.resize(width, 475 if width < 700 else 600)
        QTest.qWait(80)
        assert not dialog.scroll.horizontalScrollBar().maximum(), (dialog.size(), name)
        assert dialog.list.currentRow() >= 0
        area = dialog.list.viewport().rect()
        row = dialog.list.visualItemRect(dialog.list.currentItem())
        assert area.top() <= row.top() <= row.bottom() <= area.bottom(), (name, width, row, area)
        assert dialog.list.isVisible() and dialog.toggle.isVisible()
        visible(dialog.toggle)
        if dialog.narrow:
            visible(dialog.switch)
            assert dialog.switch.isVisible() and not dialog.preview.isVisible()
            original = dialog.choices
            dialog.switch.click()
            QTest.qWait(60)
            assert dialog.preview.isVisible() and not dialog.list.isVisible()
            assert not dialog.scroll.horizontalScrollBar().maximum()
            visible(dialog.switch)
            QTest.keyClick(dialog.preview, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
            QTest.qWait(25)
            visible(dialog.switch)
            QTest.keyClick(dialog.preview, Qt.Key.Key_Home, Qt.KeyboardModifier.ControlModifier)
            if width == 480:
                shot(dialog, f"routes-{name}-review")
            dialog.switch.click()
            QTest.qWait(60)
            assert dialog.list.isVisible() and dialog.choices is original
        else:
            assert dialog.preview.isVisible() and not dialog.switch.isVisible()
        for control in (dialog.undo, dialog.clear, dialog.apply, dialog.close_button):
            assert dialog.rect().contains(control.geometry()), (control.text(), control.geometry(), dialog.rect())
        if width in (480, 880):
            shot(dialog, f"routes-{name}-{width}")


def coordinated(d):
    d.scope.run.click()
    ready(d)
    assert len(d.data.versions) == 6

    def choose(q):
        original = q.plan
        assert original.stops == (0, 2, 4, 5) and 1 not in original.options(1)

        def dates(r):
            assert r.choices.through == (3, 1, 2, 2, 1, 3)
            assert not r.apply.isEnabled()
            QTest.mouseClick(r.chart, Qt.MouseButton.LeftButton, pos=QPoint(round(r.chart.position(1)), 67))
            assert r.list.currentRow() == 1
            QTest.keyClick(r.list, Qt.Key.Key_Space)
            assert r.choices.preview.stops == (0, 1, 3, 5) and q.plan is original
            shot(r, "routes-shift")
            r.list.setCurrentRow(4)
            assert "add one visit" in r.hint.text()
            r.toggle.click()
            assert r.choices.total == 2 and len(r.choices.preview.stops) == 5
            reflow(r, "both")
            r.clear.click()
            assert r.choices.preview == original
            r.undo.click()
            assert r.choices.preview.included == (1, 4)
            r.undo.click()
            assert r.choices.preview.included == (1,)
            r.list.setCurrentRow(1)
            r.apply.click()

        inspect_modal(q.include.click, "Include saves", dates, timeout=30)
        assert q.plan.stops == (0, 1, 3, 5) and q.list.currentRow() == 1 and q.restore.isEnabled()
        assert not q.choice.isEnabled()
        compact(q)
        shot(q, "routes-request")
        q.only.click()
        assert not q.plan.included
        q.only.click()
        assert q.plan.included == (1,)
        with patch.object(QApplication, "clipboard") as cb:
            q.copy.click()
            text = cb.return_value.setText.call_args.args[0]
        assert "You included v2" in text and all(value not in text for value in (*PASSES, RIDGE, "2025-"))
        q.trace.click()

    inspect_modal(d.planner.click, "Reading plan", choose, timeout=40)
    assert d.walk.itinerary.active.included == (1,) and d.detail.page.id == 2
    d.walk.ahead.click()
    assert d.detail.page.id == 4 and d.walk.stop.currentIndex() == 2

    def resume(q):
        assert q.plan.included == (1,) and q.list.currentRow() == 2

        def cancel(r):
            r.clear.click()
            assert not r.choices.preview.included
            QTest.keyClick(r, Qt.Key.Key_Escape)

        inspect_modal(q.include.click, "Include saves", cancel)
        assert q.plan.stops == (0, 1, 3, 5) and q.plan.included == (1,)
        q.restore.click()
        assert q.plan.stops == (0, 2, 4, 5) and not q.plan.included
        q.close_button.click()

    inspect_modal(d.planner.click, "Reading plan", resume, timeout=15)
    assert d.walk.itinerary.active.included == (1,)
    d.scope.last.setCurrentIndex(4)
    assert d.walk.itinerary is None and d.data is None


def boundary(d):
    d.scope.run.click()
    ready(d)
    assert len(d.data.versions) == 250

    def read(q):
        assert len(q.plan.stops) == 85

        def preview(r):
            assert r.choices.total == WIDE
            QTest.keyClick(r.list, Qt.Key.Key_End)
            assert not r.toggle.isEnabled()
            QTest.keyClick(r.list, Qt.Key.Key_Up)
            assert r.list.currentRow() == 248
            assert r.choices.through[248] == WIDE // 2
            r.toggle.click()
            assert r.choices.total == WIDE // 2
            reflow(r, "large")
            assert f"{WIDE // 2:,}" in r.preview.toPlainText()
            r.apply.click()

        inspect_modal(q.include.click, "Include saves", preview, timeout=30)
        assert q.plan.included == (248,) and q.list.currentRow() == 83
        q.trace.click()

    inspect_modal(d.planner.click, "Reading plan", read, timeout=40)
    assert d.detail.page.id == 249
    d.walk.ahead.click()
    assert d.detail.page.id == 250 and not d.walk.ahead.isEnabled()


def main():
    if not __debug__:
        raise ValueError("Run without optimization.")
    faulthandler.dump_traceback_later(180, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    short = [tuple(PASSES[j] for j in range(3) if j + 1 <= i <= j + 2) for i in range(6)]
    long = [()] + [(f"Passage {j + 1}",) for j, n in enumerate([3] * 82 + [2]) for _ in range(n)] + [()]
    with tempfile.TemporaryDirectory(prefix="octo-routes-", ignore_cleanup_errors=True) as folder:
        for rows, inspect, theme in ((short, coordinated, "light"), (long, boundary, "dark")):
            with window(Path(folder) / theme) as browser:
                requests = Offline(browser)
                browser.current_browser().page().setUrlRequestInterceptor(requests)
                browser.set_theme(theme, persist=False)
                for i, words in enumerate(rows):
                    page = ReadablePage("\n\n".join(("Tram services", *words)), f"Notice {i + 1}", RIDGE)
                    _, saved = browser.saved_pages.save(page, private=False, now=1_749_945_600 + i * 86400)
                    assert saved
                before = browser.saved_pages.snapshot()
                inspect_modal(browser.open_revision_map, TITLE, inspect, timeout=90)
                assert browser.saved_pages.snapshot() == before and not browser.notes
                assert not requests.external and not browser.archive_workers
    faulthandler.cancel_dump_traceback_later()
    print("Two coordinated stops, additional visit, undo, cancel, resume and 250 saves passed.")
    print("Two themes, seven widths, unchanged snapshots and zero external requests on test tabs.")


if __name__ == "__main__":
    main()
