"""Two explicit, read-only paragraph selections between the same two boundaries."""

from __future__ import annotations

from PyQt6.QtCore import QAbstractListModel, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import QBoxLayout, QHBoxLayout, QListView, QSizePolicy, QVBoxLayout, QWidget

from octobrowse.page_changes import Change
from octobrowse.revision_map import RevisionMap
from octobrowse.section_history import Line, Section
from .reflow import fit_row, fit_scroll
from .revision_detail import combo
from .trail_tools import TrailWindow, highlight, plain, single, wrap
from .widgets import button


class Lines(QAbstractListModel):
    def __init__(self, chart: RevisionMap, parent: QWidget):
        super().__init__(parent)
        self.chart = chart
        self.lines: tuple[Line, ...] = ()

    def replace(self, lines: tuple[Line, ...]):
        self.beginResetModel()
        self.lines = lines
        self.endResetModel()

    def rowCount(self, parent=None):
        return 0 if parent and parent.isValid() else len(self.lines)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and 0 <= index.row() < len(self.lines) and role in (
            Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole,
        ):
            line = self.lines[index.row()]
            return f"¶{line.place.paragraph}    {single(self.chart.tracks[line.row].text[:300], 200)}"
        return None


class Column(QWidget):
    selected = pyqtSignal()

    def __init__(self, name: str, chart: RevisionMap, colors, trace):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.title = wrap("", "ReadingTitle")
        box.addWidget(self.title)
        self.boundary = wrap("")
        box.addWidget(self.boundary)
        self.list = QListView()
        self.list.setUniformItemSizes(True)
        self.list.setAccessibleName(f"{name} paragraphs inside the boundaries")
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setMinimumHeight(90)
        self.list.setStyleSheet(
            f"QListView {{background: {colors.field};color:{colors.text};border:1px solid {colors.line};"
            f"border-radius:6px;}} QListView:focus {{border-color:{colors.accent};}} "
            "QListView::item {padding:7px;}"
            f"QListView::item:selected {{background:{colors.tint};color:{colors.text};}}"
        )
        self.model = Lines(chart, self.list)
        self.list.setModel(self.model)
        self.list.selectionModel().currentChanged.connect(lambda *_: self.selected.emit())
        box.addWidget(self.list, 1)
        self.text = plain(f"{name} selected text")
        self.text.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.text.setMinimumHeight(115)
        box.addWidget(self.text, 1)
        self.info = wrap("")
        box.addWidget(self.info)
        self.visit = button("Trace paragraph →", lambda: trace(self.line()))
        self.visit.setAccessibleName(f"Trace the selected {name.lower()} paragraph in Revision Map")
        self.visit.setToolTip("Show its exact occurrence in Revision Map. This clears the paragraph filter.")
        box.addWidget(self.visit)

    def line(self):
        index = self.list.currentIndex()
        return self.model.lines[index.row()] if index.isValid() else None

    def display(self, name: str, part: Section, version: int, index: int):
        lines = part.editions[version]
        self.title.setText(f"{name}    /    v{version + 1}    ·    Group {part.patterns[version]}")
        a, b = (self.model.chart.tracks[k].places[version].paragraph for k in (part.above, part.below))
        self.boundary.setText(f"Between ¶{a} and ¶{b}    ·    {len(lines):,} inside")
        with QSignalBlocker(self):
            self.model.replace(lines)
            if lines:
                self.list.setCurrentIndex(self.model.index(min(index, len(lines) - 1)))
                self.list.scrollTo(self.list.currentIndex())

    def render(self, spans, colors):
        line = self.line()
        self.visit.setEnabled(line is not None)
        if line:
            place = line.place
            highlight(self.text, spans, colors.text, colors.tint)
            self.info.setText(f"¶{place.paragraph}   ·   Occurrence {line.occurrence}"
                              f"   ·   Characters [{place.start}, {place.end})")
        else:
            self.text.setPlainText("There are no paragraphs between these two boundaries in this save.")
            self.info.clear()


class CompareSection(TrailWindow):
    def __init__(self, parent, section: Section, version: int):
        super().__init__(parent.browser, "Compare section", 1040, 735)
        self.setParent(parent, self.windowFlags())
        self.part = section
        self.chart: RevisionMap = parent.data
        self.route: Line | None = None
        self.content.addWidget(wrap("Between two common paragraphs", "PaletteTitle"))
        self.content.addWidget(wrap(
            "Both boundaries occur once in every save and keep their order. "
            "Groups share the same exact paragraphs in the same order. "
            "Choose a line on each side to compare. A nearby passage may be unrelated."
        ))
        self.upper = wrap(f"From    “{single(self.chart.tracks[section.above].text[:260], 150)}”", "ReadingTitle")
        self.lower = wrap(f"To    “{single(self.chart.tracks[section.below].text[:260], 150)}”", "ReadingTitle")
        self.content.addWidget(self.upper)
        self.content.addWidget(self.lower)
        self.edition = combo("Comparison save and group")
        for i, v in enumerate(self.chart.versions):
            self.edition.addItem(f"v{i + 1}   ·   {v.edition.stamp[:10]}   ·   Group {section.patterns[i]}"
                                 f"   ·   {len(section.editions[i]):,} inside")
        self.previous = button("‹ Different", lambda: self.step(-1))
        self.next = button("Different ›", lambda: self.step(1))
        self.previous.setAccessibleName("Previous save with different paragraphs")
        self.next.setAccessibleName("Next save with different paragraphs")
        self.switch = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.switch.addWidget(self.edition, 1)
        steps = QHBoxLayout()
        steps.addWidget(self.previous)
        steps.addWidget(self.next)
        self.switch.addLayout(steps)
        self.content.addLayout(self.switch)
        self.columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.columns.setSpacing(14)
        self.first = Column("Reference", self.chart, self.colors, self.trace)
        self.second = Column("Comparison", self.chart, self.colors, self.trace)
        for view in (self.first, self.second):
            self.columns.addWidget(view, 1)
            view.selected.connect(self.render)
        self.content.addLayout(self.columns, 1)
        ref = section.reference.place.version
        self.first.display("Reference", section, ref, section.editions[ref].index(section.reference))
        self.edition.setCurrentIndex(section.target(version))
        self.edition.currentIndexChanged.connect(self.change)
        self.change(self.edition.currentIndex())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "second"):
            width = self.width() - 68
            fit_row(self.switch, width)
            fit_row(self.columns, width, minimum=825)
            fit_scroll(self.scroll, self.first, self.second)

    def step(self, direction: int):
        i = self.part.different(self.edition.currentIndex(), direction)
        if i is not None:
            self.edition.setCurrentIndex(i)

    def change(self, i: int):
        self.previous.setEnabled(self.part.different(i, -1) is not None)
        self.next.setEnabled(self.part.different(i, 1) is not None)
        self.second.display("Comparison", self.part, i, self.first.list.currentIndex().row())
        self.render()

    def render(self):
        a, b = self.first.line(), self.second.line()

        def preview(item: Line | None):
            return self.chart.tracks[item.row].text if item else ""

        left, right = preview(a), preview(b)
        if max(len(left), len(right)) > 8000:
            def trim(text):
                return ((text if len(text) <= 8000 else text[:7900] + "… [preview shortened]", False),)

            spans = trim(left), trim(right)
            message = "Long preview shortened. Trace the paragraph to copy its full citation."
        else:
            spans = Change("Selected", left, right).highlights()
            message = ("The two selected texts match exactly." if left == right else
                       "Selected lines only. Highlights show word differences in short, similar texts.")
        self.first.render(spans[0], self.colors)
        self.second.render(spans[1], self.colors)
        self.status.setText(f"{max(self.part.patterns)} groups across {len(self.part.editions)} saves. {message}")

    def trace(self, line: Line | None):
        if line is not None and self.guard():
            self.route = line
            self.accept()
