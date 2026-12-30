"""An additive, reversible preflight for outgoing and incoming board selections."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QAbstractSpinBox, QBoxLayout, QHBoxLayout, QSlider, QSpinBox, QSplitter, QVBoxLayout, QWidget,
)

from octobrowse.trail_changes import Changes, Transition
from octobrowse.trails import Trails
from octobrowse.transfer_review import Review, omissions

from .count_strip import Column, CountStrip
from .reflow import fit_row, fit_scroll
from .trail_review import ChangeDialog, picker
from .trail_select import _checked, _item, _list, _set
from .trail_tools import TrailWindow, plain, single, tooltip, wrap
from .widgets import button, label

if TYPE_CHECKING:
    from main import OctoBrowse


class GapDialog(TrailWindow):
    """No file or browser state changes. Only acceptance can add to the parent selection."""

    def __init__(self, browser: OctoBrowse, scan: Trails, plan: Review, *, incoming: bool) -> None:
        super().__init__(browser, "Review transfer gaps", 1025, 740)
        self.scan, self.plan = scan, plan
        self.original = omissions(scan, plan.events, plan.fixed)
        self.additions: frozenset[int] = frozenset()
        self.content.addWidget(wrap("Review transfer gaps", "PaletteTitle"))
        self.content.addWidget(wrap(
            ("Only copies from the selected backup are visible. Earlier omissions are unknown. " if incoming else
             "This review uses the versions loaded with the board. ")
            + "A change counts when both neighboring versions in this set are included."
            + (" Partial scan. Unchecked comparisons are excluded." if self.original.partial_sources else "")
        ))
        self.tally = wrap("", "ReviewTotals")
        self.content.addWidget(self.tally)
        self.chooser = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.pairs = picker("Originally omitted version pairs", 15)
        for t in self.original.missing:
            before, after = self.scan.pages[t.before], self.scan.pages[t.after]
            count = t.rows().bit_count()
            title = f"v{t.version - 1} → v{t.version}   ·   Changes   {count}   ·   {single(after.page.title, 64)}"
            self.pairs.addItem(title)
            self.pairs.setItemData(self.pairs.count() - 1, tooltip(
                f"{before.page.url} · {before.timestamp} → {after.timestamp}"), Qt.ItemDataRole.ToolTipRole)
        self.chooser.addWidget(self.pairs, 1)
        moves = QHBoxLayout()
        self.read = button("Compare copies…", self.compare)
        self.pair = button("Add both sides", self.add_pair)
        moves.addWidget(self.read)
        moves.addWidget(self.pair)
        self.chooser.addLayout(moves)
        self.content.addLayout(self.chooser)
        self.detail = wrap("")
        self.content.addWidget(self.detail)
        if not self.original.missing:
            for control in (self.read, self.pair, self.pairs):
                control.hide()
        self.pairs.currentIndexChanged.connect(self.describe)
        self.tools = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.budget_controls = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        budget = QHBoxLayout()
        budget.addWidget(label("Extra copy limit", "ReadingTitle"))
        self.limit = QSpinBox()
        self.limit.setAccessibleName("Maximum additional copies for a suggestion")
        self.limit.setRange(0, len(plan.options) - 1)
        self.limit.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.limit.setMinimumWidth(45)
        self.limit.setValue(min(2, self.limit.maximum()))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Adjust extra copy limit")
        self.slider.setRange(0, self.limit.maximum())
        self.slider.setValue(self.limit.value())
        self.slider.valueChanged.connect(self.limit.setValue)
        self.limit.valueChanged.connect(self.slider.setValue)
        self.slider.setEnabled(self.limit.maximum() > 0)
        budget.addWidget(self.slider, 1)
        budget.addWidget(self.limit)
        self.suggest = button("Preview suggestion", self.suggestion)
        self.suggest.setToolTip("Replace the proposed additions with the best set at this limit. "
                                "Your original selection always stays checked.")
        self.budget_controls.addLayout(budget)
        self.budget_controls.addWidget(self.suggest)
        self.tools.addLayout(self.budget_controls)
        self.manual = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.latest = button("Add latest", lambda: self.add(self.original.latest))
        self.all_pairs = button("Add all pairs", self.add_pairs)
        self.reset = button("Reset", lambda: self.change(set()))
        for widget in (self.latest, self.all_pairs, self.reset):
            self.manual.addWidget(widget)
        self.tools.addLayout(self.manual)
        self.content.addLayout(self.tools)
        self.curve = CountStrip(self.colors)
        self.curve.setAccessibleName("Suggested coverage by extra copy limit. Use arrow keys to change the limit.")
        total, sources = self.original.total_changes, len(scan.sources)
        columns = [
            Column(f"+{i}", f"Limit {i} · Add {len(p.added)} copies · {p.characters:,} characters",
                   (p.retained, p.latest))
            for i, p in enumerate(plan.options)
        ]
        self.curve.populate(columns, [f"Changes / {total:,}", f"Latest / {sources}"], [total, sources],
                            self.limit.value())
        self.curve.currentCellChanged.connect(lambda _row, col, *_: self.limit.setValue(col))
        self.curve.setVisible(self.limit.maximum() > 0)
        self.content.addWidget(self.curve)
        self.content.addWidget(wrap(
            "Choose a column to explore a limit, then preview its suggestion. Suggestions favor changes, then "
            "latest copies. Ties favor fewer copies, less text and later versions. Manual choices can exceed the limit."
        ))
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 6, 0)
        self.added = wrap("", "ReadingTitle")
        column.addWidget(self.added)
        self.copies = _list("Additional copies. Check to propose including a copy.")
        self.labels: dict[int, str] = {}
        for group in scan.sources:
            for version, pos in enumerate(group, 1):
                self.labels[pos] = f"v{version} of {len(group)}"
        for pos in scan.related:
            if pos in plan.fixed:
                continue
            page = scan.pages[pos]
            marker = "  ·  Latest" if pos in self.original.latest else ""
            name = f"{self.labels[pos]}{marker}   /   {single(page.page.title, 64)}"
            item = _item(name, pos, False)
            item.setToolTip(tooltip(f"{name} · {page.timestamp} · {page.page.url}"))
            self.copies.addItem(item)
        column.addWidget(self.copies, 1)
        self.split.addWidget(left)
        self.text = plain("Complete saved text, address and date of the candidate addition")
        self.text.setObjectName("ReadingText")
        self.split.addWidget(self.text)
        self.split.setSizes([425, 500])
        self.content.addWidget(self.split, 1)
        self.apply = button("Use additions", self.commit, "Primary")
        self.bar.insertWidget(1, self.apply)
        self.close_button.setText("Cancel")
        self.copies.itemChanged.connect(self.refresh)
        self.copies.currentRowChanged.connect(self.show_copy)
        self.limit.valueChanged.connect(self.budget)
        if self.copies.count():
            self.copies.setCurrentRow(0)
        else:
            self.text.setPlainText("All available copies are already included.")
            self.suggest.setEnabled(False)
        self.refresh()
        self.budget()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "split"):
            small = event.size().width() < 785
            available = event.size().width() - 60
            fit_row(self.budget_controls, available)
            fit_row(self.manual, available)
            fit_row(self.chooser, available, minimum=725)
            fit_row(self.tools, available, minimum=725)
            self.split.setOrientation(Qt.Orientation.Vertical if small else Qt.Orientation.Horizontal)
            self.split.setMinimumHeight(420 if small else 218)
            fit_scroll(self.scroll)

    def show_copy(self) -> None:
        if (item := self.copies.currentItem()) is not None:
            pos = item.data(Qt.ItemDataRole.UserRole)
            page = self.scan.pages[pos]
            self.text.setPlainText(f"{page.page.title}\n{page.page.url}\n{page.timestamp}\n\n{page.page.text}")

    def budget(self) -> None:
        if self.curve.currentColumn() != self.limit.value():
            with QSignalBlocker(self.curve):
                self.curve.setCurrentCell(0, self.limit.value())
        proposal = self.plan.for_limit(self.limit.value())
        self.status.setText(f"Suggestion   +{len(proposal.added)}   ·   {proposal.retained:,} "
                            f"of {self.original.total_changes:,} changes   ·   {proposal.latest} "
                            f"of {len(self.scan.sources)} latest copies   ·   {proposal.characters:,} extra characters")

    def suggestion(self) -> None:
        proposal = self.plan.for_limit(self.limit.value())
        self.change(set(proposal.added))

    def add(self, positions) -> None:
        self.change(set(positions).union(self.additions) - self.plan.fixed)

    def change(self, wanted: set[int]) -> None:
        _set(self.copies, wanted)
        self.refresh()
        for index in range(self.copies.count()):
            if self.copies.item(index).data(Qt.ItemDataRole.UserRole) in wanted:
                self.copies.setCurrentRow(index)
                break

    def current_pair(self) -> Transition | None:
        idx = self.pairs.currentIndex()
        return self.original.missing[idx] if idx >= 0 else None

    def describe(self) -> None:
        t = self.current_pair()
        if not t:
            self.detail.setText("No observed change pairs are missing from the initial selection.")
            return
        selected = self.plan.fixed | self.additions
        missing = sum(i not in selected for i in (t.before, t.after))
        self.pair.setEnabled(missing > 0)
        states = [f"{name} {mask.bit_count()}" for mask, name in (
            (t.lost, "Quotes no longer found"), (t.found, "Quotes newly found"),
            (t.repeated, "Repetition changes"), (t.spacing, "Spacing changes"),
        ) if mask]
        message = ("Both included", "One side missing", "Both sides missing")[missing]
        url = single(self.scan.pages[t.after].page.url, 80)
        self.detail.setText(f"{message}   ·   {', '.join(states)}   ·   {url}")

    def refresh(self) -> None:
        self.additions = frozenset(_checked(self.copies))
        current = self.plan.fixed | self.additions
        summary = omissions(self.scan, self.plan.events, current)
        self.tally.setText(f"Preview   ·   {summary.description}")
        size = sum(len(self.scan.pages[i].page.text) for i in self.additions)
        self.added.setText(f"Add {len(self.additions)} copies   ·   {size:,} characters")
        self.apply.setEnabled(bool(self.additions))
        self.latest.setEnabled(bool(summary.latest))
        self.all_pairs.setEnabled(bool(summary.missing))
        self.reset.setEnabled(bool(self.additions))
        self.describe()

    def add_pair(self) -> None:
        if t := self.current_pair():
            self.add((t.before, t.after))

    def add_pairs(self) -> None:
        self.add(i for t in self.original.missing for i in (t.before, t.after))

    def compare(self) -> None:
        if not self.guard() or not (pair := self.current_pair()):
            return
        events = Changes((pair,), (pair.before, pair.after), self.original.partial_sources)
        dialog = ChangeDialog(self.browser, self.scan, events)
        dialog.left.show_version.hide()
        dialog.right.show_version.hide()
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def commit(self) -> None:
        if self.additions and self.guard():
            self.accept()
