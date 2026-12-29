"""Candidate links, exact quotations and a source timeline. No page actions from text."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QPlainTextEdit, QStackedWidget, QVBoxLayout, QWidget,
)

from octobrowse.cortex.budget import MAX_QUERY
from octobrowse.cortex.evidence import Edge, Layer, Relation
from octobrowse.cortex.sources import Document, Kind, Passage, check_plain
from ..widgets import button, label
from .pairing import PairPicker, mark_words
from .views import ScrollPanel, clear_list, day, line, list_view, local_input, note

if TYPE_CHECKING:
    from .lab import ResearchLab

PAGE = 40
MAX_ANNOTATIONS = 64
MANUAL = 5


def source_info(doc: Document) -> str:
    time = day(doc.dated) if doc.dated is not None else "Unknown"
    meaning = "Saved" if doc.kind == Kind.SAVED else "Dated"
    return (f"{doc.title}\n{doc.url}\n{doc.revision}   ·   {doc.label.value}\n{meaning}   {time}\n"
            f"Captured   {day(doc.captured)}\nSHA-256   {doc.fingerprint}\n"
            f"{len(doc.text):,} captured characters" + ("   ·   limited capture" if doc.clipped else ""))


def reading(name: str) -> QPlainTextEdit:
    view = QPlainTextEdit()
    view.setReadOnly(True)
    view.setAccessibleName(name)
    view.setMinimumSize(80, 46)
    view.setTabChangesFocus(True)
    return view


class Citation(QWidget):
    def __init__(self, lab: ResearchLab, side: str) -> None:
        super().__init__(lab)
        self.lab = lab
        self.part: Passage | None = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        top = QHBoxLayout()
        top.addWidget(label(f"{side}    /    OBSERVED TEXT", "LabGroup"))
        top.addStretch()
        self.open = button("Explore", self.reveal)
        self.open.setAccessibleName(f"Open quotation {side} in Explore")
        top.addWidget(self.open)
        box.addLayout(top)
        self.title = note("", "LabTitle")
        self.address = note()
        self.quote = reading(f"Observed quotation {side}")
        self.quote.setPlaceholderText("Select a link to compare the original wording.")
        box.addWidget(self.title)
        box.addWidget(self.quote, 1)
        box.addWidget(self.address)
        self.present(None)

    def present(self, part: Passage | None) -> None:
        self.part = part
        self.open.setEnabled(bool(part))
        if part is None:
            self.title.clear()
            self.address.clear()
            self.quote.clear()
            return
        doc = part.source
        self.title.setText(line(doc.title, 42))
        self.address.setText(f"{line(doc.url, 44)}\n{doc.revision}  ·  [{part.start}, {part.end})  ·  "
                             f"{doc.fingerprint[:12]}")
        self.quote.setPlainText(part.quote)

    def reveal(self) -> None:
        if self.part:
            self.lab.focus_row(self.part)


class ComparePanel(ScrollPanel):
    def __init__(self, lab: ResearchLab) -> None:
        super().__init__(lab)
        self.lab = lab
        self.edges: tuple[Edge, ...] = ()
        self.page = 0
        self.notes: dict[tuple[str, str, str], str] = {}
        layout = QHBoxLayout(self.body)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(14)
        left = QVBoxLayout()
        self.kind = QComboBox()
        self.kind.setAccessibleName("Relationship or source timeline")
        self.kind.addItems(["All passage links", "Candidate differences", "Repeated reporting",
                            "Shared terms", "Source timeline", "Choose two passages"])
        self.kind.currentIndexChanged.connect(self.filter)
        left.addWidget(self.kind)
        self.selector = QStackedWidget()
        left.addWidget(self.selector, 1)
        linked = QWidget()
        links = QVBoxLayout(linked)
        links.setContentsMargins(0, 0, 0, 0)
        self.items = list_view("Links between selected sources")
        self.items.currentRowChanged.connect(self.display)
        links.addWidget(self.items, 1)
        nav = QHBoxLayout()
        self.prev = button("Previous", lambda: self.turn(-1))
        self.more = button("More", lambda: self.turn(1))
        self.total = note()
        nav.addWidget(self.prev)
        nav.addWidget(self.total, 1)
        nav.addWidget(self.more)
        links.addLayout(nav)
        self.selector.addWidget(linked)
        self.manual = PairPicker(self)
        self.selector.addWidget(self.manual)
        layout.addLayout(left, 3)

        self.details = QStackedWidget()
        self.details.setMinimumWidth(0)
        self.compare = QWidget()
        box = QVBoxLayout(self.compare)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(5)
        top = QHBoxLayout()
        self.hint = note()
        self.split = button("Compare live panes", self.live_compare)
        self.split.setToolTip("Pair two selected, awake tabs and open the browser’s existing text comparison")
        self.words = QCheckBox("Unshared words")
        self.words.setToolTip("Highlight words present on only one side, ignoring case. This does not compare meaning.")
        self.words.toggled.connect(self.highlight)
        top.addWidget(self.hint, 1)
        top.addWidget(self.words)
        top.addWidget(self.split)
        box.addLayout(top)
        center = QHBoxLayout()
        self.a = Citation(lab, "A")
        self.b = Citation(lab, "B")
        center.addWidget(self.a, 1)
        center.addWidget(self.b, 1)
        box.addLayout(center, 1)
        local = QHBoxLayout()
        self.layer = QComboBox()
        self.layer.addItems([layer.value for layer in Layer if layer != Layer.QUOTE])
        self.layer.setAccessibleName("Type of personal comment")
        self.layer.currentIndexChanged.connect(self.show_note)
        self.entry = local_input()
        self.entry.setAccessibleName("Session-only comment for this passage pair")
        self.entry.setMaxLength(MAX_QUERY)
        self.entry.setClearButtonEnabled(True)
        self.entry.setPlaceholderText("Session only. Cleared on a new analysis.")
        self.entry.returnPressed.connect(self.annotate)
        self.add_note = button("Keep here", self.annotate)
        self.add_note.setToolTip("Keep with this pair until the analysis changes. Save an empty comment to remove it.")
        local.addWidget(self.layer)
        local.addWidget(self.entry, 1)
        local.addWidget(self.add_note)
        box.addLayout(local)
        self.details.addWidget(self.compare)
        self.timeline = reading("Selected source, version, time and full content fingerprint")
        self.details.addWidget(self.timeline)
        layout.addWidget(self.details, 7)
        self.refresh()

    def refresh(self) -> None:
        self.notes.clear()
        self.timeline.clear()
        self.manual.reset()
        self.words.setChecked(False)
        self.filter()

    def begin(self) -> None:
        lab = self.lab
        if not lab.result or not (row := lab.current()) or not lab.check_saved():
            return
        self._pair(row.part)

    def review_group(self, inspected: Passage, other: Passage) -> None:
        lab = self.lab
        if (not lab.result or not lab.check_saved() or inspected.identifier == other.identifier
                or not lab.selection.resolves(inspected) or not lab.selection.resolves(other)):
            return
        if (key := self.key()) and self.entry.text().strip() != self.notes.get(key, ""):
            lab.tabs.setCurrentWidget(self)
            self.entry.setFocus()
            lab.status.setText("Keep or clear your current comment before comparing a grouped match.")
            return
        self._pair(inspected, other)

    def _pair(self, first: Passage, second: Passage | None = None) -> None:
        lab = self.lab
        self.manual.reset(first)
        self.manual.b = second
        if self.kind.currentIndex() == MANUAL:
            self.manual.rebuild()
        else:
            self.kind.setCurrentIndex(MANUAL)
        lab.tabs.setCurrentWidget(self)
        # Some Qt styles preselect the first row when a list gains focus.
        self.manual.filter.setFocus()

    def filter(self) -> None:
        self.page = 0
        mode = self.kind.currentIndex()
        self.details.setCurrentIndex(int(mode == 4))
        self.selector.setCurrentIndex(int(mode == MANUAL))
        self.edges = ()
        if mode == MANUAL:
            clear_list(self.items, [])
            if not self.manual.a and (row := self.lab.current()):
                self.manual.reset(row.part)
            self.manual.rebuild()
            return
        if self.lab.result:
            wanted = (tuple(Relation), (Relation.DIFFERENCE,), (Relation.DUPLICATE, Relation.NEAR),
                      (Relation.SHARED,), ())[mode]
            self.edges = tuple(e for e in self.lab.result.graph.visible() if e.relation in wanted)
        self.render()

    def turn(self, delta: int) -> None:
        self.page = min(max(0, self.page + delta), max(0, (len(self.edges) - 1) // PAGE))
        self.render()

    def render(self) -> None:
        labels = []
        visible = self.edges[self.page * PAGE:(self.page + 1) * PAGE]
        if self.lab.result:
            graph = self.lab.result.graph
            if self.kind.currentIndex() == 4:
                for doc in graph.timeline:
                    stamp = day(doc.dated if doc.dated is not None else doc.captured)
                    labels.append(f"{line(doc.title, 36)}\n{doc.revision}   ·   {stamp}")
            else:
                for edge in visible:
                    a, b = graph.pair(edge)
                    detail = f"   ·   {line(a.quote, 28)}" if edge.relation != Relation.DIFFERENCE else ""
                    labels.append(f"{edge.title}{detail}\n{line(a.source.title, 22)}  /  {line(b.source.title, 22)}")
        clear_list(self.items, labels)
        self.prev.setEnabled(self.page > 0)
        self.more.setEnabled(len(self.edges) > (self.page + 1) * PAGE)
        term = "link" if len(self.edges) == 1 else "links"
        self.total.setText(str(len(labels)) if self.kind.currentIndex() == 4 else f"{len(self.edges)} {term}")
        self.display()

    def display(self) -> None:
        lab = self.lab
        result = lab.result
        index = self.items.currentRow()
        start = self.page * PAGE + index
        self.timeline.clear()
        a = b = None
        manual = self.kind.currentIndex() == MANUAL
        if not result:
            hint = "Analyze articles in Explore to compare their wording."
        elif manual:
            a, b = self.manual.a, self.manual.b
            side = "A" if self.manual.left.isChecked() else "B"
            if a and b:
                origin = "Same source." if a.source.key == b.source.key else "No automated finding."
                hint = f"Your pairing   ·   {origin} Choose another passage for {side} on the left."
            else:
                hint = f"Your pairing   ·   Select a passage for {side} on the left. No link is required."
        elif 0 <= index and start < len(self.edges):
            edge = self.edges[start]
            a, b = result.graph.pair(edge)
            hint = edge.hint + (f" Shared terms include {', '.join(edge.anchors[:3])}." if edge.anchors else "")
        else:
            if self.kind.currentIndex() == 4 and 0 <= index < len(result.graph.timeline):
                self.timeline.setPlainText(source_info(result.graph.timeline[index]))
            hint = "No matching links. Try Choose two passages. Absence of a flag cannot show agreement."
        for card, name in ((self.a, "A"), (self.b, "B")):
            card.quote.setPlaceholderText(f"Choose passage {name} on the left." if manual else
                                          "Select a link to compare the original wording.")
        for widget in (self.words, self.layer, self.entry, self.add_note):
            widget.setEnabled(bool(a and b))
        self.a.present(a)
        self.b.present(b)
        self.hint.setText(hint)
        self.highlight()
        self.split.setEnabled(bool(a and b and a.source.key != b.source.key
                                   and a.source.kind == b.source.kind == Kind.LIVE))
        self.show_note()

    def highlight(self) -> None:
        mark_words(self.a.quote, self.b.quote, bool(self.words.isChecked() and self.a.part and self.b.part))

    def key(self) -> tuple[str, str, str] | None:
        if self.a.part and self.b.part:
            return self.a.part.identifier, self.b.part.identifier, self.layer.currentText()
        return None

    def show_note(self) -> None:
        key = self.key()
        self.entry.setText(self.notes.get(key, "") if key else "")

    def annotate(self) -> None:
        if not self.lab.enabled or not self.lab.standard() or not (key := self.key()):
            return
        text = self.entry.text().strip()
        if not text:
            self.notes.pop(key, None)
            self.lab.status.setText("Comment removed from this analysis.")
            return
        if key not in self.notes and len(self.notes) >= MAX_ANNOTATIONS:
            self.lab.status.setText("Comment limit reached. Remove another comment first.")
            return
        try:
            check_plain(text, MAX_QUERY)
        except ValueError:
            self.show_note()
            self.lab.status.setText("Use a brief, non-sensitive comment.")
            return
        self.notes[key] = text
        self.lab.status.setText("Kept with this pair only. Comments clear when the analysis changes.")

    def live_compare(self) -> None:
        lab, a, b = self.lab, self.a.part, self.b.part
        if not a or not b or a.source.key == b.source.key or not lab.standard() or not lab.enabled:
            return
        serial = lab.serial
        original_view = lab.browser.current_browser()

        def proceed(ok: bool) -> None:
            if (not ok or not lab.standard() or serial != lab.serial or not lab.enabled
                    or self.a.part != a or self.b.part != b or lab.tabs.currentWidget() is not self
                    or lab.browser.current_browser() is not original_view):
                return
            one = lab.captures.links.get(a.source.key)
            two = lab.captures.links.get(b.source.key)
            if not one or not two or not one.valid(lab.browser) or not two.valid(lab.browser):
                return
            tabs = lab.browser.tabs
            first, second = one.live.view, two.live.view
            if tabs.partner(first) is second and not tabs.page_fullscreen:
                tabs.setCurrentWidget(first)
            elif not tabs.split(first, second):
                lab.status.setText("Leave fullscreen or end the existing pair first. Both tabs are unchanged.")
                return
            lab.browser.compare_panes()

        # Return to WebEngine before opening a dialog that reads both renderer processes.
        lab.captures.check_all(lambda ok: QTimer.singleShot(0, lambda: proceed(ok)))
