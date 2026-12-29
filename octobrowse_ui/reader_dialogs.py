"""Appearance and keyboard-navigable passage chooser for Reader View."""

from __future__ import annotations

import re
from collections.abc import Callable

from PyQt6.QtCore import QEvent, QSignalBlocker, QSortFilterProxyModel, QStringListModel, Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QListView, QPlainTextEdit,
    QSpinBox, QVBoxLayout, QWidget,
)

from octobrowse.reader import FONTS, MAX_SIZE, MIN_SIZE, PAPERS, SPACING, WIDTHS, ReaderStyle

from .widgets import ToolDialog, button, label


class AppearanceDialog(ToolDialog):
    def __init__(
        self, parent: QWidget, style: ReaderStyle, private: bool, preview: Callable[[ReaderStyle], None],
    ) -> None:
        super().__init__(parent, "Reader Appearance", 388, 424)
        self.preview = preview
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(label("Reader appearance", "PaletteTitle"))
        form = QFormLayout()
        form.setSpacing(10)
        layout.addLayout(form)
        self.fields: dict[str, QComboBox] = {}
        for key, title, choices in (
            ("paper", "Page", PAPERS), ("font", "Typeface", FONTS),
            ("width", "Text width", WIDTHS), ("spacing", "Line spacing", SPACING),
        ):
            field = QComboBox()
            field.setAccessibleName(title)
            for value, name in choices.items():
                field.addItem(name, value)
            self.fields[key] = field
            form.addRow(title, field)
            field.currentIndexChanged.connect(self.changed)
        self.size_px = QSpinBox()
        self.size_px.setRange(MIN_SIZE, MAX_SIZE)
        self.size_px.setSuffix(" px")
        self.size_px.setAccessibleName("Text size in pixels")
        form.addRow("Text size", self.size_px)
        self.size_px.valueChanged.connect(self.changed)
        self.remember = QCheckBox("Use for new Reader tabs")
        self.remember.setVisible(not private)
        layout.addWidget(self.remember)
        if private:
            layout.addWidget(label("Private changes apply only to this tab."))
        layout.addStretch()
        row = QHBoxLayout()
        row.addWidget(button("Reset", self.reset))
        row.addStretch()
        row.addWidget(button("Cancel", self.reject))
        row.addWidget(button("Apply", self.accept, "Primary"))
        layout.addLayout(row)
        self.select(style)

    def select(self, style: ReaderStyle) -> None:
        for key, field in self.fields.items():
            with QSignalBlocker(field):
                field.setCurrentIndex(field.findData(getattr(style, key)))
        with QSignalBlocker(self.size_px):
            self.size_px.setValue(style.size)

    def reset(self) -> None:
        self.select(ReaderStyle())
        self.changed()

    def changed(self) -> None:
        self.preview(ReaderStyle(**{k: f.currentData() for k, f in self.fields.items()}, size=self.size_px.value()))


class PassageDialog(ToolDialog):
    """Filter full paragraphs with a virtualized list, including very long pages."""

    def __init__(self, parent: QWidget, passages: tuple[str, ...], current: int) -> None:
        super().__init__(parent, "Jump to Passage", 680, 540)
        self.chosen = -1
        self.passages = passages
        self.match: tuple[int, int] | None = None
        self.term = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)
        layout.addWidget(label("Jump to a passage", "PaletteTitle"))
        self.search = QLineEdit()
        self.search.setObjectName("SearchField")
        self.search.setPlaceholderText("Search all paragraphs or enter # followed by a number")
        self.search.setAccessibleName("Search passages")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.results = QListView()
        self.results.setObjectName("Passages")
        self.results.setAccessibleName("Matching paragraphs")
        self.results.setUniformItemSizes(True)
        self.results.setEditTriggers(QListView.EditTrigger.NoEditTriggers)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.model = QStringListModel([f"#{n}    {text}" for n, text in enumerate(passages, 1)], self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.results.setModel(self.proxy)
        layout.addWidget(self.results, 1)
        self.excerpt = QPlainTextEdit()
        self.excerpt.setObjectName("ReadingText")
        self.excerpt.setAccessibleName("Passage preview")
        self.excerpt.setReadOnly(True)
        self.excerpt.setMaximumHeight(116)
        layout.addWidget(self.excerpt)
        self.results.selectionModel().currentChanged.connect(self.preview)
        row = QHBoxLayout()
        self.count = label("")
        row.addWidget(self.count)
        row.addStretch()
        row.addWidget(button("Cancel", self.reject))
        self.jump = button("Go to passage", self.choose, "Primary")
        row.addWidget(self.jump)
        layout.addLayout(row)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.choose)
        self.search.installEventFilter(self)
        self.results.activated.connect(self.choose)
        self.filter("")
        self.results.setCurrentIndex(self.proxy.index(current, 0))
        self.search.setFocus()

    def filter(self, text: str) -> None:
        term = text.strip()
        self.term = term
        if term.startswith("#") and term[1:].isascii() and term[1:].isdigit():
            self.term = ""
            self.proxy.setFilterRegularExpression(f"^{term} ")
        elif term.isascii() and term.isdigit() and len(term) <= 5:
            # A survey count of 86 should never match a paragraph numbered 86.
            self.proxy.setFilterRegularExpression(r"^#\d+    [\s\S]*" + term)
        else:
            self.proxy.setFilterFixedString(term)
        self.results.setCurrentIndex(self.proxy.index(0, 0))
        self.count.setText(f"{self.proxy.rowCount():,} of {self.model.rowCount():,} passages")
        self.jump.setEnabled(bool(self.proxy.rowCount()))
        self.preview()

    def preview(self) -> None:
        index = self.proxy.mapToSource(self.results.currentIndex())
        self.match = None
        if not index.isValid():
            self.excerpt.clear()
            return
        text = self.passages[index.row()]
        found = re.search(re.escape(self.term), text, re.IGNORECASE) if self.term else None
        start, end = found.span() if found else (0, 0)
        left, right = max(0, start - 145), max(420, end + 210)
        self.excerpt.setPlainText(("…" if left else "") + text[left:right] + ("…" if right < len(text) else ""))
        if found:
            # DOM ranges use UTF-16 offsets, including when a preceding character is an emoji.
            self.match = (len(text[:start].encode("utf-16-le")) // 2, len(text[:end].encode("utf-16-le")) // 2)
            self.excerpt.find(found.group())
            self.excerpt.centerCursor()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.proxy.rowCount():
                offset = -1 if event.key() == Qt.Key.Key_Up else 1
                index = (self.results.currentIndex().row() + offset) % self.proxy.rowCount()
                self.results.setCurrentIndex(self.proxy.index(index, 0))
                return True
        return super().eventFilter(obj, event)

    def choose(self) -> None:
        index = self.proxy.mapToSource(self.results.currentIndex())
        if index.isValid():
            self.chosen = index.row()
            self.accept()
