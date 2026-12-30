"""Choose individual notes and saved versions. Always preview the full records."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QBoxLayout, QCheckBox, QHBoxLayout, QListWidget, QListWidgetItem, QSplitter, QVBoxLayout, QWidget,
)

from octobrowse.trail_changes import Changes, changes
from octobrowse.trail_pack import Plan, coverage
from octobrowse.trail_transfer import Pair, Prepared
from octobrowse.trails import Trails
from octobrowse.transfer_review import omissions

from .reflow import fit_row
from .trail_tools import plain, single, tooltip, wrap
from .widgets import button, label


def _item(title: str, value: int | str, selected: bool) -> QListWidgetItem:
    item = QListWidgetItem(title)
    item.setToolTip(tooltip(title))
    item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
    item.setData(Qt.ItemDataRole.UserRole, value)
    item.setCheckState(Qt.CheckState.Checked if selected else Qt.CheckState.Unchecked)
    return item


def _checked(view: QListWidget) -> set:
    return {item.data(Qt.ItemDataRole.UserRole) for row in range(view.count())
            if (item := view.item(row)).checkState() == Qt.CheckState.Checked}


def _set(view: QListWidget, chosen: set) -> None:
    with QSignalBlocker(view):
        for i in range(view.count()):
            item = view.item(i)
            active = item.data(Qt.ItemDataRole.UserRole) in chosen
            item.setCheckState(Qt.CheckState.Checked if active else Qt.CheckState.Unchecked)


def _list(name: str) -> QListWidget:
    view = QListWidget()
    view.setAccessibleName(name)
    view.setUniformItemSizes(True)
    view.setStyleSheet(
        "QListWidget::item {padding:3px 5px;}"
        "QListWidget::indicator:unchecked {border:1px solid #848ca5; border-radius:3px;}"
    )
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    view.setMinimumHeight(118)
    return view


class Selection(QWidget):
    changed = pyqtSignal(bool)
    requested = pyqtSignal()
    transitions = pyqtSignal()
    requested_review = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.data: Prepared | None = None
        self._events: Changes | None = None
        self._previous: frozenset[int] | None = None
        self.records: dict[str, dict] = {}
        self.showing: QListWidget | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.total = wrap("", "ReviewTotals")
        layout.addWidget(self.total)
        self.warnings = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.gaps = wrap("")
        self.gaps.setAccessibleName("Changes carried by the current selection")
        self.warnings.addWidget(self.gaps, 1)
        controls = QHBoxLayout()
        self.undo_additions = button("Undo additions", self.undo)
        self.undo_additions.hide()
        controls.addWidget(self.undo_additions)
        self.review = button("Review gaps…", lambda: self.requested_review.emit())
        self.review.setEnabled(False)
        controls.addWidget(self.review)
        self.warnings.addLayout(controls)
        layout.addLayout(self.warnings)
        self.panes = QSplitter()
        self.panes.setChildrenCollapsible(False)
        layout.addWidget(self.panes, 1)
        options = QWidget()
        self.panes.addWidget(options)
        left = QVBoxLayout(options)
        left.setContentsMargins(0, 0, 0, 0)
        cards = QHBoxLayout()
        cards.addWidget(label("Board cards", "ReadingTitle"), 1)
        self.all_cards = button("All cards", lambda: self.select_cards(True))
        self.none = button("Clear", lambda: self.select_cards(False))
        cards.addWidget(self.all_cards)
        cards.addWidget(self.none)
        left.addLayout(cards)
        self.notes = _list("Notes to include")
        self.notes.currentItemChanged.connect(self.show_note)
        self.notes.itemClicked.connect(self.show_note)
        self.notes.itemChanged.connect(self.restrict)
        left.addWidget(self.notes, 1)
        self.copy_tools = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.sources = label("Saved copies", "ReadingTitle")
        self.copy_tools.addWidget(self.sources, 1)
        self.match = button("Match quotes", lambda: self.requested.emit())
        self.match.setToolTip("Select a small set of matches. Corrections and later copies may be omitted.")
        self.keep_changes = button("Keep changes", lambda: self.transitions.emit())
        self.keep_changes.setToolTip("Keep the first and latest copies and both sides of every quote status change.")
        self.latest = button("Latest", self.choose_latest)
        self.all_copies = button("All copies", self.choose_all)
        self.options = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        for first, second in ((self.match, self.keep_changes), (self.latest, self.all_copies)):
            pair = QHBoxLayout()
            pair.addWidget(first)
            pair.addWidget(second)
            self.options.addLayout(pair)
        self.copy_tools.addLayout(self.options)
        left.addLayout(self.copy_tools)
        self.pages = _list("Saved versions to include")
        self.pages.currentItemChanged.connect(self.show_page)
        self.pages.itemClicked.connect(self.show_page)
        self.pages.itemChanged.connect(self.recount)
        left.addWidget(self.pages, 1)
        right = QWidget()
        self.panes.addWidget(right)
        detail = QVBoxLayout(right)
        detail.setContentsMargins(6, 0, 0, 0)
        self.heading = wrap("Select a record to inspect", "ReadingTitle")
        self.record = plain("Complete text and metadata of this record")
        self.record.setStyleSheet("QPlainTextEdit {padding:8px;font-size:14px;}")
        self.record.setMinimumHeight(145)
        detail.addWidget(self.heading)
        detail.addWidget(self.record, 1)
        self.metadata = QCheckBox("Show raw metadata")
        self.metadata.toggled.connect(self.redraw)
        detail.addWidget(self.metadata)
        self.description = wrap(
            "Includes full text, addresses, dates, comments and quote context. Check for private details. "
            "Matching quotes only checks wording in the chosen copies."
        )
        detail.addWidget(self.description)
        self.panes.setSizes([460, 524])

    def fit(self, width: int) -> None:
        fit_row(self.warnings, width, minimum=600)
        button_width = sum(self.options.itemAt(i).minimumSize().width() for i in (0, 1)) + 14
        compact = width < max(795, button_width + 342)
        available = width if compact else width // 2 - 18
        self.options.setDirection(QBoxLayout.Direction.TopToBottom if available < button_width
                                  else QBoxLayout.Direction.LeftToRight)
        self.copy_tools.setDirection(QBoxLayout.Direction.TopToBottom
                                     if available < button_width + self.sources.sizeHint().width() + 10
                                     else QBoxLayout.Direction.LeftToRight)
        self.panes.setOrientation(Qt.Orientation.Vertical if compact else Qt.Orientation.Horizontal)
        self.panes.setMinimumHeight(705 if compact else 401)
        # Update the splitter before the scroll area caches its previous size.
        self.panes.widget(0).layout().activate()
        self.panes.refresh()
        self.layout().activate()
        self.updateGeometry()

    def load(self, data: Prepared, pack: Plan | None) -> None:
        self.data = data
        self.showing = None
        self.records = {n["id"]: n for n in data.notes}
        self.record.clear()
        with QSignalBlocker(self.notes):
            self.notes.clear()
            for i, card in enumerate(data.board.cards, 1):
                note = self.records[card.note_id]
                title = single(note["title"] or note["quote"] or note["body"])
                self.notes.addItem(_item(f"{i}   {card.role}   ·   {title}", card.note_id, True))
        chosen = set(pack.selected) if pack is not None else set(data.scan.related)
        self._versions(chosen)
        if self.notes.count():
            self.notes.setCurrentRow(0)

    def show_note(self, item: QListWidgetItem | None) -> None:
        if item:
            self.showing = self.notes
            note = self.records[item.data(Qt.ItemDataRole.UserRole)]
            self.heading.setText("Note   /   " + single(note["title"] or note["kind"], 52))
            self.record.setPlainText(note_text(note, raw=self.metadata.isChecked()))

    def redraw(self) -> None:
        if self.showing is self.pages:
            self.show_page(self.pages.currentItem())
        elif self.showing is self.notes:
            self.show_note(self.notes.currentItem())

    def show_page(self, item: QListWidgetItem | None) -> None:
        if item and self.data:
            self.showing = self.pages
            copy = self.data.scan.pages[item.data(Qt.ItemDataRole.UserRole)]
            self.heading.setText("Saved copy   /   " + single(copy.page.title or copy.page.method, 48))
            info = asdict(copy.page)
            body = info.pop("text")
            details = (f"\n\nSaved metadata\n{json.dumps(info, indent=2, ensure_ascii=False)}"
                       f"\nSaved at {copy.saved_at}" if self.metadata.isChecked() else "")
            self.record.setPlainText(f"{copy.timestamp}\n{copy.page.url}\n\n{body}{details}")

    def select_cards(self, all_cards: bool) -> None:
        _set(self.notes, set(self.records) if all_cards else set())
        self.restrict()

    def restrict(self) -> None:
        self._versions(_checked(self.pages))
        if self.notes.currentItem():
            self.show_note(self.notes.currentItem())
        else:
            self.heading.setText("Select a record to inspect")
            self.record.clear()

    def _versions(self, chosen: set[int]) -> None:
        if not self.data:
            return
        focus = self.focus()
        self._events = changes(focus)
        with QSignalBlocker(self.pages):
            self.pages.clear()
            latest = set(focus.latest)
            counts = focus.match_counts()
            for idx in focus.related:
                copy = focus.pages[idx]
                located = counts[idx]
                name = single(copy.page.title or copy.page.url, 68)
                marker = "  ·  Latest" if idx in latest else ""
                title = f"{copy.timestamp[:10]}   ·   {located} matched{marker}   /   {name}"
                self.pages.addItem(_item(title, idx, idx in chosen))
        self.recount()

    def focus(self) -> Trails:
        return self.data.focus(_checked(self.notes))

    def recount(self) -> None:
        if not self.data:
            return
        focus = self.focus()
        selected = _checked(self.pages)
        stats = coverage(focus, selected)
        self._previous = None
        self.undo_additions.hide()
        self.review.setEnabled(bool(focus.related))
        if self._events is not None:
            gaps = omissions(focus, self._events, selected)
            self.gaps.setText(gaps.description if focus.related else "No related versions to review.")
        self.total.setText(
            f"{len(_checked(self.notes))} cards    ·    {stats.copies} of {len(focus.related)} copies    ·    "
            f"{stats.characters:,} text characters    ·    {stats.located} of {stats.quotes} quotes located"
            + ("    ·    Partial scan" if focus.partial else "")
        )
        for widget in (self.all_copies, self.latest, self.keep_changes):
            widget.setEnabled(bool(focus.related))
        self.match.setEnabled(any(t.matches for t in focus.tracks))
        self.changed.emit(bool(selected))

    def choose(self, indices) -> None:
        _set(self.pages, set(indices))
        self.recount()

    def intent(self) -> tuple[int, frozenset[str], frozenset[int]]:
        return id(self.data), frozenset(_checked(self.notes)), frozenset(_checked(self.pages))

    def include(self, additions: frozenset[int]) -> None:
        original = self.intent()[2]
        if not additions or additions & original or not additions.issubset(self.focus().related):
            raise ValueError("Choose additional versions for the current board.")
        self.choose(original | additions)
        self._previous = original
        self.undo_additions.show()

    def undo(self) -> None:
        if self._previous is not None:
            self.choose(self._previous)

    def choose_latest(self) -> None:
        self.choose(self.focus().latest)

    def choose_all(self) -> None:
        self.choose(self.focus().related)

    def pair(self) -> Pair:
        return self.data.select(_checked(self.notes), _checked(self.pages))


def note_text(note: dict, *, raw: bool = False) -> str:
    info = {k: v for k, v in note.items() if k not in ("quote", "body")}
    text = (f'{note["title"]}\n{note["url"]}\n\nQuotation\n{note["quote"] or "—"}\n\n'
            f'Comment\n{note["body"] or "—"}')
    if raw:
        return text + "\n\nNote metadata and context\n" + json.dumps(info, ensure_ascii=False, indent=2)
    instant = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=int(note["updated_at"]))
    date = instant.strftime("%Y-%m-%d %H:%M UTC")
    text += f'\n\n{note["kind"].capitalize()}   ·   Updated {date}'
    for i, anchor in enumerate(note.get("anchors", ()), 1):
        text += (f'\n\nSaved context {i}\n{anchor["prefix"]}〔{anchor["exact"]}〕{anchor["suffix"]}')
    return text
