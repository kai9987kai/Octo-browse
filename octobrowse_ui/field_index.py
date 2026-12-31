"""A one-pass index of changes across the selected sources."""

from __future__ import annotations

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QCheckBox, QHeaderView, QLineEdit, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from octobrowse.measurements import key
from octobrowse.number_trails import Catalog

from .reflow import fit_row
from .trail_review import picker
from .trail_tools import tooltip, wrap
from .widgets import button


class FieldIndex(QWidget):
    selected = pyqtSignal(str)
    requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.data: Catalog | None = None
        self.rows = ()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.intro = wrap(
            "Compare consecutive editions of each source. A rewrite keeps the same quantity in another notation. "
            "Missing or repeated labels interrupt comparisons. Select a row to trace the original passages."
        )
        layout.addWidget(self.intro)
        self.filters = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.filter = QLineEdit()
        self.filter.setClearButtonEnabled(True)
        self.filter.setPlaceholderText("Filter field names")
        self.filter.setAccessibleName("Filter discovered field names. Press Enter to trace the first match.")
        self.filter.textChanged.connect(self.display)
        self.filters.addWidget(self.filter, 1)
        self.order = picker("Order the field list", 16)
        self.order.addItems(("Most changes", "Most rewrites", "Most clear readings", "Name A–Z"))
        self.order.currentIndexChanged.connect(self.display)
        self.filters.addWidget(self.order)
        self.changed = QCheckBox("Changes only")
        self.changed.toggled.connect(self.display)
        self.filters.addWidget(self.changed)
        layout.addLayout(self.filters)
        self.table = QTableWidget(0, 6)
        self.table.setAccessibleName("Changes by field. Press Enter to trace the selected field.")
        self.table.setObjectName("Review")
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setTabKeyNavigation(False)
        self.table.setMinimumHeight(196)
        self.table.setWordWrap(False)
        self.table.setHorizontalHeaderLabels(("Field name", "Sources", "Clear", "Pairs", "Rewrites", "Changes"))
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(max(37, self.fontMetrics().height() + 18))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, 6):
            self.table.setColumnWidth(i, max(96, self.fontMetrics().horizontalAdvance("Rewrites") + 32))
        self.table.currentCellChanged.connect(self.choose)
        self.table.itemActivated.connect(lambda: self.requested.emit())
        layout.addWidget(self.table, 1)
        self.detail = wrap("", "ReviewTotals")
        layout.addWidget(self.detail)
        self.actions = row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.tally = wrap("")
        row.addWidget(self.tally)
        row.addStretch()
        self.trace = button("Trace selected field", lambda: self.requested.emit(), "Primary")
        self.filter.returnPressed.connect(self.trace.click)
        row.addWidget(self.trace)
        layout.addLayout(row)
        self.hide()

    def fit(self, width: int) -> None:
        fit_row(self.filters, width, minimum=540)
        fit_row(self.actions, width)
        self.table.setColumnHidden(1, width < 730)
        self.table.setColumnHidden(2, width < 640)
        self.table.setColumnHidden(4, width < 530)

    def clear(self) -> None:
        self.data = None
        self.rows = ()
        self.table.setRowCount(0)
        self.detail.clear()
        self.tally.clear()
        self.filter.clear()
        self.order.setCurrentIndex(0)
        self.hide()

    def load(self, result: Catalog, initial: str = "") -> None:
        self.data = result
        with QSignalBlocker(self.changed):
            self.changed.setChecked(False)
        self.display()
        if initial:
            for index, row in enumerate(self.rows):
                if key(row.name) == key(initial):
                    self.table.setCurrentCell(index, 0)
                    break
        self.show()
        self.table.setFocus()

    def display(self) -> None:
        if self.data is None:
            return
        text = key(" ".join(self.filter.text().split()))
        rows = (row for row in self.data.labels
                if (not self.changed.isChecked() or row.changes) and text in key(row.name))
        priorities = (
            lambda row: (-row.changes, -row.comparisons, key(row.name)),
            lambda row: (-row.equivalent, -row.comparisons, key(row.name)),
            lambda row: (-row.clear, -row.sources, key(row.name)),
            lambda row: key(row.name),
        )
        self.rows = tuple(sorted(rows, key=priorities[self.order.currentIndex()]))
        self.tally.setText(f"Showing {len(self.rows)} of {len(self.data.labels)} fields")
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(self.rows))
            for i, row in enumerate(self.rows):
                for j, field in enumerate((row.name, row.sources, row.clear, row.comparisons,
                                           row.equivalent, row.changes)):
                    item = QTableWidgetItem(str(field))
                    if j:
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    else:
                        item.setToolTip(tooltip(row.name))
                    self.table.setItem(i, j, item)
            self.table.setCurrentCell(0 if self.rows else -1, 0)
        self.choose()

    def choose(self) -> None:
        index = self.table.currentRow()
        self.trace.setEnabled(0 <= index < len(self.rows))
        if self.trace.isEnabled():
            row = self.rows[index]
            self.detail.setText(
                f"{row.name}   ·   {row.clear} clear readings   ·   Sources  {row.sources}   ·   "
                f"{row.comparisons} comparable pairs   ·   Rewrites  {row.equivalent}   ·   {row.changes} changes"
            )
            self.selected.emit(row.name)
        elif self.filter.text().strip():
            self.detail.setText("No matching field names. Try fewer words or clear the filter.")
        else:
            self.detail.setText("No changes to compare. Clear Changes only to see all recognized fields.")
