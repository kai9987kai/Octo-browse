"""Inspect the Ridge Line plans and a full library of 250 saves in an offline OctoBrowse window."""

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
from octobrowse.ridge_lesson import GLASS, GLASS_NOTICE, RIDGE, TURN, VAULT
from octobrowse.saved_pages import MAX_COPIES
from tests.live_cortex_smoke import Offline
from tests.live_map_smoke import shot
from tests.live_revision_smoke import TITLE, ready, select
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import inspect_modal


def compact(dialog):
    dialog.resize(500, 465)
    QTest.qWait(130)
    assert not dialog.scroll.horizontalScrollBar().maximum(), dialog.size()
    for i in range(dialog.bar.count()):
        control = dialog.bar.itemAt(i).widget()
        if control:
            rect = control.geometry()
            assert dialog.rect().contains(rect), (control.text(), rect, dialog.rect())


def example(d):
    d.scope.demo.click()
    ready(d)
    assert GLASS in d.detail.quote.toPlainText()

    def read(q):
        assert q.plan.stops == (0, 2, 3, 4, 5)
        assert q.only.isVisible() and q.plan.paragraphs == 9
        shot(q, "reading-plan")
        QTest.keyClick(q.strip, Qt.Key.Key_End)
        assert not q.choice.isEnabled()
        q.only.click()
        assert q.plan.stops == (0, 3, 5)
        QTest.mouseClick(q.strip, Qt.MouseButton.LeftButton, pos=QPoint(round(q.strip.stop_x(2)), 38))
        assert q.plan.stops == (0, 2, 5)
        assert "Absent" in q.quote.toPlainText() and GLASS in q.quote.toPlainText()
        with patch.object(QApplication, "clipboard") as clipboard:
            q.copy.click()
            result = clipboard.return_value.setText.call_args.args[0]
            assert result == q.plan.text()
            assert "3 of 6" in result and "v3" in result and GLASS not in result and RIDGE not in result
        shot(q, "reading-one")
        compact(q)
        shot(q, "reading-compact")
        q.trace.click()

    inspect_modal(d.planner.click, "Reading plan", read, timeout=20)
    assert d.detail.page.id == 3 and not d.detail.place
    assert GLASS in d.detail.summary.text()
    shot(d, "reading-walk")
    d.walk.back.click()
    assert d.detail.page.id == 1 and not d.walk.back.isEnabled()
    d.walk.ahead.click()
    assert d.detail.page.id == 3

    def resume(q):
        assert q.plan.stops == (0, 2, 5) and q.only.isChecked() and q.list.currentRow() == 1
        q.restore.click()
        assert q.plan.stops == (0, 3, 5)

    inspect_modal(d.planner.click, "Reading plan", resume, timeout=20)
    assert d.walk.itinerary.active.stops == (0, 2, 5)

    def compare(q):
        assert q.first.text.toPlainText() == GLASS
        assert q.second.text.toPlainText() == GLASS_NOTICE

    inspect_modal(d.compare.click, "Compare section", compare, timeout=20)
    select(d, "order")
    assert not d.walk.isVisible() and d.walk.itinerary is None

    def reversed_order(q):
        assert q.plan.stops == (0, 3, 4, 5)
        QTest.keyClick(q.strip, Qt.Key.Key_Right)
        assert TURN in q.quote.toPlainText() and VAULT in q.quote.toPlainText()
        assert q.plan.stops[q.list.currentRow()] == 4
        shot(q, "reading-order")
        q.trace.click()

    inspect_modal(d.planner.click, "Reading plan", reversed_order, timeout=20)
    assert d.detail.page.id == 5 and d.detail.turn().before == 3
    assert d.index.mode.currentData() == "order" and d.detail.turn().after == 4
    compact(d)
    d.walk.stop.setFocus()
    QTest.keyClick(d.walk.stop, Qt.Key.Key_Up)
    QTest.qWait(100)
    view = d.scroll.viewport()
    assert view.rect().contains(d.detail.strip.mapTo(view, d.detail.strip.rect().center()))
    shot(d, "reading-walk-compact")
    assert d.detail.page.id == 4 and d.detail.turn().before == 3
    d.walk.end.click()
    assert not d.walk.isVisible() and d.detail.page.id == 4


def dense(d):
    d.scope.run.click()
    ready(d)
    assert len(d.data.versions) == MAX_COPIES

    def visit(q):
        assert q.plan.stops == tuple(range(MAX_COPIES))
        QTest.keyClick(q.strip, Qt.Key.Key_End)
        QTest.keyClick(q.strip, Qt.Key.Key_Left)
        assert q.list.currentRow() == MAX_COPIES - 2 and not q.choice.isEnabled()
        shot(q, "reading-dense")
        compact(q)
        q.trace.click()

    inspect_modal(d.planner.click, "Reading plan", visit, timeout=20)
    assert d.detail.page.id == MAX_COPIES - 1


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    faulthandler.dump_traceback_later(160, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-plan-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            requests = Offline(browser)
            browser.current_browser().page().setUrlRequestInterceptor(requests)
            inspect_modal(browser.open_revision_map, TITLE, example, timeout=60)
            assert not browser.saved_pages.snapshot()
            browser.set_theme("dark", persist=False)
            for i in range(MAX_COPIES):
                body = f"Schedule {i + 1}\n\n" + (TURN if i % 2 else VAULT)
                page = ReadablePage(body, "Alternating saves", RIDGE)
                _, changed = browser.saved_pages.save(page, private=False, now=1_749_945_600 + i)
                assert changed
            before = browser.saved_pages.snapshot()
            inspect_modal(browser.open_revision_map, TITLE, dense, timeout=60)
            assert browser.saved_pages.snapshot() == before and not browser.notes
            assert not requests.external and not browser.archive_workers
    faulthandler.cancel_dump_traceback_later()
    print("Reading plans, adjustable stops, both sides of a reversal and 250 saved versions passed.")
    print("No writes from inspection. No external requests from the test tab. No real profile.")


if __name__ == "__main__":
    main()
