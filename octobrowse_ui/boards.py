"""Native research boards beside the active browser page."""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from PyQt6.QtCore import QPoint, QSignalBlocker, QSize, QTimer, QUrl, Qt
from PyQt6.QtGui import QHideEvent, QShowEvent
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QListWidgetItem, QMenu, QMessageBox,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from octobrowse.boards import ROLES, Board, ResearchBoards, web_key
from octobrowse.page_changes import source_quotes

from .board_cards import DATA, CardDisplay, CardList
from .board_marks import BoardMarks
from .chrome import Colors
from .highlights import LiveSource, research_url
from .icons import icon
from .widgets import SearchField, button, label

if TYPE_CHECKING:
    from main import OctoBrowse


class BoardPanel(QWidget):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.setObjectName("ResearchBoard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumWidth(326)
        self.setAccessibleName("Research boards")
        self.tools: dict[QPushButton, str] = {}
        self.previous: ResearchBoards | None = None
        self.pending: tuple[object, str] | None = None
        self.preview_note = ""
        self.marks = BoardMarks(self)
        self.hide()
        box = QVBoxLayout(self)
        box.setContentsMargins(13, 10, 13, 10)
        box.setSpacing(8)
        header = QHBoxLayout()
        header.addWidget(label("Research boards", "ReadingTitle"), 1)
        self.undo = self._tool("back", "Undo last board change", self.undo_change)
        self.undo.setEnabled(False)
        header.addWidget(self.undo)
        header.addWidget(self._tool("close", "Close research boards", lambda: self.browser.toggle_panel(self)))
        box.addLayout(header)
        line = QHBoxLayout()
        self.picker = QComboBox()
        self.picker.setObjectName("BoardPicker")
        self.picker.setAccessibleName("Active research board")
        self.picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.picker.currentIndexChanged.connect(self.switch)
        line.addWidget(self.picker, 1)
        self.new = self._tool("plus", "New board", self.create)
        self.more = self._tool("more", "Rename, back up or delete boards", self.board_menu)
        line.addWidget(self.new)
        line.addWidget(self.more)
        box.addLayout(line)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.capture = button("Highlight", self.marks.capture, "Primary")
        self.capture.setToolTip("Select a passage in a standard web tab and press Ctrl+Alt+H to save it as a note")
        self.add_notes = button("Add notes", self.choose_notes)
        self.add_notes.setToolTip("Link notes you have already saved")
        self.review = button("Review", self.review_board)
        self.review.setToolTip("Check all board quotes against the current and previous saved copies")
        self.export = button("Export", self.export_board)
        self.export.setToolTip("Review and export this board as HTML or Markdown")
        actions.addWidget(self.capture, 1)
        actions.addWidget(self.add_notes, 1)
        actions.addWidget(self.review)
        actions.addWidget(self.export)
        box.addLayout(actions)
        filters = QHBoxLayout()
        self.cards = CardList()
        self.search = SearchField(self.cards, "Search cards")
        self.cards.setObjectName("BoardCards")
        self.search.setObjectName("BoardSearch")
        self.search.setMaxLength(250)
        self.search.textChanged.connect(self.populate)
        self.search.returnPressed.connect(self.locate)
        filters.addWidget(self.search, 1)
        self.here = QCheckBox("This page")
        self.here.toggled.connect(self.populate)
        filters.addWidget(self.here)
        box.addLayout(filters)
        info = QHBoxLayout()
        self.stats = label("", "BoardHint")
        info.addWidget(self.stats, 1)
        self.visible_marks = QCheckBox("Show highlights")
        self.visible_marks.setChecked(browser.settings.board_highlights)
        self._describe_marks()
        self.visible_marks.toggled.connect(self._marks_toggled)
        self.visible_marks.clicked.connect(self._remember_marks)
        info.addWidget(self.visible_marks)
        box.addLayout(info)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.cards)
        self.empty = label("", "BoardEmpty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.stack.addWidget(self.empty)
        box.addWidget(self.stack, 1)
        self.cards.currentRowChanged.connect(self.update_actions)
        self.cards.itemActivated.connect(self.locate)
        self.cards.move_requested.connect(self.move_card)
        self.cards.remove_requested.connect(self.remove_card)
        self.cards.edit_requested.connect(self.edit)
        self.cards.customContextMenuRequested.connect(self.context_menu)
        self.cards.model().rowsMoved.connect(self._dropped)
        self.setFocusProxy(self.cards)
        status = QHBoxLayout()
        self.message = label("", "BoardHint")
        self.message.setWordWrap(True)
        status.addWidget(self.message, 1)
        self.refresh_marks = self._tool("reload", "Check this page again", lambda: self.marks.refresh())
        status.addWidget(self.refresh_marks)
        box.addLayout(status)
        footer = QHBoxLayout()
        self.source = button("Locate", self.locate)
        self.history = button("Quote history", self.trace)
        self.history.setToolTip("Trace this quote through saved versions without visiting the source")
        self.card_more = self._tool("more", "Card type, order, note and removal", self.card_menu)
        footer.addWidget(self.source, 1)
        footer.addWidget(self.history, 1)
        footer.addWidget(self.card_more)
        box.addLayout(footer)
        self.rebuild()

    def _tool(self, name: str, description: str, callback) -> QPushButton:
        control = button("", callback, "BoardTool")
        control.setToolTip(description)
        control.setAccessibleName(description)
        control.setIconSize(QSize(17, 17))
        self.tools[control] = name
        return control

    def apply_colors(self, colors: Colors) -> None:
        for control, name in self.tools.items():
            control.setIcon(icon(name, colors.subtle))
        self.capture.setIcon(icon("highlight", "#ffffff"))
        self.source.setIcon(icon("locate", colors.accent))
        self.cards.delegate.colors = colors
        self.cards.viewport().update()

    @property
    def library(self) -> ResearchBoards:
        return self.browser.settings.boards

    @property
    def board(self) -> Board:
        return self.library.current

    @property
    def selected_id(self) -> str:
        current = self.cards.currentItem()
        return current.data(DATA).note_id if current else ""

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.rebuild()
        self.marks.refresh()

    def hideEvent(self, event: QHideEvent) -> None:
        self.pending = None
        self._end_preview()
        self.marks.clear()
        super().hideEvent(event)

    def _describe_marks(self) -> None:
        self.visible_marks.setText("Only this card" if self.preview_note else "Show highlights")
        self.visible_marks.setToolTip(
            "Temporary highlight for this card. Clear it here or leave this page. Sites can detect highlights."
            if self.preview_note else
            "Remember whether to mark quotes while the board is open. Sites can detect highlights."
        )

    def _marks_toggled(self, checked: bool) -> None:
        if not checked:
            self.preview_note = ""
        self._describe_marks()
        self.update_actions()
        self.marks.refresh()

    def _remember_marks(self, checked: bool) -> None:
        # Only a deliberate click changes the default. Restores and Locate once never opt in.
        view = self.browser.current_browser()
        if view is not None and view.property("private"):
            return
        settings = self.browser.settings
        previous = settings.board_highlights
        if previous == checked:
            return
        settings.board_highlights = checked
        if self.browser.save_settings() is False:
            settings.board_highlights = previous
            self.browser.set_status("Could not save highlight settings. This change lasts until you close the app.")

    def _end_preview(self) -> None:
        if self.preview_note:
            self.visible_marks.setChecked(False)

    def page_changed(self) -> None:
        if not self.isVisible():
            return
        self._end_preview()
        if self.here.isChecked():
            self.populate()
        else:
            self.update_actions()
        focus = ""
        if self.pending:
            view, note_id = self.pending
            if view is not self.browser.current_browser():
                self.pending = None
            elif (source := LiveSource.active(self.browser)) is not None:
                note = self.browser.research_note_by_id(note_id)
                if note and web_key(note["url"]) == web_key(source.address):
                    focus = note_id
                self.pending = None
        self.marks.refresh(focus)

    def show_results(self, message: str, labels: dict[str, str] | None = None) -> None:
        self.message.setText(message)
        self.cards.delegate.labels = labels or {}
        self.cards.viewport().update()

    def notes_changed(self) -> None:
        self._end_preview()
        self.previous = None
        self.undo.setEnabled(False)
        if self.isVisible():
            self.rebuild()
            self.marks.refresh()

    def rebuild(self, focus: str = "", *, clear_filters: bool = False) -> None:
        if clear_filters:
            with QSignalBlocker(self.search), QSignalBlocker(self.here):
                self.search.clear()
                self.here.setChecked(False)
        with QSignalBlocker(self.picker):
            self.picker.clear()
            self.picker.addItems([board.name for board in self.library.boards])
            self.picker.setCurrentIndex(self.library.selected)
            self.picker.setToolTip(escape(self.board.name))
        self.undo.setEnabled(self.previous is not None)
        self.export.setEnabled(bool(self.board.cards))
        self.populate(focus=focus)

    def populate(self, _value=None, *, focus: str = "") -> None:
        selected = focus or self.selected_id
        terms = self.search.text().casefold().split()
        current = LiveSource.active(self.browser) if self.here.isChecked() else None
        key = web_key(current.address) if current else ""
        self.cards.setDragDropMode(
            CardList.DragDropMode.NoDragDrop if terms or self.here.isChecked() else CardList.DragDropMode.InternalMove
        )
        count = len(self.board.cards)
        sources: set[str] = set()
        row = 0
        with QSignalBlocker(self.cards):
            self.cards.clear()
            for card, note in self.board.entries(self.browser.notes):
                source = web_key(note["url"])
                if self.here.isChecked() and (not key or source != key):
                    continue
                if terms:
                    haystack = " ".join([card.role, note["title"], note["quote"], note["body"], note["url"]]).casefold()
                    if not all(term in haystack for term in terms):
                        continue
                if source:
                    sources.add(source)
                host = urlsplit(note["url"]).hostname if source else None
                title = note["title"] or "Research note"
                preview = " ".join((note["quote"] or note["body"]).split())[:400]
                data = CardDisplay(
                    card.note_id, card.role, ROLES.index(card.role), host or "Local note", title, preview
                )
                item = QListWidgetItem(f"{card.role} · {data.host} · {title}\n{preview}")
                item.setData(DATA, data)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
                self.cards.addItem(item)
                if data.note_id == selected:
                    row = self.cards.count() - 1
            self.cards.setCurrentRow(row if self.cards.count() else -1)
        n = self.cards.count()
        self.stack.setCurrentWidget(self.cards if n else self.empty)
        self.empty.setText(
            "Collect your first passage\n\nSelect text on a web page and press Ctrl+Alt+H, or add an existing note."
            if not count else "No matching cards.\n\nTry clearing search or turning off This page."
        )
        self.stats.setText(f"{n} of {count} cards" if n != count else (
            f"{n} card{'' if n == 1 else 's'} · {len(sources)} source{'' if len(sources) == 1 else 's'}"
        ))
        self.update_actions()

    def update_actions(self) -> None:
        note = self.browser.research_note_by_id(self.selected_id)
        key = web_key(note["url"]) if note else ""
        source = LiveSource.active(self.browser) if note else None
        here = bool(key and source and key == web_key(source.address))
        quotable = bool(note and key and source_quotes([note], note["url"]))
        once = bool(self.preview_note) or not self.visible_marks.isChecked()
        locate = "Locate once" if once else "Locate"
        self.source.setText(locate if here and quotable else "View note" if here or not key else "Open source")
        self.source.setToolTip(
            "Open the source in a standard tab" if key and not here else
            "Temporarily show just this card on the page. The site can detect it." if once and quotable else
            "Locate this passage or read the note"
        )
        self.source.setEnabled(bool(note))
        self.review.setEnabled(bool(self.board.cards))
        self.card_more.setEnabled(bool(note))
        self.history.setEnabled(quotable)

    def change(self, next_state: ResearchBoards, focus: str = "", *, reset: bool = False, undo: bool = False) -> bool:
        old = self.library
        if old == next_state:
            return False
        self.browser.settings.boards = next_state
        if self.browser.save_settings() is False:
            self.browser.settings.boards = old
            self.browser.refresh_current_dashboard()
            self.rebuild()
            return False
        self.previous = None if undo or old.boards == next_state.boards else old
        self._end_preview()
        if old.boards != next_state.boards:
            self.browser.rebuild_library_index()
        self.pending = None
        self.rebuild(focus, clear_filters=reset)
        self.marks.refresh()
        return True

    def undo_change(self) -> None:
        if self.previous is not None:
            self.change(self.previous.retain(self.browser.notes), reset=True, undo=True)

    def switch(self, index: int) -> None:
        if index >= 0:
            self.change(self.library.select(index), reset=True)

    def create(self, _checked: bool = False, *, rename: bool = False) -> None:
        name, ok = QInputDialog.getText(
            self, "Rename board" if rename else "New research board", "Board name",
            text=self.board.name if rename else "",
        )
        if ok:
            try:
                self.change(self.library.rename(name) if rename else self.library.create(name), reset=not rename)
            except ValueError as exc:
                QMessageBox.information(self, "Research boards", str(exc))

    def board_menu(self) -> None:
        menu = QMenu(self)
        menu.addAction("Rename board…", lambda: self.create(rename=True))
        menu.addAction("Research backup…", self.browser.open_research_backup)
        menu.addSeparator()
        menu.addAction("Delete board…", self.delete)
        menu.exec(self.more.mapToGlobal(QPoint(0, self.more.height())))
        menu.deleteLater()

    def delete(self) -> None:
        if QMessageBox.question(
            self, "Delete board", "Remove this board and its cards? The original notes will stay in Notes.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        ) == QMessageBox.StandardButton.Yes:
            self.change(self.library.delete(), reset=True)

    def choose_notes(self) -> None:
        from .board_dialogs import AddNotesDialog

        dialog = AddNotesDialog(self.browser, self.board, self.browser.notes)
        if dialog.exec() and dialog.selected():
            self.add(dialog.selected(), dialog.kind.currentText())
        dialog.deleteLater()

    def add(self, ids: list[str], role: str = ROLES[0]) -> None:
        board = self.board.add(ids, role)
        self.change(self.library.update(board).retain(self.browser.notes), ids[0], reset=True)
        self.reveal(ids[0])

    def reveal(self, identifier: str) -> None:
        if not self.isVisible():
            self.browser.open_panel(self)
        self.select_card(identifier)
        self.marks.refresh()

    def select_card(self, identifier: str) -> None:
        """Bring a card into view without interrupting a current document watch."""
        self.rebuild(identifier, clear_filters=True)
        if self.cards.currentItem():
            self.cards.scrollToItem(self.cards.currentItem())

    def review_board(self) -> None:
        from .board_review import BoardReviewDialog

        dialog = BoardReviewDialog(self.browser, self.board)
        if dialog.exec() and dialog.selected:
            item = dialog.selected.item
            if dialog.route == "history":
                self.browser.open_quote_history(item.note_id, quote_index=item.index)
            else:
                self.reveal(item.note_id)
        dialog.deleteLater()

    def export_board(self) -> None:
        from .board_dialogs import BoardExportDialog

        dialog = BoardExportDialog(self.browser, self.board, self.browser.notes)
        dialog.exec()
        dialog.deleteLater()

    def context_menu(self, point: QPoint) -> None:
        item = self.cards.itemAt(point)
        if item is not None:
            self.cards.setCurrentItem(item)
            self.card_menu(position=self.cards.viewport().mapToGlobal(point))

    def card_menu(self, _checked: bool = False, *, position: QPoint | None = None) -> None:
        if not self.selected_id:
            return
        menu = QMenu(self)
        menu.addAction("View note", self.view)
        menu.addAction("Edit note…\tF2", self.edit)
        menu.addAction("Quote history…", self.trace).setEnabled(self.history.isEnabled())
        menu.addAction("Evidence Trails…", lambda: self.browser.open_evidence_trails(note_id=self.selected_id))
        menu.addSeparator()
        for role in ROLES:
            action = menu.addAction(role)
            action.setCheckable(True)
            action.setChecked(self.cards.currentItem().data(DATA).role == role)
            action.triggered.connect(lambda _checked=False, kind=role: self.classify(kind))
        menu.addSeparator()
        row = self.cards.currentRow()
        enabled = self.cards.count() == len(self.board.cards)
        menu.addAction("Move up\tCtrl+Up", lambda: self.move_card(-1)).setEnabled(enabled and row > 0)
        menu.addAction("Move down\tCtrl+Down", lambda: self.move_card(1)).setEnabled(
            enabled and row + 1 < self.cards.count()
        )
        menu.addAction("Remove from board\tDel", self.remove_card)
        menu.exec(position or self.card_more.mapToGlobal(QPoint(0, self.card_more.height())))
        menu.deleteLater()

    def classify(self, role: str) -> None:
        self.change(self.library.update(self.board.classify(self.selected_id, role)))

    def move_card(self, delta: int) -> None:
        order = [card.note_id for card in self.board.cards]
        if self.cards.count() != len(order):
            self.browser.set_status("Clear filters before reordering cards.")
            return
        row = self.cards.currentRow()
        if row >= 0 and 0 <= row + delta < len(order):
            order.insert(row + delta, order.pop(row))
            self.change(self.library.update(self.board.reorder(order)), self.selected_id)

    def _dropped(self) -> None:
        # Finish the native drag operation before rebuilding the Qt model.
        state = self.library
        order = [self.cards.item(i).data(DATA).note_id for i in range(self.cards.count())]

        def commit() -> None:
            if state == self.library and len(order) == len(self.board.cards):
                self.change(state.update(state.current.reorder(order)))

        QTimer.singleShot(0, commit)

    def remove_card(self) -> None:
        if self.selected_id and self.change(self.library.update(self.board.remove(self.selected_id))):
            self.browser.set_status("Card removed. The note is still in Notes. Use the undo arrow to restore it.")

    def view(self) -> None:
        if self.selected_id:
            self.browser.open_research_note(self.selected_id)

    def edit(self) -> None:
        note = self.browser.research_note_by_id(self.selected_id)
        if note:
            self.browser.open_research_capture_dialog(None, quote=note["quote"], existing_note=note, from_board=True)

    def trace(self) -> None:
        if self.selected_id:
            self.browser.open_quote_history(self.selected_id)

    def locate(self) -> None:
        browser = self.browser
        identifier = self.selected_id
        note = browser.research_note_by_id(identifier)
        if not note:
            return
        key = web_key(note["url"])
        if not key:
            self.view()
            return
        source = LiveSource.active(browser)
        here = bool(source and web_key(source.address) == key)
        if not here:
            for i in range(browser.tabs.count()):
                view = browser.tabs.widget(i)
                if view.property("private") is not False:
                    continue
                address = view.url()
                if address.isEmpty() and view.property("loading"):
                    address = view.page().requestedUrl()
                if web_key(research_url(address)) == key:
                    browser.tabs.setCurrentIndex(i)
                    break
            else:
                view = browser.add_tab(QUrl(note["url"]), "Research Source", private=False)
                self.pending = view, identifier
                return
            if not LiveSource.active(browser):
                self.pending = view, identifier
                return
        elif not source_quotes([note], note["url"]):
            self.view()
            return
        if source_quotes([note], note["url"]):
            if self.preview_note or not self.visible_marks.isChecked():
                if not here:
                    return  # Opening another source is not permission to reveal any marks on it.
                self.preview_note = identifier
                self.visible_marks.setChecked(True)
            self.marks.refresh(identifier)
