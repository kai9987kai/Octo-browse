"""Explicit inputs and locked scopes for a local saved-number scan."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QBoxLayout, QComboBox, QLineEdit, QVBoxLayout, QWidget

from octobrowse.ferry_lesson import FIELD
from octobrowse.measurements import MAX_LABEL, Quantity, label_text, parse
from octobrowse.number_trails import Catalog
from octobrowse.saved_pages import SavedPage

from .reflow import fit_row
from .trail_review import picker
from .trail_tools import single, tooltip
from .widgets import button, label


class Query(QWidget):
    edited = pyqtSignal()
    submitted = pyqtSignal()
    browse = pyqtSignal()

    def __init__(self, source: SavedPage | None, urls: tuple[str, ...] | None, example_only: bool) -> None:
        super().__init__()
        self.urls = urls
        self.source = source
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.head = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.head.addWidget(label("Number Trails", "PaletteTitle"))
        self.scope = picker("Saved copies to check", 16)
        if not example_only:
            if urls is not None:
                self.scope.addItem(f"Link Basket   ·   {len(urls)} selected", "basket")
            else:
                if source is not None:
                    self.scope.addItem("This source   ·   " + single(source.page.title), "source")
                    self.scope.setItemData(0, tooltip(source.page.url), Qt.ItemDataRole.ToolTipRole)
                self.scope.addItem("All Saved Pages", "all")
        if urls is None or example_only:
            self.scope.addItem("Fictional ferry example", "example")
        self.scope.setEnabled(self.scope.count() > 1)
        self.scope.currentIndexChanged.connect(self.new_scope)
        self.head.addWidget(self.scope, 1)
        self.demo = button("Try the ferry example", self.example)
        self.demo.setVisible(urls is None and not example_only)
        self.head.addWidget(self.demo)
        box.addLayout(self.head)
        self.row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.terms = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.field = picker("Field name, such as Crossing time", 14)
        self.field.setEditable(True)
        self.field.setToolTip("Enter the words before a number or choose Find fields to fill the list.")
        self.field.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.field.setCompleter(None)
        self.field.lineEdit().setPlaceholderText("Field name, e.g. Crossing time")
        self.field.lineEdit().setAccessibleName("Field name")
        self.field.lineEdit().returnPressed.connect(self.submitted.emit)
        self.field.currentTextChanged.connect(lambda: self.edited.emit())
        self.terms.addWidget(self.field, 1)
        self.find = button("Find fields", lambda: self.browse.emit())
        self.find.setToolTip("List field names with at least one recognized amount in this selection.")
        self.terms.addWidget(self.find)
        self.row.addLayout(self.terms, 3)
        self.actions = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.limit = QLineEdit()
        self.limit.setAccessibleName("Optional upper limit with unit")
        self.limit.setToolTip("A crossing moves between above this limit and at or below it.")
        self.limit.setPlaceholderText("Upper limit, e.g. 75 min")
        self.limit.setClearButtonEnabled(True)
        self.limit.returnPressed.connect(self.submitted.emit)
        self.limit.textChanged.connect(lambda: self.edited.emit())
        self.actions.addWidget(self.limit, 1)
        self.trace = button("Trace", lambda: self.submitted.emit(), "Primary")
        self.actions.addWidget(self.trace)
        self.row.addLayout(self.actions, 2)
        box.addLayout(self.row)

    def fit(self, width: int) -> None:
        fit_row(self.head, width, minimum=670)
        fit_row(self.row, width, minimum=720)
        fit_row(self.terms, width)
        fit_row(self.actions, width)

    def selection(self) -> tuple[str, ...] | None:
        scope = self.scope.currentData()
        if scope == "source" and self.source is not None:
            return (self.source.page.url,)
        if scope in ("example", "basket"):
            return self.urls
        if scope == "all" and self.urls is None:
            return None
        raise ValueError("Select a scope.")

    def inputs(self) -> tuple[str, Quantity | None]:
        name = label_text(self.field.currentText())
        raw = self.limit.text().strip()
        limit = parse(raw) if raw else None
        if raw and limit is None:
            raise ValueError("Use a limit with the same unit, such as 75 min or 18:00, or leave it empty.")
        return name, limit

    def new_scope(self) -> None:
        self.field.clear()
        self.field.clearEditText()
        self.limit.clear()
        self.edited.emit()

    def example(self) -> None:
        example = self.scope.findData("example")
        if example < 0:
            return
        self.scope.setCurrentIndex(example)
        self.field.setEditText(FIELD)
        self.limit.setText("75 min")
        self.submitted.emit()

    def show_labels(self, data: Catalog) -> None:
        self.field.blockSignals(True)
        self.field.clear()
        for i, item in enumerate(data.labels):
            self.field.addItem(item.name)
            hint = f"{item.editions} editions   ·   {item.sources} sources   ·   {item.occurrences} occurrences"
            self.field.setItemData(i, tooltip(hint), Qt.ItemDataRole.ToolTipRole)
        self.field.setCurrentIndex(0 if data.labels else -1)
        self.field.blockSignals(False)
        if data.labels:
            self.field.setFocus()
            self.field.lineEdit().selectAll()

    def set_initial(self, name: str) -> None:
        if len(name) <= MAX_LABEL and "\n" not in name:
            self.field.setEditText(name)
