"""Review the exact source text, occurrence and a witness to an order change."""

from __future__ import annotations

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import QBoxLayout, QComboBox, QHBoxLayout, QSizePolicy, QSpinBox, QVBoxLayout, QWidget

from octobrowse.evidence import MAX_QUOTE_CHARS
from octobrowse.revision_map import Place, RevisionMap, Reversal
from octobrowse.saved_pages import SavedPage
from .reflow import fit_row
from .revision_index import Strip, description
from .trail_tools import context, highlight, plain, single, wrap
from .widgets import button, label


def combo(name):
    box = QComboBox()
    box.setAccessibleName(name)
    box.setMinimumContentsLength(9)
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return box


def line(*items):
    layout = QHBoxLayout()
    for item in items:
        layout.addWidget(item)
    return layout


class Detail(QWidget):
    requested = pyqtSignal(str)
    inspected = pyqtSignal()

    def __init__(self, colors):
        super().__init__()
        self.colors = colors
        self.chart: RevisionMap | None = None
        self.row = -1
        self.changes: tuple[int, ...] = ()
        self.page: SavedPage | None = None
        self.place: Place | None = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(7)
        self.heading = wrap("", "ReadingTitle")
        self.summary = wrap("")
        box.addWidget(self.heading)
        box.addWidget(self.summary)
        self.strip = Strip(colors)
        box.addWidget(self.strip)
        self.version = combo("Edition, date and count")
        self.previous = button("‹ Change", lambda: self.step(-1))
        self.previous.setAccessibleName("Previous change")
        self.next = button("Change ›", lambda: self.step(1))
        self.next.setAccessibleName("Next change")
        self.moves = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.moves.addWidget(self.version, 1)
        self.moves.addLayout(line(self.previous, self.next))
        box.addLayout(self.moves)
        self.strip.selected.connect(self.version.setCurrentIndex)
        self.version.currentIndexChanged.connect(self.choose_version)
        self.pair = QWidget()
        evidence = QVBoxLayout(self.pair)
        evidence.setContentsMargins(0, 0, 0, 0)
        evidence.setSpacing(4)
        self.comparison = combo("Editions with a witnessed reversal")
        self.comparison.currentIndexChanged.connect(self.compare)
        self.before = button("Earlier", lambda: self.visit(False))
        self.after = button("Later", lambda: self.visit(True))
        self.before.setAccessibleName("Inspect earlier side of the order change")
        self.after.setAccessibleName("Inspect later side of the order change")
        self.pairs = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.pairs.addWidget(self.comparison, 1)
        self.pairs.addLayout(line(self.before, self.after))
        evidence.addLayout(self.pairs)
        self.proof = wrap("")
        self.proof.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        evidence.addWidget(self.proof)
        box.addWidget(self.pair)
        self.quote = plain("Selected paragraph in its context")
        self.quote.setMinimumHeight(110)
        box.addWidget(self.quote, 1)
        self.location = wrap("")
        self.location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.location)
        self.occurrence = QSpinBox()
        self.occurrence.setAccessibleName("Occurrence in selected edition")
        self.occurrence.setKeyboardTracking(False)
        self.occurrence.valueChanged.connect(lambda: self.inspected.emit())
        self.occurs = label("Occurrence")
        self.copy = button("Copy citation", lambda: self.requested.emit("copy"))
        self.copy.setToolTip("Include the exact quote, full URL, save date, offsets and text hash")
        self.read = button("Read offline", lambda: self.requested.emit("read"))
        self.note = button("New note…", lambda: self.requested.emit("note"))
        self.actions = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.actions.addLayout(line(self.occurs, self.occurrence))
        self.actions.addStretch()
        self.buttons = line(self.copy, self.note, self.read)
        self.actions.addLayout(self.buttons)
        box.addLayout(self.actions)
        self.show_row(None, -1)

    def fit(self, available: int | None = None):
        width = min(self.width(), available) if available else self.width()
        vertical = fit_row(self.buttons, width - 7)
        for layout in (self.moves, self.pairs, self.actions):
            fit_row(layout, width - 7)
        if vertical:
            self.actions.setDirection(QBoxLayout.Direction.TopToBottom)

    def show_row(self, chart: RevisionMap | None, row: int) -> None:
        self.chart, self.row = chart, row
        self.place = self.page = None
        self.changes = ()
        self.quote.clear()
        for w in (self.heading, self.summary, self.proof, self.location):
            w.clear()
        self.strip.show_track(None, 0)
        with QSignalBlocker(self.version), QSignalBlocker(self.comparison):
            self.version.clear()
            self.comparison.clear()
            if chart is None or row < 0:
                self.hide()
                return
            track = chart.tracks[row]
            n = len(chart.versions)
            counts = track.counts(n)
            self.strip.show_track(track, n)
            self.heading.setText(description(track))
            self.summary.setText(f"“{single(track.text[:340], 180)}”\n"
                                 f"{len(track.places):,} occurrences across {track.present.bit_count()} of {n} saves"
                                 f"   ·   {track.variations.bit_count()} count changes")
            for i, version in enumerate(chart.versions):
                stamp = version.edition.stamp[:10]
                self.version.addItem(f"v{i + 1}   ·   {stamp}   ·   {counts[i]:,} found")
            for w in ((track.endpoints,) if track.endpoints else ()) + track.turns:
                if w == self.comparison.currentData():
                    continue
                self.comparison.addItem(f"Reversal   ·   v{w.before + 1} → v{w.after + 1}", w)
            self.pair.setVisible(self.comparison.count() > 0)
            steps = {i for i in range(1, n) if track.variations & (1 << i)}
            steps.update(w.after for w in track.turns)
            self.changes = tuple(sorted(steps))
            self.version.setCurrentIndex(track.places[0].version)
        self.show()
        self.compare()
        self.choose_version(self.version.currentIndex())

    def compare(self):
        if not self.chart or not (turn := self.turn()):
            return
        a, b = self.chart.tracks[self.row], self.chart.tracks[turn.witness]

        def relative(i: int):
            pa, pb = a.in_version(i)[0].paragraph, b.in_version(i)[0].paragraph
            return f"v{i + 1}     A ¶{pa}   {'before' if pa < pb else 'after'}   B ¶{pb}"

        self.proof.setText(f"A is the selected paragraph. B is “{single(b.text[:205], 116)}”.\n"
                           f"{relative(turn.before)}     /     {relative(turn.after)}")

    def turn(self) -> Reversal | None:
        return self.comparison.currentData()

    def visit(self, later: bool):
        if turn := self.turn():
            self.version.setCurrentIndex(turn.after if later else turn.before)

    def step(self, direction: int):
        i = self.version.currentIndex()
        if direction < 0:
            targets = [c - 1 for c in self.changes if c <= i]
            if targets:
                self.version.setCurrentIndex(targets[-1])
        else:
            targets = [c for c in self.changes if c > i]
            if targets:
                self.version.setCurrentIndex(targets[0])

    def choose_version(self, i):
        if i < 0 or self.chart is None:
            return
        self.strip.show_version(i)
        count = self.strip.counts[i]
        self.previous.setEnabled(any(c <= i for c in self.changes))
        self.next.setEnabled(any(c > i for c in self.changes))
        with QSignalBlocker(self.occurrence):
            self.occurrence.setRange(1 if count else 0, count)
            self.occurrence.setValue(1 if count else 0)
        self.occurs.setVisible(count > 1)
        self.occurrence.setVisible(count > 1)
        self.occurrence.setSuffix(f" / {count}" if count > 1 else "")
        self.inspected.emit()

    def inspect(self, page: SavedPage, example: bool):
        i = self.version.currentIndex()
        edition = self.chart.versions[i]
        self.page = edition.verify(page)
        stamp = f"v{i + 1}   ·   #{page.id}   ·   {page.timestamp}"
        self.place = None
        self.read.setVisible(not example)
        self.note.setVisible(not example)
        if self.occurrence.value():
            self.place = place = self.chart.locate(page, self.row, i, self.occurrence.value())
            text = self.chart.tracks[self.row].text
            visible = text if len(text) <= 8000 else text[:7900] + "… [preview shortened]"
            spans = context(page.page.text, place.start, place.end, ((visible, True),))
            highlight(self.quote, spans, self.colors.text, self.colors.tint)
            stamp += f"\nParagraph {place.paragraph}   ·   Characters [{place.start}, {place.end})"
            if len(text) > MAX_QUOTE_CHARS:
                stamp += "   ·   Too long for a note"
        else:
            self.quote.setPlainText("This exact paragraph is absent from this saved text. "
                                    "It may have been edited, moved into a longer paragraph or omitted during capture.")
        self.location.setText(stamp)
        self.copy.setEnabled(self.place is not None)
        self.note.setEnabled(bool(self.place and self.place.end - self.place.start <= MAX_QUOTE_CHARS))
        self.fit()
