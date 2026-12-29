"""Review one board against Saved Pages without navigation or a network request."""

from __future__ import annotations

from time import perf_counter
from typing import TYPE_CHECKING

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QTimer, Qt
from PyQt6.QtGui import QColor, QFont, QTextCharFormat
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QPlainTextEdit, QProgressBar,
    QSplitter, QTableView, QVBoxLayout, QWidget,
)

from octobrowse.board_review import LABELS, Finding, citations, counts_report, review, summary
from octobrowse.boards import Board

from .chrome import Colors
from .widgets import ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse


class ReviewTable(QAbstractTableModel):
    """Render just the visible rows, even for boards with multi-quote summary cards."""

    headers = ("Card", "Title", "Current", "Previous")

    def __init__(self, parent: QWidget, colors: Colors) -> None:
        super().__init__(parent)
        self.colors = colors
        self.rows: list[Finding] = []

    def reset(self, rows: list[Finding]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.headers[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        column = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            number = str(row.item.number)
            if row.item.multiple:
                number += f".{row.item.index + 1}"
            return (
                number, row.item.title, LABELS[row.current.status],
                LABELS[row.previous.status] if row.previous else "—",
            )[column]
        if role == Qt.ItemDataRole.ForegroundRole and column == 2:
            return QColor({
                "present": self.colors.success, "check": self.colors.danger, "unverified": self.colors.subtle,
            }[row.category])
        return None


class BoardReviewDialog(ToolDialog):
    def __init__(self, browser: OctoBrowse, board: Board) -> None:
        super().__init__(browser, "Review Research Board", 1120, 642)
        self.findings: list[Finding] = []
        self.selected: Finding | None = None
        self.route = ""
        items = citations(board, browser.notes)
        self.pending = review(items, browser.saved_pages)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.advance)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)
        row = QHBoxLayout()
        row.addWidget(label("Review research board", "PaletteTitle"))
        row.addStretch()
        self.copy = button("Copy counts", self.copy_counts)
        self.copy.setToolTip("Copy totals only, without titles, notes, passages or addresses")
        self.copy.setEnabled(False)
        row.addWidget(self.copy)
        layout.addLayout(row)
        heading = label(f"{board.name}    ·    Current and previous versions in Saved Pages", "ReadingTitle")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        self.totals = label("Checking saved text…", "ReviewTotals")
        self.totals.setWordWrap(True)
        layout.addWidget(self.totals)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setRange(0, len(items))
        layout.addWidget(self.progress)
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("SearchField")
        self.search.setPlaceholderText("Find cards, quotes or sources")
        self.search.setAccessibleName("Search this review")
        self.search.setMaxLength(250)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        tools.addWidget(self.search, 1)
        self.kind = QComboBox()
        self.kind.setAccessibleName("Filter review results")
        for title, key in (
            ("All results", ""), ("Needs review", "check"), ("Lost match", "lost"),
            ("Matched", "present"), ("Unchecked", "unverified"),
        ):
            self.kind.addItem(title, key)
        self.kind.currentIndexChanged.connect(self.filter)
        tools.addWidget(self.kind)
        column.addLayout(tools)
        self.table = QTableView()
        self.table.setObjectName("Review")
        self.table.setAccessibleName("Board passages in saved versions")
        self.model = ReviewTable(self.table, browser.colors)
        self.table.setModel(self.model)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(55)
        self.table.setColumnWidth(0, 65)
        self.table.setColumnWidth(2, 132)
        self.table.setColumnWidth(3, 132)
        self.table.selectionModel().currentRowChanged.connect(self.show_row)
        self.table.activated.connect(lambda: (self.history if self.history.isEnabled() else self.show_card).click())
        column.addWidget(self.table, 1)
        self.count = label("")
        column.addWidget(self.count)
        self.split.addWidget(left)
        detail = QWidget()
        right = QVBoxLayout(detail)
        right.setContentsMargins(12, 0, 0, 0)
        self.title = label("", "ReadingTitle")
        self.title.setWordWrap(True)
        self.title.setMaximumHeight(52)
        right.addWidget(self.title)
        self.address = QLineEdit()
        self.address.setAccessibleName("Original web address")
        self.address.setReadOnly(True)
        self.address.setObjectName("SourceUrl")
        right.addWidget(self.address)
        self.preview = QPlainTextEdit()
        self.preview.setAccessibleName("Quotation and saved version details")
        self.preview.setReadOnly(True)
        self.preview.setObjectName("ReadingText")
        self.preview.document().setDocumentMargin(14)
        right.addWidget(self.preview, 1)
        commands = QHBoxLayout()
        self.show_card = button("Show card", lambda: self.open_result("card"))
        self.history = button("Quote history", lambda: self.open_result("history"), "Primary")
        commands.addWidget(self.show_card)
        commands.addWidget(self.history)
        right.addLayout(commands)
        self.split.addWidget(detail)
        self.split.setSizes([620, 425])
        layout.addWidget(self.split, 1)
        footer = QHBoxLayout()
        self.hint = label("Checks text presence only. Saved copies can omit passages. No sites are opened.")
        self.hint.setWordWrap(True)
        footer.addWidget(self.hint, 1)
        footer.addWidget(button("Close", self.reject))
        layout.addLayout(footer)
        shortcut(self, "Ctrl+F", self.search.setFocus)
        self.search.returnPressed.connect(self.table.setFocus)
        self.filter()
        self.timer.start(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "split"):
            vertical = event.size().width() < 870
            self.split.setOrientation(Qt.Orientation.Vertical if vertical else Qt.Orientation.Horizontal)

    def advance(self) -> None:
        # Yield between sources and long batches. Closing the dialog cancels the generator.
        deadline = perf_counter() + .008
        while perf_counter() < deadline:
            finding = next(self.pending, None)
            if finding is None:
                self.progress.hide()
                self.findings.sort(key=lambda f: (f.item.number, f.item.index))
                self.totals.setText(summary(self.findings) if self.findings else "Add a card to review this board.")
                self.copy.setEnabled(bool(self.findings))
                self.filter()
                return
            self.findings.append(finding)
        self.progress.setValue(len(self.findings))
        self.timer.start(1)

    def filter(self) -> None:
        terms = self.search.text().casefold().split()
        kind = self.kind.currentData()
        rows = []
        for result in self.findings:
            if kind and result.category != kind and not (kind == "lost" and result.lost_match):
                continue
            item = result.item
            if terms:
                text = " ".join((item.title, item.quote, item.role, item.url)).casefold()
                if not all(term in text for term in terms):
                    continue
            rows.append(result)
        self.model.reset(rows)
        self.count.setText(f"{len(rows):,} of {len(self.findings):,} results")
        if rows:
            self.table.setCurrentIndex(self.model.index(0, 1))
        else:
            self.show_row(QModelIndex())

    def show_row(self, index) -> None:
        result = self.model.rows[index.row()] if index.isValid() else None
        self.selected = result
        self.history.setEnabled(bool(result and result.item.quote and result.item.url))
        self.show_card.setEnabled(result is not None)
        if not result:
            self.title.setText("No matching results" if self.findings else "Quotation")
            self.preview.clear()
            self.address.clear()
            return
        item = result.item
        self.title.setText(f"{item.role}   ·   {item.title}")
        self.address.setText(item.url)
        self.address.setCursorPosition(0)
        self.preview.clear()
        cursor = self.preview.textCursor()
        colors = self.model.colors
        body = QTextCharFormat()
        title = QTextCharFormat()
        title.setFontWeight(QFont.Weight.DemiBold)
        title.setForeground(QColor(colors.accent))
        secondary = QTextCharFormat()
        secondary.setForeground(QColor(colors.subtle))
        secondary.setFontPointSize(9)
        cursor.beginEditBlock()
        cursor.insertText(item.quote or "This card contains a note without a quotation.", body)
        if result.lost_match:
            cursor.insertText("\n\nThe previous copy had a unique match. See Quote history for details.", secondary)
        for prefix, observation in (("Current", result.current), ("Previous", result.previous)):
            if observation:
                cursor.insertText(f"\n\n{prefix}   ·   {LABELS[observation.status]}", title)
                if observation.saved:
                    cursor.insertText("\n" + observation.saved, secondary)
                cursor.insertText("\n" + observation.detail, body)
                if observation.excerpt:
                    cursor.insertText("\n" + observation.excerpt, secondary)
        cursor.endEditBlock()
        self.preview.verticalScrollBar().setValue(0)

    def copy_counts(self) -> None:
        QApplication.clipboard().setText(counts_report(self.findings))
        self.hint.setText("Copied counts for the whole board. Titles, quotes and addresses stayed out of the report.")

    def open_result(self, route: str) -> None:
        if self.selected:
            self.route = route
            self.accept()

    def done(self, result: int) -> None:
        self.timer.stop()
        self.pending.close()
        super().done(result)
