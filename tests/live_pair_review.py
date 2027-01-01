"""Review both possible orders in the Ridge Line split pair, with real pages and native controls."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QPoint, QStandardPaths, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.ridge_lesson import TURN, VAULT
from octobrowse_ui.map_demo import start
from octobrowse_ui.pair_review import TITLE
from tests.live_map_smoke import settled, shot
from tests.live_trails_smoke import window
from tests.live_workflow_smoke import inspect_modal, js, wait_until


def exercise(browser):
    start(browser)
    lesson = browser._map_demo
    wait_until(lesson.go.isEnabled, "both mapped guides", 28)
    d = browser._page_map
    s = d.session
    settled(s)
    assert s.linked and d.review.isEnabled() and not s.skip_ties
    d.sync.click()
    assert not s.linked
    initial = s.matches
    alternative, = initial.excluded
    text = s.outlines[0].blocks[alternative[0]].text
    assert text in (VAULT, TURN)
    for i, view in enumerate(lesson.views, 1):
        js(view, f"window.scrollTo(0,{i * 170})")
    wait_until(lambda: all(sample.top > 80 for sample in s.samples), "read the starting positions")

    def places():
        return tuple(js(view, "[window.scrollX,window.scrollY,location.href,history.length]") for view in lesson.views)

    before = places()

    def browse(dialog):
        assert dialog.review.orders == 2
        dialog.mode.setCurrentIndex(dialog.mode.findData("tie"))
        assert dialog.list.count() == 2
        QTest.keyClick(dialog.list, Qt.Key.Key_Home)
        assert TURN in dialog.quotes[0].toPlainText()
        QTest.keyClick(dialog.list, Qt.Key.Key_End)
        assert VAULT in dialog.quotes[1].toPlainText()
        dialog.resize(832, 704)
        QTest.qWait(80)
        bar = dialog.diagram
        assert bar.isVisible() and len(bar.pairs) == 2
        first = QPoint(round(bar.position(0, bar.pairs[0][0])), 28)
        QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=first)
        assert TURN in dialog.quotes[1].toPlainText()
        shot(dialog, "alternatives")
        dialog.resize(490, 563)
        QTest.qWait(40)
        assert dialog.list.isVisible() and dialog.skip.isEnabled()
        assert dialog.width() < 556 and dialog.height() < 671 and not bar.isVisible()
        assert dialog.scroll.horizontalScrollBar().maximum() == 0
        shot(dialog, "alternatives-small")
        dialog.skip.click()

    inspect_modal(d.review.click, TITLE, browse, timeout=20)
    assert s.skip_ties and len(s.matches.pairs) == len(initial.pairs) - 1
    assert len(s.matches.excluded) == 2 and not s.linked and d.review.isEnabled()

    def choose(dialog):
        dialog.query.setText(text)
        assert dialog.list.count() == 1 and dialog.choice.pair == alternative
        assert all(text in q.toPlainText() for q in dialog.quotes)
        assert "Outside" in dialog.note.text() and dialog.use.isEnabled()
        dialog.use.click()

    inspect_modal(d.review.click, TITLE, choose, timeout=20)
    assert s.manual == (alternative,) and alternative in s.matches.pairs and s.skip_ties
    assert d.selection[d.side] == alternative[d.side]

    def fixed(dialog):
        assert dialog.review.orders == 1
        dialog.mode.setCurrentIndex(dialog.mode.findData("blocked"))
        assert dialog.list.count() == 1 and not dialog.use.isEnabled()
        assert dialog.choice.pair != alternative
        dialog.mode.setCurrentIndex(dialog.mode.findData("fixed"))
        assert dialog.list.count() == 1 and dialog.choice.pair == alternative
        dialog.skip.click()

    inspect_modal(d.review.click, TITLE, fixed, timeout=20)
    assert not s.skip_ties and s.manual == (alternative,)
    d.undo.click()
    assert not s.manual and s.matches == initial

    def locate(dialog):
        dialog.query.setText(text)
        dialog.locate.click()

    inspect_modal(d.review.click, TITLE, locate)
    assert d.selection[d.side] == alternative[d.side]
    assert places() == before and not any(s.past) and not any(s.future)

    def changed(dialog):
        js(lesson.views[0], "document.querySelector('h2').textContent='New edition'")
        wait_until(lambda: not dialog.isVisible(), "close review on a content change")
        assert not dialog.action and not any(q.toPlainText() for q in dialog.quotes)
        dialog.confirm("skip")

    inspect_modal(d.review.click, TITLE, changed)
    assert not s.docs and not s.matches and not s.manual and not s.skip_ties and not lesson.go.isEnabled()
    assert not lesson.network.blocked


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python without optimization.")
    faulthandler.dump_traceback_later(140, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-choice-", ignore_cleanup_errors=True) as folder:
        with window(Path(folder) / "profile") as browser:
            exercise(browser)
    faulthandler.cancel_dump_traceback_later()
    print("Real panes, two choices, skip, manual, undo, untouched positions and mutation passed. Offline.")
