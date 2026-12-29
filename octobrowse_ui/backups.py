"""Saved Pages backup, source-level restore preview and guarded undo."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, QThread, Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
    QProgressBar, QSplitter, QStackedWidget, QTextEdit, QVBoxLayout, QWidget,
)

from octobrowse import protected_backup
from octobrowse.page_archive import SUFFIX, Check, RestorePlan, plan_restore, read_backup, write_backup
from octobrowse.saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, RestoreReceipt, SavedPages

from .saved import _difference_text
from .widgets import ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse

_FILTER = f"OctoBrowse Saved Pages (*{SUFFIX})"
_PROTECTED = f"Password-protected Saved Pages (*{protected_backup.SUFFIX})"
_BOTH = f"All Saved Pages backups (*{SUFFIX} *{protected_backup.SUFFIX});;{_PROTECTED};;{_FILTER}"
Result = int | RestorePlan | RestoreReceipt
Operation = Callable[[SavedPages, Check], Result]


def _copies(count: int) -> str:
    return f"{count} {'copy' if count == 1 else 'copies'}"


class BackupPasswordDialog(ToolDialog):
    """A one-use passphrase. Never copy this into settings or a restore plan."""

    def __init__(self, parent: QWidget, creating: bool) -> None:
        title = "Protect this backup" if creating else "Unlock backup"
        super().__init__(parent, title, 480, 306 if creating else 230)
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 18, 22, 18)
        box.setSpacing(10)
        box.addWidget(label(title, "PaletteTitle"))
        hint = label(
            "Choose a long, unique passphrase and keep it somewhere safe. "
            "If you forget it, OctoBrowse cannot recover this backup."
            if creating else "Enter the password used to create this file. Spaces and case matter."
        )
        hint.setWordWrap(True)
        box.addWidget(hint)
        self.password = QLineEdit()
        self.confirm = QLineEdit() if creating else None
        for entry, text in ((self.password, "Password"), (self.confirm, "Repeat password")):
            if entry is not None:
                entry.setPlaceholderText(text)
                entry.setAccessibleName(text)
                entry.setEchoMode(QLineEdit.EchoMode.Password)
                entry.setInputMethodHints(Qt.InputMethodHint.ImhHiddenText | Qt.InputMethodHint.ImhSensitiveData)
                entry.textChanged.connect(self._validate)
                box.addWidget(entry)
        self.message = label("")
        self.message.setWordWrap(True)
        box.addWidget(self.message)
        bar = QHBoxLayout()
        bar.addStretch()
        bar.addWidget(button("Cancel", self.reject))
        self.proceed = button("Create protected backup" if creating else "Unlock", self.accept, "Primary")
        self.proceed.setDefault(True)
        bar.addWidget(self.proceed)
        box.addLayout(bar)
        self._validate()

    def _validate(self) -> None:
        problem = ""
        try:
            protected_backup.validate_password(self.password.text())
        except ValueError as exc:
            problem = str(exc)
        if not problem and self.confirm is not None and self.password.text() != self.confirm.text():
            problem = "Passwords must match."
        self.message.setText(problem or "This password will not be saved.")
        self.proceed.setEnabled(not problem)

    @classmethod
    def ask(cls, parent: QWidget, *, creating: bool) -> str | None:
        dialog = cls(parent, creating)
        try:
            if dialog.exec() and dialog.proceed.isEnabled():
                return dialog.password.text()
            return None
        finally:
            dialog.password.clear()
            if dialog.confirm is not None:
                dialog.confirm.clear()
            dialog.deleteLater()


class ArchiveJob(QThread):
    """Run an interruptible file operation with no access to live widgets."""

    def __init__(self, operation: Callable[[Check], object], parent: QWidget) -> None:
        super().__init__(parent)
        self.operation: Callable[[Check], object] | None = operation
        self.result: object = None
        self.problem = ""

    def check(self) -> None:
        if self.isInterruptionRequested():
            raise InterruptedError("Cancelled. Nothing was changed.")

    def run(self) -> None:
        try:
            self.check()
            if self.operation:
                self.result = self.operation(self.check)
        except (OSError, ValueError, sqlite3.Error, OverflowError) as exc:
            self.problem = str(exc) or "Could not complete the operation."
        except MemoryError:
            self.problem = "Not enough memory to complete this operation."
        finally:
            self.operation = None  # release any passphrase captured by the worker


class BackupJob(ArchiveJob):
    """Open Saved Pages on the worker thread, with its own SQLite connection."""

    def __init__(self, path: str, operation: Operation, parent: QWidget) -> None:
        def work(check: Check) -> Result:
            with SavedPages(path) as store:
                check()
                return operation(store, check)

        super().__init__(work, parent)
        self.undo = False


class BackupDialog(ToolDialog):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser, "Saved Pages Backup", 940, 664)
        self.browser = browser
        self.changed = False
        self.job: BackupJob | None = None
        self.plan: RestorePlan | None = None
        self.receipt: RestoreReceipt | None = None
        self.local_size = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(label("Saved Pages backup", "PaletteTitle"))
        header.addStretch()
        self.save = button("Create backup…", self.export)
        self.choose = button("Open backup…", self.choose_file, "Primary")
        header.addWidget(self.save)
        header.addWidget(self.choose)
        layout.addLayout(header)
        options = QHBoxLayout()
        self.protect = QCheckBox("Protect with a password")
        self.protect.setToolTip("Applies to new backups only. Protected files require OctoBrowse 4.0 or later.")
        options.addWidget(self.protect)
        self.format_hint = label("")
        self.format_hint.setWordWrap(True)
        options.addWidget(self.format_hint, 1)
        layout.addLayout(options)
        self.protect.toggled.connect(self._format)
        self._format()
        self.stack = QStackedWidget()
        self.start = label(
            "Create a backup or open one to review it.\n"
            "Notes, settings, passwords and browsing history stay out.\n\n"
            "Choose which sources to add. Copies already here will be skipped.\n"
            "No page will be visited, replaced or deleted when restoring.",
            "EmptyState",
        )
        self.start.setWordWrap(True)
        self.start.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(self.start)
        self.preview = QWidget()
        self._build_preview()
        self.stack.addWidget(self.preview)
        layout.addWidget(self.stack, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumHeight(6)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = label("Only open backups you trust. Local copies remain unencrypted.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        bottom = QHBoxLayout()
        self.undo = button("Undo last restore", self.undo_restore)
        self.undo.hide()
        self.selection = label("")
        self.selection.setWordWrap(True)
        bottom.addWidget(self.selection, 1)
        bottom.addWidget(self.undo)
        self.close_button = button("Close", self.reject)
        bottom.addWidget(self.close_button)
        self.restore = button("Restore selected", self.apply, "Primary")
        bottom.addWidget(self.restore)
        self.restore.hide()
        layout.addLayout(bottom)
        shortcut(self, "Ctrl+S", self.save.click)
        shortcut(self, "Ctrl+O", self.choose.click)
        shortcut(self, "Ctrl+F", self.search.setFocus)
        self.save.setToolTip("Write all saved versions to a verified file (Ctrl+S)")
        self.choose.setToolTip("Preview a backup before restoring (Ctrl+O)")

    def _format(self) -> None:
        self.format_hint.setText(
            "New backups use .octopagesx (4.0+). Only the exported file is encrypted."
            if self.protect.isChecked() else
            "New backups use .octopages (3.9+). Addresses and page text are unencrypted."
        )

    def _build_preview(self) -> None:
        layout = QVBoxLayout(self.preview)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.summary = label("")
        self.summary.setWordWrap(True)
        bar.addWidget(self.summary, 1)
        self.select_all = button("Select all", lambda: self.select("all"))
        self.select_new = button("New sources", lambda: self.select("new"))
        bar.addWidget(self.select_new)
        bar.addWidget(self.select_all)
        bar.addWidget(button("None", lambda: self.select("none")))
        layout.addLayout(bar)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        list_box = QVBoxLayout(left)
        list_box.setContentsMargins(0, 0, 8, 0)
        self.search = QLineEdit()
        self.search.setMaxLength(200)
        self.search.setPlaceholderText("Filter by title or address")
        self.search.setAccessibleName("Filter backup sources by title or address")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_sources)
        list_box.addWidget(self.search)
        self.sources = QListWidget()
        self.sources.setObjectName("SearchResults")
        self.sources.setAccessibleName("Sources to restore")
        self.sources.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sources.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.sources.itemChanged.connect(self._totals)
        self.sources.currentRowChanged.connect(self._source)
        list_box.addWidget(self.sources, 1)
        split.addWidget(left)
        detail = QWidget()
        box = QVBoxLayout(detail)
        box.setContentsMargins(12, 0, 0, 0)
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setObjectName("SourceUrl")
        self.address.setAccessibleName("Source address")
        box.addWidget(self.address)
        self.versions = QComboBox()
        self.versions.setAccessibleName("Inspect a backup or local version")
        self.versions.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.versions.currentIndexChanged.connect(self._version)
        compare = QHBoxLayout()
        compare.addWidget(self.versions, 1)
        self.compare = button("Compare with local", self._version)
        self.compare.setCheckable(True)
        compare.addWidget(self.compare)
        box.addLayout(compare)
        self.legend = label("−  Local current copy       +  Selected backup version")
        self.legend.hide()
        box.addWidget(self.legend)
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setObjectName("ReadingText")
        self.text.setAccessibleName("Version text preview")
        box.addWidget(self.text, 1)
        split.addWidget(detail)
        split.setSizes([340, 530])
        layout.addWidget(split, 1)
        self.keep = QCheckBox("Keep my current version for existing sources")
        self.keep.setChecked(True)
        self.keep.toggled.connect(self._totals)
        layout.addWidget(self.keep)

    def _run(self, description: str, operation: Operation, *, cancellable: bool = False, undo: bool = False) -> None:
        if self.job:
            return
        self.status.setText(description)
        self.job = job = BackupJob(self.browser.saved_pages.path, operation, self)
        job.undo = undo
        for control in (self.stack, self.undo, self.restore, self.save, self.choose, self.protect):
            control.setEnabled(False)
        self.close_button.setText("Cancel" if cancellable else "Close")
        self.close_button.setEnabled(cancellable)
        self.progress.show()
        self.browser.archive_workers.append(job)
        job.finished.connect(self._finished)
        job.start()

    def done(self, result: int) -> None:
        if self.job:
            if self.close_button.isEnabled():
                self.job.requestInterruption()
            return
        super().done(result)

    def _finished(self) -> None:
        job = self.job
        if not job:
            return
        self.job = None
        self.browser.archive_workers.remove(job)
        job.deleteLater()
        self.progress.hide()
        self.close_button.setText("Close")
        for control in (self.stack, self.undo, self.close_button, self.save, self.choose, self.protect):
            control.setEnabled(True)
        self._totals()
        if job.problem:
            self.status.setText(job.problem)
            return
        result = job.result
        if isinstance(result, RestorePlan):
            self.show_plan(result)
        elif isinstance(result, RestoreReceipt):
            self.changed = True
            self.receipt = result
            self._reset_preview()
            self.undo.show()
            self.start.setText(f"Restored {_copies(len(result.inserted))}.\n\nYour original copies are still here.")
            self.status.setText("Undo is available until you close this window or the collection changes.")
        elif job.undo:
            self.changed = True
            self.receipt = None
            self._reset_preview()
            self.undo.hide()
            self.start.setText(f"Restore undone. Removed only the {_copies(result)} added by that restore.")
            self.status.setText("Your previous versions are unchanged.")
        else:
            detail = "Password-protected." if self.protect.isChecked() else "Unencrypted. Keep the file private."
            self.status.setText(f"Backed up and verified {_copies(result)}. {detail}")

    def _reset_preview(self) -> None:
        self.plan = None
        self.sources.clear()
        self.versions.clear()
        self.text.clear()
        self.address.clear()
        self.stack.setCurrentWidget(self.start)
        self.selection.clear()
        self.restore.hide()

    def export(self) -> None:
        protected = self.protect.isChecked()
        suffix = protected_backup.SUFFIX if protected else SUFFIX
        name = f"OctoBrowse-{date.today().isoformat()}{suffix}"
        path, _ = QFileDialog.getSaveFileName(
            self, "Create Saved Pages backup", name, _PROTECTED if protected else _FILTER
        )
        if path:
            password = BackupPasswordDialog.ask(self, creating=True) if protected else None
            if protected and password is None:
                return
            self._run(
                "Writing and verifying all saved versions…",
                lambda store, check: write_backup(store, Path(path), password=password, check=check), cancellable=True,
            )

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open Saved Pages backup", "", _BOTH)
        if not path:
            return
        protected = Path(path).suffix.lower() == protected_backup.SUFFIX
        password = BackupPasswordDialog.ask(self, creating=False) if protected else None
        if protected and password is None:
            return

        def preview(store: SavedPages, check: Check) -> RestorePlan:
            incoming = read_backup(Path(path), password=password, check=check)
            check()
            return plan_restore(store.snapshot(), incoming)

        self._reset_preview()
        self._run("Checking the file and comparing it with local copies…", preview, cancellable=True)

    def show_plan(self, plan: RestorePlan) -> None:
        self.search.clear()
        self.plan = plan
        self.local_size = sum(len(item.page.text) for item in plan.local)
        duplicates = sum(bool(item.id) for item in plan.incoming)
        self.summary.setText(
            f"{len(plan.sources)} source{'' if len(plan.sources) == 1 else 's'}   ·   "
            f"{_copies(len(plan.incoming))}   ·   {duplicates} already here"
        )
        with QSignalBlocker(self.sources):
            self.sources.clear()
            for source in plan.sources:
                missing = source.missing
                tag = "Existing source" if source.current else "New source"
                text = f"{tag}   ·   {missing} to add" if missing else "Already here"
                title = " ".join(source.versions[-1].page.title.split())
                item = QListWidgetItem(f"{title}\n{text}")
                if missing:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Unchecked)
                else:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
                self.sources.addItem(item)
        self.keep.setChecked(True)
        self.keep.setVisible(any(s.current and s.missing for s in plan.sources))
        self.stack.setCurrentWidget(self.preview)
        self.restore.show()
        self.select_all.setText("Select all")
        self.select_new.setText("New sources")
        self.select("new")
        self.sources.setCurrentRow(0)
        self.sources.setFocus()

    def select(self, mode: str) -> None:
        if self.plan:
            with QSignalBlocker(self.sources):
                for i, source in enumerate(self.plan.sources):
                    if source.missing:
                        checked = not self.sources.item(i).isHidden() and (
                            mode == "all" or (mode == "new" and source.current is None)
                        )
                        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
                        self.sources.item(i).setCheckState(state)
            self._totals()

    def filter_sources(self) -> None:
        if self.plan is None:
            return
        terms = self.search.text().casefold().split()
        self.select_all.setText("Only shown" if terms else "Select all")
        self.select_new.setText("Only new shown" if terms else "New sources")
        first = -1
        for i, source in enumerate(self.plan.sources):
            fields = ((item.page.title + " " + item.page.url).casefold() for item in source.versions)
            match = not terms or any(all(term in text for term in terms) for text in fields)
            self.sources.item(i).setHidden(not match)
            if match and first < 0:
                first = i
        self.sources.setCurrentRow(first)
        self._totals()

    def _selected(self):
        if self.plan:
            for i, source in enumerate(self.plan.sources):
                if self.sources.item(i).checkState() == Qt.CheckState.Checked:
                    yield source

    def _totals(self) -> None:
        if not self.plan:
            return
        selected = list(self._selected())
        copies = sum(s.missing for s in selected)
        characters = sum(s.characters for s in selected)
        fits = len(self.plan.local) + copies <= MAX_COPIES and self.local_size + characters <= MAX_TOTAL_CHARS
        self.restore.setEnabled(copies > 0 and fits)
        hidden = sum(
            s.missing for i, s in enumerate(self.plan.sources)
            if self.sources.item(i).isHidden() and self.sources.item(i).checkState() == Qt.CheckState.Checked
        )
        extra = f"   ·   {hidden} hidden" if hidden else ""
        self.selection.setText(f"{_copies(copies)} selected   ·   {characters:,} characters{extra}")
        if not fits:
            self.status.setText("Select fewer sources to stay within 250 copies and 12 million characters.")
        elif not copies:
            self.status.setText("No additions selected. Copies already here are skipped.")
        elif any(s.current for s in selected):
            self.status.setText(
                "Missing versions will be placed before your current copy, even if their dates are later."
                if self.keep.isChecked() else
                "Versions after the last common copy can become current. Your local copies remain available."
            )
        else:
            self.status.setText("Only new sources are selected. Select an existing source to merge missing versions.")

    def _source(self, index: int) -> None:
        if self.plan is None or index < 0:
            self.address.clear()
            self.versions.clear()
            self.compare.hide()
            self.legend.hide()
            self.text.setPlainText("No matching sources.")
            return
        source = self.plan.sources[index]
        self.compare.setChecked(False)
        with QSignalBlocker(self.versions):
            self.versions.clear()
            for copy in reversed(source.versions):
                state = "Already here" if copy.id else "From backup"
                self.versions.addItem(f"{state}   ·   {copy.timestamp}", copy)
            if source.current:
                self.versions.addItem(f"Local current   ·   {source.current.timestamp}", source.current)
        self._version()

    def _version(self) -> None:
        copy = self.versions.currentData()
        if copy and self.plan:
            current = self.plan.sources[self.sources.currentRow()].current
            self.address.setText(copy.page.url)
            self.address.setCursorPosition(0)
            self.compare.setVisible(bool(current))
            self.compare.setEnabled(bool(current and copy.id != current.id))
            self.legend.setVisible(self.compare.isChecked() and self.compare.isEnabled())
            if self.compare.isChecked() and self.compare.isEnabled():
                self.compare.setText("View text")
                _difference_text(current, copy.page, [], self.browser.dark_mode, self.text)
                self.text.setAccessibleName("Changes from the local current copy to the backup version")
                return
            self.compare.setChecked(False)
            self.compare.setText("Compare with local")
            self.text.setAccessibleName("Version text preview")
            body = copy.page.text
            title = copy.page.title
            self.text.setPlainText(body if body.split("\n", 1)[0] == title else title + "\n\n" + body)

    def apply(self) -> None:
        plan = self.plan
        if plan and self.restore.isEnabled():
            ordered = plan.order({source.key for source in self._selected()}, keep_current=self.keep.isChecked())
            self._run("Restoring the selected sources…", lambda store, _check: store.restore(plan.local, ordered))

    def undo_restore(self) -> None:
        if receipt := self.receipt:
            self._run("Undoing this restore…", lambda store, _check: store.undo_restore(receipt), undo=True)
