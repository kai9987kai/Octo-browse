"""Exercise the isolated lesson in WebEngine at two window sizes, without touching user profiles."""

from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.cortex.storage import NAME
from octobrowse.cortex.tutorial import REPORT_A, REPORT_B
from octobrowse.cortex_positions import PolicyStatus
from octobrowse_ui.cortex.demo import ADDRESS, start
from octobrowse_ui.cortex.next_evidence import DISTINCT
from octobrowse_ui.cortex.two import TWO
from tests.live_cortex_smoke import Offline, snap, wait_result
from tests.live_workflow_smoke import js, wait_until


def compare_orders(browser, lab) -> None:
    lab.tabs.setCurrentWidget(lab.explore)
    lab.explore.query.setText("Harbor nesting pairs")
    QTest.keyClick(lab.explore.query, Qt.Key.Key_Return)
    result = wait_result(lab)
    lab.compare.begin()
    lab.compare.manual.items.setCurrentRow(0)
    assert lab.compare.manual.a and lab.compare.manual.b
    lab.compare.entry.setText("Review where the count stopped.")
    lab.compare.add_note.click()
    assert lab.compare.notes
    lab.compare.entry.setText("Unfinished edit")
    lab.tabs.setCurrentWidget(lab.inspection)
    lab.inspection.mode.setCurrentIndex(0)
    lab.inspection.go.click()
    trail = lab.inspection.trail
    assert len(trail.visited) == 1
    lab.tabs.setCurrentWidget(lab.explore)
    lab.explore.hits.setCurrentRow(2)
    snap(browser, "harbor-rank-button")
    assert lab.explore.rankings.isEnabled()
    QTest.keyClick(lab.explore.rankings, Qt.Key.Key_Space)
    ranks = lab.rankings
    assert ranks
    wait_until(lambda: not ranks.pending, "ranking comparison")
    assert ranks.positions.status == PolicyStatus.OPTIONAL and not ranks.positions.pico
    assert ranks.positions.cortex == (1, 2, 7, 3, 4, 5, 6, 8, 9)
    assert ranks.selected() == 2 and ranks.quote.toPlainText() == result.original[2].part.quote
    QTest.keyClick(ranks.moved, Qt.Key.Key_Space)
    assert ranks.table.rowCount() == 5 and ranks.selected() == 2
    assert "Original #3" in ranks.detail.text() and "Cortex #7" in ranks.detail.text()
    snap(ranks, "harbor-rankings")
    QTest.keyClick(ranks.policy, Qt.Key.Key_Space)
    wait_until(lambda: not ranks.pending, "policy comparison")
    if os.environ.get("OCTO_REQUIRE_PICO") == "1":
        assert ranks.positions.status == PolicyStatus.READY
    if ranks.positions.pico:
        assert ranks.method.currentText() == "PICO"
        assert ranks.positions.pico == (1, 2, 7, 4, 3, 6, 5, 8, 9)
    else:
        assert ranks.positions.status == PolicyStatus.UNAVAILABLE and ranks.method.currentText() == "Cortex"
    assert lab.result is result and lab.current() is result.original[2]
    ranks.resize(530, 425)
    QTest.qWait(80)
    for action in (ranks.show_row, ranks.close_button):
        assert action.width() >= action.minimumSizeHint().width()
    QTest.keyClick(ranks.method, Qt.Key.Key_Home)
    QTest.keyClick(ranks.table, Qt.Key.Key_Home, Qt.KeyboardModifier.ControlModifier)
    assert ranks.selected() == 3 and ranks.quote.toPlainText() == result.original[3].part.quote
    QTest.keyClick(ranks.show_row, Qt.Key.Key_Space)
    assert not lab.rankings and lab.current() is result.original[3]
    assert lab.inspection.trail == trail and lab.result is result
    assert lab.compare.notes and lab.compare.entry.text() == "Unfinished edit"
    assert not lab.learning.receipt and not lab.learning.ledger.entries
    print("Order comparison, moves, original citation, unfinished comment and inspection trail passed.")


def run(browser, folder: Path) -> None:
    offline = Offline(browser)
    browser.profile.setUrlRequestInterceptor(offline)
    view = start(browser)
    lab = browser._cortex_dock
    browser.show()
    wait_until(lambda: view.property("sample_ready") and lab.isVisible(), "local article")
    assert view.url().toString() == ADDRESS and browser.security_badge.text() == "Sample"
    result = wait_result(lab)
    assert result.ranked == result.original and not result.scores and not lab.learning.opt_in.isChecked()
    assert js(view, "Array.from(document.querySelectorAll('article p'),n => n.textContent)") == [REPORT_A, REPORT_B]
    assert not js(view, "document.querySelectorAll('script,form,link,iframe,img,object,video,audio').length")
    assert js(view, "document.documentElement.scrollWidth <= window.innerWidth + 1")
    assert view.height() > 105 and lab.height() > 200
    # Chromium can finish DOM loading several frames before its compositor presents the article.
    if QApplication.platformName() == "windows":
        wait_until(lambda: view.grab().toImage().pixelColor(12, 12).red() < 80, "painted local chart")
    snap(browser, "harbor-explore")
    lab.tabs.setCurrentWidget(lab.compare)
    assert "42 nests" in lab.compare.a.quote.toPlainText() and "37 nests" in lab.compare.b.quote.toPlainText()
    QTest.keyClick(lab.compare.words, Qt.Key.Key_Space)
    assert "42" in [s.cursor.selectedText() for s in lab.compare.a.quote.extraSelections()]
    assert "37" in [s.cursor.selectedText() for s in lab.compare.b.quote.extraSelections()]
    snap(browser, "harbor-compare")
    lab.tabs.setCurrentWidget(lab.explore)
    QTest.keyClick(lab.explore.pair, Qt.Key.Key_Space)
    pair = lab.compare.manual
    assert lab.tabs.currentWidget() is lab.compare and pair.right.isChecked()
    assert pair.a == lab.current().part and pair.b is None
    QTest.keyClicks(pair.filter, "newsletter")
    # Three title matches plus the reprinted paragraph that names the newsletter.
    assert pair.items.count() == 4 and [p.source.key for p in pair.choices].count("relay") == 1
    QTest.keyClick(pair.items, Qt.Key.Key_Home)
    assert pair.b and "37 nests" in pair.b.quote
    snap(browser, "harbor-manual")
    QTest.keyClick(pair.swap, Qt.Key.Key_Space)
    assert pair.a and "37 nests" in pair.a.quote and not pair.filter.text()
    QTest.keyClick(lab.compare.b.open, Qt.Key.Key_Space)
    assert lab.tabs.currentWidget() is lab.explore and lab.current().part == pair.b
    assert lab.result is result and not lab.learning.opt_in.isChecked()
    lab.compare.kind.setCurrentIndex(0)
    lab.tabs.setCurrentWidget(lab.inspection)
    QTest.keyClick(lab.inspection.go, Qt.Key.Key_Space)
    snap(browser, "harbor-next")
    QTest.keyClick(lab.inspection.go, Qt.Key.Key_Space)
    assert "37 nests" in lab.inspection.quote.toPlainText()
    trail = lab.inspection.trail
    current = view.url()
    QTest.keyClick(lab.inspection.mode, Qt.Key.Key_End)
    QTest.keyClick(lab.inspection.mode, Qt.Key.Key_Up)
    assert lab.inspection.mode.currentText() == DISTINCT
    assert lab.inspection.alternates.count() == 1 and lab.inspection.offer.index == 3
    assert lab.inspection.review.isVisible() and lab.inspection.trail == trail
    snap(browser, "harbor-distinct")
    QTest.keyClick(lab.inspection.review, Qt.Key.Key_Space)
    assert lab.tabs.currentWidget() is lab.compare and pair.a and pair.b
    assert pair.a.quote == pair.b.quote and pair.a.source.key != pair.b.source.key
    assert lab.selection.resolves(pair.a) and lab.selection.resolves(pair.b)
    assert view.url() == current and lab.inspection.trail == trail and lab.result is result
    lab.compare.kind.setCurrentIndex(0)
    lab.tabs.setCurrentWidget(lab.inspection)
    QTest.keyClick(lab.inspection.mode, Qt.Key.Key_Home)
    assert lab.inspection.mode.currentIndex() == 0 and lab.inspection.alternates.count() == 0
    print("Distinct rank keyboard, review pair, original citations and unchanged trail passed.")
    lab.tabs.setCurrentWidget(lab.forge)
    QTest.keyClick(lab.forge.start, Qt.Key.Key_Space)
    assert lab.forge.preview
    lab.forge.contrast.setCurrentIndex(2)
    lab.forge.size.setCurrentIndex(3)
    lab.forge.space.setCurrentIndex(2)
    snap(browser, "harbor-preview")
    assert lab.forge.before.toPlainText() == lab.forge.after.toPlainText() == REPORT_A
    assert "PageForge" in lab.status.text()
    lab.tabs.setCurrentWidget(lab.model_panel)
    assert result.backend in lab.status.text()
    lab.model_panel.report.setCurrentIndex(1)
    assert lab.model_panel.card.bars[1][1].text() == "0.894"
    snap(browser, "harbor-benchmarks")
    browser.resize(980, 700)
    browser.resizeDocks([lab], [354], Qt.Orientation.Vertical)
    browser.set_theme("dark", persist=False)
    QTest.qWait(400)
    assert browser.width() <= 1000
    for index in range(lab.tabs.count()):
        widget = lab.tabs.widget(index)
        lab.tabs.setCurrentIndex(index)
        QTest.qWait(100)
        for button in widget.findChildren(QPushButton):
            if button.isVisibleTo(widget):
                assert button.width() >= button.minimumSizeHint().width(), (index, button.text())
        assert js(view, "document.documentElement.scrollWidth <= window.innerWidth + 1")
        snap(browser, f"compact-{index}")
    # The Lab may scroll at this size, but it must not widen the main window.
    browser.resize(700, 660)
    lab.tabs.setCurrentWidget(lab.inspection)
    lab.inspection.mode.setCurrentText(DISTINCT)
    QTest.qWait(120)
    assert lab.inspection.review.isVisible()
    assert lab.inspection.review.width() >= lab.inspection.review.minimumSizeHint().width()
    assert browser.width() <= 720
    lab.inspection.mode.setCurrentIndex(0)
    lab.tabs.setCurrentWidget(lab.learning)
    QTest.qWait(120)
    assert browser.width() <= 720 and lab.learning.horizontalScrollBar().maximum() > 0
    lab.learning.ensureWidgetVisible(lab.learning.erase_all)
    assert lab.learning.horizontalScrollBar().value() > 0
    assert lab.disable_button.isVisible()
    lab.tabs.setCurrentWidget(lab.explore)
    lab.explore.query.setFocus()
    lab.explore.query.selectAll()
    question = "Who counted nesting pairs at dawn? Which newsletter lists a correction?"
    QTest.keyClicks(lab.explore.query, question)
    QTest.keyClick(lab.explore.query, Qt.Key.Key_Return)
    joint = wait_result(lab)
    assert joint.request.query == question and joint.insufficient
    panel = lab.inspection
    assert lab.explore.check_parts.isVisible() and panel.mode.currentIndex() == 0
    QTest.keyClick(lab.explore.check_parts, Qt.Key.Key_Space)
    assert lab.tabs.currentWidget() is panel
    review = panel.two
    assert panel.mode.currentText() == TWO and review.plan is None and not lab.queue.active
    assert "Who counted" in review.parts.toPlainText() and "newsletter" in review.parts.toPlainText()
    assert browser.width() <= 720 and review.run.isVisible()
    QTest.keyClick(review.run, Qt.Key.Key_Space)
    wait_until(lambda: review.plan is not None and panel.go.isEnabled(), "separate question checks")
    assert not panel.trail.visited and lab.result is joint and panel.go.text().endswith(" A")
    browser.resize(1320, 875)
    browser.resizeDocks([lab], [434], Qt.Orientation.Vertical)
    QTest.qWait(200)
    QTest.keyClick(panel.go, Qt.Key.Key_Space)
    assert "volunteers counted" in panel.quote.toPlainText() and panel.go.text().endswith(" B")
    assert "Insufficient evidence" in lab.status.text() and joint.insufficient
    snap(browser, "harbor-two")
    QTest.keyClick(panel.go, Qt.Key.Key_Space)
    assert "newsletter lists a correction" in panel.quote.toPlainText()
    assert len(panel.trail.visited) == 2 and not panel.go.isEnabled()
    assert panel.alternates.count() == 1
    QTest.keyClick(panel.review, Qt.Key.Key_Space)
    assert pair.a and pair.b and pair.a.quote == pair.b.quote and pair.a.source.key != pair.b.source.key
    lab.tabs.setCurrentWidget(panel)
    QTest.keyClick(panel.back, Qt.Key.Key_Space)
    assert panel.go.text().endswith(" B") and panel.go.isEnabled()
    QTest.keyClick(panel.open, Qt.Key.Key_Space)
    assert lab.tabs.currentWidget() is lab.explore and lab.current().part == panel.current()
    assert lab.result is joint and view.url() == current and not lab.learning.opt_in.isChecked()
    print("Two questions keyboard, separate checks, original abstention, inspection budget and undo passed.")
    QTest.keyClick(lab.explore.rankings, Qt.Key.Key_Space)
    ranks = lab.rankings
    assert ranks
    wait_until(lambda: not ranks.pending, "joint comparison")
    assert ranks.positions.status == PolicyStatus.DECLINED and not ranks.policy.isVisible()
    QTest.keyClick(ranks, Qt.Key.Key_Escape)
    assert not lab.rankings and lab.result is joint and review.plan and len(panel.trail.visited) == 1
    compare_orders(browser, lab)
    assert view.url() == current
    assert not offline.external and not (folder / NAME).exists()
    lab.close()
    assert not review.parts.toPlainText() and review.plan is None and review.pending is None
    assert lab.explore.check_parts.isHidden() and not panel.alternates.count()
    assert not lab.enabled and not lab.selection.documents and lab.forge.preview is None
    assert not pair.choices and pair.a is pair.b is None
    assert not browser.saved_pages.usage().copies and not browser.notes
    print("Lesson text, no external requests, six tabs, keyboard, compact and default sizes, no persistence passed.")


def main():
    faulthandler.dump_traceback_later(120, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-lesson-", ignore_cleanup_errors=True) as name:
        folder = Path(name)
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(folder))
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        browser.resize(1320, 875)
        try:
            run(browser, folder)
        finally:
            browser.close()
            wait_until(lambda: not browser.isVisible(), "close")
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
