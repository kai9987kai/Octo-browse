"""Choose linked notes or review the exact cards to take out of the browser."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QListWidget,
    QListWidgetItem, QPlainTextEdit, QVBoxLayout, QWidget,
)

from octobrowse.board_export import BoardDocument
from octobrowse.boards import ROLES, Board, web_key

from .reader_export import write_document
from .widgets import SearchField, ToolDialog, button, label, shortcut


class AddNotesDialog(ToolDialog):
    def __init__(self, parent: QWidget, board: Board, notes: list[dict]) -> None:
        super().__init__(parent, "Add Notes to Board", 650, 550)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(10)
        box.addWidget(label("Add existing notes", "PaletteTitle"))
        header = label(f"{board.name}   ·   Edits stay in sync wherever you use a note.")
        header.setWordWrap(True)
        box.addWidget(header)
        known = {card.note_id for card in board.cards}
        self.available = [n for n in reversed(notes) if n["id"] not in known]
        self.list = QListWidget()
        self.list.setAccessibleName("Notes not yet on this board")
        self.search = SearchField(self.list, "Find notes by title, quote, text or address")
        self.search.textChanged.connect(self.filter)
        box.addWidget(self.search)
        self.empty = label("", "EmptyState")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        box.addWidget(self.empty, 1)
        box.addWidget(self.list, 1)
        for note in self.available:
            preview = " ".join((note["quote"] or note["body"]).split())[:200]
            item = QListWidgetItem(f"{note['title'] or 'Research note'}\n{preview}")
            item.setCheckState(Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.itemChanged.connect(self.totals)
        self.list.itemActivated.connect(self.toggle)
        footer = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.setAccessibleName("Card type")
        self.kind.addItems(ROLES)
        footer.addWidget(self.kind)
        self.count = label("")
        footer.addWidget(self.count, 1)
        footer.addWidget(button("Cancel", self.reject))
        self.add = button("Add to board", self.accept, "Primary")
        footer.addWidget(self.add)
        box.addLayout(footer)
        self.filter()
        self.search.setFocus()

    def toggle(self, item: QListWidgetItem) -> None:
        checked = item.checkState() == Qt.CheckState.Checked
        item.setCheckState(Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked)

    def selected(self) -> list[str]:
        return [n["id"] for i, n in enumerate(self.available)
                if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def totals(self) -> None:
        count = len(self.selected())
        hidden = sum(
            self.list.item(i).isHidden() and self.list.item(i).checkState() == Qt.CheckState.Checked
            for i in range(self.list.count())
        )
        self.count.setText(f"{count} selected" + (f"  ·  {hidden} hidden" if hidden else ""))
        self.add.setEnabled(count > 0)

    def filter(self) -> None:
        terms = self.search.text().casefold().split()
        first = -1
        for i, note in enumerate(self.available):
            text = " ".join(note[k] for k in ("title", "url", "quote", "body")).casefold()
            shown = all(term in text for term in terms)
            self.list.item(i).setHidden(not shown)
            if shown and first < 0:
                first = i
        self.list.setCurrentRow(first)
        self.list.setVisible(first >= 0)
        self.empty.setVisible(first < 0)
        self.empty.setText("No matching notes." if self.available else
                           "No more notes to add. Select a passage on a standard web page and press Ctrl+Alt+H.")
        self.totals()


class BoardExportDialog(ToolDialog):
    def __init__(self, parent: QWidget, board: Board, notes: list[dict]) -> None:
        super().__init__(parent, "Export Research Board", 910, 610)
        self.board = board
        self.notes = notes
        self.entries = board.entries(notes)
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 18)
        box.setSpacing(12)
        row = QHBoxLayout()
        row.addWidget(label("Export research board", "PaletteTitle"))
        row.addStretch()
        self.include_notes = QCheckBox("Include my notes")
        row.addWidget(self.include_notes)
        box.addLayout(row)
        description = label(
            f"{board.name}   ·   Exports include checked quotes, titles, card types and web addresses. "
            "Notes without quotes are skipped unless you include notes."
        )
        description.setWordWrap(True)
        box.addWidget(description)
        columns = QHBoxLayout()
        left = QVBoxLayout()
        bar = QHBoxLayout()
        bar.addWidget(button("Select all", lambda: self.select_all(True)))
        bar.addWidget(button("Clear", lambda: self.select_all(False)))
        bar.addStretch()
        left.addLayout(bar)
        self.list = QListWidget()
        self.list.setObjectName("SearchResults")
        self.list.setAccessibleName("Cards for export")
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        for card, note in self.entries:
            tag = "Quote" if note["quote"] else "Note only"
            item = QListWidgetItem(f"{card.role}   ·   {tag}\n{note['title'] or 'Research note'}")
            item.setCheckState(Qt.CheckState.Checked)
            self.list.addItem(item)
        left.addWidget(self.list, 1)
        columns.addLayout(left, 2)
        right = QVBoxLayout()
        right.addWidget(label("Card preview", "ReadingTitle"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setObjectName("ReadingText")
        self.preview.setAccessibleName("Selected card and source as included in the document")
        self.preview.document().setDocumentMargin(16)
        right.addWidget(self.preview, 1)
        columns.addLayout(right, 3)
        box.addLayout(columns, 1)
        self.status = label("These exports are unencrypted. Review each card and its address before sharing.")
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        footer = QHBoxLayout()
        self.summary = label("")
        footer.addWidget(self.summary, 1)
        footer.addWidget(button("Close", self.reject))
        self.copy = button("Copy Markdown", self.copy_markdown)
        self.md = button("Save Markdown…", lambda: self.save(False))
        self.html = button("Save HTML…", lambda: self.save(True), "Primary")
        for control in (self.copy, self.md, self.html):
            footer.addWidget(control)
        box.addLayout(footer)
        self.list.currentRowChanged.connect(self.show_card)
        self.list.itemChanged.connect(self.sync)
        self.include_notes.toggled.connect(self.sync)
        self.list.setCurrentRow(0)
        shortcut(self, "Ctrl+S", self.html.click)
        self.sync()

    def select_all(self, checked: bool) -> None:
        with QSignalBlocker(self.list):
            for i in range(self.list.count()):
                self.list.item(i).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.sync()

    def sync(self) -> None:
        selected = {card.note_id for i, (card, _) in enumerate(self.entries)
                    if self.list.item(i).checkState() == Qt.CheckState.Checked}
        self.document = BoardDocument.build(
            self.board, self.notes, selected, include_notes=self.include_notes.isChecked(),
        )
        self.summary.setText(self.document.summary)
        for control in (self.copy, self.md, self.html):
            control.setEnabled(bool(self.document.entries))
        self.show_card()

    def show_card(self) -> None:
        index = self.list.currentRow()
        if index < 0:
            self.preview.clear()
            return
        card, note = self.entries[index]
        if self.list.item(index).checkState() != Qt.CheckState.Checked:
            self.preview.setPlainText("Excluded from this export.")
        elif not note["quote"] and not self.include_notes.isChecked():
            self.preview.setPlainText("No quote. Select “Include my notes” to export this card.")
        else:
            source = note["url"] if web_key(note["url"]) else "No web source"
            parts = [card.role, note["title"] or "Research note", note["quote"]]
            if self.include_notes.isChecked() and note["body"]:
                parts.append("Notes\n" + note["body"])
            self.preview.setPlainText("\n\n".join(filter(None, [*parts, source])))

    def copy_markdown(self) -> None:
        QApplication.clipboard().setText(self.document.markdown())
        self.status.setText("Copied the selected cards and sources as Markdown.")

    def save(self, html: bool) -> None:
        extension, filters = ("html", "HTML (*.html *.htm)") if html else ("md", "Markdown (*.md)")
        path, _ = QFileDialog.getSaveFileName(self, "Export research board", f"Research board.{extension}", filters)
        if not path:
            return
        if Path(path).suffix.lower() not in ((".html", ".htm") if html else (".md",)):
            self.status.setText(f"Choose a file ending in .{extension}.")
            return
        try:
            write_document(path, self.document.html() if html else [self.document.markdown()])
        except (OSError, ValueError) as exc:
            self.status.setText(f"Could not save this export. {exc}")
            return
        self.status.setText(f"Saved {self.document.summary}. The file is unencrypted.")
