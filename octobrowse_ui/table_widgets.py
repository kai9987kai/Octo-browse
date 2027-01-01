"""Shared literal-text controls for Table Lens. No widget per cell."""

from __future__ import annotations

from collections.abc import Iterable

from PyQt6.QtCore import QAbstractTableModel, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QSizePolicy, QTableView, QVBoxLayout, QWidget,
)

from octobrowse.table_match import Join, Pair, common
from octobrowse.tables import Table
from .trail_tools import single, tooltip
from .widgets import label


def line(*widgets: QWidget | None) -> QHBoxLayout:
    box = QHBoxLayout()
    box.setSpacing(7)
    for item in widgets:
        if item is None:
            box.addStretch()
        else:
            box.addWidget(item)
    return box


def sections(*items: QHBoxLayout) -> QHBoxLayout:
    """Keep related controls together when the parent switches this row to a column."""
    row = line()
    for section in items:
        row.addLayout(section)
    return row


def column(owner: QWidget) -> QVBoxLayout:
    box = QVBoxLayout(owner)
    box.setContentsMargins(2, 10, 2, 2)
    box.setSpacing(9)
    return box


def picker(name: str, items: Iterable[str] = (), width: int = 100) -> QComboBox:
    combo = QComboBox()
    combo.setAccessibleName(name)
    combo.setMinimumWidth(width)
    combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(1)
    combo.setMaxVisibleItems(14)
    combo.addItems(list(items))
    return combo


def fill(combo: QComboBox, items: Iterable[str], selected: int = 0) -> None:
    with QSignalBlocker(combo):
        combo.clear()
        for i, text in enumerate(items):
            combo.addItem(single(text, 88))
            combo.setItemData(i, tooltip(text), Qt.ItemDataRole.ToolTipRole)
        combo.setCurrentIndex(selected)
        combo.setToolTip(combo.currentData(Qt.ItemDataRole.ToolTipRole) or "")


def field(t: Table, n: int) -> str:
    return f"{n + 1}  ·  {t.headings[n]}"


class PairPicker(QWidget):
    """Explicit A and B columns, including renamed headings. Keys are already excluded."""

    changed = pyqtSignal()

    def __init__(self, title: str):
        super().__init__()
        self.a = picker(title + " in A", width=110)
        self.b = picker(title + " in B", width=110)
        self.matches: dict[int, int] = {}
        self.columns: tuple[tuple[int, ...], ...] = ()
        row = line(label(title, "FieldName"), label("A"), self.a, label("B"), self.b)
        row.setContentsMargins(0, 0, 0, 0)
        row.setStretch(2, 1)
        row.setStretch(4, 1)
        self.setLayout(row)
        self.a.currentIndexChanged.connect(self._first)
        self.b.currentIndexChanged.connect(self._changed)

    def setup(self, join: Join | None, select: Pair | None = None) -> None:
        self.matches.clear()
        self.columns = ()
        if join is None:
            fill(self.a, ())
            fill(self.b, ())
            return
        self.matches.update(common(join.first, join.second))
        self.columns = tuple(tuple(c for c in range(t.width) if c not in {k[side] for k in join.keys})
                             for side, t in enumerate((join.first, join.second)))
        if not select:
            select = next(((a, b) for a, b in self.matches.items()
                           if a in self.columns[0] and b in self.columns[1]), (-1, -1))
        for i, (combo, t) in enumerate(((self.a, join.first), (self.b, join.second))):
            available = self.columns[i]
            position = available.index(select[i]) if select[i] in available else -1
            fill(combo, ["Choose a field", *(field(t, c) for c in available)], position + 1)

    @property
    def pair(self) -> Pair:
        if not self.columns or min(self.a.currentIndex(), self.b.currentIndex()) <= 0:
            raise ValueError("Select a field in each table. Verify that the two fields represent the same thing.")
        return self.columns[0][self.a.currentIndex() - 1], self.columns[1][self.b.currentIndex() - 1]

    def _first(self, index: int) -> None:
        match = self.matches.get(self.columns[0][index - 1]) if index > 0 else None
        with QSignalBlocker(self.b):
            self.b.setCurrentIndex(self.columns[1].index(match) + 1 if match in self.columns[1] else 0)
        self._changed()

    def _changed(self) -> None:
        for combo in (self.a, self.b):
            combo.setToolTip(combo.currentData(Qt.ItemDataRole.ToolTipRole) or "")
        self.changed.emit()


class Sheet(QAbstractTableModel):
    checked = pyqtSignal()

    def __init__(self, parent):
        super().__init__(parent)
        self.names: tuple[str, ...] = ()
        self.rows: tuple[tuple[str, ...], ...] = ()
        self.selected: set[int] | None = None

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.names)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.names):
            if role == Qt.ItemDataRole.DisplayRole:
                return self.names[section]
            if role == Qt.ItemDataRole.ToolTipRole:
                return tooltip(self.names[section])
        return super().headerData(section, orientation, role)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        r, c = index.row(), index.column()
        if not 0 <= r < len(self.rows) or not 0 <= c < len(self.names):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self.rows[r][c]
        if role == Qt.ItemDataRole.ToolTipRole:
            return tooltip(self.rows[r][c])
        if self.selected is not None and c == 0 and role == Qt.ItemDataRole.CheckStateRole:
            return Qt.CheckState.Checked if r in self.selected else Qt.CheckState.Unchecked
        return None

    def flags(self, index):
        flags = super().flags(index)
        if index.isValid() and not index.column() and self.selected is not None:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if (role != Qt.ItemDataRole.CheckStateRole or self.selected is None or not index.isValid()
                or index.column() or not 0 <= index.row() < len(self.rows)):
            return False
        if value in (Qt.CheckState.Checked, Qt.CheckState.Checked.value):
            self.selected.add(index.row())
        else:
            self.selected.discard(index.row())
        self.dataChanged.emit(index, index)
        self.checked.emit()
        return True

    def choose(self, indices: Iterable[int]) -> None:
        if self.selected is None:
            return
        self.selected = set(indices)
        self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, 0))
        self.checked.emit()


class Grid(QTableView):
    moved = pyqtSignal(int, int)

    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("Review")
        self.setAccessibleName(title)
        self.sheet = Sheet(self)
        self.setModel(self.sheet)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(max(34, self.fontMetrics().height() + 16))
        self.horizontalHeader().setMinimumSectionSize(55)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.widths: list[int] = []
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setMinimumHeight(142)
        self.selectionModel().currentChanged.connect(self._moved)

    def _moved(self, index, _old):
        if index.isValid():
            self.moved.emit(index.row(), index.column())

    def show_rows(self, names: Iterable[str] = (), rows: Iterable[tuple[str, ...]] = (), *,
                  check: bool = False, current: tuple[int, int] = (0, 0)) -> None:
        m = self.sheet
        headings, lines = tuple(names), tuple(rows)
        m.beginResetModel()
        m.names = headings
        m.rows = lines
        m.selected = set(range(len(lines))) if check else None
        m.endResetModel()
        metrics = self.fontMetrics()
        self.widths = []
        for i, heading in enumerate(headings):
            item = max((metrics.horizontalAdvance(row[i][:46]) for row in lines[:45]), default=36)
            title = metrics.horizontalAdvance(heading[:46]) + 22
            self.widths.append(min(max(75, title, item + (52 if check and i == 0 else 24)), 270))
        self._fit()
        if lines:
            self.focus_cell(*current)

    def _fit(self) -> None:
        if not self.widths:
            return
        gap = max(0, self.viewport().width() - sum(self.widths))
        extra, more = divmod(gap, len(self.widths))
        for i, width in enumerate(self.widths):
            self.setColumnWidth(i, width + extra + int(i < more))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "widths"):
            self._fit()

    def focus_cell(self, row: int, col: int) -> None:
        index = self.sheet.index(row, col)
        self.setCurrentIndex(index)
        self.scrollTo(index)
