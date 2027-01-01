"""Select an exact source and a contiguous interval in logical save order."""

from __future__ import annotations

from collections import defaultdict

from PyQt6.QtCore import QSignalBlocker, pyqtSignal
from PyQt6.QtWidgets import QBoxLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from octobrowse.ridge_lesson import guides
from octobrowse.saved_pages import SavedPages, source_key
from .reflow import fit_row
from .revision_detail import combo
from .trail_tools import single
from .widgets import button, label


class Scope(QWidget):
    edited = pyqtSignal()
    submitted = pyqtSignal()
    requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.saved: dict[str, list[tuple[int, str, str, str]]] = {}
        self.sources = combo("Saved source or fictional example")
        self.first = combo("First saved version to include")
        self.last = combo("Last saved version to include")
        self.url = QLineEdit()
        self.url.setAccessibleName("Full address of the latest version of this saved source")
        self.url.setReadOnly(True)
        self.run = button("Map versions", lambda: self.submitted.emit(), "Primary")
        self.demo = button("Try Ridge Line", self.example)
        self.reload = button("Refresh", lambda: self.requested.emit())
        self.reload.setToolTip("Read the list of saved sources again")
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        self.top = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.top.addWidget(self.sources, 3)
        self.top.addWidget(self.url, 4)
        self.buttons = QHBoxLayout()
        self.buttons.addWidget(self.reload)
        self.buttons.addWidget(self.demo)
        self.top.addLayout(self.buttons)
        box.addLayout(self.top)
        self.choices = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        for text, combo_box in (("From", self.first), ("Through", self.last)):
            group = QHBoxLayout()
            group.addWidget(label(text))
            group.addWidget(combo_box, 1)
            self.choices.addLayout(group, 1)
        self.choices.addWidget(self.run)
        box.addLayout(self.choices)
        self.sources.currentIndexChanged.connect(self.source)
        self.first.currentIndexChanged.connect(self.interval)
        self.last.currentIndexChanged.connect(self.interval)

    @property
    def fictional(self):
        return self.sources.currentData() == "example"

    def fill(self, store: SavedPages | None, requested: str = "") -> None:
        versions = defaultdict(list)
        if store:
            for hit in store.search():
                versions[source_key(hit.url)].append((hit.id, hit.title, hit.url, hit.date.strftime("%Y-%m-%d")))
        self.saved = {key: list(reversed(rows)) for key, rows in versions.items()}
        self.saved["example"] = [(g.id, g.page.title, g.page.url, g.timestamp[:10]) for g in guides()]
        with QSignalBlocker(self.sources):
            self.sources.clear()
            for key, rows in self.saved.items():
                prefix = "Example   ·   " if key == "example" else ""
                self.sources.addItem(f"{prefix}{len(rows)} saves   ·   {single(rows[-1][1])}", key)
            if requested in self.saved:
                i = self.sources.findData(requested)
            else:
                i = next((i for i, key in enumerate(self.saved) if key != "example" and len(self.saved[key]) > 1), 0)
            self.sources.setCurrentIndex(i)
        self.source()

    def source(self):
        rows = self.saved.get(self.sources.currentData(), [])
        self.url.setText(rows[-1][2] if rows else "")
        self.url.setCursorPosition(0)
        for combo_box in (self.first, self.last):
            with QSignalBlocker(combo_box):
                combo_box.clear()
                for i, (identity, _, _, date) in enumerate(rows):
                    combo_box.addItem(f"{i + 1}   ·   #{identity}   ·   {date}", identity)
                combo_box.setCurrentIndex(0 if combo_box is self.first else len(rows) - 1)
        self.interval()

    def interval(self):
        self.run.setEnabled(0 <= self.first.currentIndex() < self.last.currentIndex())
        self.edited.emit()

    def selection(self):
        rows = self.saved.get(self.sources.currentData(), [])
        first = self.first.currentIndex()
        last = self.last.currentIndex()
        if not 0 <= first < last < len(rows):
            raise ValueError("Select two or more saves in order, or try Ridge Line.")
        return rows[first][2], tuple(item[0] for item in rows[first:last + 1])

    def example(self):
        self.sources.setCurrentIndex(self.sources.findData("example"))
        self.source()
        self.submitted.emit()

    def fit(self, width: int):
        fit_row(self.top, width, minimum=705)
        fit_row(self.choices, width, minimum=675)
