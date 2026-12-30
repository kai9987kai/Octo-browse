"""Explicit, transient query controls for the offline timeline."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QBoxLayout, QCheckBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from octobrowse.phrase_match import MAX_PHRASE, Phrases
from octobrowse.saved_pages import SavedPage

from .reflow import fit_row
from .trail_review import picker
from .trail_tools import single, tooltip, wrap
from .widgets import button, label


def _field(name: str) -> QLineEdit:
    field = QLineEdit()
    field.setAccessibleName(name)
    field.setClearButtonEnabled(True)
    field.setPlaceholderText(name)
    field.setMaxLength(2 * MAX_PHRASE + 1)  # Qt counts UTF-16 units. Validate code points before use.
    return field


class QueryBar(QWidget):
    submitted = pyqtSignal()
    edited = pyqtSignal()

    def __init__(self, source: SavedPage | None = None, initial: str = "") -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.heading = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.heading.addWidget(label("Phrase Timeline", "PaletteTitle"))
        self.scope = picker("Saved text to search", 18)
        if source:
            self.scope.addItem("This source only · " + single(source.page.title, 60), source.page.url)
            self.scope.setItemData(0, tooltip(source.page.url), Qt.ItemDataRole.ToolTipRole)
        self.scope.addItem("All Saved Pages", "")
        self.scope.addItem("Fictional tram example", None)
        self.heading.addWidget(self.scope, 1)
        self.try_example = button("Try the tram example", self.example)
        self.heading.addWidget(self.try_example)
        box.addLayout(self.heading)
        inputs = QHBoxLayout()
        self.first = _field("Phrase A")
        self.second = _field("Phrase B (optional)")
        if len(initial) <= MAX_PHRASE:
            self.first.setText(initial)
        for name, field in (("A", self.first), ("B", self.second)):
            inputs.addWidget(label(name, "ReadingTitle"))
            inputs.addWidget(field, 1)
            field.returnPressed.connect(self.submitted.emit)
            field.textChanged.connect(lambda: self.edited.emit())
        self.search = button("Search", lambda: self.submitted.emit(), "Primary")
        inputs.addWidget(self.search)
        box.addLayout(inputs)
        self.options = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        choices = QHBoxLayout()
        self.case = QCheckBox("Match case")
        self.space = QCheckBox("Flexible spacing")
        self.space.setToolTip("Treat a run of spaces, line breaks or tabs as a single space.")
        for widget in (self.case, self.space):
            choices.addWidget(widget)
            widget.toggled.connect(lambda: self.edited.emit())
        choices.addStretch()
        self.options.addLayout(choices)
        self.options.addWidget(wrap("Counts use non-overlapping text matches in saved order."))
        box.addLayout(self.options)
        self.scope.currentIndexChanged.connect(lambda: self.edited.emit())

    def fit(self, width: int) -> None:
        fit_row(self.heading, width, minimum=645)
        fit_row(self.options, width, minimum=635)

    def query(self) -> Phrases:
        return Phrases(self.first.text(), self.second.text(), self.case.isChecked(), self.space.isChecked())

    def example(self) -> None:
        self.scope.setCurrentIndex(self.scope.count() - 1)
        self.first.setText("23:40")
        self.second.setText("23:15")
        self.submitted.emit()
