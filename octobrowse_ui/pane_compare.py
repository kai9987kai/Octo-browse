"""On-demand, in-memory text alignment for a pair of live web tabs."""

from __future__ import annotations

import weakref
from typing import TYPE_CHECKING

from PyQt6 import sip
from PyQt6.QtCore import QSignalBlocker, QTimer
from PyQt6.QtGui import (
    QColor, QFont, QTextCharFormat, QTextCursor, QTextLength, QTextTableFormat,
)
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QTextEdit, QVBoxLayout

from octobrowse.library_index import fold_search_text
from octobrowse.page_changes import AlignedSection, align_panes
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage

from .tab_search import Document, skipped
from .widgets import ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse

PER_PAGE = 16


class PaneComparison(ToolDialog):
    """Bind both reads to the visible pair, document generations and profile."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser, "Compare Pane Text", 1040, 704)
        self.browser = browser
        self.pair = browser.tabs.active_pair
        source = browser.current_browser()
        self.profile = source.page().profile()
        self.private = bool(source.property("private"))
        self.token = 0
        self.documents: tuple[Document, ...] = ()
        self.pending: dict[int, ReadablePage] = {}
        self.sections: tuple[AlignedSection, ...] = ()
        self.filtered: list[AlignedSection] = []
        self.start = 0
        self.selected: AlignedSection | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        bar = QHBoxLayout()
        bar.addWidget(label("Compare private panes" if self.private else "Compare pane text", "PaletteTitle"))
        bar.addStretch()
        self.count = label("")
        bar.addWidget(self.count)
        layout.addLayout(bar)

        controls = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.setAccessibleName("Passages to display")
        self.mode.addItems(("Differences", "Shared text", "All sections"))
        self.mode.currentIndexChanged.connect(self.filter)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter sections by a word or phrase in either pane")
        self.search.setAccessibleName("Filter sections in both panes")
        self.search.setClearButtonEnabled(True)
        self.search.setMaxLength(200)
        self.search.textChanged.connect(self.filter)
        self.reload = button("Read again", self.read)
        self.reload.setToolTip("Extract both pages again without reloading the websites")
        controls.addWidget(self.mode)
        controls.addWidget(self.search, 1)
        controls.addWidget(self.reload)
        layout.addLayout(controls)

        sources = QHBoxLayout()
        self.addresses = []
        for name in ("A", "B"):
            address = QLineEdit()
            address.setReadOnly(True)
            address.setObjectName("SourceUrl")
            address.setAccessibleName(f"Pane {name} source")
            sources.addWidget(label(name))
            sources.addWidget(address, 1)
            self.addresses.append(address)
        layout.addLayout(sources)
        self.body = QTextEdit()
        self.body.setObjectName("ReadingText")
        self.body.setReadOnly(True)
        self.body.setAccessibleName("Aligned passages from the two web pages")
        layout.addWidget(self.body, 1)
        self.note = label("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        footer = QHBoxLayout()
        self.previous = button("Previous", lambda: self.move_page(-1))
        self.next = button("Next", lambda: self.move_page(1))
        self.range = label("")
        for control in (self.previous, self.range, self.next):
            footer.addWidget(control)
        footer.addStretch()
        self.find = button("Find row in tabs", self.find_row)
        self.find.setToolTip("Find the beginning of the selected passage in each available pane")
        footer.addWidget(self.find)
        footer.addWidget(button("Close", self.reject, "Primary"))
        layout.addLayout(footer)
        self.body.cursorPositionChanged.connect(self._row_changed)
        shortcut(self, "Ctrl+Return", self.find_row)
        shortcut(self, "Ctrl+F", self.search.setFocus)
        shortcut(self, "Ctrl+PgDown", lambda: self.move_page(1))
        shortcut(self, "Ctrl+PgUp", lambda: self.move_page(-1))
        shortcut(self, "F5", self.read)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self._timeout)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self._check_pair)
        self.read()

    def _clear(self, message: str = "") -> None:
        self.token += 1
        self.timeout.stop()
        self.watch.stop()
        self.documents = ()
        self.pending.clear()
        self.sections = ()
        self.filtered.clear()
        self.selected = None
        self.body.setPlainText(message)
        self.note.setText("Reads loaded pages in this profile. No pages are visited or saved.")
        for address in self.addresses:
            address.clear()
        self.count.clear()
        self.range.clear()
        for action in (self.mode, self.search, self.previous, self.next, self.find):
            action.setEnabled(False)
        self.reload.setEnabled(True)

    def done(self, result: int) -> None:
        self._clear()
        self.search.clear()
        super().done(result)

    def _timeout(self) -> None:
        self._clear("One or both pages took too long to respond. Try Read again.")

    def _check_pair(self) -> bool:
        tabs = self.browser.tabs
        if (
            self.browser.shutting_down or tabs.active_pair is not self.pair or tabs.page_fullscreen
            or len(self.documents) != 2 or any(
                not doc.current(self.browser) or doc.view.property("private") is not self.private
                or doc.view.page().profile() is not self.profile
                or self.pair.widget(doc.position).view is not doc.view
                for doc in self.documents
            )
        ):
            self._clear("A page or the split changed. Choose Read again to refresh both sides.")
            return False
        return True

    def read(self) -> None:
        self._clear("Reading both pages…")
        if self.pair is None or self.browser.tabs.active_pair is not self.pair:
            self._clear("Choose two tabs in split view first.")
            return
        views = [self.pair.widget(i).view for i in (0, 1)]
        for name, view in zip(("A", "B"), views, strict=True):
            if problem := skipped(self.browser, view):
                self._clear(f"Pane {name} is {problem}. Use two loaded web pages.")
                return
        self.documents = tuple(Document.capture(view, i) for i, view in enumerate(views))
        if not self._check_pair():
            return
        self.reload.setEnabled(False)
        self.timeout.start(4000)
        self.watch.start(250)
        ref, token = weakref.ref(self), self.token
        for doc in self.documents:
            if token != self.token:
                break

            def accept(page: ReadablePage, index=doc.position) -> None:
                dialog = ref()
                if dialog is not None and not sip.isdeleted(dialog) and token == dialog.token:
                    dialog._received(index, page)

            self.browser.extract_readable_page(doc.view, accept)

    def _received(self, index: int, page: ReadablePage) -> None:
        if not self._check_pair() or self.sections:
            return
        if not page.text:
            self._clear("Both panes need readable text. Try another pair of pages.")
            return
        self.pending[index] = page
        if len(self.pending) < 2:
            return
        self.timeout.stop()
        self.reload.setEnabled(True)
        first, second = self.pending[0], self.pending[1]
        self.pending.clear()
        self.sections = align_panes(first, second)
        for address, doc in zip(self.addresses, self.documents, strict=True):
            address.setText(doc.address)
            address.setCursorPosition(0)
        different = sum(not section.shared for section in self.sections)
        noun = "difference" if different == 1 else "differences"
        self.count.setText(f"{different} {noun}   ·   {len(self.sections) - different} shared")
        self.note.setText(
            "Extraction limit reached. Only the first 120,000 readable characters per page are compared."
            if max(len(first.text), len(second.text)) >= MAX_READABLE_CHARS else
            "Short wording edits are highlighted. Click a row, then press Ctrl+Enter to find its opening words."
        )
        self.mode.setEnabled(True)
        self.search.setEnabled(True)
        with QSignalBlocker(self.mode):
            self.mode.setCurrentIndex(0 if different else 1)
        self.filter()

    def filter(self) -> None:
        if not self.sections:
            return
        query = fold_search_text(self.search.text().strip())
        mode = self.mode.currentIndex()
        self.filtered = [
            section for section in self.sections
            if (mode == 2 or section.shared == bool(mode))
            and (not query or query in fold_search_text(section.left) or query in fold_search_text(section.right))
        ]
        self.start = 0
        self._render()

    def move_page(self, step: int) -> None:
        target = self.start + step * PER_PAGE
        if 0 <= target < len(self.filtered):
            self.start = target
            self._render()

    def _render(self) -> None:
        """Insert plain text into a bounded table, never interpret page markup."""
        end = min(self.start + PER_PAGE, len(self.filtered))
        self.previous.setEnabled(self.start > 0)
        self.next.setEnabled(end < len(self.filtered))
        self.range.setText(f"{self.start + 1}–{end} of {len(self.filtered)}" if end else "0 sections")
        self.selected = None
        self.find.setEnabled(False)
        self.body.clear()
        if not self.filtered:
            self.body.setPlainText("No sections match this filter.")
            return
        colors = self.browser.colors
        table_format = QTextTableFormat()
        table_format.setBorder(0)
        table_format.setCellPadding(11)
        table_format.setCellSpacing(4)
        percent = QTextLength.Type.PercentageLength
        table_format.setWidth(QTextLength(percent, 100))
        table_format.setColumnWidthConstraints([QTextLength(percent, 50)] * 2)
        cursor = self.body.textCursor()
        cursor.beginEditBlock()
        table = cursor.insertTable(end - self.start, 2, table_format)
        heading, normal, mark = QTextCharFormat(), QTextCharFormat(), QTextCharFormat()
        heading.setForeground(QColor(colors.subtle))
        heading.setFontWeight(QFont.Weight.DemiBold)
        normal.setForeground(QColor(colors.text))
        mark.setFontWeight(QFont.Weight.Bold)
        mark.setForeground(QColor(colors.accent))
        mark.setBackground(QColor(colors.tint))
        for i, section in enumerate(self.filtered[self.start:end]):
            names = (section.left_label, section.right_label)
            for column, spans in enumerate(section.highlights()):
                cell = table.cellAt(i, column)
                style = cell.format()
                style.setBackground(QColor(colors.field if i % 2 else colors.hover))
                cell.setFormat(style)
                line = cell.firstCursorPosition()
                line.insertText(names[column] or "No corresponding passage", heading)
                if names[column]:
                    line.insertBlock()
                    for part, changed in spans:
                        line.insertText(part, mark if changed else normal)
        cursor.endEditBlock()
        self.body.setTextCursor(table.cellAt(0, 0).firstCursorPosition())
        self.body.verticalScrollBar().setValue(0)
        self._row_changed()

    def _row_changed(self) -> None:
        cursor = self.body.textCursor()
        table = cursor.currentTable()
        self.selected = None
        self.find.setEnabled(False)
        self.body.setExtraSelections([])
        if not table or not self.filtered:
            return
        row = table.cellAt(cursor).row()
        if not 0 <= row < len(self.filtered) - self.start:
            return
        self.selected = self.filtered[self.start + row]
        headings = []
        for column in (0, 1):
            highlight = QTextEdit.ExtraSelection()
            title = table.cellAt(row, column).firstCursorPosition()
            title.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            highlight.cursor = title
            highlight.format.setForeground(QColor(self.browser.colors.accent))
            highlight.format.setBackground(QColor(self.browser.colors.tint))
            highlight.format.setFontUnderline(True)
            headings.append(highlight)
        self.body.setExtraSelections(headings)
        self.find.setText(f"Find row {self.start + row + 1} in tabs")
        self.find.setEnabled(True)

    def find_row(self) -> None:
        if self.selected is None or not self._check_pair():
            return
        targets = [
            (doc.view, phrase)
            for doc, phrase in zip(self.documents, self.selected.find_phrases(), strict=True) if phrase
        ]
        if targets:
            self.accept()
            for view, phrase in targets:
                self.browser.find_toolbar.show_match(view, phrase, False)
            tabs = self.browser.tabs
            if len(targets) == 1:
                tabs.setCurrentWidget(targets[0][0])
            tabs.currentWidget().setFocus()
