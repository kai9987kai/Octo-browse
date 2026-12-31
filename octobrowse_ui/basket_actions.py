"""Explicit paste, workspace and navigation review surfaces for Link Basket."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLineEdit, QPlainTextEdit, QTableWidget, QVBoxLayout,
)

from octobrowse.link_basket import MAX_INPUT, Basket, Receipt, pasted

from .basket_review import encoded, normalized
from .trail_tools import plain, wrap
from .widgets import ToolDialog, button


def large(addresses: tuple[str, ...]) -> bool:
    return len(addresses) > 36 or sum(map(len, addresses)) > 12_000


class LinksTable(QTableWidget):
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Space and not event.modifiers():
            item = self.item(self.currentRow(), 0)
            if item:
                checked = item.checkState() == Qt.CheckState.Checked
                item.setCheckState(Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked)
                return
        super().keyPressEvent(event)


class _PasteBox(QPlainTextEdit):
    """Inspect only plain text from an explicit paste, and never shorten a pasted URL."""

    def canInsertFromMimeData(self, source) -> bool:
        return source.hasText()

    def insertFromMimeData(self, source) -> None:
        text = source.text()
        if len(text) + len(self.toPlainText()) - len(self.textCursor().selectedText()) > MAX_INPUT:
            self.parentWidget().status.setText("Paste too large. Paste a smaller batch. No text was inserted.")
            return
        self.insertPlainText(text)


class PasteDialog(ToolDialog):
    def __init__(self, owner, basket: Basket) -> None:
        super().__init__(owner, "Add addresses", 780, 486)
        self.basket = basket
        self.receipt: Receipt | None = None
        self.batch: tuple[str, ...] = ()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.addWidget(wrap("Paste addresses for review", "PaletteTitle"))
        layout.addWidget(wrap(
            "One complete HTTP or HTTPS address per line. Remove access tokens and private links first. "
            "Nothing is opened or saved. Repeats are grouped and retain their original check mark."
        ))
        self.text = _PasteBox(self)
        self.text.setTabChangesFocus(True)
        self.text.setAcceptDrops(False)
        self.text.setAccessibleName("Addresses or exported workspace Markdown")
        self.text.setPlaceholderText("https://example.org/article\nhttps://example.org/article#results")
        layout.addWidget(self.text, 1)
        self.markdown = QCheckBox("Use OctoBrowse workspace Markdown")
        layout.addWidget(self.markdown)
        self.status = wrap("Titles, split layouts and pins stay in the original workspace.")
        layout.addWidget(self.status)
        tools = QHBoxLayout()
        tools.addStretch()
        tools.addWidget(button("Cancel", self.reject))
        tools.addWidget(button("Add to basket", self.collect, "Primary"))
        layout.addLayout(tools)
        self.text.setFocus()

    def collect(self) -> None:
        try:
            candidates = pasted(self.text.toPlainText(), markdown=self.markdown.isChecked())
            if large(candidates):
                self.batch = candidates
                self.accept()
                return
            basket, receipt = self.basket.collect(candidates, "Pasted", normalized)
            if not receipt.added and not receipt.duplicates:
                self.status.setText("No eligible addresses. Use complete HTTP or HTTPS links without credentials.")
                return
            self.basket, self.receipt = basket, receipt
            self.accept()
        except ValueError as exc:
            self.status.setText(str(exc))


class ReviewDialog(ToolDialog):
    """A second, full-address confirmation for persistent actions and network requests."""

    def __init__(self, owner, addresses: tuple[str, ...], *, save: bool) -> None:
        super().__init__(owner, "Save a new workspace" if save else "Open missing links", 825, 490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        self.name = QLineEdit(self)
        self.name.setPlaceholderText("New workspace name")
        self.name.setAccessibleName("New workspace name")
        count = len(addresses)
        noun = "address" if count == 1 else "addresses"
        if save:
            layout.addWidget(wrap(f"Save {count} checked {noun} as a new workspace", "PaletteTitle"))
            layout.addWidget(wrap(
                "Only the listed destinations and host names will be saved. Check full addresses for sensitive data. "
                "Existing workspaces, tabs, pins and layouts stay as they are. No sites will be opened."
            ))
            layout.addWidget(self.name)
        else:
            layout.addWidget(wrap(f"Visit {count} missing {noun} in the background", "PaletteTitle"))
            layout.addWidget(wrap(
                "Opening contacts these sites in your standard profile. Sites can use your existing sign-ins. "
                "Review all addresses, including query strings and fragments. Open and sleeping tabs are left alone."
            ))
            self.name.hide()
        self.preview = plain("Complete addresses in order")
        self.preview.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.preview.setPlainText("\n\n".join(encoded(address) for address in addresses))
        layout.addWidget(self.preview, 1)
        tools = QHBoxLayout()
        tools.addStretch()
        self.cancel = button("Cancel", self.reject)
        tools.addWidget(self.cancel)
        self.confirm = button("Save workspace" if save else "Open in background", self.accept, "Primary")
        tools.addWidget(self.confirm)
        layout.addLayout(tools)
        if save:
            self.confirm.setEnabled(False)
            self.name.textChanged.connect(lambda name: self.confirm.setEnabled(1 <= len(name.strip()) <= 80))
            self.name.setFocus()
        else:
            self.cancel.setFocus()
