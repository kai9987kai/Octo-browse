"""Read both sides of a changed quotation. No live fetch, navigation or automatic edits."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, Qt, QTimer
from PyQt6.QtWidgets import QBoxLayout, QComboBox, QHBoxLayout, QLineEdit, QSplitter, QVBoxLayout, QWidget

from octobrowse.page_changes import Change, Spans
from octobrowse.trail_changes import KINDS, Changes, Transition
from octobrowse.trail_wording import possible_edit
from octobrowse.trails import LABELS, Check, Trails

from .trail_tools import TrailWindow, context, highlight, plain, single, wrap
from .widgets import button, label

if TYPE_CHECKING:
    from main import OctoBrowse


@dataclass(frozen=True, slots=True)
class Extract:
    label: str
    start: int
    end: int
    text: str


def extract(scan: Trails, row: int, pos: int, check: Check) -> Extract:
    result = scan.detail(row, pos)
    check()
    if result.start >= 0:
        return Extract(LABELS[result.status], result.start, result.end, result.matched_text)
    if result.status == "missing":
        hint = possible_edit(scan.tracks[row].item.quote, scan.pages[pos].page.text, check=check)
        if hint:
            detail = "Possible edit" + (" with a different number" if hint.different_numbers else "")
            return Extract("Not found   ·   " + detail, hint.start, hint.end, hint.text)
    if result.status == "ambiguous":
        return Extract(f"Repeated {result.candidates} times", -1, -1, "")
    return Extract(LABELS[result.status], -1, -1, "")


class Side(QWidget):
    def __init__(self, name: str, callback) -> None:
        super().__init__()
        self.name = name
        box = QVBoxLayout(self)
        box.setContentsMargins(7 if name == "After" else 0, 0, 7 if name == "Before" else 0, 2)
        self.title = wrap(name, "ReadingTitle")
        self.time = wrap("")
        self.observation = wrap("", "ReviewTotals")
        self.excerpt = plain(f"{name} saved text")
        self.excerpt.setStyleSheet("QPlainTextEdit {font-size:15px; padding:7px;}")
        self.excerpt.setMinimumHeight(124)
        self.show_version = button("Show in trail", callback)
        self.show_version.setAccessibleName(f"Show {name.lower()} version in the trail")
        head = QHBoxLayout()
        head.addWidget(self.title, 1)
        head.addWidget(self.show_version)
        box.addLayout(head)
        box.addWidget(self.time)
        box.addWidget(self.observation)
        box.addWidget(self.excerpt, 1)

    def reset(self, page, number: int) -> None:
        self.title.setText(f"{self.name}    ·    Version {number}")
        self.time.setText(f"{page.timestamp}    /    {single(page.page.title, 46)}")
        self.excerpt.clear()
        self.observation.setText("Reading this version…")
        self.show_version.setEnabled(False)

    def render(self, text: str, detail: Extract, spans: Spans, ink: str, tint: str) -> None:
        if detail.start < 0:
            self.observation.setText(detail.label + "    ·    Showing the beginning of this copy")
            self.excerpt.setPlainText(text[:1800] + ("…" if len(text) > 1800 else ""))
        else:
            self.observation.setText(f"{detail.label}    [{detail.start}, {detail.end})")
            highlight(self.excerpt, context(text, detail.start, detail.end, spans), ink, tint)
        self.show_version.setEnabled(True)


def picker(description: str, minimum: int = 12) -> QComboBox:
    combo = QComboBox()
    combo.setAccessibleName(description)
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(minimum)
    return combo


class ChangeDialog(TrailWindow):
    """A source pair can have many changed quotes. Materialize just that pair's choices."""

    def __init__(self, browser: OctoBrowse, scan: Trails, events: Changes, *, row: int | None = None) -> None:
        super().__init__(browser, "Review quotation changes", 985, 730)
        if not events.pairs:
            raise ValueError("No changes between reviewed saved copies.")
        self.scan = scan
        self.events = events
        self.pairs: tuple[Transition, ...] = ()
        self.target: tuple[int, int] | None = None
        self.initial = row
        self.head = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.head.addWidget(label("Quotation changes", "PaletteTitle"), 1)
        self.filter = picker("Filter changed passages", 19)
        for key, name in KINDS.items():
            if count := events.count(key):
                self.filter.addItem(f"{name}  ({count})", key)
        self.head.addWidget(self.filter)
        self.content.addLayout(self.head)
        self.summary = wrap(
            "Compare consecutive copies from the same source. A possible edit is a reading hint. "
            "A missing match does not establish that a claim is false."
            + (" Partial scan. Unchecked pairs are excluded." if events.partial_sources else "")
        )
        self.content.addWidget(self.summary)
        controls = QHBoxLayout()
        self.pair = picker("Saved version pair", 8)
        self.previous = button("Previous", lambda: self.move_by(-1))
        self.following = button("Next", lambda: self.move_by(1))
        controls.addWidget(self.pair, 1)
        controls.addWidget(self.previous)
        controls.addWidget(self.following)
        self.content.addLayout(controls)
        self.card = picker("Quotation changed in this pair")
        self.content.addWidget(self.card)
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setAccessibleName("Source of both saved copies")
        self.content.addWidget(self.address)
        self.quote = plain("Original quotation")
        self.quote.setStyleSheet(
            f"QPlainTextEdit {{font-size:15px; padding:6px; border-left:3px solid {self.colors.accent};}}"
        )
        self.quote.setFixedHeight(70)
        self.content.addWidget(self.quote)
        self.panes = QSplitter()
        self.panes.setChildrenCollapsible(False)
        self.left = Side("Before", lambda: self.reveal(False))
        self.right = Side("After", lambda: self.reveal(True))
        self.panes.addWidget(self.left)
        self.panes.addWidget(self.right)
        self.panes.setSizes([470, 470])
        self.content.addWidget(self.panes, 1)
        self.retry = button("Read again", self.select_quote)
        self.bar.insertWidget(1, self.retry)
        self.filter.currentIndexChanged.connect(self.populate)
        self.pair.currentIndexChanged.connect(self.select_pair)
        self.card.currentIndexChanged.connect(self.select_quote)
        QTimer.singleShot(0, self.populate)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "panes"):
            small = self.width() < 760
            self.head.setDirection(QBoxLayout.Direction.TopToBottom if small else QBoxLayout.Direction.LeftToRight)
            self.panes.setOrientation(Qt.Orientation.Vertical if small else Qt.Orientation.Horizontal)
            self.panes.setMinimumHeight(548 if small else 252)

    def populate(self) -> None:
        if not self.guard():
            return
        key = self.filter.currentData()
        self.pairs = tuple(t for t in reversed(self.events.pairs) if t.rows(key))
        focus = self.initial
        index = 0
        with QSignalBlocker(self.pair):
            self.pair.clear()
            for i, t in enumerate(self.pairs):
                page = self.scan.pages[t.after]
                self.pair.addItem(f"{page.timestamp[:10]}    ·    V{t.version - 1} → V{t.version}    /    "
                                  f"{single(page.page.title or page.page.url, 76)}")
                if focus is not None and t.rows(key) & (1 << focus):
                    index, focus = i, None
            self.pair.setCurrentIndex(index)
        self.select_pair()

    def select_pair(self, *, last: bool = False) -> None:
        pair = self.pairs[self.pair.currentIndex()]
        mask = pair.rows(self.filter.currentData())
        with QSignalBlocker(self.card):
            self.card.clear()
            while mask:
                bit = mask & -mask
                mask ^= bit
                row = bit.bit_length() - 1
                track = self.scan.tracks[row]
                item = track.item
                tag = next(label for key, label in KINDS.items() if key != "all" and pair.rows(key) & bit)
                number = f"{item.number}.{item.index + 1}" if item.multiple else str(item.number)
                self.card.addItem(f"{tag}    /    {number}   {single(item.title, 88)}    ·    {item.role}", row)
            start = self.card.findData(self.initial) if self.initial is not None else -1
            self.card.setCurrentIndex(self.card.count() - 1 if last else max(0, start))
            self.initial = None
        self.select_quote()

    def move_by(self, step: int) -> None:
        if self.job or not self.guard():
            return
        position = self.card.currentIndex() + step
        if 0 <= position < self.card.count():
            self.card.setCurrentIndex(position)
        elif 0 <= (pair := self.pair.currentIndex() + step) < len(self.pairs):
            with QSignalBlocker(self.pair):
                self.pair.setCurrentIndex(pair)
            self.select_pair(last=step < 0)

    def select_quote(self) -> None:
        if not self.pairs or self.job or not self.guard():
            return
        p, c = self.pair.currentIndex(), self.card.currentIndex()
        self.previous.setEnabled(p > 0 or c > 0)
        self.following.setEnabled(p + 1 < len(self.pairs) or c + 1 < self.card.count())
        pair, row, scan = self.pairs[p], self.card.currentData(), self.scan
        item = scan.tracks[row].item
        self.quote.setPlainText(item.quote)
        self.address.setText(item.url)
        self.address.setCursorPosition(0)
        self.left.reset(scan.pages[pair.before], pair.version - 1)
        self.right.reset(scan.pages[pair.after], pair.version)
        self.retry.setVisible(True)

        def read(check):
            before = extract(scan, row, pair.before, check)
            after = extract(scan, row, pair.after, check)
            highlights = Change("", before.text, after.text).highlights()
            check()
            return pair, row, before, after, highlights

        self.work("Checking both saved copies…", read, self.display)

    def display(self, result) -> None:
        pair, row, before, after, highlights = result
        if pair != self.pairs[self.pair.currentIndex()] or row != self.card.currentData():
            self.select_quote()
            return
        older, newer = self.scan.pages[pair.before], self.scan.pages[pair.after]
        self.left.render(older.page.text, before, highlights[0], self.colors.danger, self.colors.tint)
        self.right.render(newer.page.text, after, highlights[1], self.colors.accent, self.colors.tint)
        self.retry.hide()
        self.status.setText(
            f"Version pair {self.pair.currentIndex() + 1} of {len(self.pairs)}    ·    "
            f"Quotation {self.card.currentIndex() + 1} of {self.card.count()} in this pair"
        )

    def reveal(self, after: bool) -> None:
        if self.pairs and not self.job and self.guard():
            pair = self.pairs[self.pair.currentIndex()]
            self.target = self.card.currentData(), pair.after if after else pair.before
            self.accept()
