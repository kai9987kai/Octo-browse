"""Review and recheck a local Number Trails report, without rendering untrusted HTML."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QBoxLayout, QCheckBox, QFileDialog, QVBoxLayout, QWidget

from octobrowse.number_report import Report, validate_path
from octobrowse.number_series import Series

from .reader_export import write_document
from .reflow import fit_row
from .trail_tools import plain, wrap
from .widgets import ToolDialog, button


class NumberReport(ToolDialog):
    def __init__(self, owner: QWidget, series: Series, example: bool, available: Callable[[], bool]) -> None:
        super().__init__(owner, "Number Trails report", 910, 640)
        self.series = series
        self.example = example
        self.available = available
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 14)
        box.addWidget(wrap("Review the numbers", "PaletteTitle"))
        box.addWidget(wrap(
            "The report includes this field, its values, dates and any limit. Manual comparisons stay here. "
            "Clipboard text and saved files are unencrypted. Check for private details before sharing."
        ))
        self.identify = QCheckBox("Include titles, full addresses, exact fields, offsets and text hashes")
        self.identify.toggled.connect(self.render)
        box.addWidget(self.identify)
        self.preview = plain("Report text and data used to draw the offline chart")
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

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "actions"):
            fit_row(self.actions, event.size().width() - 36)

    def render(self) -> None:
        self.report = Report(self.series, self.identify.isChecked(), self.example)
        self.preview.setPlainText(self.report.text())
        self.status.setText("Check file compares an existing HTML report byte for byte without opening it in a tab.")

    def ready(self) -> bool:
        if self.available():
            return True
        self.reject()
        return False

    def copy(self) -> None:
        if self.ready():
            QApplication.clipboard().setText(self.report.text())
            self.status.setText("Copied the reviewed report.")

    def save(self) -> None:
        if not self.ready():
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save number report", "Numbers.html", "HTML (*.html *.htm)")
        if path and self.ready():
            try:
                validate_path(Path(path), existing=False)
                write_document(path, (self.report.html(),))
                self.status.setText("Saved the reviewed report and chart as offline HTML.")
            except (OSError, ValueError, RuntimeError):
                self.status.setText("Could not save the report. Choose a local HTML file in a writable folder.")

    def compare(self) -> None:
        if not self.ready():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Check number report", "", "HTML (*.html *.htm)")
        if path and self.ready():
            try:
                same = self.report.matches(Path(path))
                self.status.setText(
                    "Exact document match. This checks the displayed data only and cannot establish authorship."
                    if same else "Different document. Check the source, copies, field, limit and disclosure options."
                )
            except (OSError, ValueError, RuntimeError):
                self.status.setText("Could not check this file. Choose a readable local HTML report.")
