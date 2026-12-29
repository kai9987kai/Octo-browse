"""Session-only human comparison, independent of the graph and all relevance scores."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING
from unicodedata import normalize

from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtGui import QColor, QTextCursor
from PyQt6.QtWidgets import QHBoxLayout, QPlainTextEdit, QRadioButton, QTextEdit, QVBoxLayout, QWidget

from octobrowse.cortex.budget import MAX_QUERY
from octobrowse.cortex.sources import Passage
from ..widgets import button
from .views import clear_list, line, list_view, local_input, note

if TYPE_CHECKING:
    from .compare import ComparePanel

# A display aid only. No linguistic segmentation, stemming or numerical inference.
_WORD = re.compile(r"[^\W_][\w\u0300-\u036f]*")


def _key(text: str) -> str:
    return normalize("NFC", text).casefold()


def _paint(view: QPlainTextEdit, text: str, other: set[str], color: str) -> None:
    # Read Qt's own normalized text. Its cursor uses UTF-16 rather than Python code points.
    spans = []
    offset = previous = 0
    for word in _WORD.finditer(text):
        if _key(word[0]) in other:
            continue
        offset += len(text[previous:word.start()].encode("utf-16-le")) // 2
        cursor = QTextCursor(view.document())
        cursor.setPosition(offset)
        offset += len(word[0].encode("utf-16-le")) // 2
        previous = word.end()
        cursor.setPosition(offset, QTextCursor.MoveMode.KeepAnchor)
        extra = QTextEdit.ExtraSelection()
        extra.cursor = cursor
        extra.format.setBackground(QColor(color))
        extra.format.setForeground(QColor("#172526"))
        spans.append(extra)
    view.setExtraSelections(spans)
    view.setAccessibleDescription(f"{len(spans)} highlighted word occurrences absent from the other quotation.")


def mark_words(first: QPlainTextEdit, second: QPlainTextEdit, enabled: bool) -> None:
    if not enabled:
        for view in first, second:
            view.setExtraSelections([])
            view.setAccessibleDescription("")
        return
    a, b = first.toPlainText(), second.toPlainText()
    _paint(first, a, {_key(word) for word in _WORD.findall(b)}, "#ffedb7")
    _paint(second, b, {_key(word) for word in _WORD.findall(a)}, "#bcf1e3")


class PairPicker(QWidget):
    """Keep one side fixed while the reader browses the other, even with zero graph links."""

    def __init__(self, panel: ComparePanel):
        super().__init__(panel)
        self.panel = panel
        self.a: Passage | None = None
        self.b: Passage | None = None
        self.choices: tuple[Passage, ...] = ()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(5)
        controls = QHBoxLayout()
        self.left = QRadioButton("Choose A")
        self.right = QRadioButton("Choose B")
        self.right.setChecked(True)
        self.swap = button("Swap", self.exchange)
        self.swap.setToolTip("Exchange the two quotations")
        controls.addWidget(self.left)
        controls.addWidget(self.right)
        controls.addStretch()
        controls.addWidget(self.swap)
        box.addLayout(controls)
        self.filter = local_input()
        self.filter.setMaxLength(MAX_QUERY)
        self.filter.setPlaceholderText("Find a source or phrase")
        self.filter.setAccessibleName("Filter the current results by title, address or quoted words")
        self.filter.setClearButtonEnabled(True)
        box.addWidget(self.filter)
        self.items = list_view("Choose a passage for comparison")
        box.addWidget(self.items, 1)
        self.empty = note()
        box.addWidget(self.empty)
        self.left.toggled.connect(self.rebuild)
        self.filter.textChanged.connect(self.relist)
        self.items.currentRowChanged.connect(self.pick)

    def reset(self, first: Passage | None = None) -> None:
        self.a, self.b = first, None
        self.choices = ()
        with QSignalBlocker(self.left), QSignalBlocker(self.filter):
            self.right.setChecked(True)
            self.filter.setText("")  # Discard the field's undo history along with the session.
        clear_list(self.items, [])
        self.swap.setEnabled(False)
        self.empty.clear()
        self.empty.hide()

    def rebuild(self) -> None:
        self.relist()
        self.panel.display()

    def relist(self) -> None:
        lab = self.panel.lab
        a = self.left.isChecked()
        active, fixed = (self.a, self.b) if a else (self.b, self.a)
        options, labels = [], []
        query = _key(self.filter.text().strip())
        for i, row in enumerate(lab.result.ranked if lab.result else (), 1):
            part = row.part
            if fixed and part.identifier == fixed.identifier:
                continue
            doc = part.source
            if query and not any(query in _key(t) for t in (doc.title, doc.url, part.quote)):
                continue
            options.append(part)
            labels.append(f"{i:02d}   {line(doc.title, 36)}\n{line(part.quote, 54)}")
        self.choices = tuple(options)
        with QSignalBlocker(self.items):
            clear_list(self.items, labels)
            self.items.setCurrentRow(options.index(active) if active in options else -1)
        self.items.setAccessibleName(f"Passages for {'A' if a else 'B'}. {len(options)} available.")
        self.empty.setText("No match. Change the filter." if query else "Analyze at least two passages in Explore.")
        self.empty.setVisible(not options)
        self.swap.setEnabled(bool(self.a and self.b))

    def pick(self, index: int) -> None:
        lab = self.panel.lab
        if not 0 <= index < len(self.choices) or not lab.result or not lab.check_saved():
            return
        part = self.choices[index]
        if not lab.selection.resolves(part):
            return
        if self.left.isChecked():
            self.a = part
        else:
            self.b = part
        self.swap.setEnabled(bool(self.a and self.b))
        self.panel.display()

    def exchange(self) -> None:
        if self.a and self.b and self.panel.lab.check_saved():
            self.a, self.b = self.b, self.a
            with QSignalBlocker(self.filter):
                self.filter.setText("")
            self.rebuild()
