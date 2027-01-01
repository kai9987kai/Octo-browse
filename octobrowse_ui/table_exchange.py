"""File pickers and native previews. No external viewers, automatic copies or active markup."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PyQt6.QtWidgets import QCheckBox, QFileDialog, QVBoxLayout, QWidget

from octobrowse import table_files
from octobrowse.number_report import validate_path
from octobrowse.table_report import Report
from octobrowse.tables import Table
from .reader_export import write_document
from .table_widgets import Grid, line
from .trail_tools import plain, wrap
from .widgets import ToolDialog, button, label

FILES = "Tables (*.octotable *.csv *.tsv)"
HTML = "Offline HTML (*.html *.htm)"
SNAPSHOT = "Table snapshot (*.octotable)"
FAILED = "Could not access an ordinary local file. Check the location, size and available space."


class ImportTable(ToolDialog):
    def __init__(self, parent: QWidget, side: int, path: Path):
        super().__init__(parent, "Preview table", 795, 555)
        self.path = path
        self.table: Table | None = None
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(11)
        box.addWidget(label(f"Open in {'AB'[side]}", "ReadingTitle"))
        self.header = QCheckBox("Use first row as field names")
        self.header.setChecked(True)
        self.header.setVisible(path.suffix.lower() != table_files.EXTENSION)
        self.header.toggled.connect(self._load)
        box.addWidget(self.header)
        box.addWidget(wrap("Only open public data. CSV and TSV use UTF-8. Spaces are normalized. "
                           "Formulas stay literal. Do not include subtotals when adding up a column."))
        self.grid = Grid("Review incoming table")
        box.addWidget(self.grid, 1)
        self.status = wrap("")
        box.addWidget(self.status)
        self.use = button("Use this table", self.accept, "Primary")
        box.addLayout(line(None, button("Cancel", self.reject), self.use))
        self._load()

    def _load(self) -> None:
        self.table = None
        self.grid.show_rows()
        try:
            t = self.table = table_files.read(self.path, header=self.header.isChecked())
            self.grid.show_rows(t.headings, t.rows)
            self.status.setText(f"{len(t.rows)} data rows  ·  {t.width} columns  ·  SHA-256 {t.fingerprint[:16]}…")
        except ValueError as exc:
            self.status.setText(str(exc))
        except (OSError, RuntimeError):
            self.status.setText(FAILED)
        self.use.setEnabled(self.table is not None)


class ExportTable(ToolDialog):
    """A snapshot is always a complete table. Reports start with counts only."""

    def __init__(self, parent: QWidget, source: Report | Table, eligible: Callable[[], bool]):
        super().__init__(parent, "Review offline export", 890, 610)
        self.source = source
        self.eligible = eligible
        self.snapshot = isinstance(source, Table)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(10)
        box.addWidget(label("Save the full table" if self.snapshot else f"Report   ·   {source.title}",
                            "ReadingTitle"))
        self.details = QCheckBox("Include the displayed data, field names, captions and table fingerprints")
        self.details.setVisible(not self.snapshot)
        self.details.toggled.connect(self.show_preview)
        box.addWidget(self.details)
        box.addWidget(wrap("Review before sharing. Cell text can contain private information or links. "
                           "No page addresses, file paths or browser identifiers are added."))
        self.preview = plain("Export notes")
        self.preview.setFixedHeight(113)
        box.addWidget(self.preview)
        self.grid = Grid("Export contents")
        box.addWidget(self.grid, 1)
        self.status = wrap("")
        box.addWidget(self.status)
        self.check = button("Check a file…", self.verify)
        self.save = button("Save snapshot…" if self.snapshot else "Save HTML…", self.write, "Primary")
        box.addLayout(line(self.check, None, button("Close", self.reject), self.save))
        self.show_preview()

    def show_preview(self) -> None:
        if isinstance(self.source, Table):
            t = self.source
            self.preview.setPlainText(f"{t.caption or 'Untitled'}   ·   {t.headers} header rows, "
                                      f"{len(t.rows)} data rows, {t.width} columns\n"
                                      f"All original cells and spans, including rows hidden by Explore filters.\n"
                                      f"SHA-256 {t.fingerprint}")
            self.grid.show_rows(t.headings, t.rows)
            self.status.setText("A .octotable file can reopen this full snapshot in either slot.")
        else:
            notes, heads, rows = self.source.preview(self.details.isChecked())
            self.preview.setPlainText("\n".join(notes))
            self.preview.moveCursor(self.preview.textCursor().MoveOperation.Start)
            self.grid.show_rows(heads, rows)
            self.status.setText("Check a file compares exact bytes at this disclosure level, without opening the page.")

    def _active(self) -> bool:
        return self.isVisible() and self.eligible()

    def verify(self) -> None:
        if not self._active():
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Check a local file", "", SNAPSHOT if self.snapshot else HTML)
        if not filename or not self._active():
            return
        path = Path(filename)
        try:
            if isinstance(self.source, Table):
                if path.suffix.lower() != table_files.EXTENSION:
                    raise ValueError("Choose a .octotable file.")
                same = table_files.read(path) == self.source
            else:
                same = self.source.matches(path, self.details.isChecked())
            self.status.setText("Exact match with this preview." if same else "The file differs from this preview.")
        except ValueError as exc:
            self.status.setText(str(exc))
        except (OSError, RuntimeError):
            self.status.setText(FAILED)

    def write(self) -> None:
        if not self._active():
            return
        filename, _ = QFileDialog.getSaveFileName(self, "Save a local file",
                                                  "Table.octotable" if self.snapshot else "Table report.html",
                                                  SNAPSHOT if self.snapshot else HTML)
        if not filename or not self._active():
            return
        try:
            if isinstance(self.source, Table):
                table_files.validate(Path(filename), existing=False)
                content = table_files.pack(self.source)
            else:
                validate_path(Path(filename), existing=False)
                content = self.source.render(self.details.isChecked())
            write_document(filename, (content,))
            self.status.setText("Saved. Use Check a file to compare with this preview.")
        except ValueError as exc:
            self.status.setText(str(exc))
        except (OSError, RuntimeError):
            self.status.setText(FAILED)
