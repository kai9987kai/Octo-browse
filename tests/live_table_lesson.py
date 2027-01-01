"""Drive the actual lesson, including its second and third entries, and invalidate its sources."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.post_lesson import ROOT, page
from octobrowse_ui.table_demo import start
from tests.live_tables_smoke import active, shot
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import js, load, wait_until


def exercise(browser):
    start(browser)
    lesson = browser._table_demo
    a, b = lesson.views

    def open_activity(i):
        if i:
            lesson.buttons[i].click()
        wait_until(lambda: getattr(browser, "_table_lens", None) and browser._table_lens.join,
                   "open the two verified tables", 40)
        lens = active(browser)
        assert len(lens.session.docs) == 2 and lens.eligible()
        assert lens.source(0).item.index == lens.source(1).item.index == i
        return lens

    lens = open_activity(0)
    assert lens.tabs.currentWidget() is lens.mix and lens.mix.breakdown.reversal
    note = lens.mix.report().render(True)
    assert "−46 pp" in note and "−56 pp" in note and ROOT not in note
    QTest.keyClick(lens.mix.plot, Qt.Key.Key_Home)
    assert "83% → 93%" in lens.mix.dynamic.text()
    lens.mix.half.click()
    shot(lens, "delivery")
    lens.close()
    assert not js(a, "!!globalThis.__octoTables")
    shot(browser, "harbor")
    lens = open_activity(1)
    assert lens.tabs.currentWidget() is lens.totals and lens.join.keys == ((0, 0), (1, 1))
    lens.totals.buttons[1].click()
    assert "4300 g" in lens.totals.result.text()
    lens.choose[0].click()
    lens.explore.fields.setCurrentIndex(2)
    lens.explore.mode.setCurrentText("Above")
    lens.explore.query.setText("0.5 kg")
    lens.tabs.setCurrentWidget(lens.groups)
    lens.groups.amount.setCurrentIndex(2)
    assert lens.groups.data.groups[0].members == (0, 1)
    assert "3800 g" in lens.groups.summary.text()
    shot(lens, "groups")
    lens.groups.entries.focus_cell(1, 0)
    lens.groups.inspect.click()
    assert lens.explore.position() == (1, 2)
    assert lens.explore.indices == (0, 1, 2)
    assert "row 4, cell 2" in lens.explore.note()
    lens.jump.click()
    wait_until(lambda: "_table_lens" not in vars(browser), "show North at dusk")
    assert browser.current_browser() is a and js(a, "scrollY") > 0
    lens = open_activity(2)
    lens.mix.plot.setValue(0)
    assert "60% → 70%" in lens.mix.dynamic.text()
    lens.mix.tie.click()
    assert "60% → 60%" in lens.mix.dynamic.text()
    shot(lens, "crossing")
    lens.close()
    # Identity and generation are both required. Identical markup is insufficient.
    load(b, page(1), ROOT + "/dispatch/1")
    lesson.buttons[0].click()
    QTest.qWait(120)
    assert "_table_lens" not in vars(browser)
    assert not js(a, "!!globalThis.__octoTables") and not js(b, "!!globalThis.__octoTables")
    assert not lesson.network.blocked and not browser.notes and not browser.saved_pages.usage().copies


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization.")
    faulthandler.dump_traceback_later(135, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="table-lesson-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            exercise(browser)
    faulthandler.cancel_dump_traceback_later()
    print("Three split table lessons, controls, member drilldown and invalidation passed. No external requests.")
