"""Trace a quotation through saved versions without fetching its source."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
    QProgressBar, QSplitter, QVBoxLayout, QWidget,
)

from octobrowse.boards import web_key
from octobrowse.evidence import QuoteCheck, check_quote
from octobrowse.page_changes import source_quotes
from octobrowse.saved_pages import PageHit

from .saved import STORAGE_ERRORS
from .widgets import ToolDialog, button, label

if TYPE_CHECKING:
    from main import OctoBrowse

_LABEL = {"exact": "Exact match", "normalized": "Spacing changed", "missing": "Not found", "ambiguous": "Repeated"}


class QuoteHistoryDialog(ToolDialog):
    def __init__(self, browser: OctoBrowse, note: dict, *, quote_index: int = 0) -> None:
        super().__init__(browser, "Quote History", 950, 686)
        self.store = browser.saved_pages
        self.url = note["url"]
        self.items = source_quotes([note], self.url) if web_key(self.url) else []
        self.versions: tuple[PageHit, ...] = ()
        self.results: list[QuoteCheck | None] = []
        self.chosen_id: int | None = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._next)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        row = QHBoxLayout()
        row.addWidget(label("Quote history", "PaletteTitle"))
        row.addStretch()
        self.picker = QComboBox()
        self.picker.setAccessibleName("Choose a quotation from this note")
        for index, _item in enumerate(self.items, 1):
            self.picker.addItem(f"Quotation {index} of {len(self.items)}")
        if 0 <= quote_index < len(self.items):
            self.picker.setCurrentIndex(quote_index)
        self.picker.setVisible(len(self.items) > 1)
        self.picker.currentIndexChanged.connect(self.restart)
        row.addWidget(self.picker)
        layout.addLayout(row)
        self.address = QLineEdit(self.url if self.items else "")
        self.address.setReadOnly(True)
        self.address.setObjectName("SourceUrl")
        self.address.setAccessibleName("Source address")
        self.address.setCursorPosition(0)
        layout.addWidget(self.address)
        self.quote = QPlainTextEdit()
        self.quote.setReadOnly(True)
        self.quote.setAccessibleName("Original quote")
        self.quote.setObjectName("ReadingText")
        self.quote.setMaximumHeight(80)
        self.quote.document().setDocumentMargin(10)
        layout.addWidget(self.quote)
        self.summary = label("")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        layout.addWidget(self.progress)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.timeline = QListWidget()
        self.timeline.setObjectName("SearchResults")
        self.timeline.setAccessibleName("Saved versions, current first")
        self.timeline.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.timeline.currentRowChanged.connect(self._show)
        self.timeline.itemActivated.connect(self.open_copy)
        split.addWidget(self.timeline)
        right = QWidget()
        details = QVBoxLayout(right)
        details.setContentsMargins(12, 0, 0, 0)
        self.title = label("", "ReadingTitle")
        self.title.setWordWrap(True)
        details.addWidget(self.title)
        self.context = QPlainTextEdit()
        self.context.setReadOnly(True)
        self.context.setObjectName("ReadingText")
        self.context.setAccessibleName("Saved text and matching passage")
        self.context.document().setDocumentMargin(16)
        details.addWidget(self.context, 1)
        self.reason = label("")
        self.reason.setWordWrap(True)
        details.addWidget(self.reason)
        split.addWidget(right)
        split.setSizes([285, 560])
        layout.addWidget(split, 1)
        footer = QHBoxLayout()
        warning = label("Checks text presence only. Saved versions may omit parts of the page.")
        warning.setWordWrap(True)
        footer.addWidget(warning, 1)
        footer.addWidget(button("Close", self.reject))
        self.open = button("Open saved copy", self.open_copy, "Primary")
        footer.addWidget(self.open)
        layout.addLayout(footer)
        self.restart()

    def restart(self) -> None:
        self.timer.stop()
        self.timeline.clear()
        self.versions = ()
        self.results.clear()
        self._show(-1)
        self.progress.hide()
        if not self.items:
            self.summary.setText("Choose a note with a quotation from an ordinary web page.")
            return
        self.quote.setPlainText(self.items[self.picker.currentIndex()][1])
        try:
            self.versions = self.store.revisions(self.url)
        except STORAGE_ERRORS as exc:
            self.summary.setText(f"Could not read Saved Pages. {exc}")
            return
        if not self.versions:
            self.summary.setText("No saved versions yet. Open the source and use Ctrl+Alt+S to save its readable text.")
            return
        self.summary.setText(f"Checking {len(self.versions)} saved versions…")
        self.progress.setRange(0, len(self.versions))
        self.progress.setValue(0)
        self.progress.show()
        self.timer.start(0)

    def _next(self) -> None:
        """Read one copy per event-loop turn. Retain only observations."""
        index = len(self.results)
        hit = self.versions[index]
        _, quote, anchor = self.items[self.picker.currentIndex()]
        result = None
        try:
            copy = self.store.get(hit.id)
            if copy and web_key(copy.page.url) == web_key(self.url):
                result = check_quote(copy.page.text, quote, anchor)
        except STORAGE_ERRORS:
            pass  # Mark an unreadable version as unavailable, never as missing.
        self.results.append(result)
        tag = _LABEL[result.status] if result else "Unavailable"
        position = "Current" if index == 0 else f"Version {len(self.versions) - index}"
        when = hit.date.strftime("%d %b %Y   ·   %H:%M UTC")
        item = QListWidgetItem(f"{position}   ·   {tag}\n{when}")
        item.setData(Qt.ItemDataRole.UserRole, hit.id)
        self.timeline.addItem(item)
        if index == 0:
            self.timeline.setCurrentRow(0)
        self.progress.setValue(index + 1)
        if len(self.results) < len(self.versions):
            self.timer.start(1)
        else:
            self.progress.hide()
            counts = [f"{sum(r is not None and r.status == k for r in self.results)} {v.lower()}" for k, v in
                      (("exact", "exact"), ("normalized", "spacing only"), ("ambiguous", "repeated"),
                       ("missing", "not found"))]
            if None in self.results:
                counts.append(f"{self.results.count(None)} unavailable")
            self.summary.setText("Current first    •    " + "    ·    ".join(counts))

    def _show(self, index: int) -> None:
        self.context.clear()
        self.title.clear()
        self.reason.clear()
        self.open.setEnabled(False)
        if index < 0 or index >= len(self.results):
            return
        hit, result = self.versions[index], self.results[index]
        try:
            copy = self.store.get(hit.id)
        except STORAGE_ERRORS:
            copy = None
        if not result or not copy or web_key(copy.page.url) != web_key(self.url):
            self.reason.setText("This version is unavailable.")
            return
        self.open.setEnabled(True)
        self.title.setText(copy.page.title[:120])
        self.reason.setText(result.message)
        text = copy.page.text
        self.context.setPlainText(text)
        if result.start >= 0 and text[result.start:result.end] == result.matched_text:
            cursor = self.context.textCursor()
            cursor.setPosition(len(text[:result.start].encode("utf-16-le")) // 2)
            cursor.setPosition(len(text[:result.end].encode("utf-16-le")) // 2, QTextCursor.MoveMode.KeepAnchor)
            self.context.setTextCursor(cursor)
            self.context.centerCursor()

    def open_copy(self) -> None:
        if self.open.isEnabled():
            self.chosen_id = self.versions[self.timeline.currentRow()].id
            self.accept()

    def done(self, result: int) -> None:
        self.timer.stop()
        super().done(result)
