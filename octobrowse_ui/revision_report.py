"""Review one local paragraph history before copying, writing or checking it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QBoxLayout, QCheckBox, QFileDialog, QVBoxLayout, QWidget

from octobrowse.number_report import validate_path
from octobrowse.revision_report import Report
from .reader_export import write_document
from .reflow import fit_row
from .trail_tools import plain, wrap
from .widgets import ToolDialog, button


class Review(ToolDialog):
    def __init__(self, parent: QWidget, report: Report, available: Callable[[], bool]):
        super().__init__(parent, "Revision Map report", 870, 655)
        self.available = available
        self.report = report
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 14)
        box.addWidget(wrap("Review the paragraph history", "PaletteTitle"))
        box.addWidget(wrap(
            "Includes counts, positions and the selected order comparison, if any. "
            "Clipboard text and saved files are unencrypted. Check the preview for sensitive details."
        ))
        self.identify = QCheckBox("Include exact text, titles, full URLs, dates, offsets and hashes")
        self.identify.toggled.connect(self.render)
        box.addWidget(self.identify)
        self.preview = plain("Report contents")
        box.addWidget(self.preview, 1)
        self.status = wrap("")
        box.addWidget(self.status)
        self.actions = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.actions.addWidget(button("Check file…", self.compare))
        self.actions.addStretch()
        self.actions.addWidget(button("Copy report", self.copy))
        self.actions.addWidget(button("Save HTML…", self.save, "Primary"))
        self.actions.addWidget(button("Close", self.accept))
        box.addLayout(self.actions)
        self.render()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "actions"):
            fit_row(self.actions, self.width() - 42)

    def render(self):
        self.report = replace(self.report, identify=self.identify.isChecked())
        self.preview.setPlainText(self.report.text())
        self.status.setText("Check file reads the bytes of a local HTML file without opening it in the browser.")

    def ready(self):
        if self.available():
            return True
        self.reject()
        return False

    def copy(self):
        if self.ready():
            QApplication.clipboard().setText(self.report.text())
            self.status.setText("Copied the reviewed text.")

    def save(self):
        if self.ready():
            path, _ = QFileDialog.getSaveFileName(self, "Save revision report", "Revisions.html", "HTML (*.html *.htm)")
            if path and self.ready():
                try:
                    validate_path(Path(path), existing=False)
                    write_document(path, (self.report.html(),))
                    self.status.setText("Saved the reviewed report as offline HTML.")
                except ValueError as exc:
                    self.status.setText(str(exc))
                except (OSError, RuntimeError):
                    self.status.setText("Could not save this file. Choose a writable local HTML file.")

    def compare(self):
        if self.ready():
            path, _ = QFileDialog.getOpenFileName(self, "Check revision report", "", "HTML (*.html *.htm)")
            if path and self.ready():
                try:
                    same = self.report.matches(Path(path))
                    self.status.setText(
                        "Exact document match. This checks the displayed data only and cannot establish authorship."
                        if same else "Different file. Check the paragraph, versions, order comparison and disclosure."
                    )
                except (OSError, ValueError, RuntimeError):
                    self.status.setText("Could not check this file. Choose a readable local HTML report.")
