"""End-to-end Table Lens. Local pages, disposable profile and no system clipboard writes."""

from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.post_lesson import cargo, page, rates
from octobrowse.table_files import read
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_trails_smoke import actions, command, window
from tests.live_workflow_smoke import inspect_modal, js, wait_until


def shot(widget, name):
    if place := os.environ.get("OCTO_46_SHOTS"):
        Path(place).mkdir(exist_ok=True, parents=True)
        QTest.qWait(100)
        assert widget.grab().save(str(Path(place) / (name + ".png")))


def active(browser):
    wait_until(lambda: "_table_lens" in vars(browser) and browser._table_lens.isVisible(), "Table Lens")
    dialog = browser._table_lens
    dialog.move(-4000, -4000)
    dialog.resize(1050, 820)
    return dialog


def local_tools(browser, root):
    command(browser, "Table Lens")()
    lens = active(browser)
    assert not lens.session.docs and lens.welcome.isVisible()
    shot(lens, "start")
    lens.welcome.start.click()
    assert not lens.session.docs and lens.tabs.currentWidget() is lens.mix
    m = lens.mix
    assert m.breakdown.reversal and "55% → 65%" in m.dynamic.text()
    shot(lens, "mix")
    QTest.keyClick(m.plot, Qt.Key.Key_End)
    assert m.plot.share == 1 and "27% → 37%" in m.dynamic.text()
    QTest.keyClick(m.plot, Qt.Key.Key_Home)
    assert m.plot.share == 0 and "83% → 93%" in m.dynamic.text()
    m.half.click()
    assert m.plot.share == Fraction(1, 2) and not m.tie.isEnabled()
    lens.examples.menu().actions()[2].trigger()
    assert m.tie.isEnabled()
    QTest.keyClick(m.plot, Qt.Key.Key_Left)
    m.tie.click()
    assert "Exact tie" in m.dynamic.text()
    lens.examples.menu().actions()[1].trigger()
    totals = lens.totals
    assert "4400 g" in totals.result.text()
    totals.buttons[0].click()
    assert "4200 g" in totals.result.text()
    QTest.keyClick(totals.grid, Qt.Key.Key_Space)
    assert "3900 g" in totals.result.text(), totals.result.text()
    totals.buttons[1].click()
    assert "4300 g" in totals.result.text()
    shot(lens, "totals")
    lens.tabs.setCurrentWidget(lens.compare)
    compare = lens.compare
    compare.show_only.setCurrentText("Same amount")
    assert len(compare.indices) == 1
    compare.second.click()
    assert lens.side == 1 and lens.explore.position() == (1, 2)
    assert "row 4, cell 3" in lens.explore.note()
    lens.choose[0].click()
    lens.tabs.setCurrentWidget(lens.columns)
    lens.columns.grid.focus_cell(2, 0)
    lens.columns.high.click()
    explore = lens.explore
    assert explore.position() == (0, 2)
    explore.order.setCurrentText("Descending")
    explore.mode.setCurrentText("Above")
    explore.query.setText("500 g")
    assert explore.indices == (0, 2, 1)
    explore.grid.focus_cell(2, 2)
    assert "row 4, cell 1" in explore.note()
    shot(lens, "explore")
    with patch.object(QApplication, "clipboard") as clipboard:
        lens.copy.click()
        assert "row 4, cell 1" in clipboard.return_value.setText.call_args.args[0]
    snapshot = root / "export.octotable"

    def save(dialog):
        assert not dialog.details.isVisible()
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(snapshot), "")):
            dialog.save.click()
        assert read(snapshot) == cargo()[0]

    inspect_modal(lens.save.click, "Review offline export", save)
    lens.reset()
    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(snapshot), "")):
        inspect_modal(lambda: lens.from_file(0), "Preview table", lambda d: d.use.click())
    assert lens.source(0).table == cargo()[0] and not lens.source(1)
    second = root / "mail.tsv"
    second.write_bytes(b"Shift\tLocation\tGrams\nDawn\tWest\t1.4 kg\nDusk\tNorth\t800 g\n")
    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(second), "")):
        inspect_modal(lambda: lens.from_file(1), "Preview table", lambda d: d.use.click())

    def match(dialog):
        dialog.choose.setCurrentIndex(0)
        dialog._apply(0)
        for pair, (a, b) in zip(dialog.controls[:2], ((1, 2), (2, 1)), strict=True):
            pair[0].setCurrentIndex(a)
            pair[1].setCurrentIndex(b)
        assert dialog.match.counts["Paired"] == 2
        dialog.use.click()

    inspect_modal(lens.keys.click, "Match rows", match)
    compare.value.a.setCurrentIndex(1)
    compare.value.b.setCurrentIndex(1)
    assert len(compare.indices) == 4
    report = root / "comparison.html"

    def export(dialog):
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(report), "")), \
                patch.object(QFileDialog, "getOpenFileName", return_value=(str(report), "")):
            dialog.save.click()
            assert b"North" not in report.read_bytes()
            dialog.details.click()
            dialog.check.click()
            assert "differs" in dialog.status.text()
            dialog.save.click()
            assert b"North" in report.read_bytes()
            dialog.check.click()
            assert "Exact match" in dialog.status.text()

    inspect_modal(lens.report.click, "Review offline export", export)
    lens.close_button.click()
    assert "_table_lens" not in vars(browser)


def exercise(browser, root):
    assert "octobrowse_ui.table_lens" not in sys.modules
    shortcuts = actions(browser)
    for name in ("Table Lens", "Compare Pane Tables"):
        assert any(a.text().startswith(name) for a in browser.findChildren(QAction))
    requests = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(requests)

    with patch.object(browser, "_wire_browser", side_effect=isolate):
        private = tab(browser, "private", "<p>HIDDEN_466</p>", private=True)
        command(browser, "Table Lens")()
        assert "_table_lens" not in vars(browser)
        left = tab(browser, "april", page(0))
        local_tools(browser, root)
        browser.open_table_lens()
        lens = active(browser)
        lens.single.click()
        wait_until(lambda: not lens.session.busy, "single scan")
        assert lens.source(0).table == rates()[0] and len(lens.options[1]) == 3
        lens.pickers[1].setCurrentIndex(2)
        assert lens.source(1).table == cargo()[0]
        browser.tabs.setCurrentWidget(private)
        assert "_table_lens" not in vars(browser)
        right = tab(browser, "may", page(1))
        browser.tabs.setCurrentWidget(left)
        assert browser.tabs.split(left, right)
        browser.tabs.setCurrentWidget(left)
        wait_until(lambda: left.isVisible() and right.isVisible(), "both panes")
        command(browser, "Compare Pane Tables")()
        lens = active(browser)
        wait_until(lambda: lens.session.scans and not lens.session.busy, "two scans")
        assert not lens.join
        inspect_modal(lens.keys.click, "Match rows", lambda d: d.use.click())
        assert lens.join.keys == ((0, 0),) and lens.mix.breakdown.reversal
        lens.pickers[0].setCurrentIndex(2)
        lens.pickers[1].setCurrentIndex(2)
        assert not lens.join

        def preview(dialog):
            shot(dialog, "keys")
            assert dialog.match.keys == ((0, 0), (1, 1))
            dialog.use.click()

        inspect_modal(lens.keys.click, "Match rows", preview)
        assert lens.join.counts["Paired"] == 3
        shot(lens, "compare")
        lens.compare.grid.focus_cell(1, 2)
        lens.compare.second.click()
        assert lens.side == 1 and lens.explore.position() == (1, 2)
        assert lens.session.docs[lens.source(1).pane].view is right
        lens.jump.click()
        wait_until(lambda: "_table_lens" not in vars(browser), "verify original address")
        assert not js(right, "!!globalThis.__octoTables"), "right renderer retained script"
        assert not js(left, "!!globalThis.__octoTables"), "left renderer retained script"
        assert browser.current_browser() is right, "focus after cell jump"
        assert not requests.external and actions(browser) == shortcuts
        assert browser.save_settings()
        assert "HIDDEN_466" not in browser.store.path.read_text(encoding="utf-8")


def main():
    if not __debug__:
        raise ValueError("Run without optimization.")
    faulthandler.dump_traceback_later(130, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="table-desktop-", ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        with window(root / "profile") as browser:
            exercise(browser, root)
    faulthandler.cancel_dump_traceback_later()
    print("Table Lens menu, local files, examples, reports, real split and cell return passed. No external requests.")


if __name__ == "__main__":
    main()
