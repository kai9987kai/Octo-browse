"""Native, plain-text widgets for untrusted research material."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QTextCursor
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QScrollArea, QSizePolicy,
    QSplitter, QTextEdit, QVBoxLayout, QWidget,
)

from octobrowse.cortex.budget import MAX_DOCUMENTS, MAX_QUERY
from octobrowse.cortex.features import Row
from octobrowse.cortex.ranking import Order
from octobrowse.cortex.sources import Document, Kind, Passage, SourceType, check_plain, safe_address
from octobrowse.cortex_pair import questions
from octobrowse.readability import MAX_READABLE_TITLE_CHARS
from octobrowse.saved_pages import PageHit, source_key
from ..widgets import ToolDialog, button, label

if TYPE_CHECKING:
    from .lab import ResearchLab


class _PanelLayout(QVBoxLayout):
    def hasHeightForWidth(self) -> bool:
        # A wrapped label makes QScrollArea request the *preferred* height of all
        # the lists, even when they fit the viewport at their minimum size.
        return False


class ScrollPanel(QScrollArea):
    """Wrap one tab, keeping navigation and status reachable with large fonts or narrow docks."""

    def __init__(self, parent: QWidget, contents: QWidget | None = None) -> None:
        super().__init__(parent)
        self.body = QWidget() if contents is None else contents
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setMinimumSize(245, 289)
        surface = QWidget()
        surface.setObjectName("LabSurface")
        frame = _PanelLayout(surface)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.addWidget(self.body)
        self.setWidget(surface)


def fit(widget: QWidget) -> None:
    widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    widget.setMinimumWidth(0)


def local_input() -> QLineEdit:
    field = QLineEdit()
    field.setInputMethodHints(Qt.InputMethodHint.ImhSensitiveData | Qt.InputMethodHint.ImhNoPredictiveText)
    return field


def note(text: str = "", role: str = "Hint") -> QLabel:
    result = label(text, role)
    fit(result)
    result.setWordWrap(True)
    result.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return result


def day(timestamp: float) -> str:
    date = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=int(timestamp))
    return date.strftime("%d %b %Y  %H:%M UTC")


def line(text: str, limit: int = 68) -> str:
    clean = " ".join(text.split())
    return clean if len(clean) <= limit else clean[:limit - 1] + "…"


def clear_list(view: QListWidget, values: list[str], index: int = 0) -> None:
    previous = view.blockSignals(True)
    view.clear()
    view.addItems(values)
    if values:
        view.setCurrentRow(min(max(index, 0), len(values) - 1))
    view.blockSignals(previous)


def list_view(title: str) -> QListWidget:
    view = QListWidget()
    view.setAccessibleName(title)
    view.setTextElideMode(Qt.TextElideMode.ElideRight)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    view.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
    view.setMinimumSize(100, 62)
    return view


def highlighted(widget: QPlainTextEdit, part: Passage, *, context: bool = False) -> None:
    """The source document stays plain text. Qt offsets count UTF-16 units."""
    text = part.source.text if context else part.quote
    widget.setPlainText(text)
    extra = QTextEdit.ExtraSelection()
    cursor = widget.textCursor()
    # Qt stores a CRLF as one paragraph separator. Citation offsets stay in the original string.
    offset = len(text[:part.start].replace("\r\n", "\n").encode("utf-16-le")) // 2 if context else 0
    cursor.setPosition(offset)
    cursor.setPosition(offset + len(part.quote.encode("utf-16-le")) // 2, QTextCursor.MoveMode.KeepAnchor)
    extra.cursor = cursor
    extra.format.setBackground(QColor("#fff0aa"))
    extra.format.setForeground(QColor("#27251d"))
    widget.setExtraSelections([extra])
    cursor.clearSelection()
    cursor.setPosition(offset)
    widget.setTextCursor(cursor)
    widget.centerCursor()


class SavedPicker(ToolDialog):
    """Show metadata only. Do not read any version bodies before confirmation."""

    def __init__(self, lab: ResearchLab) -> None:
        super().__init__(lab, "Choose a saved version", 690, 455)
        self.lab = lab
        saved = lab.browser.saved_pages
        items = saved.version_catalog()
        self.revision = saved.revision_token()
        self.hits: list[PageHit] = []
        self.previous: dict[int, int] = {}
        seen: dict[str, int] = {}
        for item in items:
            key = source_key(item.url)
            if key in seen:
                self.previous[seen[key]] = item.id
            seen[key] = item.id
            try:
                safe_address(item.url)
                check_plain(item.title or item.url, MAX_READABLE_TITLE_CHARS)
            except ValueError:
                continue
            self.hits.append(item)
        self.hidden_count = len(items) - len(self.hits)
        box = QVBoxLayout(self)
        self.filter = local_input()
        self.filter.setPlaceholderText("Filter by saved title or address")
        self.filter.setMaxLength(MAX_QUERY)
        self.filter.setAccessibleName("Filter saved versions")
        box.addWidget(self.filter)
        box.addWidget(note("Latest version first. Use Ctrl or Shift to select several copies. "
                           "Changing the filter resets your selection."))
        self.list = list_view("Saved versions")
        self.list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        box.addWidget(self.list, 1)
        self.status = note()
        box.addWidget(self.status)
        actions = QHBoxLayout()
        self.pair = button("Select previous too", self.select_pair)
        self.pair.setToolTip("Also select the preceding saved version of this address in the current list")
        actions.addWidget(self.pair)
        actions.addStretch()
        actions.addWidget(button("Cancel", self.reject))
        self.choose = button("Add version", self.accept, "Primary")
        actions.addWidget(self.choose)
        box.addLayout(actions)
        self.filter.textChanged.connect(self.refresh)
        self.list.itemSelectionChanged.connect(self.review)
        self.list.itemActivated.connect(self.confirm)
        self.refresh()

    def selected(self) -> list[PageHit]:
        return [self.visible_hits[index] for index in sorted(i.row() for i in self.list.selectedIndexes())]

    def review(self) -> None:
        chosen = self.selected()
        previous = self.previous.get(chosen[0].id) if len(chosen) == 1 else None
        self.pair.setEnabled(previous is not None and any(h.id == previous for h in self.visible_hits))
        keys = {doc.key for doc in self.lab.selection.documents}
        keys.update(f"saved-{item.id}" for item in chosen)
        over = len(keys) > MAX_DOCUMENTS
        self.choose.setEnabled(bool(chosen) and not over)
        self.choose.setText(f"Add {len(chosen)} versions" if len(chosen) > 1 else "Add version")
        if not self.hits and not self.hidden_count:
            self.status.setText("No saved pages yet. Try the offline lesson or add a standard article.")
            return
        text = f"{len(chosen)} of {len(self.visible_hits)} selected. "
        text += (f"Limit exceeded. Keep at most {MAX_DOCUMENTS} sources." if over else
                 "Only selected versions will be read.")
        if self.hidden_count:
            text += f" Hidden by the article filter: {self.hidden_count}."
        self.status.setText(text)

    def select_pair(self) -> None:
        chosen = self.selected()
        if len(chosen) == 1:
            other = self.previous.get(chosen[0].id)
            for i, hit in enumerate(self.visible_hits):
                if hit.id == other:
                    item = self.list.item(i)
                    item.setSelected(True)
                    self.list.scrollToItem(item)
                    return

    def confirm(self) -> None:
        if self.choose.isEnabled():
            self.accept()

    def refresh(self) -> None:
        query = self.filter.text().casefold()
        self.visible_hits = [h for h in self.hits if query in (h.title + "\n" + h.url).casefold()]
        clear_list(self.list, [f"#{h.id}   {line(h.title, 60)}\n{day(h.saved_at)}   ·   {line(h.url, 64)}"
                               for h in self.visible_hits])
        self.review()


class Explore(ScrollPanel):
    def __init__(self, lab: ResearchLab) -> None:
        super().__init__(lab)
        self.lab = lab
        content = QVBoxLayout(self.body)
        content.setContentsMargins(12, 10, 12, 8)
        bar = QHBoxLayout()
        self.query = local_input()
        self.query.setAccessibleName("Research question")
        self.query.setPlaceholderText("Ask about your selected sources")
        self.query.setMaxLength(MAX_QUERY)
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(lab.search)
        self.query.textChanged.connect(lab.changed)
        self.order = QComboBox()
        self.order.setAccessibleName("Passage ranking")
        for method in Order:
            self.order.addItem(method.value, method.value)
        self.order.currentIndexChanged.connect(lab.order_changed)
        self.run = button("Analyze", lab.search, "Primary")
        self.cancel = button("Cancel", lab.cancel)
        self.cancel.setEnabled(False)
        self.lesson = button("Try lesson", lab.lesson)
        bar.addWidget(self.query, 1)
        for action in self.order, self.run, self.cancel, self.lesson:
            bar.addWidget(action)
        content.addLayout(bar)

        split = QSplitter()
        split.setChildrenCollapsible(False)
        content.addWidget(split, 1)
        self.sources = list_view("Selected sources")
        self.hits = list_view("Ranked excerpts")
        self.title = note("Select a page to begin.", "LabTitle")
        self.address = note()
        self.quote = QPlainTextEdit()
        self.quote.setReadOnly(True)
        self.quote.setTabChangesFocus(True)
        self.quote.setAccessibleName("Verbatim source excerpt")
        self.quote.setMinimumSize(100, 48)
        self.quote.setPlaceholderText("An exact quote and source reference will appear here.")
        self.reason = note()
        self.jump = button("Show in source", lab.jump)
        self.clip = button("Save quote…", lab.save_quote)
        self.clip.setToolTip("Review an exact passage before saving it to your current research board")
        self.clip.setEnabled(False)
        self.context = button("Full context", lab.context)
        self.pair = button("Compare…", lambda: lab.compare.begin())
        self.pair.setToolTip("Keep this excerpt as A and select a second passage in Compare")
        self.pair.setEnabled(False)
        self.feedback = button("Rate", lambda: lab.tabs.setCurrentWidget(lab.learning))
        self.feedback.setToolTip("Review this suggestion and optionally give explicit feedback")
        self.feedback.setEnabled(False)
        self.context.setCheckable(True)
        self.jump.setEnabled(False)
        self.context.setEnabled(False)
        self.source_count = label("Selected sources", "LabGroup")
        self.hit_count = label("Passages", "LabGroup")
        self.rankings = button("Compare rankings…", lab.compare_rankings)
        self.rankings.setToolTip("See what moved without resetting comments or inspections")
        self.rankings.setEnabled(False)
        self.add_live = button("This page", lab.capture)
        self.add_live.setToolTip("Read the current standard article once")
        self.add_saved = button("Saved copy", lab.choose_saved)
        self.remove = button("Remove", lab.remove)
        self.label = QComboBox()
        self.label.setAccessibleName("Source type, assigned by you")
        self.label.setToolTip("Optional source label. The Lab does not rate publishers.")
        for item in SourceType:
            self.label.addItem(item.value)
        self.label.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.label.setMinimumContentsLength(6)
        self.label.activated.connect(lab.assign_label)
        self.label.setEnabled(False)
        self.remove.setEnabled(False)
        self.sources.currentRowChanged.connect(self.select_source)
        self.hits.currentRowChanged.connect(lab.selected)
        self.hits.itemActivated.connect(lab.jump)
        self.sources.itemActivated.connect(lab.preview_source)

        source, ranking, reading = QWidget(), QWidget(), QWidget()
        split.addWidget(source)
        split.addWidget(ranking)
        split.addWidget(reading)
        left, mid, right = QVBoxLayout(source), QVBoxLayout(ranking), QVBoxLayout(reading)
        for box in left, mid, right:
            box.setContentsMargins(4, 0, 4, 0)
            box.setSpacing(5)
        left.addWidget(self.source_count)
        add = QHBoxLayout()
        add.addWidget(self.add_live)
        add.addWidget(self.add_saved)
        left.addLayout(add)
        left.addWidget(self.sources, 1)
        edit = QHBoxLayout()
        edit.addWidget(self.label, 1)
        edit.addWidget(self.remove)
        left.addLayout(edit)
        heading = QHBoxLayout()
        heading.addWidget(self.hit_count, 1)
        heading.addWidget(self.rankings)
        mid.addLayout(heading)
        mid.addWidget(self.hits, 1)
        self.check_parts = button("Review two questions…", lab.review_questions)
        self.check_parts.setToolTip("Preview each part in Next evidence. No new search until you confirm.")
        self.check_parts.hide()
        mid.addWidget(self.check_parts)
        title = QHBoxLayout()
        title.addWidget(self.title, 1)
        title.addWidget(self.clip)
        right.addLayout(title)
        right.addWidget(self.address)
        right.addWidget(self.quote, 1)
        right.addWidget(self.reason)
        self.actions = QHBoxLayout()
        self.actions.addWidget(self.jump)
        self.actions.addWidget(self.context)
        self.actions.addWidget(self.pair)
        self.actions.addWidget(self.feedback)
        self.actions.addStretch()
        right.addLayout(self.actions)
        split.setSizes([248, 335, 542])

    def sync(self, index: int = 0) -> None:
        documents = self.lab.selection.documents
        self.source_count.setText(f"Sources   {len(documents)} / {MAX_DOCUMENTS}")
        names = [f"{i}.  {line(d.title, 42)}\n{d.revision}   ·   {len(d.text):,} characters"
                 for i, d in enumerate(documents, 1)]
        clear_list(self.sources, names, index)
        self.select_source()
        self.lesson.setEnabled(not documents or all(d.kind == Kind.EXAMPLE for d in documents))
        if not self.lab.result:
            self.display(None)

    def source(self) -> Document | None:
        index = self.sources.currentRow()
        documents = self.lab.selection.documents
        return documents[index] if 0 <= index < len(documents) else None

    def select_source(self) -> None:
        doc = self.source()
        self.remove.setEnabled(doc is not None)
        self.label.setEnabled(doc is not None and doc.kind != Kind.EXAMPLE)
        for index, item in enumerate(SourceType):
            text = item.value.partition(" (")[0] if doc and doc.kind == Kind.EXAMPLE else item.value
            self.label.setItemText(index, text)
        self.label.setCurrentIndex(list(SourceType).index(doc.label if doc else SourceType.UNKNOWN))

    def show_rows(self, rows: tuple[Row, ...]) -> None:
        self.rankings.setEnabled(bool(rows) and not self.cancel.isEnabled() and self.lab.rankings is None)
        self.check_parts.hide()
        if rows and self.lab.result is not None:
            try:
                questions(self.lab.result.request.query)
            except ValueError:
                pass
            else:
                self.check_parts.show()
        self.hit_count.setText(f"Passages   {len(rows)}" if rows else "Passages")
        names = [f"{i:02d}   {line(row.part.source.title, 36)}\n{line(row.part.quote)}"
                 for i, row in enumerate(rows, 1)]
        clear_list(self.hits, names)
        self.lab.selected()

    def display(self, row: Row | None) -> None:
        self.jump.setEnabled(bool(row))
        self.clip.setEnabled(bool(row and row.part.source.kind in (Kind.SAVED, Kind.LIVE)))
        self.context.setEnabled(bool(row))
        self.pair.setEnabled(bool(row and self.lab.result and len(self.lab.result.ranked) > 1))
        self.feedback.setEnabled(bool(row))
        self.jump.setText("Read article" if row and row.part.source.kind == Kind.EXAMPLE else "Show in source")
        if not row:
            self.context.setChecked(False)
            self.title.setText("Select a page to begin." if not self.lab.selection.documents else "Ask a question.")
            self.address.clear()
            self.reason.clear()
            self.quote.clear()
            self.quote.setExtraSelections([])
            return
        part = row.part
        source = part.source
        self.title.setText(line(source.title, 58))
        self.address.setText(f"{line(source.url, 64)}\n{source.revision}   ·   [{part.start}, {part.end})   ·   "
                             f"{source.fingerprint[:12]}")
        result = self.lab.result
        self.reason.setText(result.explanation(row) if result else row.reason)
        highlighted(self.quote, part, context=self.context.isChecked())
