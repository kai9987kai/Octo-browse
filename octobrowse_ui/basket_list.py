"""An ordered, checkable list with open-tab and saved-copy coverage."""

from __future__ import annotations

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QHeaderView, QLineEdit, QTableWidgetItem, QVBoxLayout, QWidget,
)

from octobrowse.link_basket import Basket, Edits

from .basket_actions import LinksTable
from .basket_review import Review, encoded
from .reflow import fit_row
from .trail_review import picker
from .trail_tools import tooltip, wrap
from .widgets import button


def line() -> QBoxLayout:
    box = QBoxLayout(QBoxLayout.Direction.LeftToRight)
    box.setSpacing(7)
    return box


class BasketList(QWidget):
    changed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.edits = Edits()
        self.before: Review | None = None
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.setContentsMargins(0, 0, 0, 0)
        self.totals = wrap("", "ReviewTotals")
        layout.addWidget(self.totals)
        self.table = LinksTable(0, 5)
        self.table.setObjectName("Review")
        self.table.setAccessibleName("Link Basket. Press Space to check or uncheck a destination.")
        self.table.setHorizontalHeaderLabels(["Destination", "In this window", "Saved", "Seen", "Added from"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.setTabKeyNavigation(False)
        self.table.setWordWrap(False)
        self.table.setMinimumHeight(186)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(max(37, self.fontMetrics().height() + 16))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setMinimumSectionSize(62)
        for i, sample in ((1, "In this window"), (2, "Saved"), (3, "Seen"), (4, "Workspace + 3")):
            self.table.setColumnWidth(i, self.fontMetrics().horizontalAdvance(sample) + 38)
        self.table.itemChanged.connect(self.toggled)
        self.table.currentCellChanged.connect(self.show_address)
        layout.addWidget(self.table, 1)
        self.empty = wrap(
            "Plan a reading session without opening any sites\n\n"
            "1.  Paste one address per line, or collect links from your tabs, saved pages or workspaces.\n\n"
            "2.  Check the destinations to keep. Repeats share a row. Press Space to toggle a row.\n\n"
            "3.  Read saved copies offline, save a new workspace or review which missing tabs to open.",
            "EmptyState",
        )
        layout.addWidget(self.empty, 1)
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.address.setAccessibleName("Full encoded address of the highlighted destination")
        layout.addWidget(self.address)
        self.detail = wrap("")
        layout.addWidget(self.detail)
        self.actions = line()
        self.selection = line()
        self.preset = picker("Choose a set of addresses to check", 14)
        self.preset.addItems([
            "All links", "No links", "Missing tabs", "Already open", "With saved copies", "No saved copies",
            "Seen more than once", "Same site as row",
        ])
        self.selection.addWidget(self.preset, 1)
        self.apply = button("Select only", self.select)
        self.selection.addWidget(self.apply)
        self.actions.addLayout(self.selection, 1)
        self.order = line()
        self.up = button("Move up", lambda: self.move(-1))
        self.down = button("Move down", lambda: self.move(1))
        self.remove = button("Remove checked", lambda: self.update_list(self.basket.remove()))
        self.remove.setToolTip("Remove checked addresses from this basket only. Use Undo to bring them back.")
        for control in (self.up, self.down, self.remove):
            self.order.addWidget(control)
        self.actions.addLayout(self.order)
        self.history = line()
        self.undo = button("Undo", lambda: self.restore(True))
        self.redo = button("Redo", lambda: self.restore(False))
        for control in (self.undo, self.redo):
            self.history.addWidget(control)
        self.actions.addLayout(self.history)
        layout.addLayout(self.actions)

    @property
    def basket(self) -> Basket:
        return self.edits.current

    def fit(self, width: int) -> None:
        fit_row(self.actions, width, minimum=834)
        fit_row(self.selection, width)
        fit_row(self.order, width)
        self.table.setColumnHidden(4, width < 780)
        self.table.setColumnHidden(3, width < 620)
        self.table.setColumnHidden(2, width < 440)

    def update_list(self, basket: Basket, index: int | None = None) -> None:
        self.edits.update(basket)
        self.render(index)

    def restore(self, undo: bool) -> None:
        if undo:
            self.edits.undo()
        else:
            self.edits.redo()
        self.render()

    def render(self, index: int | None = None) -> None:
        if self.before is None:
            return
        links = self.basket.links
        if index is None:
            index = self.table.currentRow()
        with QSignalBlocker(self.table):
            self.table.clearContents()
            self.table.setRowCount(len(links))
            for i, entry in enumerate(links):
                match = self.before.match(entry)
                saved = "Unknown" if match.copies is None else str(match.copies)
                origin = entry.origins[0]
                if len(entry.origins) > 1:
                    origin += f" + {len(entry.origins) - 1}"
                values = (encoded(entry.address), match.description(), saved, str(entry.count), origin)
                for col, text in enumerate(values):
                    item = QTableWidgetItem(text)
                    item.setToolTip(tooltip(text if col != 4 else ", ".join(entry.origins)))
                    if col == 0:
                        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                        item.setCheckState(Qt.CheckState.Checked if entry.checked else Qt.CheckState.Unchecked)
                    self.table.setItem(i, col, item)
            if links:
                self.table.setCurrentCell(max(0, min(index, len(links) - 1)), 0)
        self.show_address()
        self.refresh_selection()

    def refresh_selection(self) -> None:
        if self.before is None:
            return
        rows = self.basket.checked
        missing = len(self.before.missing(self.basket))
        repeated = sum(row.count - 1 for row in self.basket.links)
        have = sum(bool(self.before.match(row).copies) for row in rows)
        saved = f"{have} with saved text" if self.before.copies is not None else "Saved Pages unavailable"
        tab = "tab" if missing == 1 else "tabs"
        noun = "repeat" if repeated == 1 else "repeats"
        self.totals.setText(
            f"{len(rows)} of {len(self.basket.links)} checked   ·   {missing} missing {tab}   ·   {saved}"
            f"   ·   {repeated} {noun} grouped"
        )
        empty = not self.basket.links
        self.empty.setVisible(empty)
        for control in (self.totals, self.table, self.address, self.detail, self.up, self.down, self.remove,
                        self.preset, self.apply):
            control.setVisible(not empty)
        for control in (self.undo, self.redo):
            control.setVisible(not empty or self.edits.can_undo or self.edits.can_redo)
        self.remove.setEnabled(bool(rows))
        self.apply.setEnabled(bool(self.basket.links))
        self.undo.setEnabled(self.edits.can_undo)
        self.redo.setEnabled(self.edits.can_redo)
        self.changed.emit()

    def show_address(self) -> None:
        index = self.table.currentRow()
        valid = self.before is not None and 0 <= index < len(self.basket.links)
        self.up.setEnabled(valid and index > 0)
        self.down.setEnabled(valid and index < len(self.basket.links) - 1)
        if not valid:
            self.address.clear()
            self.detail.setText("Add links to start. No sites are opened during review.")
            return
        entry = self.basket.links[index]
        self.address.setText(encoded(entry.address))
        self.address.setCursorPosition(0)
        match = self.before.match(entry)
        saved = f"{match.copies} saved" if match.copies is not None else "Unknown saved count"
        origins = " + ".join(entry.origins)
        self.detail.setText(
            f"{index + 1}   ·   {origins}   ·   Seen {entry.count}   ·   {match.description()}   ·   {saved}"
            "   ·   Saved editions share one source across page fragments."
        )

    def selected(self) -> set[int]:
        return {i for i in range(self.table.rowCount())
                if self.table.item(i, 0).checkState() == Qt.CheckState.Checked}

    def toggled(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            self.edits.update(self.basket.select(self.selected()))
            self.refresh_selection()

    def select(self) -> None:
        if self.before is None or not self.basket.links:
            return
        mode = self.preset.currentIndex()
        if mode in (4, 5) and self.before.copies is None:
            self.detail.setText("Saved Pages unavailable. Refresh before selecting by saved copies.")
            return
        index = self.table.currentRow()
        if index < 0:
            return
        site = self.basket.links[index].target.navigation[:3]
        indices = []
        for i, row in enumerate(self.basket.links):
            match = self.before.match(row)
            if (True, False, not match.present, bool(match.present), bool(match.copies), not match.copies,
                    row.count > 1, row.target.navigation[:3] == site)[mode]:
                indices.append(i)
        self.update_list(self.basket.select(indices))

    def move(self, offset: int) -> None:
        index = self.table.currentRow()
        if 0 <= index < len(self.basket.links) and 0 <= index + offset < len(self.basket.links):
            self.update_list(self.basket.move(index, offset), index + offset)
