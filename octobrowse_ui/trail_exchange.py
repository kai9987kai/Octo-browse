"""Guided Transfer combines two existing archives without trusting either one."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, QTimer
from PyQt6.QtWidgets import QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLineEdit

from octobrowse import page_archive, protected_backup, research_archive
from octobrowse.saved_pages import SavedPages
from octobrowse.trail_changes import Changes, changes
from octobrowse.trail_pack import Plan, plan
from octobrowse.trail_transfer import Pair, Prepared, Preview, prepare, preview, read_pair, write_pair
from octobrowse.transfer_review import Review, review as plan_additions

from .backups import BackupPasswordDialog
from .reflow import fit_scroll
from .trail_restore import ReviewDialog
from .trail_select import Selection
from .trail_tools import TrailWindow, snapshot, standard, wrap
from .widgets import button

if TYPE_CHECKING:
    from main import OctoBrowse


class OpenDialog(TrailWindow):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser, "Guided Transfer", 738, 440)
        self.incoming: Pair | None = None
        self.content.addWidget(wrap("Bring a board to this browser", "PaletteTitle"))
        self.content.addWidget(wrap(
            "Choose the two files you want to inspect. They can also come from separate backups. "
            "Only matching source addresses will appear. No changes until you review and confirm each step."
        ))
        self.notes = self._picker("Research backup", "Board.octoresearch")
        self.copies = self._picker("Saved Pages", "Sources.octopagesx or a plain .octopages backup")
        self.separate = QCheckBox("Use a second password for copies")
        self.content.addWidget(self.separate)
        self.content.addWidget(wrap(
            "Need to create a transfer? Open Evidence Trails on the sending browser and choose Transfer board. "
            "Use the individual backup tools for notes outside a board or for sources without any matching notes.",
            "ReviewTotals",
        ))
        self.content.addStretch()
        self.inspect = button("Inspect files…", self.read, "Primary")
        self.bar.insertWidget(1, self.inspect)
        self.update_files()

    def _picker(self, name: str, sample: str) -> QLineEdit:
        row = QHBoxLayout()
        field = QLineEdit()
        field.setReadOnly(True)
        field.setAccessibleName(name + " file")
        field.setPlaceholderText(sample)
        field.textChanged.connect(self.update_files)
        row.addWidget(field, 1)
        row.addWidget(button(name + "…", lambda: self.choose(field)))
        self.content.addLayout(row)
        return field

    def choose(self, field: QLineEdit) -> None:
        if not self.guard():
            return
        research = field is self.notes
        filters = (f"Research (*{research_archive.SUFFIX})" if research
                   else f"Saved Pages (*{protected_backup.SUFFIX} *{page_archive.SUFFIX})")
        path = Path(self.notes.text()).parent if self.notes.text() else ""
        value, _ = QFileDialog.getOpenFileName(self, "Choose " + field.accessibleName(), str(path), filters)
        if value and self.guard():
            field.setText(value)
            field.setCursorPosition(len(value))

    def update_files(self) -> None:
        plain = self.copies.text().lower().endswith(page_archive.SUFFIX)
        self.separate.setEnabled(not plain)
        self.inspect.setEnabled(bool(self.copies.text() and self.notes.text()))
        self.status.setText("The chosen Saved Pages file is unencrypted." if plain else
                            "Passwords are used only to read these files.")

    def read(self) -> None:
        if self.job or not self.guard() or not self.inspect.isEnabled():
            return
        notes, pages = Path(self.notes.text()), Path(self.copies.text())
        password = BackupPasswordDialog.ask(self, creating=False)
        if not password or not self.guard():
            return
        page_password = None
        if self.separate.isEnabled() and self.separate.isChecked():
            page_password = BackupPasswordDialog.ask(self, creating=False)
            if not page_password or not self.guard():
                return
        self.work("Checking both files…", lambda check: read_pair(notes, pages, password, page_password, check),
                  self.opened)

    def opened(self, pair: Pair) -> None:
        self.incoming = pair
        self.accept()


class ExchangeDialog(TrailWindow):
    """Choose one board, then exactly which notes and related copies to move."""

    def __init__(self, browser: OctoBrowse, *, incoming: Pair | None = None, example: bool = False) -> None:
        super().__init__(browser, "Guided Transfer", 1060, 721)
        self.incoming = incoming
        self.example = example
        self.saved: Path | None = None
        header = QHBoxLayout()
        self.title = wrap("Receive a board" if incoming else "Transfer a board", "PaletteTitle")
        header.addWidget(self.title)
        self.board = QComboBox()
        self.board.setAccessibleName("Board to transfer")
        self.board.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.board.setMinimumContentsLength(12)
        header.addWidget(self.board, 1)
        self.content.addLayout(header)
        self.hint = wrap(
            "Choose what to bring into this profile. Only related versions from the selected files are shown."
            if incoming else
            ("Fictional example. " if example else "") +
            "Save two verified, password-protected files in a new folder. No upload or account needed."
        )
        self.content.addWidget(self.hint)
        self.selection = Selection()
        self.selection.requested.connect(self.compact)
        self.selection.transitions.connect(self.keep_changes)
        self.selection.requested_review.connect(self.review_gaps)
        self.content.addWidget(self.selection, 1)
        self.transfer = button("Review additions…" if incoming else "Save transfer…", self.next_step, "Primary")
        self.transfer.setEnabled(False)
        self.selection.changed.connect(self.enable)
        self.bar.insertWidget(1, self.transfer)
        self.destination = QLineEdit()
        self.destination.setAccessibleName("Verified transfer folder")
        self.destination.setReadOnly(True)
        self.destination.hide()
        self.content.addWidget(self.destination)
        if self.incoming:
            for i, board in enumerate(self.incoming.library.boards.boards):
                if board.cards:
                    self.board.addItem(board.name, i)
            self.board.currentIndexChanged.connect(self.examine)
            QTimer.singleShot(0, self.examine)
        else:
            self.board.setEnabled(False)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "selection"):
            # Drive this from the window. The splitter can itself be wider
            # than the viewport, so its resize alone cannot signal a shrink.
            self.selection.fit(event.size().width() - 56)
            fit_scroll(self.scroll, self.selection)

    def enable(self, enabled: bool) -> None:
        self.transfer.setEnabled(enabled)
        if self.saved:
            self.saved = None
            self.destination.clear()
            self.destination.hide()
        if not enabled:
            self.status.setText("Choose at least one card with a related saved copy and select a version.")
        else:
            self.status.setText("Check the selected records before continuing.")

    def examine(self) -> None:
        if not self.incoming or self.job or not self.guard():
            return
        pair = self.incoming
        board = pair.library.boards.boards[self.board.currentData()]
        self.transfer.setEnabled(False)
        self.selection.hide()
        self.work("Tracing quotations in the selected backups…",
                  lambda check: prepare(board, pair.library, pair.pages, check), self.display)

    def display(self, data: Prepared, pack: Plan | None = None) -> None:
        if not self.incoming:
            with QSignalBlocker(self.board):
                self.board.clear()
                self.board.addItem(data.board.name)
        self.selection.show()
        self.selection.load(data, pack)
        if not data.scan.related:
            self.status.setText("No saved copies match this board. Try another board or use Research Backup.")
        elif pack:
            self.describe_plan(pack)

    def compact(self) -> None:
        if self.selection.data and not self.job:
            focus = self.selection.focus()
            self.work("Choosing copies for the strongest matches…", lambda check: plan(focus, check=check),
                      self.use_plan)

    def use_plan(self, result: Plan) -> None:
        self.selection.choose(result.selected)
        self.describe_plan(result)

    def keep_changes(self) -> None:
        if self.selection.data and not self.job:
            focus = self.selection.focus()
            self.work("Reviewing consecutive copies…", lambda check: changes(focus, check=check), self.preserve)

    def preserve(self, events: Changes) -> None:
        self.selection.choose(events.retained)
        self.status.setText(
            f"First and latest copies plus both sides of {events.count()} quote status changes. "
            + ("Kept all copies of partially checked sources." if events.partial_sources
               else "Other edits may be omitted.")
        )

    def review_gaps(self) -> None:
        if not self.selection.data or self.job or not self.guard():
            return
        scan, intent = self.selection.focus(), self.selection.intent()
        if not scan.related:
            return

        def display(result: Review) -> None:
            from .transfer_gaps import GapDialog

            if intent != self.selection.intent():
                self.status.setText("The selection changed. Review gaps again.")
                return
            dialog = GapDialog(self.browser, scan, result, incoming=bool(self.incoming))
            try:
                if dialog.exec() and self.guard():
                    if intent != self.selection.intent():
                        self.status.setText("The selection changed. Review gaps again.")
                        return
                    self.selection.include(dialog.additions)
                    self.status.setText("Added copies to the selection. Review full text before continuing.")
            finally:
                dialog.deleteLater()

        self.work("Checking how many changes each copy limit can preserve…",
                  lambda check: plan_additions(scan, intent[2], check=check), display)

    def describe_plan(self, result: Plan) -> None:
        if not result.selected:
            self.status.setText("No unique matches. Choose Latest or select individual copies to include.")
        else:
            method = "Minimum copies" if result.minimum else "Suggested copies"
            self.status.setText(f"{method} for the strongest matches. Later corrections may be omitted.")

    def next_step(self) -> None:
        if self.job or not self.transfer.isEnabled() or not self.guard():
            return
        try:
            pair = self.selection.pair()
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        if self.incoming:
            self.inspect(pair)
        else:
            directory = QFileDialog.getExistingDirectory(self, "Save a new transfer folder in…")
            if directory and self.guard():
                password = BackupPasswordDialog.ask(self, creating=True)
                if password and self.guard():
                    self.save(pair, Path(directory), password)

    def save(self, pair: Pair, parent: Path, password: str) -> None:
        if not self.guard() or self.job:
            return
        path = None
        if not self.example:
            current = snapshot(self.browser)
            data = self.selection.data
            ids = {note["id"] for note in data.notes}
            if (data.board not in current.boards.boards
                    or tuple(n for n in current.notes if n["id"] in ids) != data.notes):
                self.status.setText("The board changed. Refresh Evidence Trails before creating a transfer.")
                return
            path = self.browser.saved_pages.path
            if path == ":memory:":
                if any(self.browser.saved_pages.get(p.id) != p for p in pair.pages):
                    self.status.setText("Saved copies changed. Refresh Evidence Trails.")
                    return
                path = None

        def write(check):
            if path:
                with SavedPages(path) as store:
                    for copy in pair.pages:
                        check()
                        if store.get(copy.id) != copy:
                            raise ValueError("A selected copy changed. Refresh Evidence Trails.")
            return write_pair(pair, parent, password, check)

        self.work("Writing and verifying two protected backups…", write, self.written, publishes_files=True)

    def written(self, directory: Path) -> None:
        self.saved = directory
        self.destination.setText(str(directory))
        self.destination.show()
        self.status.setText("Both files verified. Open them together with Guided Transfer on the other browser.")
        self.scroll.ensureWidgetVisible(self.destination)

    def inspect(self, pair: Pair) -> None:
        library = snapshot(self.browser)
        path = self.browser.saved_pages.path
        if path == ":memory:":
            self.status.setText("A local Saved Pages database is required to review a restore.")
            return

        def review(check):
            with SavedPages(path) as store:
                return preview(library, store.snapshot(), pair, check)

        self.work("Checking edits, duplicates, available space and quotation coverage…", review, self.reviewed)

    def reviewed(self, state: Preview) -> None:
        if not self.guard():
            return
        review = ReviewDialog(self.browser, state)
        try:
            review.exec()
            if self.guard():
                if review.applied or review.receipt:
                    self.accept()
                else:
                    self.status.setText("No additions retained. You can adjust the selection and review again.")
        finally:
            review.deleteLater()


def send_board(browser: OctoBrowse, data: Prepared, example: bool = False, pack: Plan | None = None) -> None:
    if standard(browser):
        dialog = ExchangeDialog(browser, example=example)
        try:
            dialog.display(data, pack)
            dialog.exec()
        finally:
            dialog.deleteLater()


def receive_board(browser: OctoBrowse) -> None:
    if not standard(browser):
        return
    picker = OpenDialog(browser)
    try:
        if not picker.exec() or not picker.incoming or not standard(browser):
            return
        pair, picker.incoming = picker.incoming, None
    finally:
        picker.deleteLater()
    dialog = ExchangeDialog(browser, incoming=pair)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
