"""Review the exact copies and optional per-source notes going into one HTML file."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from PyQt6.QtCore import QIODevice, QSaveFile, QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QListWidget, QListWidgetItem,
    QPlainTextEdit, QVBoxLayout, QWidget,
)

from octobrowse.offline_reader import Chapter, group_notes, reader_html
from octobrowse.saved_pages import SavedPages, source_key
from octobrowse.workspace_review import WorkspaceReview

from .saved import STORAGE_ERRORS
from .widgets import ToolDialog, button, label


def write_reader(path: str, name: str, chapters: list[Chapter]) -> None:
    """Commit only a complete, explicitly named HTML document."""
    if Path(path).suffix.lower() not in (".htm", ".html"):
        raise ValueError("Choose a file name ending in .html or .htm.")
    write_document(path, reader_html(name, chapters))


def write_document(path: str, sections: Iterable[str]) -> None:
    """Atomically write text chunks already reviewed in a native export tool."""
    output = QSaveFile(path)
    output.setDirectWriteFallback(False)
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    try:
        for section in sections:
            data = section.encode("utf-8")
            if output.write(data) != len(data):
                raise OSError(output.errorString())
        if not output.commit():
            raise OSError(output.errorString())
    except Exception:
        output.cancelWriting()
        raise


class ReaderExportDialog(ToolDialog):
    def __init__(
        self, parent: QWidget, store: SavedPages, review: WorkspaceReview, notes: list[dict],
        selected_id: int | None = None,
    ) -> None:
        super().__init__(parent, "Export Offline Reader", 930, 650)
        self.store = store
        self.name = review.name
        self.sources = [s for s in review.sources if s.versions]
        self.choices = [s.versions[0] for s in self.sources]
        grouped = group_notes(notes)
        self.notes = [grouped.get(source_key(s.url), ()) for s in self.sources]
        self.included: set[int] = set()
        self.failed: set[int] = set()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(label("Export an offline reader", "PaletteTitle"))
        intro = label(
            f"{self.name}   ·   Choose one version per checked source. Only sources with saved text appear here."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        columns = QHBoxLayout()
        columns.setSpacing(18)
        left = QVBoxLayout()
        actions = QHBoxLayout()
        actions.addWidget(button("Select all", lambda: self._select_all(True)))
        actions.addWidget(button("Clear selection", lambda: self._select_all(False)))
        actions.addStretch()
        left.addLayout(actions)
        self.list = QListWidget()
        self.list.setAccessibleName("Sources to export")
        self.list.setObjectName("SearchResults")
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        left.addWidget(self.list, 1)
        columns.addLayout(left, 2)

        right = QVBoxLayout()
        self.version = QComboBox()
        self.version.setAccessibleName("Saved version to export")
        right.addWidget(self.version)
        self.with_notes = QCheckBox("Include source notes")
        self.with_notes.setToolTip("Includes every note for this address. Notes may refer to other versions.")
        right.addWidget(self.with_notes)
        self.preview = QPlainTextEdit()
        self.preview.setObjectName("ReadingText")
        self.preview.setAccessibleName("Preview of the selected version and included notes")
        self.preview.setReadOnly(True)
        self.preview.document().setDocumentMargin(14)
        right.addWidget(self.preview, 1)
        columns.addLayout(right, 3)
        layout.addLayout(columns, 1)
        privacy = label(
            "This printable HTML file is unencrypted. It includes the workspace name, selected page addresses, "
            "text and any notes you include. Review the preview before sharing."
        )
        privacy.setWordWrap(True)
        layout.addWidget(privacy)
        self.status = label("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        footer = QHBoxLayout()
        self.summary = label("")
        footer.addWidget(self.summary, 1)
        footer.addWidget(button("Cancel", self.reject))
        self.save = button("Save HTML…", self._save, "Primary")
        footer.addWidget(self.save)
        layout.addLayout(footer)

        initial = self.choices.index(selected_id) if selected_id in self.choices else 0
        for row, _source in enumerate(self.sources):
            item = QListWidgetItem()
            item.setCheckState(Qt.CheckState.Checked if row == initial else Qt.CheckState.Unchecked)
            self.list.addItem(item)
            self._label(row)
        self.list.currentRowChanged.connect(self._select)
        self.list.itemChanged.connect(self._sync)
        self.with_notes.toggled.connect(self._notes_changed)
        self.version.currentIndexChanged.connect(self._version_changed)
        if self.sources:
            self.list.setCurrentRow(initial)
        self._sync()
        self.list.setFocus()

    def _label(self, row: int) -> None:
        source = self.sources[row]
        version = len(source.versions) - source.versions.index(self.choices[row])
        description = f"Version {version}"
        if row in self.included:
            count = len(self.notes[row])
            description += f"   ·   {count} note{'s' if count != 1 else ''}"
        with QSignalBlocker(self.list):
            self.list.item(row).setText(f"{source.title}\n{description}")

    def _select_all(self, checked: bool) -> None:
        self.list.blockSignals(True)
        try:
            for row in range(self.list.count()):
                self.list.item(row).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        finally:
            self.list.blockSignals(False)
        self._sync()

    def _checked(self) -> list[int]:
        return [i for i in range(self.list.count()) if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def _sync(self) -> None:
        rows = self._checked()
        count = len(rows)
        row = self.list.currentRow()
        # An unchecked source loses its opt-in. Reselecting all sources
        # should never bring previously deselected commentary back.
        removed = self.included.difference(rows)
        self.included.difference_update(removed)
        for index in removed:
            self._label(index)
        if row in removed:
            self.with_notes.setChecked(False)
        notes = sum(len(self.notes[row]) for row in rows if row in self.included)
        self.summary.setText(
            f"{count} source{'s' if count != 1 else ''} selected   ·   {notes} note{'s' if notes != 1 else ''}"
        )
        self.with_notes.setEnabled(row in rows and bool(self.notes[row]))
        invalid = bool(self.failed.intersection(rows))
        self.save.setEnabled(bool(rows) and not invalid)
        self.status.setText("Choose a different version or uncheck the unavailable source." if invalid else "")
        self.status.setVisible(invalid)

    def _select(self, row: int) -> None:
        if row < 0:
            return
        source = self.sources[row]
        self.version.blockSignals(True)
        self.with_notes.blockSignals(True)
        try:
            self.version.clear()
            for i, copy_id in enumerate(source.versions):
                self.version.addItem(f"Version {len(source.versions) - i}   ·   Copy #{copy_id}", copy_id)
            self.version.setCurrentIndex(self.version.findData(self.choices[row]))
            count = len(self.notes[row])
            self.with_notes.setText(f"Include {count} note{'s' if count != 1 else ''} for this source")
            self.with_notes.setChecked(row in self.included)
        finally:
            self.version.blockSignals(False)
            self.with_notes.blockSignals(False)
        self._preview(row)

    def _version_changed(self) -> None:
        row = self.list.currentRow()
        if row >= 0 and self.version.currentData() in self.sources[row].versions:
            self.choices[row] = self.version.currentData()
            self._preview(row)

    def _notes_changed(self, enabled: bool) -> None:
        row = self.list.currentRow()
        if row < 0:
            return
        if enabled and row in self._checked():
            self.included.add(row)
        else:
            self.included.discard(row)
        self._preview(row)

    def _chapter(self, row: int) -> Chapter:
        source = self.sources[row]
        chosen = self.choices[row]
        copy = self.store.get(chosen)
        if (
            copy is None or copy.id != chosen or chosen not in source.versions
            or source_key(copy.page.url) != source_key(source.url)
        ):
            raise ValueError("This version is no longer available. Reopen the workspace to refresh saved copies.")
        return Chapter(copy, self.notes[row] if row in self.included else ())

    def _preview(self, row: int) -> None:
        try:
            self.preview.setPlainText(self._chapter(row).preview())
            self.failed.discard(row)
        except STORAGE_ERRORS as exc:
            self.preview.setPlainText(f"Could not load this version.\n{exc}")
            self.failed.add(row)
        self._label(row)
        self._sync()

    def _save(self) -> None:
        rows = self._checked()
        if not rows or self.failed.intersection(rows):
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Offline Reader", "offline-reader.html", "HTML files (*.html *.htm)",
        )
        if not path:
            return
        try:
            # Read the exact reviewed IDs again after the native file dialog.
            # Never silently substitute a newer version or omit a deleted one.
            chapters = []
            for row in rows:
                try:
                    chapters.append(self._chapter(row))
                except STORAGE_ERRORS:
                    self.list.setCurrentRow(row)
                    self._preview(row)
                    return
            write_reader(path, self.name, chapters)
        except STORAGE_ERRORS as exc:
            self.status.setText(f"Could not save the reader. {exc}")
            self.status.show()
            return
        self.accept()
