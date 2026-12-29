"""Preview and reverse tab order without resuming, closing, duplicating or navigating tabs."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QCheckBox, QComboBox, QHeaderView, QHBoxLayout, QLineEdit, QTableView,
)

from octobrowse.tab_order import Order, Preview, Slots, arrange

from .tab_moves import Receipt, Window, apply, capture, undo
from .trail_tools import TrailWindow, standard, tooltip, wrap
from .widgets import button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse

DISPLAY = Qt.ItemDataRole.DisplayRole
CHECK = Qt.ItemDataRole.CheckStateRole
CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked


class OrderTable(QAbstractTableModel):
    """Each row keeps its snapshot identity, even for identical pages."""

    changed = pyqtSignal()
    headings = ("Use", "Now", "After", "Page", "Site", "Card")

    def __init__(self, parent: Organizer) -> None:
        super().__init__(parent)
        self.colors = parent.colors
        self.slots: Slots = ()
        self.rows: tuple[int, ...] = ()
        self.selected: set[int] = set()
        self.preview = Preview((), (), 0)
        self.after: dict[int, int] = {}
        self.matching: set[int] = set()
        self.proposed = False

    def load(self, slots: Slots, mode: Order) -> None:
        self.slots = slots
        self.selected = {i for i, tab in enumerate(slots) if tab}
        self.matching = set()
        self.plan(mode, False)

    def plan(self, mode: Order, proposed: bool) -> None:
        preview = arrange(self.slots, self.selected, mode)
        source = preview.order if proposed else range(len(self.slots))
        rows = tuple(i for i in source if self.slots[i])
        reset = rows != self.rows or proposed != self.proposed
        if reset:
            self.beginResetModel()
        self.preview = preview
        self.rows = rows
        self.proposed = proposed
        self.after = {old: new for new, old in enumerate(preview.order)}
        if reset:
            self.endResetModel()
        elif self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, len(self.headings) - 1))

    def match(self, query: str) -> None:
        terms = query.casefold().split()
        self.matching = {
            i for i, tab in enumerate(self.slots) if tab and terms
            and all(term in (tab.title + " " + tab.site).casefold() for term in terms)
        }
        if self.rows:
            self.dataChanged.emit(self.index(0, 3), self.index(len(self.rows) - 1, 4))

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.headings)

    def headerData(self, section, orientation, role=DISPLAY):
        if role == DISPLAY and orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.headings):
            return self.headings[section]
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 0 and not self.proposed:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole) -> bool:
        if (not index.isValid() or role != CHECK or index.column() != 0 or self.proposed
                or not 0 <= index.row() < len(self.rows)):
            return False
        original = self.rows[index.row()]
        if value == CHECKED or value == CHECKED.value:
            self.selected.add(original)
        else:
            self.selected.discard(original)
        self.changed.emit()
        return True

    def data(self, index, role=DISPLAY):
        if not index.isValid() or not 0 <= index.row() < len(self.rows) or not 0 <= index.column() < len(self.headings):
            return None
        original = self.rows[index.row()]
        if original >= len(self.slots) or self.slots[original] is None:
            return None
        tab = self.slots[original]
        new = self.after[original]
        col = index.column()
        if role == CHECK and col == 0:
            return CHECKED if original in self.selected else UNCHECKED
        if role == DISPLAY:
            return ("", str(original + 1), str(new + 1), tab.title, tab.site, str(tab.card or "—"))[col]
        if role == Qt.ItemDataRole.ToolTipRole and col in (3, 4):
            return tooltip(tab.title if col == 3 else tab.site)
        if role == Qt.ItemDataRole.AccessibleTextRole:
            if col == 0:
                return "Included" if original in self.selected else "Hold position"
            return self.data(index, DISPLAY)
        if role == Qt.ItemDataRole.ForegroundRole:
            if original not in self.selected:
                return QColor(self.colors.subtle)
            if col == 2 and new != original:
                return QColor(self.colors.accent)
        if role == Qt.ItemDataRole.BackgroundRole and (
            col == 2 and new != original or col in (3, 4) and original in self.matching
        ):
            return QColor(self.colors.tint)
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (1, 2, 5):
            return Qt.AlignmentFlag.AlignCenter
        return None


class Organizer(TrailWindow):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser, "Tab Organizer", 1016, 666)
        self.state: Window | None = None
        top = self.top = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.title = label("Tab Organizer", "PaletteTitle")
        top.addWidget(self.title, 1)
        self.mode = QComboBox()
        self.mode.setAccessibleName("Arrange checked tabs by")
        for mode in Order:
            self.mode.addItem(mode.value)
        self.preview = QCheckBox("Preview order")
        self.preview.setToolTip("View the proposed strip in order. Uncheck to edit individual choices.")
        top.addWidget(self.mode)
        options = QHBoxLayout()
        options.addWidget(self.preview)
        self.refresh = button("Refresh", self.reload)
        options.addWidget(self.refresh)
        top.addLayout(options)
        self.content.addLayout(top)
        self.total = wrap("", "ReviewTotals")
        self.content.addWidget(self.total)
        tools = self.tools = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a page or site")
        self.search.setAccessibleName("Highlight title or site matches without hiding other rows")
        self.search.setMaxLength(120)
        self.search.setClearButtonEnabled(True)
        tools.addWidget(self.search, 1)
        self.matches = button("Only matches", lambda: self.choose(self.model.matching))
        self.all = button("All", lambda: self.choose(set(self.model.rows)))
        self.none = button("None", lambda: self.choose(set()))
        checks = QHBoxLayout()
        checks.addWidget(self.matches)
        checks.addWidget(self.all)
        checks.addWidget(self.none)
        tools.addLayout(checks)
        self.content.addLayout(tools)
        self.table = QTableView()
        self.table.setObjectName("Review")
        self.table.setAccessibleName("Eligible tabs and proposed positions")
        self.model = OrderTable(self)
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setMinimumHeight(165)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setStyleSheet("QTableView::indicator:unchecked {border:1px solid #848ca5; border-radius:3px;}")
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(max(39, self.table.fontMetrics().height() + 15))
        header = self.table.horizontalHeader()
        for i in (0, 1, 2, 5):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setMinimumSectionSize(70)
        self.table.setColumnWidth(4, 238)
        self.content.addWidget(self.table, 1)
        self.explain = wrap("")
        self.content.addWidget(self.explain)
        self.rules = wrap("Only checked positions can change. Current, private, pinned, split, sleeping, loading "
                          "and internal tabs stay put. Nothing closes or reloads.")
        self.content.addWidget(self.rules)
        self.undo = button("Undo order", self.revert)
        self.apply = button("Apply order", self.commit, "Primary")
        self.bar.insertWidget(1, self.undo)
        self.bar.insertWidget(2, self.apply)
        self.search.textChanged.connect(self.find)
        self.search.returnPressed.connect(self.go_to_match)
        self.model.changed.connect(self.plan)
        self.mode.currentIndexChanged.connect(self.plan)
        self.preview.toggled.connect(self.plan)
        shortcut(self, "Ctrl+F", self.search.setFocus)
        self.reload()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "tools"):
            width = event.size().width()
            self.title.setVisible(width >= 905)
            self.top.setDirection(QBoxLayout.Direction.TopToBottom if width < 665
                                  else QBoxLayout.Direction.LeftToRight)
            self.tools.setDirection(QBoxLayout.Direction.TopToBottom if width < 555
                                    else QBoxLayout.Direction.LeftToRight)

    def choice(self) -> Order:
        return Order(self.mode.currentText())

    def reload(self) -> None:
        if not self.guard():
            return
        try:
            self.state = capture(self.browser)
        except (ValueError, RuntimeError) as exc:
            self.state = None
            self.model.load((), self.choice())
            self.apply.setEnabled(False)
            self.undo.setEnabled(False)
            self.total.setText(str(exc))
            return
        self.search.clear()
        self.preview.setChecked(False)
        self.model.load(self.state.slots, self.choice())
        self.find()
        self.plan()
        receipt = getattr(self.browser, "_tab_order_undo", None)
        valid = isinstance(receipt, Receipt) and self.state.positions == receipt.expected
        self.undo.setEnabled(valid)
        if receipt and not valid:
            self.browser._tab_order_undo = None
            self.status.setText("The previous layout changed. Undo is no longer available.")
        else:
            self.status.setText("Review the After column before applying. Use Space in the first column to select.")

    def find(self) -> None:
        self.model.match(self.search.text())
        count = len(self.model.matching)
        self.matches.setText(f"Only matches ({count})" if self.search.text() else "Only matches")
        self.matches.setEnabled(bool(count))
        if count:
            self.go_to_match()

    def go_to_match(self) -> None:
        row = self.table.currentIndex().row()
        count = len(self.model.rows)
        for step in range(1, count + 1):
            next_row = (row + step) % count
            if self.model.rows[next_row] in self.model.matching:
                self.table.setCurrentIndex(self.model.index(next_row, 0))
                break

    def choose(self, indices: set[int]) -> None:
        self.model.selected = indices.copy()
        self.plan()

    def plan(self) -> None:
        if not self.state:
            return
        mode = self.choice()
        self.model.plan(mode, self.preview.isChecked())
        proposal = self.model.preview
        count = len(self.model.rows)
        sites = len({tab.site for tab in self.state.slots if tab})
        changes = len(proposal.moves)
        total = (f"{len(self.model.selected)} of {count} available tabs    ·    {sites} site{'s' if sites != 1 else ''}"
                 f"    ·    {proposal.changed} positions change    ·    {changes} move{'s' if changes != 1 else ''}")
        if not count:
            total = "No movable web tabs. Open a few standard pages and leave them in the background."
        elif count == 1:
            total = "One available tab. You need two movable tabs to change their order."
        elif not proposal.changed:
            total += "    ·    Already in order" if len(self.model.selected) > 1 else "    ·    Choose at least two"
        self.total.setText(total)
        detail = {
            Order.SITE: "Group by protocol, host and port in the order sites first appear in the strip.",
            Order.RECENT: "Bring more recently active tabs forward. Equal times keep their original order.",
            Order.TITLE: "Arrange by page title, ignoring case. Identical titles keep their relative order.",
            Order.BOARD: f"Follow {self.state.board} in card order. Unmatched pages follow in their current order.",
        }[mode]
        if any(tab and tab.overflow for tab in self.state.slots):
            detail += " Tabs outside the session restore limit are ordered separately."
        self.explain.setText(detail)
        self.apply.setEnabled(bool(proposal.moves))

    def commit(self) -> None:
        if not self.state or not self.guard() or not self.model.preview.moves:
            return
        try:
            receipt = apply(self.browser, self.state, self.model.preview)
        except (ValueError, RuntimeError) as exc:
            self.apply.setEnabled(False)
            self.status.setText(str(exc))
            return
        self.browser._tab_order_undo = receipt
        self.reload()
        self.status.setText("Order applied. Reopen Tab Organizer to undo while this layout is unchanged.")

    def revert(self) -> None:
        receipt = getattr(self.browser, "_tab_order_undo", None)
        if not self.guard() or not isinstance(receipt, Receipt):
            return
        try:
            undo(self.browser, receipt)
        except (ValueError, RuntimeError) as exc:
            self.undo.setEnabled(False)
            self.status.setText(str(exc))
            return
        self.browser._tab_order_undo = None
        self.reload()
        self.status.setText("Original tab order restored.")


def organize(browser: OctoBrowse) -> None:
    if not standard(browser) or browser.tabs.page_fullscreen:
        browser.set_status("Use Tab Organizer in a standard tab outside page fullscreen.")
        return
    dialog = Organizer(browser)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
