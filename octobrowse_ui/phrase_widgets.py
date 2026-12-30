"""Keyboard-accessible version strip and original-text comparison panes."""

from __future__ import annotations

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import QAbstractSpinBox, QBoxLayout, QHBoxLayout, QSizePolicy, QSpinBox, QVBoxLayout, QWidget

from octobrowse.phrase_match import Span
from octobrowse.phrase_timeline import Edition, History
from octobrowse.research import MAX_NOTE_QUOTE_CHARS
from octobrowse.saved_pages import SavedPage

from .chrome import Colors
from .count_strip import Column, CountStrip
from .reflow import fit_row
from .trail_review import picker
from .trail_tools import context, highlight, plain, single, tooltip, wrap
from .widgets import button, label


class Strip(CountStrip):
    """Each column is a whole version, including versions that matched neither term."""

    def show_counts(self, history: History, two: bool, index: int) -> None:
        self.setAccessibleName("Saved version counts. Use left and right to compare neighboring versions.")
        rows = ["A", "B"] if two else ["A"]
        high = max(max(e.counts[:len(rows)]) for e in history.editions)
        columns = []
        for i, edition in enumerate(history.editions):
            title = f"v{i + 1}"
            note = f"{title} · {edition.stamp} · {history.describe(i)} · Largest count {high:,}"
            columns.append(Column(title, note, edition.counts[:len(rows)]))
        self.populate(columns, rows, [high] * len(rows), index)


class Passage(QWidget):
    requested = pyqtSignal()
    action = pyqtSignal(str)

    def __init__(self, title: str, colors: Colors) -> None:
        super().__init__()
        self.colors = colors
        self.version: Edition | None = None
        self.page: SavedPage | None = None
        self.span: Span | None = None
        box = QVBoxLayout(self)
        box.setContentsMargins(2, 2, 2, 2)
        header = QHBoxLayout()
        header.addWidget(label(title, "ReadingTitle"))
        self.editions = picker(title + " version", 10)
        header.addWidget(self.editions, 1)
        box.addLayout(header)
        self.stamp = wrap("")
        box.addWidget(self.stamp)
        self._width = 480
        self.controls = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.term = picker(title + " phrase", 6)
        self.term.currentIndexChanged.connect(self.reset_occurrence)
        self.number = QSpinBox()
        self.number.setKeyboardTracking(False)
        self.number.setAccessibleName(title + " occurrence")
        self.number.valueChanged.connect(lambda: self.requested.emit())
        self.number.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.number.setStyleSheet("QSpinBox {padding:5px;}")
        self.back = button("−", self.number.stepDown)
        self.forward = button("+", self.number.stepUp)
        for control, step in ((self.back, "previous"), (self.forward, "next")):
            control.setAccessibleName(f"{title} · {step.capitalize()} occurrence")
            control.setToolTip(f"{step.capitalize()} occurrence")
            control.setStyleSheet("QPushButton {padding:4px; font-weight:bold;}")
            control.setFixedSize(27, 27)
        self.number.valueChanged.connect(self._arrows)
        self.controls.addWidget(self.term)
        steps = QHBoxLayout()
        steps.addWidget(self.back)
        steps.addWidget(self.number)
        steps.addWidget(self.forward)
        self.controls.addLayout(steps)
        self.location = wrap("")
        self.controls.addWidget(self.location, 1)
        box.addLayout(self.controls)
        self.excerpt = plain(title + " passage in original text")
        self.excerpt.setObjectName("ReadingText")
        self.excerpt.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.excerpt.setMinimumHeight(104)
        box.addWidget(self.excerpt, 1)
        self.actions = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.copy = button("Copy citation", lambda: self.action.emit("copy"))
        self.copy.setToolTip("Copies the exact match, title, full address, saved date, offsets and text hash.")
        self.note = button("Take note…", lambda: self.action.emit("note"))
        self.read = button("Read copy", lambda: self.action.emit("read"))
        for control in (self.copy, self.note, self.read):
            control.setAccessibleName(title + " · " + control.text())
            control.setEnabled(False)
            self.actions.addWidget(control)
        self.actions.addStretch()
        box.addLayout(self.actions)

    def fit(self, width: int) -> None:
        self._width = width
        fit_row(self.actions, width - 4)
        fit_row(self.controls, width - 4)

    def configure(self, history: History, position: int, *, prefer: int, example: bool) -> None:
        with QSignalBlocker(self.editions):
            self.editions.clear()
            for i, edition in enumerate(history.editions):
                self.editions.addItem(f"v{i + 1}    {single(edition.title, 60)}")
                self.editions.setItemData(i, tooltip(edition.url), Qt.ItemDataRole.ToolTipRole)
            self.editions.setCurrentIndex(position)
        self.select(history.editions[position], prefer=prefer, example=example)

    def select(self, edition: Edition, *, prefer: int, example: bool) -> None:
        self.version = edition
        self.stamp.setText(f"{edition.stamp}   ·   Copy #{edition.copy_id}")
        self.stamp.setToolTip(tooltip(edition.url))
        self.read.setVisible(not example)
        self.note.setVisible(not example)
        with QSignalBlocker(self.term):
            self.term.clear()
            for i, count in enumerate(edition.counts):
                if count:
                    self.term.addItem(f"Phrase {'AB'[i]}", i)
            self.term.setEnabled(self.term.count() > 1)
            if self.term.count():
                self.term.setCurrentIndex(max(0, self.term.findData(prefer)))
            else:
                self.term.addItem("No match")
        self._range()
        self.fit(self._width)

    def _range(self) -> None:
        which = self.term.currentData()
        count = self.version.counts[which] if self.version and which is not None else 0
        with QSignalBlocker(self.number):
            self.number.setRange(1 if count else 0, count)
            self.number.setValue(1 if count else 0)
            self.number.setSuffix(f" of {count:,}")
            self.number.setEnabled(count > 1)
        self._arrows()

    def _arrows(self) -> None:
        self.back.setVisible(self.number.maximum() > 1)
        self.forward.setVisible(self.number.maximum() > 1)
        self.back.setEnabled(self.number.value() > 1)
        self.forward.setEnabled(self.number.value() < self.number.maximum())

    def reset_occurrence(self) -> None:
        self._range()
        self.requested.emit()

    def clear(self) -> None:
        self.page = self.span = None
        self.excerpt.clear()
        self.location.clear()
        for control in (self.read, self.copy, self.note):
            control.setEnabled(False)

    def display(self, page: SavedPage, span: Span | None) -> None:
        self.page, self.span = page, span
        text = page.page.text
        self.read.setEnabled(True)
        if span is None:
            self.location.setText("Start of copy")
            self.fit(self._width)
            self.excerpt.setPlainText(text[:1400] + ("…" if len(text) > 1400 else ""))
            return
        start, end = span.start, span.end
        self.location.setText(f"[{start:,}, {end:,})")
        self.fit(self._width)
        self.location.setToolTip("Start and exclusive end in Unicode characters, counting from zero.")
        matched = text[start:end]
        self.copy.setEnabled(True)
        self.note.setEnabled(len(matched) <= MAX_NOTE_QUOTE_CHARS)
        if len(matched) > MAX_NOTE_QUOTE_CHARS:
            matched = matched[:200] + " … [long match shortened here] … " + matched[-200:]
        ink = self.colors.success if self.term.currentData() else self.colors.accent
        highlight(self.excerpt, context(text, start, end, ((matched, True),)), ink, self.colors.tint)
