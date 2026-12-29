"""Local lesson launcher. Only explicit demo arguments call start() on an empty temporary profile."""

from __future__ import annotations

import os
import sys
import time
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QTimer, QUrl
from PyQt6.QtWebEngineCore import QWebEngineSettings

from octobrowse.cortex.storage import NAME
from octobrowse.cortex.tutorial import FOLLOW_UP, REPORT_A, REPORT_B
from octobrowse.version import __version__

from ..widgets import label
from .advisor import TRIAL
from .next_evidence import DISTINCT
from .two import TWO

if TYPE_CHECKING:
    from main import OctoBrowse

ADDRESS = "about:blank#harbor-lesson"


def article() -> str:
    template = Path(__file__).resolve().parents[2] / "examples" / "harbor.html"
    page = template.read_text(encoding="utf-8")
    for key, text in (("{{REPORT_A}}", REPORT_A), ("{{REPORT_B}}", REPORT_B)):
        if page.count(key) != 1:
            raise ValueError("The built-in lesson is incomplete.")
        page = page.replace(key, escape(text))
    return page


def start(browser: OctoBrowse):
    if (getattr(browser.store, "isolated", False) is not True or browser.notes or browser.saved_pages.usage().copies
            or (browser.store.directory / NAME).exists()):
        raise ValueError("The Cortex lesson requires an empty temporary profile.")
    content = article()
    browser.setWindowTitle(f"OctoBrowse {__version__}  ·  Cortex offline lesson  ·  Temporary profile")
    badge = label("Temporary lesson", "PrivateBadge")
    badge.setToolTip("The demo profile is discarded on close. Explicit downloads and exports are kept.")
    browser.statusBar().insertPermanentWidget(0, badge)
    view = browser.add_tab(QUrl("about:blank"), "Harbor watch", private=False)
    view.setProperty("sample_source", ADDRESS)
    view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
    view.setHtml(content, QUrl(ADDRESS))
    browser.open_cortex()
    browser._cortex_dock.lesson()
    return view


class DemoProbe(QObject):
    """Run the same isolated, keyboard-accessible controls inside source and frozen applications."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.passed = False
        self.deadline = time.monotonic() + 30
        self.step = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(100)

    def exercise(self) -> bool:
        lab = self.browser._cortex_dock
        profile = self.browser.profile
        root = self.browser.store.directory.resolve()
        if not (lab.enabled and lab.result and len(lab.result.ranked) == 9 and lab.result.ranked == lab.result.original
                and lab.result.graph.differences and lab.result.graph.repeated
                and all(lab.selection.resolves(row.part) for row in lab.result.ranked)
                and "42 nests" in lab.compare.a.quote.toPlainText() and "37 nests" in lab.compare.b.quote.toPlainText()
                and self.browser.security_badge.text() == "Sample" and not self.browser.openai_api_key
                and not lab.learning.opt_in.isChecked() and not lab.learning.remember.isChecked()
                and Path(profile.persistentStoragePath()).resolve().is_relative_to(root)
                and Path(profile.cachePath()).resolve().is_relative_to(root)
                and not (root / NAME).exists()):
            return False
        lab.tabs.setCurrentWidget(lab.compare)
        lab.tabs.setCurrentWidget(lab.inspection)
        lab.inspection.go.click()
        lab.inspection.go.click()
        if FOLLOW_UP != lab.inspection.question.text() or len(lab.inspection.trail.visited) != 2:
            return False
        lab.inspection.mode.setCurrentText(DISTINCT)
        if lab.inspection.alternates.count() != 1 or not lab.inspection.go.isEnabled():
            return False
        lab.inspection.review.click()
        pair = lab.compare.manual
        if (lab.tabs.currentWidget() is not lab.compare or not pair.a or not pair.b
                or pair.a.quote != pair.b.quote or pair.a.source.key == pair.b.source.key
                or not lab.selection.resolves(pair.a) or not lab.selection.resolves(pair.b)
                or len(lab.inspection.trail.visited) != 2):
            return False
        lab.tabs.setCurrentWidget(lab.inspection)
        lab.inspection.mode.setCurrentIndex(0)
        lab.inspection.back.click()
        lab.tabs.setCurrentWidget(lab.learning)
        if lab.learning.up.isEnabled():
            return False
        forge = lab.forge
        lab.tabs.setCurrentWidget(forge)
        forge.start.click()
        if not forge.preview or forge.before.toPlainText() != forge.after.toPlainText():
            return False
        old = forge.preview.style
        forge.size.setCurrentIndex(forge.size.count() - 1)
        if old == forge.preview.style:
            return False
        forge.undo.click()
        if old != forge.preview.style:
            return False
        forge.quit.click()
        return forge.preview is None

    def advance(self) -> bool | None:
        lab = self.browser._cortex_dock
        if self.step == 0:
            if not self.browser.current_browser().property("sample_ready") or not lab.result:
                return None
            if not self.exercise():
                return False
            self.step = 1
            lab.explore.order.setCurrentIndex(2)
        elif self.step == 1:
            if not lab.result:
                return None
            if len(lab.result.ranked) != 9 or "PICO" not in lab.result.backend:
                return False
            self.step = 2
            lab.tabs.setCurrentWidget(lab.inspection)
            lab.inspection.mode.setCurrentText(TRIAL)
        elif self.step == 2:
            if lab.inspection.pending:
                return None
            clue = "C1 trial" if lab.result and lab.result.scores else "Coverage first"
            if not lab.inspection.go.isEnabled() or clue not in lab.inspection.why.text():
                return False
            self.step = 3
            lab.inspection.mode.setCurrentIndex(0)
            lab.tabs.setCurrentWidget(lab.model_panel)
            lab.model_panel.test.click()
        elif self.step == 3:
            if not lab.model_panel.test.isEnabled():
                return None
            details = lab.model_panel.output.toPlainText()
            if "Model verified" not in details:
                return False
            if os.environ.get("OCTO_REQUIRE_PICO") == "1" and not (
                    lab.result and lab.result.scores and "Native decisions matched" in details):
                return False
            self.step = 4
            lab.tabs.setCurrentWidget(lab.explore)
            lab.explore.query.setText("Who counted nesting pairs at dawn? Which newsletter lists a correction?")
            lab.explore.order.setCurrentIndex(0)
            lab.search()
        elif self.step == 4:
            if not lab.result:
                return None
            if not lab.result.insufficient or lab.explore.check_parts.isHidden():
                return False
            lab.explore.check_parts.click()
            review = lab.inspection.two
            if (lab.tabs.currentWidget() is not lab.inspection or lab.inspection.mode.currentText() != TWO
                    or review.pending or review.plan):
                return False
            self.step = 5
            review.run.click()
        elif self.step == 5:
            panel = lab.inspection
            if panel.two.pending:
                return None
            if not panel.two.plan or panel.trail.visited or not panel.go.isEnabled():
                return False
            panel.go.click()
            if "volunteers counted" not in panel.quote.toPlainText() or not panel.go.isEnabled():
                return False
            panel.go.click()
            if ("newsletter lists a correction" not in panel.quote.toPlainText()
                    or len(panel.trail.visited) != 2 or panel.alternates.count() != 1
                    or not lab.result or not lab.result.insufficient):
                return False
            panel.back.click()
            if not panel.go.isEnabled() or len(panel.trail.visited) != 1:
                return False
            self.step = 6
            lab.tabs.setCurrentWidget(lab.explore)
            lab.explore.rankings.click()
        elif self.step == 6:
            panel = lab.inspection
            dialog = lab.rankings
            if not dialog:
                return False
            if dialog.pending:
                return None
            if not dialog.positions or dialog.policy.isVisible() or dialog.table.rowCount() != 9:
                return False
            dialog.show_row.click()
            if lab.rankings or not panel.two.plan or len(panel.trail.visited) != 1:
                return False
            lab.disable_button.click()
            return (not lab.enabled and not lab.selection.documents and not lab.explore.query.text()
                    and panel.two.plan is panel.two.pending is None and not panel.two.parts.toPlainText()
                    and not panel.alternates.count() and not (self.browser.store.directory / NAME).exists())
        return None

    def check(self) -> None:
        if self.browser.shutting_down:
            self.timer.stop()
            return
        verdict = self.advance()
        if verdict is None and time.monotonic() < self.deadline:
            return
        self.timer.stop()
        self.passed = bool(verdict)
        if sys.stdout is not None:
            print("Cortex lesson passed." if self.passed else f"Cortex lesson failed at step {self.step}.", flush=True)
        QTimer.singleShot(0, self.browser.close)
