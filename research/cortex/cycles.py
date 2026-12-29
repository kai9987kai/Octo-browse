"""Probe session teardown repeatedly in a single synthetic Qt window.

No personal profile, browser process or global Qt settings are used. This checks
object lifetimes after worker completion. It cannot inspect native heap remnants.
"""

from __future__ import annotations

import gc
import json
import platform
import sys
import tempfile
import time
from pathlib import Path

from PyQt6.QtCore import PYQT_VERSION_STR, QCoreApplication, QEvent, QObject, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QTextEdit

from octobrowse.cortex.feedback import Receipt
from octobrowse.cortex.ranking import Request, Result
from octobrowse.cortex.sources import Document, Passage
from octobrowse.cortex.visual import Preview
from octobrowse.cortex_distinct import GroupedMatch
from octobrowse.cortex_pair import Match, PairPlan, PairRequest
from octobrowse.cortex_positions import Comparison, Positions
from octobrowse_ui.cortex.lab import ResearchLab
from octobrowse_ui.cortex.rankings import Rankings
from octobrowse_ui.cortex.tasks import Job
from tests.test_cortex_ui import Window

WATCHED = (Document, Passage, Request, Result, Receipt, Preview, Job, PairRequest, PairPlan, Match, GroupedMatch,
           Comparison, Positions, Rankings)
MARK = "session-cycle-marker"


def drain() -> dict[str, int]:
    for _ in range(2):
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gc.collect()
    types = {id(cls): cls.__name__ for cls in WATCHED}
    counts = dict.fromkeys(types.values(), 0)
    for obj in gc.get_objects():
        if name := types.get(id(type(obj))):
            counts[name] += 1
    return counts


def ready(lab: ResearchLab) -> None:
    deadline = time.monotonic() + 8
    while lab.queue.active and time.monotonic() < deadline:
        QTest.qWait(5)
    assert not lab.queue.active and not lab.queue.pending, "A worker did not settle."


def exercise(lab: ResearchLab, index: int) -> None:
    lab.present()
    lab.lesson()
    assert lab.queue.active is not None
    assert gc.is_tracked(lab.queue.active) and gc.is_tracked(lab.queue.active.request)
    ready(lab)
    assert lab.result is not None and lab.current() is not None
    state = lab.learning
    assert not state.opt_in.isChecked() and not state.remember.isChecked()
    assert not state.ledger.entries
    lab.tabs.setCurrentWidget(state)
    state.opt_in.click()
    assert state.receipt and gc.is_tracked(state.receipt)
    state.up.click()
    assert state.ledger.state(0).count == 1
    lab.tabs.setCurrentWidget(lab.compare)
    lab.compare.entry.setText(f"{MARK}-{index}")
    lab.compare.add_note.click()
    assert lab.compare.notes
    lab.tabs.setCurrentWidget(lab.explore)
    lab.explore.pair.click()
    picker = lab.compare.manual
    picker.items.setCurrentRow(0)
    assert picker.a and picker.b
    picker.filter.setText(MARK)
    lab.tabs.setCurrentWidget(lab.forge)
    lab.forge.create()
    assert lab.forge.preview and lab.forge.after.toPlainText() == lab.forge.before.toPlainText()
    lab.forge.contrast.setCurrentIndex(2)
    assert lab.forge.undo.isEnabled()
    # Check the positive control before discarding. Each target type must
    # actually be observable by the collector at least once during the run.
    held = drain()
    assert all(held[key] for key in ("Document", "Passage", "Result", "Preview")), held
    lab.tabs.setCurrentWidget(lab.explore)
    lab.explore.rankings.click()
    dialog = lab.rankings
    assert dialog and dialog.pending and gc.is_tracked(dialog.pending)
    if index % 3 != 1:
        ready(lab)
        assert dialog.positions and dialog.table.rowCount() == 9
        current = drain()
        assert current["Positions"] and current["Rankings"]
        if index % 3 == 2:
            dialog.policy.click()
            assert dialog.pending and dialog.pending.include_pico
            dialog.reject()
            assert not lab.rankings and lab.compare.notes and lab.forge.preview
    if index % 3 == 0:
        lab.close()
    elif index % 3 == 1:
        lab.disable()
    else:
        # Coalesce a burst and close while a request is still owned by Qt.
        for _ in range(3):
            lab.search()
        assert lab.queue.active is not None
        lab.close()
    ready(lab)
    assert not lab.enabled and not lab.selection.documents and lab.result is None
    assert not lab.rankings and not dialog.pending and not dialog.positions and not dialog.indices
    assert not picker.choices and not picker.a and not picker.b and not lab.compare.notes
    assert not state.ledger.entries and not state.receipt and not state.sync.isActive()
    assert not lab.forge.preview and not lab.forge.after.toPlainText() and not lab.forge.before.toPlainText()
    assert not lab.guard.isActive() and not lab.captures.timer.isActive()
    for field in lab.findChildren(QLineEdit):
        assert MARK not in field.text() and not field.isUndoAvailable() and not field.isRedoAvailable()
    for editor in lab.findChildren(QTextEdit):
        assert MARK not in editor.toPlainText()


def paired(lab: ResearchLab, index: int) -> None:
    lab.present()
    lab.lesson()
    ready(lab)
    lab.explore.query.setText(f"Who counted nesting pairs? Which newsletter lists a correction {MARK}?")
    lab.search()
    ready(lab)
    lab.explore.check_parts.click()
    panel = lab.inspection
    assert lab.tabs.currentWidget() is panel and MARK in panel.two.parts.toPlainText()
    panel.two.run.click()
    assert panel.two.pending is not None
    if index % 3 == 2:
        lab.close()
    else:
        ready(lab)
        panel.go.click()
        panel.go.click()
        assert panel.alternates.count() and len(panel.trail.visited) == 2
        positive = drain()
        assert all(positive[key] for key in ("PairRequest", "PairPlan", "Match", "GroupedMatch"))
        if index % 3 == 0:
            lab.close()
        else:
            view = lab.browser.current_browser()
            view.setProperty("private", True)
            lab.tab_changed()
            view.setProperty("private", False)
    ready(lab)
    assert not lab.enabled and not lab.selection.documents and lab.result is None
    assert panel.two.plan is panel.two.pending is None and not panel.alternates.count()
    assert not panel.two.parts.toPlainText() and not panel.trail.visited
    for field in lab.findChildren(QLineEdit):
        assert MARK not in field.text() and not field.isUndoAvailable() and not field.isRedoAvailable()
    for editor in lab.findChildren(QPlainTextEdit):
        assert MARK not in editor.toPlainText()


def run() -> dict:
    if sys.flags.optimize:
        raise RuntimeError("Run with assertions enabled.")
    app = QApplication(["Synthetic session checks"])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="cortex-cycles-") as tmp:
        window = Window(Path(tmp))
        lab = ResearchLab(window)
        window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, lab)
        samples = []
        try:
            baseline = drain()
            assert not any(baseline.values()), baseline
            for i in range(24):
                exercise(lab, i)
                after = drain()
                assert after == baseline, (i, after)
                assert not list(Path(tmp).rglob("*")), "Session-only feedback wrote profile data."
                samples.append(len(lab.findChildren(QObject)))
                paired(lab, i)
                after = drain()
                assert after == baseline, (i, after)
                assert not list(Path(tmp).rglob("*")), "Two-question check wrote profile data."
            return {
                "python": platform.python_version(), "pyqt": PYQT_VERSION_STR, "platform": app.platformName(),
                "cycles": len(samples), "per_end_condition": {"close": 8, "disable": 8, "cancel_burst": 8},
                "additional_two_question_cycles": {"close": 8, "private": 8, "pending": 8},
                "ranking_dialogs": {"close": 8, "cancel_initial": 8, "cancel_policy": 8},
                "votes_per_session": 1, "lingering_after_every_drain": baseline,
                "profile_files_after_each": 0, "qt_descendants": samples,
                "scope": "Synthetic Qt dock, drained jobs and GC-tracked objects. No claim of RAM sanitization.",
            }
        finally:
            window.shutting_down = True
            lab.shutdown()
            ready(lab)
            window.saved_pages.close()
            window.close()
            window.deleteLater()
            drain()


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
