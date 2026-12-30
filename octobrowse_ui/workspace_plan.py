"""Compare a named workspace with this window before loading any web pages."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, Qt, QUrl
from PyQt6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QTableWidget,
    QTableWidgetItem,
)

from octobrowse.session import MAX_SESSION_TABS
from octobrowse.workspace_plan import Opening

from .reflow import fit_row, fit_scroll
from .trail_tools import TrailWindow, single, standard, tooltip, wrap
from .widgets import button, label
from .workspace_open import Snapshot, apply, capture

if TYPE_CHECKING:
    from main import OctoBrowse


def _encoded(address: str) -> str:
    return QUrl(address).toString(QUrl.ComponentFormattingOption.FullyEncoded)


class _Tabs(QTableWidget):
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Space and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            item = self.item(self.currentRow(), 0)
            if item and item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                checked = item.checkState() == Qt.CheckState.Checked
                item.setCheckState(Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked)
            event.accept()
            return
        super().keyPressEvent(event)


class PlanDialog(TrailWindow):
    def __init__(self, browser: OctoBrowse, identifier: str = "") -> None:
        super().__init__(browser, "Open Missing Tabs", 925, 630)
        self.before: Snapshot | None = None
        self.requested: Opening | None = None
        self.opened = 0
        header = QHBoxLayout()
        header.addWidget(label("Workspace"))
        self.workspaces = QComboBox()
        self.workspaces.setAccessibleName("Saved workspace")
        self.workspaces.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.workspaces.setMinimumContentsLength(8)
        self.workspaces.currentIndexChanged.connect(self.preview)
        header.addWidget(self.workspaces, 1)
        self.refresh = button("Refresh", lambda: self.reload(self.workspaces.currentData()))
        header.addWidget(self.refresh)
        self.content.addLayout(header)
        self.summary = wrap("", "ReviewTotals")
        self.content.addWidget(self.summary)
        self.table = _Tabs(0, 4)
        self.table.setObjectName("Review")
        self.table.setAccessibleName("Workspace tabs. Press Space to include or skip a missing tab.")
        self.table.setHorizontalHeaderLabels(["Availability", "Site", "Saved title", "Layout"])
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setMinimumHeight(174)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(max(39, self.fontMetrics().height() + 20))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        headings = self.table.horizontalHeader()
        headings.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        headings.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        headings.setMinimumSectionSize(90)
        for column, text in [(0, "Sleeping · tab 500"), (1, "library.community.example"), (3, "Pinned · pair 50")]:
            self.table.setColumnWidth(column, self.fontMetrics().horizontalAdvance(text) + 45)
        self.table.itemChanged.connect(self.update_plan)
        self.table.currentCellChanged.connect(self.show_address)
        self.content.addWidget(self.table, 1)
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setAccessibleName("Full saved address of the selected row")
        self.address.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.content.addWidget(self.address)
        self.controls = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        controls = QHBoxLayout()
        self.all = button("All missing", lambda: self.select(True))
        self.none = button("Clear", lambda: self.select(False))
        controls.addWidget(self.all)
        controls.addWidget(self.none)
        self.save = button("Save current tabs…", self.save_workspace)
        controls.addWidget(self.save)
        self.controls.addLayout(controls)
        subset = QHBoxLayout()
        self.site = button("Only this site", lambda: self.restrict(pair=False))
        self.site.setToolTip("Check missing tabs with the same scheme, host and port. Turn off extra copies.")
        self.pair = button("Only this pair", lambda: self.restrict(pair=True))
        self.pair.setToolTip("Check missing tabs in the highlighted split. Turn off extra copies.")
        subset.addWidget(self.site)
        subset.addWidget(self.pair)
        subset.addStretch()
        self.controls.addLayout(subset)
        self.content.addLayout(self.controls)
        self.partners = QCheckBox("Open extra copies to pair tabs")
        self.partners.setToolTip("If one side is open, load a new copy of it to recreate the saved split.")
        self.partners.toggled.connect(self.update_plan)
        self.content.addWidget(self.partners)
        self.hint = wrap("Press Space to include or skip a missing tab. Only new tabs can form a split. "
                         "Each saved address needs its own match, including the query and fragment. "
                         "Private tabs are excluded.")
        self.content.addWidget(self.hint)
        self.go = button("Open in background", self.commit, "Primary")
        self.bar.insertWidget(1, self.go)
        self.reload(identifier)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "controls"):
            fit_row(self.controls, event.size().width() - 60)
            fit_scroll(self.scroll)

    def reload(self, identifier: str | None = None) -> None:
        if not self.guard():
            return
        with QSignalBlocker(self.workspaces):
            self.workspaces.clear()
            for item in self.browser.workspaces:
                self.workspaces.addItem(single(item["name"]), item["id"])
            if identifier and (index := self.workspaces.findData(identifier)) >= 0:
                self.workspaces.setCurrentIndex(index)
        self.preview()

    def save_workspace(self) -> None:
        if self.guard():
            self.browser.save_current_workspace()
            self.reload()

    def clear_preview(self) -> None:
        self.before = self.requested = None
        self.go.setEnabled(False)
        self.go.setText("Open in background")
        self.table.setRowCount(0)
        self.address.clear()
        self.partners.setChecked(False)
        self.partners.setVisible(False)
        self.all.setEnabled(False)
        self.none.setEnabled(False)
        self.site.setEnabled(False)
        self.pair.setEnabled(False)
        self.status.clear()

    def preview(self) -> None:
        self.clear_preview()
        if not self.guard():
            return
        identifier = self.workspaces.currentData()
        self.save.setVisible(not identifier)
        self.all.setVisible(bool(identifier))
        self.none.setVisible(bool(identifier))
        self.site.setVisible(bool(identifier))
        self.pair.setVisible(bool(identifier))
        if not identifier:
            self.summary.setText("Save a workspace first. You can return here later to reopen just the tabs you need.")
            return
        try:
            self.before = capture(self.browser, identifier)
        except (ValueError, RuntimeError) as exc:
            self.summary.setText(str(exc))
            return
        plan = self.before.plan
        self.summary.setText(f"{len(plan.missing)} missing    ·    {plan.present} already here    ·    "
                             f"{plan.unavailable} unavailable    ·    {len(plan.places)} saved")
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(plan.places))
            pairs = {}
            for i, place in enumerate(plan.places):
                state = "Missing" if place.missing else "Unavailable"
                if place.present:
                    kind = "Sleeping" if place.present.sleeping else "Open"
                    state = f"{kind} · tab {place.present.position + 1}"
                site = QUrl(place.address).authority(QUrl.ComponentFormattingOption.FullyEncoded)
                layout = ["Pinned"] if place.pinned else []
                if place.partner is not None:
                    number = pairs.setdefault(min(place.partner, i), len(pairs) + 1)
                    layout.append(f"Pair {number}")
                for column, value in enumerate((state, site, single(place.title, 250), " · ".join(layout))):
                    cell = QTableWidgetItem(value or "—")
                    flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
                    if column == 0 and place.missing:
                        flags |= Qt.ItemFlag.ItemIsUserCheckable
                        cell.setCheckState(Qt.CheckState.Checked)
                    cell.setFlags(flags)
                    cell.setToolTip(tooltip(value))
                    self.table.setItem(i, column, cell)
        self.partners.setVisible(any(p.missing and p.partner is not None and plan.places[p.partner].present
                                     for p in plan.places))
        self.all.setEnabled(bool(plan.missing))
        self.none.setEnabled(bool(plan.missing))
        self.table.setCurrentCell(plan.missing[0] if plan.missing else 0, 0)
        self.show_address()
        fit_row(self.controls, self.width() - 60)
        self.update_plan()

    def show_address(self) -> None:
        index = self.table.currentRow()
        plan = self.before.plan if self.before else None
        self.site.setEnabled(bool(plan and plan.related(index, pair=False)))
        self.pair.setEnabled(bool(plan and plan.related(index, pair=True)))
        if plan and 0 <= index < len(plan.places):
            address = plan.places[index].address
            self.address.setText(_encoded(address) if address else "Only ordinary HTTP and HTTPS tabs are available.")
            self.address.setCursorPosition(0)
        else:
            self.address.clear()

    def restrict(self, *, pair: bool) -> None:
        if self.before and (indices := self.before.plan.related(self.table.currentRow(), pair=pair)):
            with QSignalBlocker(self.partners):
                self.partners.setChecked(False)
            self._check(indices)

    def select(self, checked: bool) -> None:
        if self.before:
            self._check(self.before.plan.missing if checked else ())

    def _check(self, indices: tuple[int, ...]) -> None:
        if self.before:
            with QSignalBlocker(self.table):
                for i in self.before.plan.missing:
                    state = Qt.CheckState.Checked if i in indices else Qt.CheckState.Unchecked
                    self.table.item(i, 0).setCheckState(state)
            self.update_plan()

    def update_plan(self) -> None:
        if not self.before:
            return
        plan = self.before.plan
        checked = [i for i in plan.missing if self.table.item(i, 0).checkState() == Qt.CheckState.Checked]
        opening = self.requested = plan.choose(checked, complete_pairs=self.partners.isChecked())
        with QSignalBlocker(self.table):
            for i, place in enumerate(plan.places):
                cell = self.table.item(i, 0)
                if place.missing:
                    cell.setText("Add · missing" if i in checked else "Skip · missing")
                    cell.setToolTip(tooltip("Press Space to change this choice."))
                elif place.present:
                    kind = "Sleeping" if place.present.sleeping else "Open"
                    state = f"{kind} · tab {place.present.position + 1}"
                    cell.setText("Extra copy" if i in opening.extra else state)
                    cell.setToolTip(tooltip(state))
        count = len(opening.indices)
        details = [f"{len(checked)} selected"]
        if opening.extra:
            details.append(f"{len(opening.extra)} extra")
        if opening.pairs:
            details.append(f"{opening.pairs} new split{'s' if opening.pairs > 1 else ''}")
        if opening.singles_from_pairs:
            details.append(f"{opening.singles_from_pairs} without a saved partner")
        if count and self.before.ordinary + count > MAX_SESSION_TABS:
            details.append(f"Session recovery only keeps the first {MAX_SESSION_TABS} ordinary tabs.")
        if count:
            self.status.setText("  ·  ".join(details))
        elif plan.missing:
            self.status.setText("Check a missing tab to open it.")
        else:
            self.status.setText("No missing web tabs in this workspace.")
        self.go.setEnabled(bool(count))
        self.go.setText(f"Open {count} in background" if count else "Open in background")

    def commit(self) -> None:
        if not self.before or not self.requested or not self.requested.indices or not self.guard():
            return
        self.go.setEnabled(False)
        try:
            self.opened = apply(self.browser, self.before, self.requested)
        except (ValueError, RuntimeError) as exc:
            self.clear_preview()
            self.summary.setText(str(exc))
            return
        self.accept()


def show_plan(browser: OctoBrowse, identifier: str = "") -> bool:
    if not standard(browser):
        browser.set_status("Open Missing Tabs is available from a standard tab.")
        return False
    dialog = PlanDialog(browser, identifier)
    try:
        dialog.exec()
        if dialog.opened:
            browser.set_status(f"Opened {dialog.opened} workspace tabs in the background.")
        return bool(dialog.opened)
    finally:
        dialog.deleteLater()
