"""Create a private research copy or inspect an additive restore before saving."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QListWidget, QListWidgetItem,
    QPlainTextEdit, QProgressBar, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from octobrowse.research_archive import (
    SUFFIX, Check, ResearchLibrary, ResearchPlan, plan_research, read_research, write_research,
)

from .backups import ArchiveJob, BackupPasswordDialog
from .widgets import ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse

_FILTER = f"Password-protected research (*{SUFFIX})"


def _count(n: int, noun: str) -> str:
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


def commit_research(browser: OctoBrowse, expected: ResearchLibrary, after: ResearchLibrary) -> str:
    """Share the same guarded settings commit and view refresh for both restore paths."""
    if tuple(browser.notes) != expected.notes or browser.settings.boards != expected.boards:
        return "Notes or boards changed. Reopen the backup for a fresh preview."
    original = browser.notes
    browser.notes = list(deepcopy(after.notes))
    browser.settings.boards = after.boards
    if browser.save_settings() is False:
        browser.notes = original
        browser.settings.boards = expected.boards
        browser.refresh_current_dashboard()
        return "Could not save the change. Your notes and boards are unchanged."
    panel = browser.board_panel
    if expected.boards.current != after.boards.current and panel.isVisible():
        panel.visible_marks.setChecked(False)
    panel.notes_changed()
    browser.refresh_notes_sidebar()
    browser.rebuild_library_index()
    return ""


class ResearchBackupDialog(ToolDialog):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser, "Research Backup", 920, 628)
        self.browser = browser
        self.job: ArchiveJob | None = None
        self.plan: ResearchPlan | None = None
        self.receipt: tuple[ResearchLibrary, ResearchLibrary] | None = None
        self.records: dict[str, dict] = {}
        self.new_ids: set[str] = set()
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(label("Research backup", "PaletteTitle"))
        header.addStretch()
        self.save = button("Create backup…", self.export)
        self.choose = button("Open backup…", self.open_file, "Primary")
        header.addWidget(self.save)
        header.addWidget(self.choose)
        box.addLayout(header)
        self.summary = label("")
        self.summary.setWordWrap(True)
        box.addWidget(self.summary)
        self.stack = QStackedWidget()
        self.empty = label("", "EmptyState")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(self.empty)
        self.preview = QSplitter()
        self.groups = QListWidget()
        self.groups.setObjectName("SearchResults")
        self.groups.setAccessibleName("Boards and standalone notes to restore")
        self.groups.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.groups.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.groups.itemChanged.connect(self.totals)
        self.groups.currentRowChanged.connect(self.select_group)
        self.preview.addWidget(self.groups)
        right = QWidget()
        detail = QVBoxLayout(right)
        detail.setContentsMargins(12, 0, 0, 0)
        self.destination = label("")
        self.destination.setWordWrap(True)
        detail.addWidget(self.destination)
        self.notes = QComboBox()
        self.notes.setAccessibleName("Notes in this group")
        self.notes.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.notes.currentIndexChanged.connect(self.select_note)
        detail.addWidget(self.notes)
        row = QHBoxLayout()
        self.action = label("")
        self.action.setWordWrap(True)
        row.addWidget(self.action, 1)
        self.compare = QCheckBox("Show local edit")
        self.compare.toggled.connect(self.show_note)
        row.addWidget(self.compare)
        detail.addLayout(row)
        self.text = QPlainTextEdit()
        self.text.setObjectName("ReadingText")
        self.text.setReadOnly(True)
        self.text.setAccessibleName("Note preview")
        detail.addWidget(self.text, 1)
        self.preview.addWidget(right)
        self.preview.setSizes([320, 550])
        self.stack.addWidget(self.preview)
        box.addWidget(self.stack, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumHeight(6)
        self.progress.hide()
        box.addWidget(self.progress)
        self.status = label("Open only files you trust. Local notes and boards are stored unencrypted.")
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        bottom = QHBoxLayout()
        self.undo = button("Undo last restore", self.undo_restore)
        self.undo.hide()
        bottom.addWidget(self.undo)
        self.total = label("")
        self.total.setWordWrap(True)
        bottom.addWidget(self.total, 1)
        self.close_button = button("Close", self.reject)
        bottom.addWidget(self.close_button)
        self.restore = button("Restore selected", self.apply, "Primary")
        bottom.addWidget(self.restore)
        box.addLayout(bottom)
        shortcut(self, "Ctrl+O", self.choose.click)
        shortcut(self, "Ctrl+S", self.save.click)
        self.reset(
            "Keep a password-protected copy of all notes and boards.\n"
            "Includes source addresses, quotes, comments, cards and their order.\n\n"
            "Saved Pages has a separate backup. Settings and browsing history stay out.\n"
            "Open a file to inspect each board and choose what to add."
        )

    def snapshot(self) -> ResearchLibrary:
        return ResearchLibrary(tuple(deepcopy(self.browser.notes)), self.browser.settings.boards)

    def reset(self, message: str) -> None:
        self.plan = None
        self.records.clear()
        self.new_ids.clear()
        self.groups.clear()
        self.notes.clear()
        self.text.clear()
        self.total.clear()
        self.restore.hide()
        self.stack.setCurrentWidget(self.empty)
        self.empty.setText(message)
        count = _count(len(self.browser.notes), "note")
        boards = _count(len(self.browser.settings.boards.boards), "board")
        self.summary.setText(f"On this device   ·   {count}   ·   {boards}")

    def export(self) -> None:
        local = self.snapshot()
        if local.empty:
            self.status.setText("Save a note or create a board before making a backup.")
            return
        name = f"OctoBrowse-research-{date.today().isoformat()}{SUFFIX}"
        chosen, _ = QFileDialog.getSaveFileName(self, "Create research backup", name, _FILTER)
        if not chosen:
            return
        password = BackupPasswordDialog.ask(self, creating=True)
        if password is not None:
            self.run("Writing and verifying the encrypted backup…",
                     lambda check: write_research(local, Path(chosen), password, check))

    def open_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, "Open research backup", "", _FILTER)
        if not chosen:
            return
        password = BackupPasswordDialog.ask(self, creating=False)
        if password is None:
            return
        local = self.snapshot()
        self.reset("Opening research backup…")

        def preview(check: Check) -> ResearchPlan:
            incoming = read_research(Path(chosen), password, check)
            check()
            return plan_research(local, incoming)

        self.run("Checking the backup and comparing notes…", preview)

    def run(self, description: str, operation: Callable[[Check], object]) -> None:
        self.job = ArchiveJob(operation, self)
        self.status.setText(description)
        for control in (self.stack, self.undo, self.restore, self.save, self.choose):
            control.setEnabled(False)
        self.close_button.setText("Cancel")
        self.progress.show()
        self.browser.archive_workers.append(self.job)
        self.job.finished.connect(self.finished_job)
        self.job.start()

    def done(self, result: int) -> None:
        if self.job:
            self.job.requestInterruption()
            return
        super().done(result)

    def finished_job(self) -> None:
        job = self.job
        if not job:
            return
        self.job = None
        self.browser.archive_workers.remove(job)
        job.deleteLater()
        self.close_button.setText("Close")
        self.progress.hide()
        for control in (self.stack, self.undo, self.save, self.choose):
            control.setEnabled(True)
        self.totals()
        if job.problem:
            if not self.plan:
                self.empty.setText("Nothing changed. Choose a file to try again.")
            self.status.setText(job.problem)
        elif isinstance(job.result, ResearchPlan):
            self.show_plan(job.result)
        else:
            self.status.setText(f"Encrypted and verified {_count(job.result, 'note')} and all boards.")

    def show_plan(self, plan: ResearchPlan) -> None:
        self.plan = plan
        self.records = {n["id"]: n for n in plan.local.notes + plan.additions}
        self.new_ids = {n["id"] for n in plan.additions}
        self.summary.setText(
            f"Backup   ·   {_count(len(plan.incoming.notes), 'note')}   ·   "
            f"{_count(len(plan.incoming.boards.boards), 'board')}     Choose groups to add."
        )
        with QSignalBlocker(self.groups):
            self.groups.clear()
            for group in plan.groups:
                tag = "Already here" if group.existing else (
                    "New name" if group.board and group.name != group.board.name else "Add"
                )
                item = QListWidgetItem(f"{group.name}\n{tag}   ·   {_count(len(group.identifiers), 'note')}")
                if not group.existing:
                    item.setCheckState(Qt.CheckState.Checked)
                else:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
                self.groups.addItem(item)
        self.stack.setCurrentWidget(self.preview)
        self.restore.show()
        self.status.setText("Keeps both edits when notes differ. Existing notes and boards stay in place.")
        self.groups.setCurrentRow(next((i for i, group in enumerate(plan.groups) if not group.existing), 0))
        self.groups.setFocus()
        self.totals()

    def select_group(self, row: int) -> None:
        if not self.plan or row < 0:
            return
        group = self.plan.groups[row]
        target = group.board
        self.destination.setText(f"Board   ·   {target.name}" if target else "Save to Notes only")
        with QSignalBlocker(self.notes):
            self.notes.clear()
            for i, key in enumerate(group.identifiers):
                note = self.records[key]
                title = note["title"] or note["quote"] or note["body"]
                role = f"{target.cards[i].role}   ·   " if target else ""
                self.notes.addItem(f"{i + 1}.   {role}{' '.join(title[:150].split())}", key)
        self.notes.setEnabled(bool(group.identifiers))
        self.select_note()

    def select_note(self) -> None:
        key = self.notes.currentData()
        conflict = bool(self.plan and key in self.plan.conflicts)
        self.compare.setVisible(conflict)
        with QSignalBlocker(self.compare):
            self.compare.setChecked(False)
        self.show_note()

    def show_note(self) -> None:
        key = self.notes.currentData()
        if not self.plan or not key:
            self.action.setText("Empty board")
            self.text.clear()
            return
        note = self.records[key]
        action = "Add to Notes" if key in self.new_ids else "Already in Notes"
        if key in self.plan.conflicts:
            if self.compare.isChecked():
                note = self.plan.conflicts[key]
                action = "Local edit   ·   Keep unchanged"
            elif key in self.new_ids:
                action = "Different edit   ·   Keep both"
        self.action.setText(action)
        self.text.setPlainText("\n\n".join(
            note[field] for field in ("title", "url", "quote", "body") if note[field]
        ))

    def selection(self) -> set[int]:
        return {i for i in range(self.groups.count()) if self.groups.item(i).checkState() == Qt.CheckState.Checked}

    def totals(self) -> None:
        self.restore.setEnabled(False)
        if not self.plan:
            return
        selected = self.selection()
        if not selected:
            self.total.setText("Select groups to restore." if self.plan.additions or any(
                not g.existing for g in self.plan.groups
            ) else "Everything is already here.")
            return
        try:
            result = self.plan.merge(selected)
        except ValueError as exc:
            self.total.setText(str(exc))
            return
        notes = result.notes[len(self.plan.local.notes):]
        boards = sum(1 for i in selected if self.plan.groups[i].board)
        conflicts = sum(1 for n in notes if n["id"] in self.plan.conflicts)
        suffix = f"   ·   {_count(conflicts, 'different edit')}" if conflicts else ""
        self.total.setText(f"Add {_count(len(notes), 'note')} and {_count(boards, 'board')}{suffix}")
        self.restore.setEnabled(result != self.plan.local and self.job is None)

    def commit(self, expected: ResearchLibrary, after: ResearchLibrary) -> bool:
        problem = commit_research(self.browser, expected, after)
        if problem:
            self.status.setText(problem)
        return not problem

    def apply(self) -> None:
        if not self.plan or not self.restore.isEnabled():
            return
        before = self.plan.local
        after = self.plan.merge(self.selection())
        if self.commit(before, after):
            self.receipt = (before, after)
            self.reset("Restored the selected research.\nYour previous notes and boards are still here.")
            self.status.setText("Undo is available until you close this window or your research changes.")
            self.undo.show()

    def undo_restore(self) -> None:
        if self.receipt and self.commit(self.receipt[1], self.receipt[0]):
            self.receipt = None
            self.undo.hide()
            self.reset("Restore undone. Your previous notes and boards are back in place.")
            self.status.setText("Only the additions from this restore were removed.")
