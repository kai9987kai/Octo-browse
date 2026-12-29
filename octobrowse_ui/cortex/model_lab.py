"""An explicit worker probe for the installed backend, using bundled vectors only."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QPlainTextEdit, QStackedWidget, QVBoxLayout

from octobrowse.cortex.budget import MAX_CANDIDATES, MAX_DOCUMENTS, MAX_SCAN, MAX_TOTAL
from octobrowse.cortex.features import SCHEMA
from octobrowse.cortex.inference import Diagnostics
from octobrowse.cortex.model import CLASSES, HIDDEN, NAME
from ..widgets import button, label
from .benchmarks import MEASUREMENTS, PANELS, Scorecard
from .views import ScrollPanel, note

if TYPE_CHECKING:
    from .lab import ResearchLab


class ModelPanel(ScrollPanel):
    def __init__(self, lab: ResearchLab) -> None:
        super().__init__(lab)
        layout = QHBoxLayout(self.body)
        layout.setContentsMargins(18, 14, 18, 10)
        layout.setSpacing(24)
        intro = QVBoxLayout()
        intro.addWidget(label("PICO    /    LOCAL MODEL", "LabGroup"))
        intro.addWidget(note("Passage relevance", "LabHeading"))
        intro.addWidget(note(
            "Original uses the browser’s lexical score. Cortex adds phrase, coverage and proximity cues. "
            "Experimental PICO adds a small classifier trained on fictional field reports. "
            "PICO trailed Cortex on both public panels. Relevance does not establish accuracy."
        ))
        intro.addStretch()
        self.test = button("Run offline check", lab.probe, "Primary")
        self.test.setToolTip("Verify the local model and run 12 bundled vectors on a worker")
        self.test.setAccessibleName("Verify PICO with bundled examples")
        intro.addWidget(self.test)
        layout.addLayout(intro, 4)
        details = QVBoxLayout()
        self.report = QComboBox()
        self.report.setAccessibleName("Model information and stored benchmark results")
        self.report.addItem("Installed model and limits")
        for title, *_ in PANELS:
            self.report.addItem(f"Rankings   /   {title}")
        self.report.addItem("Safety, feedback and timing results")
        details.addWidget(self.report)
        self.pages = QStackedWidget()
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMinimumSize(100, 56)
        self.output.setAccessibleName("PICO model and backend check")
        self.output.setTabChangesFocus(True)
        self.pages.addWidget(self.output)
        self.card = Scorecard()
        self.pages.addWidget(self.card)
        measured = QPlainTextEdit()
        measured.setReadOnly(True)
        measured.setMinimumSize(100, 56)
        measured.setAccessibleName("Stored engineering and safety measurements")
        measured.setPlainText(MEASUREMENTS)
        measured.setTabChangesFocus(True)
        self.pages.addWidget(measured)
        details.addWidget(self.pages, 1)
        self.report.currentIndexChanged.connect(self.select)
        layout.addLayout(details, 6)
        self.reset()

    def reset(self) -> None:
        self.report.setCurrentIndex(0)
        self.information("Not checked. The adapter is optional. No automatic download.")

    def select(self, index: int) -> None:
        if 1 <= index <= len(PANELS):
            self.card.display(index - 1)
            self.pages.setCurrentIndex(1)
        else:
            self.pages.setCurrentIndex(0 if index == 0 else 2)

    def information(self, status: str) -> None:
        self.output.setPlainText(
            f"{NAME}   ·   PICO v1   ·   {SCHEMA}\n"
            f"55 inputs   /   {HIDDEN} hidden   /   4 classes   ·   i8 matrices\n"
            f"Labels: {', '.join(CLASSES)}\n\n"
            + status +
            f"\n\nUp to {MAX_DOCUMENTS} sources and {MAX_TOTAL:,} characters.\n"
            f"Scan {MAX_SCAN} passages. Rank {MAX_CANDIDATES}. One running job and one replacement.\n"
            "The original order is always available. Missing or incompatible files use deterministic Cortex."
        )

    def display(self, result: Diagnostics) -> None:
        self.report.setCurrentIndex(0)
        status = result.backend + "\n"
        if result.reference_ok:
            status += f"Model verified   ·   {result.size:,} bytes   ·   {result.count} reference vectors\n"
            status += f"SHA-256   {result.checksum}\n"
        else:
            status += "Bundled model or test vectors missing or invalid.\n"
        if result.verified:
            status += (f"Native decisions matched   ·   max logit difference {result.max_error:.2g}\n"
                       f"Last check {result.milliseconds:.2f} ms   ·   C work area {result.work_bytes:,} bytes")
        else:
            status += "Native decisions unavailable. Use Original or Cortex."
        self.information(status)
