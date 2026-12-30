"""Review exactly one saved source's count report before transferring any text."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QCheckBox, QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from octobrowse.phrase_match import Phrases
from octobrowse.phrase_report import Report
from octobrowse.phrase_timeline import History

from .reader_export import write_document
from .trail_tools import plain, wrap
from .widgets import ToolDialog, button


class ReportDialog(ToolDialog):
    def __init__(self, owner: QWidget, history: History, query: Phrases, example: bool,
                 available: Callable[[], bool]) -> None:
        super().__init__(owner, "Timeline report", 850, 600)
        self.history = history
        self.query = query
        self.example = example
        self.available = available
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.addWidget(wrap("Review the timeline report", "PaletteTitle"))
        layout.addWidget(wrap(
            "Check the search terms and dates before sharing. This report covers every version of the selected "
            "source. It includes no passages or notes. HTML files and clipboard text are unencrypted."
        ))
        self.identify = QCheckBox("Include source details")
        self.identify.setToolTip("Include titles, full addresses, copy IDs and text hashes.")
        self.identify.toggled.connect(self.render)
        layout.addWidget(self.identify)
        self.preview = plain("Complete report to copy or save")
        layout.addWidget(self.preview, 1)
        self.status = wrap("")
        layout.addWidget(self.status)
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(button("Copy report", self.copy))
        footer.addWidget(button("Save HTML…", self.save, "Primary"))
        footer.addWidget(button("Close", self.accept))
        layout.addLayout(footer)
        self.render()

    def render(self) -> None:
        self.report = Report.create(self.history, self.query, identify=self.identify.isChecked(), example=self.example)
        self.preview.setPlainText(self.report.text())
        self.status.setText("Includes titles, full addresses, copy IDs and text hashes. Check for private details."
                            if self.identify.isChecked() else "Titles, addresses, IDs and hashes are omitted.")

    def copy(self) -> None:
        if not self.available():
            self.reject()
            return
        QApplication.clipboard().setText(self.report.text())
        self.status.setText("Copied the reviewed report.")

    def save(self) -> None:
        if not self.available():
            self.reject()
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save timeline", "Timeline.html", "HTML (*.html *.htm)")
        if not self.available():
            self.reject()
        elif path:
            if Path(path).suffix.lower() not in (".html", ".htm"):
                self.status.setText("Choose a name ending in .html or .htm.")
                return
            try:
                write_document(path, (self.report.html(),))
            except OSError as exc:
                self.status.setText(f"Could not save this report. {exc}")
                return
            self.status.setText("Saved the reviewed report as offline HTML.")
