"""A local, window-owned research dock. Sessions start only by explicit choice."""

from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QDialog, QDockWidget, QHBoxLayout, QProgressBar, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from octobrowse.cortex.budget import MAX_DOCUMENTS
from octobrowse.cortex.features import Row
from octobrowse.cortex.inference import Diagnostics, Probe
from octobrowse.cortex.ranking import Order, Request, Result
from octobrowse.cortex.sources import Document, Kind, Passage, Selection, SourceType, safe_address
from octobrowse.cortex.tutorial import QUESTION, tutorial
from octobrowse.cortex_pair import PairPlan, PairRequest
from octobrowse.cortex_positions import Comparison, Positions
from ..widgets import button, label
from .advisor import Choice, Trial
from .compare import ComparePanel
from .forge import ForgePanel
from .learning import LearningPanel
from .live import Captures
from .model_lab import ModelPanel
from .next_evidence import InspectionPanel
from .rankings import Rankings
from .tasks import Output, Queue, Task
from .two import TWO
from .views import Explore, SavedPicker, ScrollPanel, note

if TYPE_CHECKING:
    from main import OctoBrowse
    from octobrowse.saved_pages import SavedPage


def _same_saved_version(doc: Document, item: SavedPage) -> bool:
    """Re-read the exact identity fields, including the canonical destination.

    Document validated the immutable title and text at capture. Comparing both
    directly avoids a second sensitive-text scan of up to 480,000 characters
    on the GUI thread. A revision hint or matching length alone is insufficient.
    """
    return (
        type(item.id) is int and doc.generation == item.id and doc.key == f"saved-{item.id}"
        and type(doc.dated) is type(item.saved_at) and doc.dated == item.saved_at
        and doc.title == (item.page.title or item.page.url)
        and doc.url == safe_address(item.page.url) and doc.text == item.page.text
    )


class ResearchLab(QDockWidget):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__("Cortex Research Lab", browser)
        self.browser = browser
        self.setObjectName("CortexLab")
        self.setAllowedAreas(Qt.DockWidgetArea.TopDockWidgetArea | Qt.DockWidgetArea.BottomDockWidgetArea)
        self.enabled = False
        self.serial = 0
        self.selection = Selection(secrets.token_hex(12))
        self.result: Result | None = None
        self.picker: SavedPicker | None = None
        self.clipping: QDialog | None = None
        self.rankings: Rankings | None = None
        self.queue = Queue(self)
        self.queue.delivered.connect(self.received)
        self.captures = Captures(browser, self, self.invalidate)
        self.guard = QTimer(self)
        self.guard.setInterval(1300)
        self.last_revision: tuple[int, int, int] | None = None
        self.guard.timeout.connect(self.audit_saved)
        self.pages = QStackedWidget()
        self.setWidget(self.pages)
        self.start_page = ScrollPanel(self)
        layout = QVBoxLayout(self.start_page.body)
        layout.setContentsMargins(32, 20, 32, 24)
        layout.addStretch()
        layout.addWidget(label("OCTO-CORTEX    /    LOCAL RESEARCH", "LabGroup"))
        layout.addWidget(label("Which sources support your question?", "LabHeading"))
        layout.addWidget(note(
            "Choose a standard article or a saved version. Compare exact excerpts locally. "
            "No cloud calls, background indexing or automatic visits."
        ))
        layout.addWidget(note(
            "The Lab starts off. Closing it clears this session. Private tabs cannot use it. "
            "Learning is a separate choice."
        ))
        choices = QHBoxLayout()
        self.enable_button = button("Enable for this window", self.enable, "Primary")
        self.demo_button = button("Try offline lesson", self.lesson)
        choices.addWidget(self.enable_button)
        choices.addWidget(self.demo_button)
        choices.addStretch()
        layout.addLayout(choices)
        layout.addStretch()
        self.pages.addWidget(self.start_page)
        self.workspace = QWidget()
        dock = QVBoxLayout(self.workspace)
        dock.setContentsMargins(0, 0, 0, 0)
        dock.setSpacing(1)
        self.tabs = QTabWidget()
        self.tabs.setAccessibleName("Research tools")
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        self.explore = Explore(self)
        self.tabs.addTab(self.explore, "Explore")
        self.compare = ComparePanel(self)
        self.inspection = InspectionPanel(self)
        self.tabs.addTab(self.compare, "Compare")
        self.tabs.addTab(self.inspection, "Next evidence")
        self.learning = LearningPanel(self)
        self.tabs.addTab(self.learning, "Learning")
        self.forge = ForgePanel(self)
        self.tabs.addTab(self.forge, "Visual preview")
        self.model_panel = ModelPanel(self)
        self.tabs.addTab(self.model_panel, "Model lab")
        self.tabs.currentChanged.connect(self.learning.present)
        self.tabs.currentChanged.connect(self.forge.prepare)
        self.tabs.currentChanged.connect(self.panel_status)
        self.disable_button = button("Turn off", self.disable)
        self.disable_button.setToolTip("End this session and forget all selected documents")
        self.tabs.setCornerWidget(self.disable_button)
        dock.addWidget(self.tabs, 1)
        foot = QHBoxLayout()
        foot.setContentsMargins(15, 2, 15, 6)
        self.status = note()
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Processing selected sources")
        self.progress.setRange(0, 0)
        self.progress.setFixedSize(84, 6)
        self.progress.hide()
        foot.addWidget(self.progress)
        foot.addWidget(self.status, 1)
        foot.addWidget(label("LOCAL ONLY", "LabGroup"))
        dock.addLayout(foot)
        self.pages.addWidget(self.workspace)
        self.pages.setCurrentIndex(0)
        browser.tabs.currentChanged.connect(self.tab_changed)
        self.toggleViewAction().triggered.connect(self.toggled)
        self.apply_colors()

    def toggled(self, visible: bool) -> None:
        if not visible or not self.standard():
            self.disable()
            self.hide()

    def apply_colors(self) -> None:
        c = self.browser.colors
        self.setStyleSheet(f"""
            QDockWidget#CortexLab {{ background:{c.base}; color:{c.text}; }}
            QDockWidget#CortexLab::title {{ padding:5px 10px; background:{c.panel}; }}
            QWidget#LabSurface {{ background:{c.panel}; color:{c.text}; }}
            QLabel#LabGroup {{ font-size:11px; font-weight:700; color:{c.accent}; }}
            QLabel#LabHeading {{ font-size:20px; font-weight:700; padding:6px 0; }}
            QLabel#LabTitle {{ font-size:14px; font-weight:600; color:{c.text}; }}
            QCheckBox, QRadioButton {{ color:{c.text}; }}
            QProgressBar {{ background:{c.panel}; color:{c.text}; border-radius:5px; text-align:center; }}
            QProgressBar::chunk {{ background:{c.tint}; border:1px solid {c.accent}; border-radius:4px; }}
            QProgressBar#Score {{ background:{c.line}; }}
            QProgressBar#Score::chunk {{ background:{c.accent}; }}
            QTabBar, QTabWidget, QStackedWidget {{ background:{c.panel}; }}
            QTabWidget::pane {{ border:0; border-top:1px solid {c.line}; background:{c.base}; }}
            QTabBar::tab {{ padding:8px 14px; background:{c.panel}; color:{c.subtle}; border:0; }}
            QTabBar::tab:selected {{ color:{c.accent}; background:{c.tint}; border-bottom:2px solid {c.accent}; }}
            QTabBar::tab:hover {{ color:{c.text}; background:{c.hover}; }}
            QListWidget {{ background:{c.field}; border:1px solid {c.line}; border-radius:7px; padding:3px; }}
            QListWidget::item {{ border-radius:5px; padding:6px; color:{c.text}; }}
            QListWidget::item:selected {{ background:{c.tint}; color:{c.accent}; }}
            QPlainTextEdit {{ background:{c.field}; color:{c.text}; border:1px solid {c.line}; padding:6px; }}
            QPlainTextEdit {{ font-size:14px; border-radius:7px; }}
            QPushButton:focus, QListWidget:focus, QComboBox:focus, QTabBar:focus {{ border:1px solid {c.accent}; }}
            QPushButton:disabled, QComboBox:disabled {{ color:{c.subtle}; background:{c.base}; }}
        """)
        self.forge.render()

    def standard(self) -> bool:
        tab = self.browser.current_browser()
        return (not self.browser.shutting_down and tab is not None and tab.property("private") is False
                and tab.page().profile() is self.browser.profile_for_tab(False))

    def present(self) -> None:
        if not self.standard():
            return
        self.show()
        self.raise_()
        self.apply_colors()
        if not self.isFloating():
            self.browser.resizeDocks([self], [max(308, min(455, self.browser.height() // 2))],
                                     Qt.Orientation.Vertical)
        (self.explore.query if self.enabled else self.enable_button).setFocus()

    def enable(self) -> None:
        if not self.standard() or self.enabled:
            return
        self.enabled = True
        self.learning.begin()
        self.pages.setCurrentIndex(1)
        self.tabs.setCurrentIndex(0)
        self.explore.sync()
        self.explore.query.setFocus()
        self.status.setText("Choose This page, a Saved copy or the offline lesson.")

    def lesson(self) -> None:
        if not self.standard() or any(d.kind != Kind.EXAMPLE for d in self.selection.documents):
            return
        self.enable()
        self.changed()
        self.selection = tutorial(self.selection.owner)
        self.explore.sync()
        self.explore.query.setText(QUESTION)
        self.search()

    def disable(self) -> None:
        self.enabled = False
        if self.picker:
            self.picker.reject()
        self.learning.end()
        self.guard.stop()
        self.last_revision = None
        self.captures.clear()
        self.selection = Selection(secrets.token_hex(12))
        self.changed()
        self.explore.query.setText("")
        self.explore.order.setCurrentIndex(0)
        self.compare.kind.setCurrentIndex(0)
        self.compare.layer.setCurrentIndex(0)
        self.inspection.mode.setCurrentIndex(0)
        self.inspection.limit.setCurrentIndex(3)
        self.model_panel.reset()
        self.explore.sync()
        self.status.clear()
        self.pages.setCurrentIndex(0)

    def shutdown(self) -> bool:
        if self.enabled:
            self.disable()
        self.queue.cancel()
        return self.queue.active is None or not self.queue.active.isRunning()

    def closeEvent(self, event: Any) -> None:
        self.disable()
        super().closeEvent(event)

    def tab_changed(self) -> None:
        if self.browser.shutting_down:
            return
        if self.clipping:
            self.clipping.reject()
        if not self.standard():
            self.disable()
            self.hide()
        elif self.enabled:
            self.forge.clear()
            if self.captures.pending:
                self.cancel()
            self.captures.audit()

    def changed(self) -> None:
        self.serial += 1
        if self.clipping:
            self.clipping.reject()
        if self.rankings:
            self.rankings.reject()
        self.queue.cancel()
        self.captures.cancel()
        self.result = None
        self.busy(False)
        self.explore.show_rows(())
        self.compare.refresh()
        self.inspection.reset()
        self.learning.clear_suggestions()
        self.forge.clear()
        if self.enabled:
            self.status.setText("Ready to analyze your selected sources.")

    def busy(self, active: bool) -> None:
        self.progress.setVisible(active)
        self.inspection.two.run.setEnabled(not active or self.inspection.two.pending is not None)
        self.model_panel.test.setEnabled(not active)
        self.explore.cancel.setEnabled(active)
        self.explore.rankings.setEnabled(not active and self.result is not None and self.rankings is None)
        self.explore.add_live.setEnabled(self.captures.pending is None)

    def cancel(self) -> None:
        self.changed()
        self.status.setText("Stopped. Your selected sources are unchanged.")

    def add(self, source: Document) -> None:
        try:
            selection = self.selection.add(source)
        except ValueError as exc:
            self.captures.discard(source.key)
            self.status.setText(str(exc))
            return
        self.changed()
        self.selection = selection
        self.explore.sync(len(selection.documents) - 1)
        if source.kind == Kind.SAVED:
            self.last_revision = None
            self.guard.start()
        self.status.setText("Source added. Enter a question." + (" Capture was limited." if source.clipped else ""))

    def capture(self) -> None:
        if not self.enabled or not self.standard():
            return
        self.changed()
        owner = self.selection.owner

        def ready(doc: Document | None) -> None:
            if self.enabled and self.standard() and owner == self.selection.owner:
                self.busy(False)
                if doc:
                    self.add(doc)
                else:
                    self.status.setText("Capture blocked or changed. Choose a public, readable standard article.")

        try:
            self.captures.request(owner, ready)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.busy(True)
        self.status.setText("Reading the selected article…")

    def choose_saved(self) -> None:
        if not self.enabled or not self.standard() or self.picker is not None:
            return
        try:
            picker = SavedPicker(self)
            self.picker = picker
            try:
                valid = picker.exec() == QDialog.DialogCode.Accepted
                if not valid or not self.enabled or not self.standard():
                    return
                chosen = picker.selected()
                if not chosen or len(chosen) > MAX_DOCUMENTS or not self.check_saved():
                    return
                saved = self.browser.saved_pages
                selection = self.selection
                existing = {d.identity: d for d in selection.documents}
                for hit in chosen:
                    item = saved.get(hit.id)
                    if (not item or picker.revision != saved.revision_token()
                            or (item.page.title, item.page.url, item.saved_at) != (hit.title, hit.url, hit.saved_at)):
                        self.status.setText("Saved Pages changed. Reopen the list before adding versions.")
                        return
                    source = Document.saved(selection.owner, item, time.time())
                    try:
                        selection = selection.add(existing.get(source.identity, source))
                    except ValueError as exc:
                        self.status.setText(str(exc))
                        return
                # All-or-nothing. Keep the analysis intact if a version changed or was rejected.
                self.changed()
                self.selection = selection
                self.explore.sync(len(selection.documents) - len(chosen))
                self.last_revision = picker.revision
                self.guard.start()
                self.status.setText("Versions added. Analyze a question, then open Compare." if len(chosen) > 1
                                    else "Source added. Enter a question.")
            finally:
                self.picker = None
                picker.deleteLater()
        except (sqlite3.Error, OSError, ValueError):
            self.status.setText("This saved version cannot be used. Choose another public article.")

    def audit_saved(self) -> None:
        try:
            token = self.browser.saved_pages.revision_token()
        except sqlite3.Error:
            token = None
        if token is None or token != self.last_revision:
            if self.check_saved():
                self.last_revision = token

    def check_saved(self) -> bool:
        if not self.enabled or not self.standard():
            return False
        for doc in self.selection.documents:
            if doc.kind == Kind.SAVED:
                try:
                    item = self.browser.saved_pages.get(doc.generation)
                    if item and _same_saved_version(doc, item):
                        continue
                except (ValueError, sqlite3.Error, OSError):
                    pass
                self.invalidate(doc.key)
                return False
        return True

    def invalidate(self, key: str) -> None:
        self.changed()
        self.selection = self.selection.without(key)
        self.captures.discard(key)
        self.explore.sync()
        self.forge.prepare()
        if not any(s.kind == Kind.SAVED for s in self.selection.documents):
            self.guard.stop()
        self.status.setText("Source changed or closed. Add it again to check the new version.")

    def remove(self) -> None:
        if doc := self.explore.source():
            self.invalidate(doc.key)
            self.status.setText("Removed from this session. The original source is unchanged.")

    def assign_label(self) -> None:
        if (doc := self.explore.source()) and doc.kind != Kind.EXAMPLE:
            updated = replace(doc, label=SourceType(self.explore.label.currentText()))
            self.changed()
            self.selection = Selection(doc.owner, tuple(updated if d == doc else d for d in self.selection.documents))

    def order_changed(self) -> None:
        run = self.result is not None
        self.changed()
        if run:
            self.search()

    def compare_rankings(self) -> None:
        if (self.rankings or not self.enabled or not self.standard() or self.explore.cancel.isEnabled()
                or not self.result or not self.result.current(self.serial, self.selection) or not self.check_saved()):
            return
        self.rankings = Rankings(self)
        self.rankings.open()
        self.rankings.start()

    def search(self) -> None:
        if not self.enabled or not self.standard() or not self.check_saved() or not self.learning.current_disk():
            return
        self.changed()
        if not self.selection.documents:
            self.status.setText("Select a source or try the offline lesson first.")
            return
        try:
            order = Order(self.explore.order.currentData())
            request = Request(self.serial, self.selection, self.explore.query.text().strip(),
                              order, self.learning.adjustment(order))
        except ValueError:
            self.status.setText("Enter a specific question without sensitive values.")
            return
        self.busy(True)
        self.status.setText("Checking selected passages on this device…")
        self.queue.submit(request)

    def review_questions(self) -> None:
        if not self.result or not self.result.current(self.serial, self.selection) or not self.check_saved():
            return
        self.inspection.mode.setCurrentText(TWO)
        self.tabs.setCurrentWidget(self.inspection)
        panel = self.inspection
        target = panel.two.run if panel.two.run.isVisible() else panel.go if panel.go.isVisible() else panel.mode
        target.setFocus()
        panel.ensureWidgetVisible(target)

    def probe(self) -> None:
        if not self.enabled or not self.standard() or self.explore.cancel.isEnabled():
            return
        self.busy(True)
        self.status.setText("Checking the built-in model and reference vectors…")
        self.queue.submit(Probe(self.serial))

    def received(self, request: Task, result: Output, error: str) -> None:
        if not self.enabled or request.serial != self.serial or not self.standard():
            return
        if isinstance(request, Comparison):
            if self.rankings:
                self.rankings.deliver(request, result if isinstance(result, Positions) else None)
            return
        if not isinstance(result, Result) and not self.check_saved():
            return
        if isinstance(request, Trial):
            self.inspection.deliver(request, result if isinstance(result, Choice) else None)
            return
        if isinstance(request, PairRequest):
            self.inspection.two.deliver(request, result if isinstance(result, PairPlan) else None)
            return
        if result is None:
            self.busy(False)
            self.status.setText(error)
            return
        if isinstance(result, Diagnostics):
            self.busy(False)
            self.model_panel.display(result)
            self.status.setText(result.backend)
            return
        if not isinstance(result, Result):
            self.busy(False)
            return

        def present(valid: bool) -> None:
            # A saved copy can change in another window during asynchronous live validation.
            if not valid or not result.current(self.serial, self.selection) or not self.check_saved():
                return
            self.busy(False)
            self.result = result
            self.explore.show_rows(result.ranked)
            self.compare.refresh()
            self.inspection.reset()
            self.panel_status()

        self.captures.check_all(present)

    def panel_status(self) -> None:
        result = self.result
        if not self.enabled or self.explore.cancel.isEnabled():
            return
        if self.tabs.currentWidget() is self.forge and self.forge.preview:
            self.status.setText("PageForge   ·   Local text only. No page styles, controls or originals are changed.")
        elif result:
            warning = "Insufficient evidence. " if result.insufficient else ""
            limited = "   ·   limited capture" if result.clipped else ""
            if self.tabs.currentWidget() is self.inspection and self.inspection.mode.currentText() == TWO:
                warning = "Joint search   ·   " + (warning or "Matches found. ")
            self.status.setText(f"{warning}{result.backend}   ·   {result.scanned} passages scanned{limited}")
        elif self.status.text().startswith("PageForge"):
            self.status.setText("Ready to analyze your selected sources.")

    def current(self) -> Row | None:
        i = self.explore.hits.currentRow()
        return self.result.ranked[i] if self.result and 0 <= i < len(self.result.ranked) else None

    def selected(self) -> None:
        self.explore.display(self.current())
        self.learning.present()

    def focus_row(self, part: Passage) -> None:
        if not self.enabled or not self.standard() or not self.check_saved() or not self.result:
            return
        if not self.selection.resolves(part):
            return
        for index, row in enumerate(self.result.ranked):
            if row.part.identifier == part.identifier:
                self.tabs.setCurrentWidget(self.explore)
                self.explore.hits.setCurrentRow(index)
                self.explore.hits.setFocus()
                break

    def context(self) -> None:
        self.selected()

    def save_quote(self) -> None:
        from .clip import save_quote

        save_quote(self)

    def preview_source(self) -> None:
        if doc := self.explore.source():
            self.status.setText(f"{doc.revision}   ·   {doc.label.value}   ·   {doc.fingerprint[:16]}")

    def jump(self) -> None:
        if (row := self.current()) and self.check_saved():
            part = row.part
            doc = part.source
            if doc.kind == Kind.LIVE:
                if not self.captures.jump(part):
                    self.invalidate(doc.key)
            elif doc.kind == Kind.SAVED:
                self.browser.open_saved_pages(copy_id=doc.generation)
            else:
                self.explore.context.setChecked(True)
                self.context()
