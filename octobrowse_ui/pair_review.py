"""Inspect order ties in a live map. Opening this dialog never moves either page."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QLineF, QPointF, QRectF, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from octobrowse.landmarks import MAX_MANUAL
from octobrowse.pair_choices import Choice, different_headings, headings, review
from .reflow import fit_row, fit_scroll
from .trail_tools import plain, single, wrap
from .widgets import SearchField, ToolDialog, button, label

if TYPE_CHECKING:
    from .page_map import PageMap

TITLE = "Review pairs"
ROLES = {"tie": "Tied", "every": "Always chosen", "fixed": "Manual", "shorter": "Shorter", "blocked": "Blocked"}
NOTES = {
    "tie": "An equally long alignment omits this match. Choose it to make it a manual pair.",
    "every": "This pair occurs in every longest alignment under your current choices.",
    "fixed": "You set this pair. Use Undo pair in Page Map to reverse your last choice.",
    "blocked": "This would cross or reuse a manual pair. Undo that choice first.",
}


class PairDiagram(QWidget):
    """Ordinal passage positions. The list exposes the same choices to the keyboard."""

    selected = pyqtSignal(int)

    def __init__(self, session):
        super().__init__()
        self.colors = session.browser.colors
        self.lengths = tuple(len(o.blocks) for o in session.outlines)
        self.show_pairs(())
        self.current = None
        self.setAccessibleName("Passage order in A and B")
        self.setToolTip("Each line joins one listed pair. The scale fits the filter. "
                        "Crossing lines cannot both guide scrolling. "
                        "Click near a line to select the pair.")
        self.setFixedHeight(100)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_pairs(self, pairs):
        self.pairs = pairs
        self.bounds = [(0, size - 1) for size in self.lengths]
        for side in range(2):
            indices = {pair[side] for pair in pairs}
            if len(indices) > 1:
                self.bounds[side] = min(indices), max(indices)
        self.update()

    def position(self, side, i):
        first, last = self.bounds[side]
        return 38 + (self.width() - 76) * (i - first + .5) / (last - first + 1)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self.pairs:
            return
        pos = event.position()
        t = max(0, min(1, (pos.y() - 28) / 44))

        def distance(i):
            a, b = self.pairs[i]
            return abs(pos.x() - ((1 - t) * self.position(0, a) + t * self.position(1, b)))

        self.selected.emit(min(range(len(self.pairs)), key=distance))

    def paintEvent(self, event):
        if not self.current:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.colors
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.field))
        p.drawRoundedRect(QRectF(self.rect()), 8, 8)
        x, y = self.current
        p.setPen(QPen(QColor(c.subtle), 1))
        for side, top in enumerate((28, 72)):
            p.drawLine(QLineF(31, top, self.width() - 16, top))
            p.drawText(QRectF(4, top - 12, 22, 24), Qt.AlignmentFlag.AlignCenter, "AB"[side])
        lines, crossed = [], []
        for a, b in self.pairs:
            if (a, b) != self.current:
                target = crossed if (x - a) * (y - b) <= 0 else lines
                target.append(QLineF(self.position(0, a), 28, self.position(1, b), 72))
        for group, pen in ((lines, QPen(QColor(c.line), 1.5)),
                           (crossed, QPen(QColor(c.success), 2.2, Qt.PenStyle.DashLine))):
            if group:
                p.setPen(pen)
                p.drawLines(group)
        p.setPen(QPen(QColor(c.accent), 3))
        p.drawLine(QLineF(self.position(0, x), 28, self.position(1, y), 72))
        p.setBrush(QColor(c.accent))
        p.setPen(QColor(c.text))
        for side, row in enumerate(self.current):
            position = self.position(side, row)
            p.drawEllipse(QPointF(position, 72 if side else 28), 4, 4)
            p.drawText(QRectF(position - 36, 76 if side else 0, 72, 24), Qt.AlignmentFlag.AlignCenter,
                       f"{'AB'[side]} {row + 1}")
        p.end()


class PairReview(ToolDialog):
    def __init__(self, dock: PageMap):
        super().__init__(dock.browser, TITLE, 855, 735)
        self.session = s = dock.session
        self.keys = s.keys
        self.matches = s.matches
        self.action = ""
        self.choice: Choice | None = None
        self.review = review(*s.outlines, s.manual)
        self.choices = self.review.items
        self.context = tuple(headings(o) for o in s.outlines)
        self.changed = different_headings(s.outlines, self.choices)
        self.used = set(s.matches.pairs)
        orders = self.review.orders
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.panel = QWidget()
        self.panel.setObjectName("PairSheet")
        self.panel.setStyleSheet(f"QWidget#PairSheet {{ background: {dock.browser.colors.panel}; }}")
        self.scroll.setWidget(self.panel)
        outer.addWidget(self.scroll)
        box = QVBoxLayout(self.panel)
        box.setContentsMargins(18, 14, 18, 14)
        box.setSpacing(9)
        heading = QHBoxLayout()
        heading.addWidget(label("Pair order", "PaletteTitle"), 1)
        self.count = label("")
        heading.addWidget(self.count)
        box.addLayout(heading)
        amount = f"{orders:,}" if orders < 1_000_000 else "1 million+"
        size = len(self.review.selected.pairs)
        lead = f"{amount} longest alignment{'s' if orders != 1 else ''}   ·   {size} pairs"
        if orders != 1:
            lead += " each"
        if self.changed:
            lead += f"   ·   {len(self.changed)} under different headings"
        self.summary = wrap(lead)
        if orders >= 1_000_000:
            self.summary.setToolTip(f"{orders:,} longest alignments")
        box.addWidget(self.summary)
        self.list = QListWidget()
        self.list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.list.setMinimumHeight(100)
        self.list.setUniformItemSizes(True)
        self.list.setAccessibleName("Possible pairs in page A order")
        self.list.currentRowChanged.connect(self.choose)
        self.query = SearchField(self.list, "Search either passage")
        self.query.setMaxLength(180)
        self.mode = QComboBox()
        self.mode.setAccessibleName("Which pairs to inspect")
        for key, name in {"all": "All candidates", **ROLES, "changed": "Different headings",
                          "used": "In the map", "left": "Outside the map"}.items():
            self.mode.addItem(name, key)
        self.tools = QHBoxLayout()
        self.tools.addWidget(self.query, 1)
        self.tools.addWidget(self.mode)
        box.addLayout(self.tools)
        self.diagram = PairDiagram(s)
        self.diagram.selected.connect(self.list.setCurrentRow)
        box.addWidget(self.diagram)
        box.addWidget(self.list, 3)
        self.note = wrap("")
        box.addWidget(self.note)
        self.quotes = [plain(f"Original map text for page {side}") for side in "AB"]
        self.columns = QHBoxLayout()
        for field in self.quotes:
            field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
            field.setMinimumHeight(72)
            field.setMinimumWidth(80)
            self.columns.addWidget(field)
        box.addLayout(self.columns, 2)
        self.info = wrap("Identical words can describe different things. Changing the pairing can move a linked pane.")
        box.addWidget(self.info)
        self.skip = button("Include ties" if s.skip_ties else "Skip ties", lambda: self.confirm("skip"))
        self.skip.setEnabled(orders > 1 or s.skip_ties)
        self.skip.setToolTip("Skip optional pairs in this map. Your own pairs always stay in place.")
        self.locate = button("Show in map", lambda: self.confirm("show"))
        self.use = button("Set manual pair", lambda: self.confirm("use"), "Primary")
        self.buttons = QHBoxLayout()
        for control in (self.skip, self.locate, self.use, button("Close", self.reject)):
            self.buttons.addWidget(control)
        box.addLayout(self.buttons)
        self.query.textChanged.connect(self.filter)
        self.query.returnPressed.connect(self.list.setFocus)
        self.mode.currentIndexChanged.connect(self.filter)
        s.cleared.connect(self.invalidate)
        s.measured.connect(self.position)
        self.choice = next((c for c in self.choices if c.pair[dock.side] == dock.selection[dock.side]), None)
        self.filter()
        self.query.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "buttons"):
            room = self.width() - self.scroll.verticalScrollBar().sizeHint().width() - 42
            self.diagram.setVisible(self.height() >= 640)
            fit_row(self.tools, room)
            fit_row(self.columns, room, minimum=530)
            fit_row(self.buttons, room)
            fit_scroll(self.scroll, self.panel)

    def valid(self):
        s = self.session
        return bool(s.keys == self.keys and s.matches is self.matches and s.valid())

    def invalidate(self, *_):
        self.action = ""
        self.hide()
        self.reject()
        for quote in self.quotes:
            quote.clear()
        self.query.clear()
        self.list.clear()
        self.diagram.show_pairs(())

    def filter(self, *_):
        s = self.session
        if not self.valid():
            return
        mode = self.mode.currentData()
        query = self.query.text()
        a, b = (set(o.find(query)) for o in s.outlines)
        visible = []
        with QSignalBlocker(self.list):
            self.list.clear()
            current = 0
            for index, choice in enumerate(self.choices):
                i, j = choice.pair
                used = choice.pair in self.used
                if (i not in a and j not in b) or not (
                    mode in ("all", choice.role) or mode == "used" and used or mode == "left" and not used
                    or mode == "changed" and choice.pair in self.changed
                ):
                    continue
                active = "In map" if used else "Outside"
                text = s.outlines[0].blocks[i].text
                line = f"A {i + 1}   ↔   B {j + 1}    ·    {ROLES[choice.role]}    ·    {active}    /    {single(text)}"
                item = QListWidgetItem(line)
                item.setData(Qt.ItemDataRole.UserRole, index)
                if choice == self.choice:
                    current = self.list.count()
                self.list.addItem(item)
                visible.append(choice.pair)
            self.list.setCurrentRow(current if self.list.count() else -1)
        self.diagram.show_pairs(tuple(visible))
        self.count.setText(f"{self.list.count()} of {len(self.choices)}")
        self.choose()

    def choose(self, *_):
        s = self.session
        item = self.list.currentItem()
        c = self.choices[item.data(Qt.ItemDataRole.UserRole)] if item and self.valid() else None
        self.choice = c
        self.diagram.current = c.pair if c else None
        self.diagram.update()
        self.locate.setEnabled(c is not None)
        self.use.setEnabled(bool(c and c.role in ("tie", "every", "shorter") and len(s.manual) < MAX_MANUAL))
        for side, quote in enumerate(self.quotes):
            if c is None:
                quote.clear()
                continue
            i = c.pair[side]
            blocks = s.outlines[side].blocks
            h = self.context[side][i]
            lead = single(blocks[h].text, 110) if h is not None else "No preceding heading"
            quote.setPlainText(f"{'AB'[side]} {i + 1}   ·   {lead}\n\n{blocks[i].text}")
        self.position()

    def position(self, *_):
        c = self.choice
        if not c:
            self.note.setText("No pairs match this filter.")
            return
        note = NOTES.get(c.role, f"Setting this pair costs {c.loss} match{'es' if c.loss != 1 else ''} in total.")
        path = self.session.path
        if path and c.pair in path.anchors:
            status = "Scroll stop"
        elif c.pair in self.used:
            status = "In map, no scroll stop"
        else:
            status = "Outside map"
        if c.pair in self.changed:
            status += "  ·  Different headings"
        self.note.setText(f"{status}    /    {note}")

    def confirm(self, action: str):
        if not self.valid():
            self.invalidate()
            return
        button_for = {"skip": self.skip, "show": self.locate, "use": self.use}
        if button_for[action].isEnabled():
            self.action = action
            self.accept()


def inspect_pairs(dock: PageMap) -> None:
    s = dock.session
    if not s.matches or not s.automatic or dock.pending or not s.valid():
        return
    dialog = PairReview(dock)
    try:
        if not dialog.exec() or not dialog.valid():
            return
        if dialog.action == "skip":
            s.set_pairs(s.manual, skip_ties=not s.skip_ties)
            dock.filter()
        elif dialog.choice:
            pair = dialog.choice.pair
            if dialog.action == "use":
                s.set_pairs((*s.manual, pair))
            dock.reveal(dock.side, pair[dock.side])
        dock.list.setFocus()
    finally:
        dialog.deleteLater()
