"""Walk the complete local history of every quotation on one board."""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, Qt, QTimer
from PyQt6.QtGui import QTextCharFormat
from PyQt6.QtWidgets import QBoxLayout, QComboBox, QHBoxLayout, QLineEdit, QSplitter, QVBoxLayout, QWidget

from octobrowse.page_changes import Change
from octobrowse.saved_pages import SavedPage, SavedPages
from octobrowse.trail_changes import Changes, changes
from octobrowse.trail_lesson import TITLE, lesson
from octobrowse.trail_pack import Plan, plan
from octobrowse.trail_transfer import Prepared, prepare
from octobrowse.trail_wording import Wording, possible_edit
from octobrowse.trails import CATEGORIES, related_pages

from .backups import ArchiveJob
from .trail_rows import TrailList
from .trail_tools import TrailWindow, context, highlight, plain, single, snapshot, standard, wrap
from .widgets import button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse


class TrailDialog(TrailWindow):
    def __init__(self, browser: OctoBrowse, *, example: bool = False, note_id: str = "") -> None:
        super().__init__(browser, "Evidence Trails")
        self.data: Prepared | None = None
        self.pack: Plan | None = None
        self.events: Changes | None = None
        self.requested = note_id
        self.example = example
        self.route: SavedPage | str | None = None
        self._reading: ArchiveJob | None = None
        self._waiting = False
        self._serial = 0
        self._finish: int | None = None
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self._detail)
        self.head = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.title = label("Evidence Trails", "PaletteTitle")
        self.head.addWidget(self.title)
        self.board = QComboBox()
        self.board.setAccessibleName("Board or offline example")
        self.board.setMinimumContentsLength(7)
        self.board.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.head.addWidget(self.board, 2)
        self.refresh = button("Refresh", self.reload)
        self.transfer = button("Transfer board…", self.export, "Primary")
        self.transfer.setEnabled(False)
        moves = QHBoxLayout()
        moves.addWidget(self.refresh)
        moves.addWidget(self.transfer)
        self.head.addLayout(moves)
        self.content.addLayout(self.head)
        self.summary = wrap("Reading the selected board…", "ReviewTotals")
        self.content.addWidget(self.summary)
        self.panes = QSplitter()
        self.panes.setChildrenCollapsible(False)
        self.content.addWidget(self.panes, 1)
        left = QWidget()
        self.panes.addWidget(left)
        listing = QVBoxLayout(left)
        listing.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("SearchField")
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Find a card or quote")
        self.search.setAccessibleName("Search card titles, quotes and sources")
        self.search.setMaxLength(220)
        self.search.setMinimumWidth(90)
        self.filter = QComboBox()
        self.filter.setAccessibleName("Filter quotation history")
        self.filter.addItem("All cards", "")
        self.filter.addItem("Needs review", "review")
        for key, title in CATEGORIES.items():
            self.filter.addItem(title, key)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.filter)
        listing.addLayout(tools)
        self.cards = TrailList(self.colors)
        listing.addWidget(self.cards, 1)
        self.legend = wrap("Last 8 copies   ·   Green for a match, red for missing, purple for repeated text.")
        listing.addWidget(self.legend)
        right = QWidget()
        self.panes.addWidget(right)
        detail = QVBoxLayout(right)
        detail.setContentsMargins(6, 0, 0, 0)
        self.heading = wrap("", "ReadingTitle")
        detail.addWidget(self.heading)
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setAccessibleName("Original source address")
        source = QHBoxLayout()
        source.addWidget(self.address, 1)
        self.timeline = button("Phrase Timeline…", self.trace_phrase)
        self.timeline.setToolTip("Check a selection in the quote, or the whole quote, across saved versions.")
        source.addWidget(self.timeline)
        detail.addLayout(source)
        self.quote = plain("Original research quotation")
        self.quote.setStyleSheet(
            f"QPlainTextEdit {{font-size:15px; padding:6px; border-left:3px solid {self.colors.accent};}}"
        )
        self.quote.setMaximumHeight(100)
        self.quote.setMinimumHeight(56)
        detail.addWidget(self.quote, 1)
        self.version_tools = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.version_title = wrap("Saved versions")
        self.version_tools.addWidget(self.version_title, 1)
        self.trail_buttons = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.compare = button("Changes…", self.review_changes)
        self.compare.setToolTip("Compare saved copies on either side of a change in any quotation on this board.")
        self.compare.setEnabled(False)
        self.trail_buttons.addWidget(self.compare)
        self.last_match = button("Last match", self.go_to_match)
        self.newest = button("Current", lambda: self.versions.select(len(self.versions.rows.indices) - 1))
        actions = QHBoxLayout()
        actions.addWidget(self.last_match)
        actions.addWidget(self.newest)
        self.trail_buttons.addLayout(actions)
        self.version_tools.addLayout(self.trail_buttons)
        detail.addLayout(self.version_tools)
        self.versions = TrailList(self.colors, versions=True)
        detail.addWidget(self.versions)
        self.observation = wrap("", "ReviewTotals")
        detail.addWidget(self.observation)
        self.excerpt = plain("Text of the selected saved version")
        self.excerpt.setStyleSheet("QPlainTextEdit {font-size:15px; padding:6px;}")
        self.excerpt.setMinimumHeight(92)
        detail.addWidget(self.excerpt, 3)
        self.show_card = button("Show card", self.reveal)
        self.jump = button("Open saved copy", self.open_copy)
        self.bar.insertWidget(1, self.show_card)
        self.bar.insertWidget(2, self.jump)
        self.panes.setStretchFactor(1, 1)
        self.panes.setSizes([365, 665])
        self.search.textChanged.connect(self.populate)
        self.search.returnPressed.connect(self.cards.setFocus)
        self.filter.currentIndexChanged.connect(self.populate)
        self.board.currentIndexChanged.connect(self.reload)
        self.cards.selectionModel().currentChanged.connect(self.pick)
        self.versions.selectionModel().currentChanged.connect(self.schedule)
        shortcut(self, "Ctrl+F", self.search.setFocus)
        self._empty()
        boards = browser.settings.boards
        self._boards(example or not any(b.cards for b in boards.boards), boards.selected)
        QTimer.singleShot(0, self.reload)

    def _boards(self, example: bool, selected: int) -> None:
        library = self.browser.settings.boards
        with QSignalBlocker(self.board):
            self.board.clear()
            for i, board in enumerate(library.boards):
                self.board.addItem(board.name, i)
            self.board.addItem("Example  ·  " + TITLE, -1)
            index = selected if 0 <= selected < len(library.boards) else library.selected
            if example:
                index = self.board.count() - 1
            self.board.setCurrentIndex(index)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "panes"):
            compact = self.width() < 790 or self.width() < self.title.sizeHint().width() + 615
            orientation = Qt.Orientation.Vertical if compact else Qt.Orientation.Horizontal
            if orientation != self.panes.orientation():
                self.panes.setOrientation(orientation)
                self.panes.setSizes([192, 490] if compact else [365, 665])
            self.title.setVisible(not compact)
            self.legend.setVisible(not compact)
            self.head.setDirection(QBoxLayout.Direction.TopToBottom if self.width() < 540
                                   else QBoxLayout.Direction.LeftToRight)
            self.version_tools.setDirection(QBoxLayout.Direction.TopToBottom if self.width() < 645
                                            else QBoxLayout.Direction.LeftToRight)
            self.trail_buttons.setDirection(QBoxLayout.Direction.TopToBottom if self.width() < 555
                                            else QBoxLayout.Direction.LeftToRight)
            self.panes.setMinimumHeight(680 if compact else 440)

    def _empty(self) -> None:
        self._serial += 1
        self.delay.stop()
        self._waiting = False
        if self._reading:
            self._reading.requestInterruption()
        self.heading.setText("Choose a quotation")
        self.versions.rows.replace(None, ())
        self.address.clear()
        self.quote.clear()
        self.excerpt.clear()
        self.observation.setText("Select a card to see when the wording was present.")
        self.version_title.setText("Saved versions")
        for control in (self.last_match, self.newest, self.jump, self.show_card, self.timeline):
            control.setEnabled(False)

    def reload(self) -> None:
        if self.job or not self.guard():
            return
        index = self.board.currentData()
        self.example = index == -1
        self._boards(self.example, index)
        index = self.board.currentData()
        self.example = index == -1
        self.data = self.pack = self.events = None
        self.compare.setEnabled(False)
        self._empty()
        self.cards.rows.replace(None, ())
        self.transfer.setEnabled(False)
        self.summary.setText("Checking saved text in version order…")
        example = self.example
        if example:
            library, pages = lesson()
            selected = library.boards.current
            path = None
        else:
            library = snapshot(self.browser)
            selected = library.boards.boards[index]
            path = self.browser.saved_pages.path
            pages = None
            if path == ":memory:":
                pages = related_pages(self.browser.saved_pages, selected, library.notes)

        def load(check):
            copies = pages
            if copies is None:
                with SavedPages(path) as store:
                    copies = related_pages(store, selected, library.notes, check)
            data = prepare(selected, library, copies, check)
            return data, plan(data.scan, check=check), changes(data.scan, check=check)

        self.work("Reading only saved sources on this board…", load, self.loaded)

    def loaded(self, result: tuple[Prepared, Plan, Changes]) -> None:
        self.data, self.pack, self.events = result
        self.compare.setEnabled(bool(self.events.pairs))
        self.compare.setText(f"Changes ({self.events.count()})…" if self.events.pairs else "No changes seen")
        t = self.data.scan
        count = sum(bool(row.item.quote) for row in t.tracks)
        found = sum(bool(row.matches) for row in t.tracks)
        earlier = sum(row.category == "earlier" for row in t.tracks)
        returned = sum(row.category == "returned" for row in t.tracks)
        prefix = "Example    /    " if self.example else ""
        compact = len(self.pack.selected)
        self.summary.setText(
            f"{prefix}{found} of {count} quotes located    ·    {earlier} last matched earlier    ·    "
            f"{returned} returned    ·    {len(t.pages)} saved copies"
            + (f"    ·    {compact} cover the matches" if compact and compact < len(t.pages) else "")
            + ("    ·    Partial scan" if t.partial else "")
        )
        self.transfer.setEnabled(bool(t.pages))
        self.populate()

    def populate(self) -> None:
        if not self.data:
            return
        scan = self.data.scan
        key = self.filter.currentData()
        query = self.search.text().strip().casefold()
        rows = []
        target = 0
        for i, row in enumerate(scan.tracks):
            item = row.item
            if key == "review":
                if row.category in ("current", "returned"):
                    continue
            elif key and key != row.category:
                continue
            if query and not any(query in field.casefold() for field in (item.title, item.quote, item.url, item.role)):
                continue
            if self.requested and self.requested == item.note_id:
                target = len(rows)
                self.requested = ""
            rows.append(i)
        self._empty()
        self.cards.rows.replace(scan, tuple(rows))
        if rows:
            self.cards.select(target)
        elif scan.tracks:
            self.heading.setText("No matching cards")
            self.observation.setText("Clear the search or choose All cards.")
            self.status.setText("No cards match these filters.")
        else:
            self.heading.setText("No cards on this board")
            self.observation.setText("Save a highlight to your board or choose the example from the board list.")
            self.status.setText("Ctrl+Alt+H adds a selected passage from a standard web page.")

    def pick(self) -> None:
        self._empty()
        row = self.cards.position()
        if row is None or not self.data:
            return
        track = self.data.scan.tracks[row]
        item = track.item
        self.heading.setText(f"{single(item.title, 76)}    ·    {item.role}")
        self.address.setText(item.url)
        self.address.setCursorPosition(0)
        self.quote.setPlainText(item.quote or "This card has no quotation.")
        self.show_card.setEnabled(not self.example)
        self.last_match.setEnabled(bool(track.matches))
        self.newest.setEnabled(bool(track.positions))
        self.timeline.setEnabled(bool(track.positions))
        self.versions.rows.replace(self.data.scan, track.positions, track)
        self.version_title.setText("1 saved version" if len(track.positions) == 1 else
                                   f"{len(track.positions)} saved versions")
        if track.positions:
            self.versions.select(len(track.positions) - 1)
        else:
            self.observation.setText(CATEGORIES[track.category])
            self.status.setText("Only text from saved copies is checked. No page is fetched.")

    def trace_phrase(self) -> None:
        row, pos = self.cards.position(), self.versions.position()
        if row is None or pos is None or not self.data or not self.guard():
            return
        from octobrowse.phrase_match import MAX_PHRASE

        from .phrase_timeline import show_timeline

        track = self.data.scan.tracks[row]
        if pos not in track.positions:
            return
        quote = track.item.quote
        if quote and self.quote.textCursor().hasSelection():
            quote = self.quote.textCursor().selectedText().replace("\u2029", "\n")
        if len(quote) > MAX_PHRASE:
            self.status.setText(f"Select up to {MAX_PHRASE} characters in the quotation to trace a shorter phrase.")
            self.quote.setFocus()
            return
        source = self.data.scan.pages[pos]
        if not self.example:
            try:
                if self.browser.saved_pages.get(source.id) != source:
                    raise ValueError("Stale version.")
            except (OSError, sqlite3.Error, ValueError, OverflowError):
                self.status.setText("That version changed. Refresh this board.")
                return
        if show_timeline(self.browser, source, quote, example=self.example):
            self.accept()

    def go_to_match(self) -> None:
        track = self.versions.rows.track
        if track and track.matches:
            self.versions.select(track.positions.index(track.matches.bit_length() - 1))

    def schedule(self) -> None:
        self._serial += 1
        if self._reading:
            self._reading.requestInterruption()
        self.excerpt.clear()
        self.status.clear()
        self.jump.setEnabled(False)
        self.observation.setText("Reading selected version…")
        self._waiting = False
        self.delay.start(35)

    def _detail(self) -> None:
        if not self.guard():
            return
        if self._reading:
            self._waiting = True
            return
        row, pos = self.cards.position(), self.versions.position()
        if row is None or pos is None or not self.data:
            return
        scan, serial = self.data.scan, self._serial

        def read(check):
            match = scan.detail(row, pos)
            check()
            text = scan.pages[pos].page.text
            quote = scan.tracks[row].item.quote
            hint = possible_edit(quote, text, check=check) if match.status == "missing" else None
            return serial, match, hint

        self._reading = job = ArchiveJob(read, self)
        job.finished.connect(self._detail_ready)
        self.browser.archive_workers.append(job)
        job.start()

    def _detail_ready(self) -> None:
        job, self._reading = self._reading, None
        self.browser.archive_workers.remove(job)
        job.deleteLater()
        if self._finish is not None:
            self.done(self._finish)
            return
        if not self.guard():
            return
        if self._waiting:
            self._waiting = False
            self._detail()
        elif job.result and job.result[0] == self._serial:
            _, result, hint = job.result
            self._display(result, hint)
        elif job.problem and not self.delay.isActive():
            self.observation.setText(job.problem)

    def _display(self, result, hint: Wording | None) -> None:
        pos, row = self.versions.position(), self.cards.position()
        if not self.data or pos is None or row is None:
            return
        page = self.data.scan.pages[pos]
        track = self.data.scan.tracks[row]
        text = page.page.text
        self.quote.setPlainText(track.item.quote or "This card has no quotation.")
        self.quote.setCurrentCharFormat(QTextCharFormat())
        if hint:
            change = Change("", track.item.quote, hint.text)
            original, revision = change.highlights()
            highlight(self.quote, original, self.colors.danger, self.colors.tint)
            highlight(self.excerpt, context(text, hint.start, hint.end, revision), self.colors.accent, self.colors.tint)
            caution = "Numbers differ." if hint.different_numbers else "Check the wording."
            self.observation.setText(
                f"Quote missing    ·    Possible edit    ·    {caution}   [{hint.start}, {hint.end})"
            )
        elif result.start >= 0:
            self.observation.setText(f"{result.message}   [{result.start}, {result.end})")
            start, end = result.start, result.end
            spans = context(text, start, end, ((text[start:end], True),))
            highlight(self.excerpt, spans, self.colors.success, self.colors.tint)
        else:
            self.excerpt.setPlainText(page.page.text[:1800] + ("…" if len(page.page.text) > 1800 else ""))
            message = {
                "unquoted": "No quotation on this card.",
                "unchecked": "Scan limit reached. This version was not checked.",
            }.get(result.status, result.message)
            self.observation.setText(message + "  Showing the start of this copy.")
        self.status.setText(
            f"{single(page.page.title, 52)}    ·    {page.timestamp}"
            + ("    ·    Example only" if self.example else "")
        )
        self.jump.setEnabled(not self.example)

    def review_changes(self) -> None:
        if not self.guard() or self.job or not self.data or not self.events or not self.events.pairs:
            return
        from .trail_review import ChangeDialog

        dialog = ChangeDialog(self.browser, self.data.scan, self.events, row=self.cards.position())
        try:
            if dialog.exec() and dialog.target and self.guard():
                row, pos = dialog.target
                if row not in self.cards.rows.indices:
                    with QSignalBlocker(self.search), QSignalBlocker(self.filter):
                        self.search.clear()
                        self.filter.setCurrentIndex(0)
                    self.populate()
                self.cards.select(self.cards.rows.indices.index(row))
                self.versions.select(self.versions.rows.indices.index(pos))
        finally:
            dialog.deleteLater()

    def reveal(self) -> None:
        index = self.cards.position()
        if self.data and not self.example and index is not None and self.guard():
            self.route = self.data.scan.tracks[index].item.note_id
            self.accept()

    def open_copy(self) -> None:
        pos = self.versions.position()
        if self.data and not self.example and pos is not None and self.guard():
            expected = self.data.scan.pages[pos]
            try:
                if self.browser.saved_pages.get(expected.id) == expected:
                    self.route = expected
                    self.accept()
                    return
            except (OSError, sqlite3.Error, ValueError, OverflowError):
                pass
            self.status.setText("That version changed. Refresh this board.")

    def export(self) -> None:
        if not self.data or not self.guard():
            return
        from .trail_exchange import send_board

        send_board(self.browser, self.data, self.example, self.pack)

    def done(self, result: int) -> None:
        self.delay.stop()
        if self._reading:
            self._finish = result
            self._reading.requestInterruption()
            return
        super().done(result)


def show_trails(browser: OctoBrowse, *, note_id: str = "") -> None:
    if not standard(browser):
        browser.set_status("Evidence Trails is available in a standard tab.")
        return
    dialog = TrailDialog(browser, note_id=note_id)
    try:
        if not dialog.exec() or not standard(browser) or dialog.example or not dialog.data:
            return
        target = dialog.route
        if isinstance(target, SavedPage):
            try:
                if browser.saved_pages.get(target.id) == target:
                    browser.open_saved_pages(copy_id=target.id)
                    return
            except (OSError, sqlite3.Error, ValueError, OverflowError):
                pass
            browser.set_status("That saved copy changed. Check the board again.")
        elif target:
            library, board = browser.settings.boards, dialog.data.board
            note = next((n for n in dialog.data.notes if n["id"] == target), None)
            if not note or board not in library.boards or note != browser.research_note_by_id(target):
                browser.set_status("That card changed. Check the board again.")
                return
            panel = browser.board_panel
            if board == library.current or panel.change(library.select(library.boards.index(board)), reset=True):
                panel.reveal(target)
    finally:
        dialog.deleteLater()
