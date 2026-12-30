"""Navigate complete version histories without hiding intervening zero counts."""

from __future__ import annotations

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import QBoxLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from octobrowse.phrase_timeline import FILTERS, History, Timeline

from .chrome import Colors
from .phrase_widgets import Passage, Strip
from .reflow import fit_row
from .trail_review import picker
from .trail_tools import single, tooltip, wrap
from .widgets import button, label


class Results(QWidget):
    requested = pyqtSignal()
    chosen = pyqtSignal(object, str)
    available = pyqtSignal(bool)

    def __init__(self, colors: Colors) -> None:
        super().__init__()
        self.data: Timeline | None = None
        self.history: History | None = None
        self.example = False
        self.targets: tuple[int, ...] = ()
        self.sources: tuple[History, ...] = ()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.summary = wrap("", "ReviewTotals")
        layout.addWidget(self.summary)
        self.tools = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.filter = picker("Show sources and jump to versions matching this condition", 16)
        self.tools.addWidget(self.filter)
        self.source = picker("Matching source", 14)
        self.tools.addWidget(self.source, 1)
        arrows = QHBoxLayout()
        self.previous = button("Previous change", lambda: self.step(-1))
        self.next = button("Next change", lambda: self.step(1))
        arrows.addWidget(self.previous)
        arrows.addWidget(self.next)
        self.tools.addLayout(arrows)
        layout.addLayout(self.tools)
        self.details = QWidget()
        layout.addWidget(self.details, 1)
        body = QVBoxLayout(self.details)
        body.setContentsMargins(0, 0, 0, 0)
        self.address = QLineEdit()
        self.address.setObjectName("SourceUrl")
        self.address.setAccessibleName("Address of selected saved copy")
        self.address.setReadOnly(True)
        body.addWidget(self.address)
        self.strip = Strip(colors)
        body.addWidget(self.strip)
        self.event = label("", "ReadingTitle")
        self.event.setWordWrap(True)
        body.addWidget(self.event)
        self.comparison = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.left = Passage("Compare with", colors)
        self.right = Passage("Selected", colors)
        for side in (self.left, self.right):
            self.comparison.addWidget(side, 1)
            side.requested.connect(self.requested.emit)
            side.action.connect(lambda action, selected=side: self.chosen.emit(selected, action))
        body.addLayout(self.comparison, 1)
        self.filter.currentIndexChanged.connect(self.apply_filter)
        self.source.currentIndexChanged.connect(self.select_source)
        self.strip.currentCellChanged.connect(self._cell)
        self.right.editions.currentIndexChanged.connect(self.move)
        self.left.editions.currentIndexChanged.connect(self.reference)
        self.hide()

    @property
    def sides(self) -> tuple[Passage, ...]:
        return (self.right,) if self.left.isHidden() else (self.left, self.right)

    def fit(self, width: int) -> None:
        stacked = width < 896
        pane_width = width if stacked else width // 2 - 12
        for side in (self.left, self.right):
            side.fit(pane_width)
        self.comparison.setDirection(QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight)
        fit_row(self.tools, width, minimum=740)

    def clear(self) -> None:
        self.hide()
        self.history = self.data = None
        self.sources = ()
        with QSignalBlocker(self.source):
            self.source.clear()
        self.summary.clear()
        self._clear_details()
        self.available.emit(False)

    def _clear_details(self) -> None:
        self.targets = ()
        self.address.clear()
        self.event.clear()
        with QSignalBlocker(self.strip):
            self.strip.setColumnCount(0)
        for side in (self.left, self.right):
            side.clear()
            side.version = None
            side.stamp.clear()
            side.stamp.setToolTip("")
            with QSignalBlocker(side.editions):
                side.editions.clear()

    def load(self, result: Timeline, example: bool) -> None:
        self.example = example
        self.data = result
        with QSignalBlocker(self.filter):
            self.filter.clear()
            for key, name in FILTERS.items():
                if not result.query.second:
                    if key in ("both", "switch"):
                        continue
                    if key == "any":
                        name = "Contains A"
                self.filter.addItem(name, key)
        self.show()
        self.apply_filter()

    def apply_filter(self) -> None:
        if not self.data:
            return
        self.sources = self.data.filtered(self.filter.currentData())
        with QSignalBlocker(self.source):
            self.source.clear()
            for i, item in enumerate(self.sources):
                self.source.addItem(f"{i + 1} / {len(self.sources)}   ·   {single(item.latest.title, 68)}")
                self.source.setItemData(i, tooltip(item.latest.url), Qt.ItemDataRole.ToolTipRole)
        self.select_source()

    def select_source(self) -> None:
        if not self.data:
            return
        self.history = None
        self.available.emit(bool(self.sources))
        self.details.setVisible(bool(self.sources))
        self.source.setEnabled(bool(self.sources))
        if not self.sources:
            self._clear_details()
            self.summary.setText(f"No source met this filter in {self.data.copies} saved copies. "
                                 "Try another filter or change the phrases.")
            self.previous.setEnabled(False)
            self.next.setEnabled(False)
            return
        for side in (self.left, self.right):
            side.clear()
        history = self.history = self.sources[self.source.currentIndex()]
        mode = self.filter.currentData()
        changes = mode in ("all", "any", "changes")
        self.targets = history.positions("changes" if changes else mode)
        rows = history.positions(mode)
        index = self.targets[0] if self.targets else rows[0]
        for widget, direction in ((self.previous, "Previous"), (self.next, "Next")):
            widget.setText(direction + (" change" if changes else " hit"))
            widget.setEnabled(bool(self.targets))
        two = bool(self.data.query.second)
        info = "A    " + history.summary(0)
        if two:
            info += "      /      B    " + history.summary(1)
        self.summary.setText(info)
        self.left.setVisible(len(history.editions) > 1)
        self.strip.show_counts(history, two, index)
        self._select(index, configure=True)

    def step(self, direction: int) -> None:
        if not self.history or not self.targets:
            return
        index = self.right.editions.currentIndex()
        choices = self.targets if direction == 1 else self.targets[::-1]
        found = next((i for i in choices if (i - index) * direction > 0), choices[0])
        self.move(found)

    def _cell(self, row: int, column: int, _previous_row: int, _previous_column: int) -> None:
        if self.history and column >= 0 and row >= 0:
            self._select(column, prefer=row)

    def move(self, index: int) -> None:
        if self.history and 0 <= index < len(self.history.editions):
            with QSignalBlocker(self.strip):
                self.strip.setCurrentCell(0, index)
            self._select(index)

    def _select(self, index: int, *, prefer: int = 0, configure: bool = False) -> None:
        history = self.history
        if not history:
            return
        other = index - 1 if index else min(1, len(history.editions) - 1)
        for side, pos, term in ((self.left, other, 0), (self.right, index, prefer)):
            if configure:
                side.configure(history, pos, prefer=term, example=self.example)
            else:
                with QSignalBlocker(side.editions):
                    side.editions.setCurrentIndex(pos)
                side.select(history.editions[pos], prefer=term, example=self.example)
        self.address.setText(history.editions[index].url)
        self.address.setCursorPosition(0)
        self._describe()
        self.requested.emit()

    def reference(self, index: int) -> None:
        if self.history and 0 <= index < len(self.history.editions):
            self.left.select(self.history.editions[index], prefer=0, example=self.example)
            self._describe()
            self.requested.emit()

    def _describe(self) -> None:
        if not self.history:
            return
        current = self.right.editions.currentIndex()
        other = self.left.editions.currentIndex()
        if self.left.isHidden():
            self.event.setText("Only one version saved")
        elif current == other:
            self.event.setText(f"v{current + 1}   ·   Same version on both sides")
        elif current == other + 1:
            self.event.setText(f"v{other + 1} → v{current + 1}     {self.history.describe(current)}")
        else:
            self.event.setText(f"Comparing v{other + 1} with v{current + 1}   ·   "
                               f"Selected v{current + 1} of {len(self.history.editions)}")
