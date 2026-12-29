"""Read-only comparison of rankings for the current analysis, including its active order."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from octobrowse.cortex_positions import Comparison, PolicyStatus, Positions
from ..widgets import ToolDialog, button, label
from .compare import reading
from .views import ScrollPanel, line, note

if TYPE_CHECKING:
    from .lab import ResearchLab


class Rankings(ToolDialog):
    """Positions are meaningful only in their original result. Never retain a second source list."""

    def __init__(self, lab: ResearchLab) -> None:
        super().__init__(lab, "Compare rankings", 925, 670)
        self.lab = lab
        self.pending: Comparison | None = None
        self.positions: Positions | None = None
        self.indices: tuple[int, ...] = ()
        self.finished.connect(self.finish)
        surface = ScrollPanel(self)
        surface.body.setMinimumHeight(500)
        frame = QVBoxLayout(self)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.addWidget(surface)
        layout = QVBoxLayout(surface.body)
        layout.setContentsMargins(18, 12, 18, 14)
        layout.setSpacing(8)
        self.question = note("", "PaletteTitle")
        layout.addWidget(self.question)
        self.caption = note()
        layout.addWidget(self.caption)
        self.method = QComboBox()
        self.method.setAccessibleName("Compare Original with")
        self.method.addItems(["Cortex", "Shown"])
        self.method.currentIndexChanged.connect(self.refresh)
        self.moved = QCheckBox("Moved only")
        self.moved.toggled.connect(self.refresh)
        self.policy = button("Include PICO", self.include)
        self.policy.setAccessibleName("Include experimental PICO ranking")
        self.policy.setToolTip("Use the optional experimental policy on just these passages")
        bar = QHBoxLayout()
        bar.addWidget(label("Compare Original with"))
        bar.addWidget(self.method)
        bar.addWidget(self.moved)
        bar.addStretch()
        bar.addWidget(self.policy)
        layout.addLayout(bar)
        self.summary = note("Checking positions…", "ReviewTotals")
        layout.addWidget(self.summary)

        self.table = QTableWidget(0, 6)
        self.table.setObjectName("Review")
        self.table.setAccessibleName("Original and alternative passage positions")
        self.table.setHorizontalHeaderLabels(["Source and excerpt", "Original", "Cortex", "PICO", "Shown", "Change"])
        self.table.horizontalHeaderItem(0).setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(max(48, self.fontMetrics().lineSpacing() * 2 + 18))
        self.table.setWordWrap(False)
        self.table.setShowGrid(False)
        self.table.setMinimumSize(440, 128)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setTabKeyNavigation(False)
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(60)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, self.table.columnCount()):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.table.currentCellChanged.connect(self.select)
        self.table.cellActivated.connect(self.reveal)
        layout.addWidget(self.table, 3)
        self.detail = note("", "LabTitle")
        self.source = note()
        self.quote = reading("Verbatim passage from the selected comparison row")
        self.quote.setMinimumHeight(60)
        layout.addWidget(self.detail)
        layout.addWidget(self.source)
        layout.addWidget(self.quote, 1)
        actions = QHBoxLayout()
        self.status = note()
        self.close_button = button("Close", self.reject)
        self.show_row = button("Show in Explore", self.reveal, "Primary")
        actions.addWidget(self.status, 1)
        actions.addWidget(self.close_button)
        actions.addWidget(self.show_row)
        layout.addLayout(actions)
        self.set_busy(True)

    def set_busy(self, active: bool) -> None:
        for widget in (self.method, self.moved, self.policy, self.table):
            widget.setEnabled(not active)
        self.show_row.setEnabled(not active and self.selected() is not None)

    def include(self) -> None:
        if self.positions and self.positions.status == PolicyStatus.OPTIONAL:
            self.start(True)

    def start(self, include: bool = False) -> None:
        lab = self.lab
        result = lab.result
        if (lab.rankings is not self or not result or self.pending or not lab.standard()
                or not result.current(lab.serial, lab.selection) or not lab.check_saved()):
            return
        self.pending = Comparison(result, include)
        self.set_busy(True)
        lab.busy(True)
        self.status.setText("Checking PICO…" if include else "Comparing the same passages…")
        lab.queue.submit(self.pending)

    def deliver(self, task: Comparison, positions: Positions | None) -> None:
        lab = self.lab
        if self.pending is not task:
            return

        def ready(ok: bool) -> None:
            if lab.rankings is not self or self.pending is not task:
                return
            self.pending = None
            lab.busy(False)
            if (not ok or task.result is not lab.result or not task.result.current(lab.serial, lab.selection)
                    or not lab.standard() or not lab.check_saved()):
                self.reject()
                return
            if not positions or len(positions.shown) != len(task.result.original):
                self.reject()
                lab.status.setText("Ranking comparison stopped. Your analysis is unchanged.")
                return
            self.positions = positions
            self.question.setText(line(task.result.request.query, 92))
            self.caption.setText(f"Shown follows Explore ({task.result.backend}). "
                                 "The other columns exclude preferences. Lower numbers rank higher.")
            self.policy.setVisible(positions.status == PolicyStatus.OPTIONAL)
            self.status.setText(positions.status.value)
            if positions.pico:
                with QSignalBlocker(self.method):
                    self.method.addItem("PICO")
                    if task.include_pico:
                        self.method.setCurrentIndex(2)
            self.refresh()
            self.set_busy(False)
            self.table.setFocus()
            lab.panel_status()

        lab.captures.check_all(ready)

    def selected(self) -> int | None:
        index = self.table.currentRow()
        return self.indices[index] if 0 <= index < len(self.indices) else None

    def order(self) -> tuple[int, ...]:
        if not self.positions:
            return ()
        return (self.positions.cortex, self.positions.shown, self.positions.pico)[self.method.currentIndex()]

    def refresh(self) -> None:
        result, data, order = self.lab.result, self.positions, self.order()
        if not result or not data or not order:
            return
        current = self.selected()
        if current is None and (row := self.lab.current()):
            current = result.original.index(row)
        total = len(order)
        k = min(total, 5)
        up = sum(rank < n for n, rank in enumerate(order, 1))
        down = sum(rank > n for n, rank in enumerate(order, 1))
        overlap = sum(rank <= k for rank in order[:k])
        method = self.method.currentText()
        self.summary.setText(f"{method}    ·    {up} up    {down} down    {total - up - down} unchanged"
                             f"    ·    {overlap} of the first {k} stay in the top {k}")
        indices = sorted(range(total), key=order.__getitem__)
        self.indices = tuple(i for i in indices if not self.moved.isChecked() or order[i] != i + 1)
        with QSignalBlocker(self.table):
            self.table.setRowCount(0)
            self.table.setRowCount(len(self.indices))
            for n, i in enumerate(self.indices):
                p = result.original[i].part
                shift = i + 1 - order[i]
                change = f"Up {shift}" if shift > 0 else f"Down {-shift}" if shift < 0 else "Same"
                values = (f"{line(p.source.title, 58)}\n{line(p.quote, 94)}", i + 1, data.cortex[i],
                          data.pico[i] if data.pico else "—", data.shown[i], change)
                for col, value in enumerate(values):
                    cell = QTableWidgetItem(str(value))
                    if col:
                        cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    if col == (2, 4, 3)[self.method.currentIndex()]:
                        font = cell.font()
                        font.setBold(True)
                        cell.setFont(font)
                    self.table.setItem(n, col, cell)
            if self.indices:
                self.table.setCurrentCell(self.indices.index(current) if current in self.indices else 0, 0)
        self.select()

    def select(self) -> None:
        i, result = self.selected(), self.lab.result
        self.show_row.setEnabled(i is not None and not self.pending)
        if i is None or not result:
            self.detail.setText("No passages moved. Clear Moved only to review all excerpts.")
            self.quote.clear()
            self.source.clear()
            return
        row = result.original[i]
        p = row.part
        move = f"Original #{i + 1}   →   {self.method.currentText()} #{self.order()[i]}"
        reason = row.reason.replace("1 terms", "1 term", 1) if len(row.matched) == 1 else row.reason
        self.detail.setText(f"{move}    ·    {reason}")
        self.source.setText(f"{line(p.source.title, 43)}   ·   {p.source.revision}   ·   [{p.start}, {p.end})"
                            f"   ·   {p.source.fingerprint[:12]}   ·   {line(p.source.url, 46)}")
        self.quote.setPlainText(p.quote)

    def reveal(self) -> None:
        lab, index = self.lab, self.selected()
        result = lab.result
        if index is None or not result or self.pending or not lab.check_saved():
            return

        def show(ok: bool) -> None:
            if (ok and lab.rankings is self and not self.pending and self.selected() == index and result is lab.result
                    and result.current(lab.serial, lab.selection) and lab.standard() and lab.check_saved()):
                self.accept()
                lab.focus_row(result.original[index].part)

        lab.captures.check_all(show)

    def finish(self) -> None:
        lab = self.lab
        if lab.rankings is not self:
            return
        lab.rankings = None
        lab.explore.rankings.setEnabled(lab.result is not None and not lab.explore.cancel.isEnabled())
        if self.pending:
            queue = lab.queue
            if queue.pending is self.pending or (queue.active and queue.active.request is self.pending):
                queue.cancel()
            self.pending = None
            lab.busy(False)
        self.positions = None
        self.indices = ()
        with QSignalBlocker(self.table):
            self.table.setRowCount(0)
        for view in (self.question, self.caption, self.detail, self.source, self.quote, self.summary, self.status):
            view.clear()
        lab.panel_status()
        self.deleteLater()
