"""Build and check Between editions and Share shifts reports without a command line.

Launch from trusted source with the desktop dependencies. Only local files selected
in this window are read. No browser instance or browsing profile is needed.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import QSignalBlocker, QThread, Qt
from PyQt6.QtGui import QIcon, QKeyEvent, QKeySequence
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QDoubleSpinBox, QFileDialog, QGridLayout, QLineEdit, QScrollArea,
    QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples import report_forms as forms, report_pairs  # noqa: E402
from octobrowse.table_files import read  # noqa: E402
from octobrowse_ui.chrome import colors, stylesheet  # noqa: E402
from octobrowse_ui.table_widgets import Grid, field, fill, line, picker  # noqa: E402
from octobrowse_ui.trail_tools import plain, wrap  # noqa: E402
from octobrowse_ui.widgets import ToolDialog, button, label  # noqa: E402

FILES = "Tables (*.csv *.tsv *.octotable)"
HTML = "Offline HTML (*.html *.htm)"
FAILURE = "Check the file location, format and size. Choose ordinary local files."


def percentage(name: str, initial: int) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setAccessibleName(name)
    box.setSuffix(" %")
    box.setRange(0, 100)
    box.setDecimals(2)
    box.setValue(initial)
    return box


def scrolling(owner: QWidget) -> tuple[QScrollArea, QVBoxLayout, QVBoxLayout]:
    """Keep the actions in reach even when both source grids need vertical room."""
    outer = QVBoxLayout(owner)
    outer.setContentsMargins(7, 4, 7, 5)
    outer.setSpacing(8)
    scroll = QScrollArea()
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    body = QWidget()
    inside = QVBoxLayout(body)
    inside.setSpacing(9)
    inside.setContentsMargins(1, 4, 1, 2)
    scroll.setWidget(body)
    outer.addWidget(scroll, 1)
    return scroll, inside, outer


class Work(QThread):
    """The calculation works on immutable snapshots. No worker can open a report or save a file."""

    def __init__(self, owner: QWidget, task: Callable):
        super().__init__(owner)
        self.task = task
        self.error = ""
        self.result = None

    def run(self):
        try:
            self.result = self.task()
        except (OSError, RuntimeError, UnicodeError):
            self.error = FAILURE
        except ValueError as exc:
            self.error = str(exc)
        except Exception:
            self.error = "Unable to prepare this report. Check the selected columns."


class Editor(QWidget):
    """Ordered copies with a separate, explicit column assignment per file."""

    def __init__(self, rates: bool):
        super().__init__()
        self.rates = rates
        self.maximum = 2 if rates else 12
        self.sources: tuple[forms.Source, ...] = ()
        self.notice = wrap("")
        self.example = button("Try example", self.load_example)
        self.add = button("Add files…", self.pick, "Primary")
        self.header = QCheckBox("Use header row")
        self.header.setChecked(True)
        self.header.setToolTip("Applies to the next CSV or TSV import. Snapshots keep their own headings.")
        self.clear = button("Clear", self.reset)
        self.files = Grid("Files in comparison order")
        self.files.setTabKeyNavigation(False)
        self.files.moved.connect(self.selected)
        self.files.setMinimumHeight(115 if rates else 150)
        self.previous = button("Move up", lambda: self.move(-1))
        self.next = button("Move down", lambda: self.move(1))
        self.remove = button("Remove", self.drop)
        self.autofill = button("Fill by heading", self.match)
        self.autofill.setToolTip("Use unique headings from this table to fill empty fields in the others.")
        self.current = label("", "ReadingTitle")
        self.names = ("Key 1", "Key 2", "Key 3") + (("Count", "Total") if rates else ("Value",))
        self.fields = []
        form = QGridLayout()
        for i, name in enumerate(self.names):
            combo = picker(name, width=83)
            combo.currentIndexChanged.connect(self.edit)
            self.fields.append(combo)
            form.addWidget(label(name), 0, i)
            form.addWidget(combo, 1, i)
            form.setColumnStretch(i, 1)
        self.grid = Grid("Normalized input cells")
        self.grid.setTabKeyNavigation(False)
        self.grid.setMinimumHeight(110)
        self.blend = percentage("Share of the B distribution in the starting mix", 50)
        self.limit = percentage("Maximum share that can move", 7)
        self.review = button("Review findings", self.calculate, "Primary")
        self.owner: Workspace
        self.scroll, layout, footer = scrolling(self)
        layout.addWidget(wrap(
            "Compare two tables. Use one row per group, whole counts and positive totals. "
            "Check that groups do not overlap." if rates else
            "Follow one value through 3–12 tables. Put the earliest first. "
            "Use up to three fields to identify the same row in each edition.", "ReviewTotals"))
        layout.addLayout(line(self.add, self.example, self.header, None, self.clear))
        layout.addWidget(self.files, 2)
        layout.addLayout(line(self.current, None, self.previous, self.next, self.remove))
        layout.addLayout(form)
        layout.addWidget(self.grid, 3)
        if rates:
            layout.addLayout(line(label("Starting mix from B"), self.blend, None,
                                  label("Maximum move"), self.limit))
        footer.addWidget(self.notice)
        footer.addLayout(line(self.autofill, None, self.review))
        self.reset()

    def reset(self):
        self.sources = ()
        self.blend.setValue(50)
        self.limit.setValue(7)
        self.header.setChecked(True)
        self.refresh(0)
        self.notice.setText("Try the example or choose public CSV, TSV or .octotable files. "
                            "Only the in-memory copies are used. Clear to start over.")

    def load_example(self):
        if self.sources:
            return
        self.sources = forms.practice(self.rates)
        self.refresh(0)
        self.notice.setText("Fictional dispatches. Select Review findings, then choose a row to see its source cells.")

    def pick(self):
        names, _ = QFileDialog.getOpenFileNames(self, "Choose local public tables", "", FILES)
        if not names:
            return
        if len(names) + len(self.sources) > self.maximum:
            self.notice.setText(f"Choose up to {self.maximum} tables in total. No tables added.")
            return
        header = self.header.isChecked()
        slots = (forms.EMPTY,) * len(self.fields)
        paths = tuple(Path(name).absolute() for name in names)

        def load():
            return tuple(forms.Source(p.name, read(p, header=header), slots) for p in paths)

        self.owner.start(load, self.append)

    def append(self, sources: tuple[forms.Source, ...]):
        index = len(self.sources)
        self.sources += sources
        self.refresh(index)
        self.notice.setText("Check the file order. Set the fields below the list for one table. "
                            "Fill by heading copies unique matches into blank slots. Check every choice.")
        self.fields[0].setFocus()

    def move(self, direction: int):
        i = self.files.currentIndex().row()
        j = i + direction
        if 0 <= i < len(self.sources) and 0 <= j < len(self.sources):
            ordered = list(self.sources)
            ordered[i], ordered[j] = ordered[j], ordered[i]
            self.sources = tuple(ordered)
            self.refresh(j)
            self.notice.setText("Order changed. Your field choices moved with the table.")

    def drop(self):
        i = self.files.currentIndex().row()
        if len(self.sources) == 1:
            self.reset()
        elif 0 <= i < len(self.sources):
            self.sources = self.sources[:i] + self.sources[i+1:]
            self.refresh(min(i, len(self.sources) - 1))
            self.notice.setText("Removed the in-memory copy. The original file is unchanged.")

    def match(self):
        i = self.files.currentIndex().row()
        if i < 0:
            return
        original = self.sources[i]
        before = sum(s.columns.count(forms.EMPTY) for s in self.sources)
        self.sources = tuple(s.fill_from(original) for s in self.sources)
        after = sum(s.columns.count(forms.EMPTY) for s in self.sources)
        self.refresh(i)
        self.notice.setText(f"Filled {before-after} empty fields using unique headings. "
                            "Check the keys and any renamed columns before reviewing.")

    def edit(self):
        i = self.files.currentIndex().row()
        if i >= 0:
            indices = tuple(box.currentIndex() - 1 for box in self.fields)
            updated = replace(self.sources[i], columns=indices)
            self.sources = self.sources[:i] + (updated,) + self.sources[i+1:]
            for box in self.fields:
                box.setToolTip(box.currentData(Qt.ItemDataRole.ToolTipRole) or "")
            self.refresh(i, choices=False)
            self.notice.setText("Use a separate field for each choice. Leave unused key slots empty in every table.")

    def refresh(self, index: int, *, choices: bool = True):
        count = len(self.sources)
        self.add.setEnabled(count < self.maximum)
        self.header.setEnabled(count < self.maximum)
        self.clear.setEnabled(bool(count))
        self.example.setEnabled(not count)
        self.autofill.setEnabled(count > 1)
        self.review.setEnabled(count >= (2 if self.rates else 3))
        rows = []
        for i, item in enumerate(self.sources):
            columns = tuple("—" if c == forms.EMPTY else field(item.table, c) for c in item.columns)
            rows.append(("AB"[i] if self.rates else str(i + 1), item.name, str(len(item.table.rows)), *columns))
        with QSignalBlocker(self.files):
            self.files.show_rows(("#", "Table", "Rows", "Key 1", "Key 2", "Key 3", *self.names[3:]),
                                 rows, current=(index, 0))
        if choices:
            self.selected(index if count else -1)

    def selected(self, i: int, _column: int = 0):
        self.previous.setEnabled(i > 0)
        self.next.setEnabled(0 <= i < len(self.sources) - 1)
        self.remove.setEnabled(i >= 0)
        self.current.setText(f"Table {'AB'[i] if self.rates else i+1}" if i >= 0 else "Choose columns")
        for combo in self.fields:
            combo.setEnabled(i >= 0)
        if i < 0:
            for combo in self.fields:
                fill(combo, ())
            self.grid.show_rows()
            return
        item = self.sources[i]
        t = item.table
        options = ["Choose…", *(field(t, c) for c in range(t.width))]
        for combo, c in zip(self.fields, item.columns, strict=True):
            fill(combo, options, c + 1)
        self.grid.show_rows(t.headings, t.rows)

    def calculate(self):
        self.owner.calculate(False)


class OriginalRows(ToolDialog):
    """Inspect a full local row without leaving the selected finding or reading the disk again."""

    def __init__(self, parent: QWidget, rows: tuple[forms.Line, ...]):
        super().__init__(parent, "Inspect source rows", 875, 508)
        self.values = Grid("All fields in the selected source rows")
        self.values.setTabKeyNavigation(False)
        self.field = plain("Complete selected reading")
        self.field.setFixedHeight(76)
        layout = QVBoxLayout(self)
        layout.addWidget(wrap("All fields from the captured rows, including fields unused in the report. "
                              "Choose a row to read its full value. Positions count physical cells and headers.",
                              "ReviewTotals"))
        layout.addWidget(self.values, 1)
        layout.addWidget(self.field)
        layout.addLayout(line(None, button("Close", self.accept)))
        initial = next((i for i, row in enumerate(rows) if row[2] in ("Count", "Value")), 0)
        self.values.moved.connect(lambda i, _: self.field.setPlainText(rows[i][4]))
        self.values.show_rows(("Table", "File", "Used as", "Field", "Reading", "Position"), rows, current=(initial, 4))
        self.values.setFocus()


class FieldComparison(ToolDialog):
    """Read two captured rows side by side while leaving the report and its selection intact."""

    def __init__(self, parent: QWidget, sources: tuple[forms.Source, ...], pairs: tuple[report_pairs.Pair, ...],
                 selected: int, rates: bool):
        super().__init__(parent, "Compare fields", 940, 604)
        self.sources, self.pairs, self.rates = sources, pairs, rates
        self.current: tuple[report_pairs.Field, ...] = ()
        self.picker = picker("Edition pair in input order")
        labels = [f"A   {i+1:02}   {sources[i].name}     →     B   {j+1:02}   {sources[j].name}"
                  for (i, _), (j, _) in pairs]
        fill(self.picker, labels, selected)
        self.picker.currentIndexChanged.connect(self.show_pair)
        self.only = QCheckBox("Changes and checks only")
        self.only.toggled.connect(self.show_pair)
        self.counts = wrap("", "ReviewTotals")
        self.values = Grid("Paired and unpaired source fields")
        self.values.setTabKeyNavigation(False)
        self.values.moved.connect(self.describe)
        self.readings = [plain(f"Original field {name}") for name in ("A", "B")]
        for view in self.readings:
            view.setFixedHeight(110)
        layout = QVBoxLayout(self)
        layout.addLayout(line(self.picker, self.only))
        layout.addWidget(self.counts)
        layout.addWidget(self.values, 1)
        layout.addLayout(line(*self.readings))
        layout.addWidget(wrap("Keys and selected measures use your mapping. Other fields need the same unique "
                              "heading. Check unmatched columns manually. Extra fields stay out of the report."))
        layout.addLayout(line(None, button("Close", self.accept)))
        self.show_pair()
        self.values.setFocus()

    def show_pair(self):
        self.picker.setToolTip(self.picker.currentData(Qt.ItemDataRole.ToolTipRole) or "")
        self.current = ()
        self.values.show_rows()
        for view in self.readings:
            view.clear()
        try:
            rows = report_pairs.compare(self.sources, self.pairs[self.picker.currentIndex()], rates=self.rates)
        except ValueError as exc:
            self.counts.setText(str(exc))
            return
        subset = tuple(r for r in rows if r.attention)
        self.current = subset if self.only.isChecked() else rows
        self.counts.setText(f"{len(rows)} fields    ·    {len(subset)} changes or checks    ·    "
                            f"{sum(r.basis == 'Unpaired' for r in rows)} unpaired")
        initial = next((i for i, row in enumerate(self.current) if row.basis in ("Value", "Count")), 0)
        self.values.show_rows(("Field", "Matched by", "Finding", "A", "B", "B − A"),
                              (r.summary for r in self.current), current=(initial, 0))

    def describe(self, row: int, _column: int):
        item = self.current[row]
        for name, view, addr, text in zip(("A", "B"), self.readings, (item.address_a, item.address_b),
                                          (item.a, item.b), strict=True):
            view.setPlainText(f"{name}   ·   {addr}\n{text}" if addr else f"{name}   ·   No paired field")


class Workspace(QWidget):
    """The output screen is always bound to one exact set of inputs and disclosure choice."""

    def __init__(self, rates: bool):
        super().__init__()
        self.job: Work | None = None
        self.result: forms.Review | None = None
        self.editor = Editor(rates)
        self.editor.owner = self
        self.stack = QStackedWidget()
        self.stack.addWidget(self.editor)
        self.output = QWidget()
        self.stack.addWidget(self.output)
        self.heading = wrap("", "ReviewTotals")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a group or scenario" if rates else "Find a key or finding")
        self.search.setAccessibleName("Filter findings in this window")
        self.search.setClearButtonEnabled(True)
        self.search.setMaxLength(256)
        self.search.textChanged.connect(self.populate)
        self.back = button("Back to fields", self.reset)
        self.matches = label("")
        self.summary = Grid("Findings")
        self.summary.setTabKeyNavigation(False)
        self.summary.moved.connect(self.inspect)
        self.summary.setMinimumHeight(145)
        self.caption = wrap("")
        self.original = button("Inspect rows…", self.show_source)
        self.pair_button = button("Compare fields…", self.compare_fields)
        self.pair_button.setToolTip("Select a row with a complete key that occurs once in each of two tables.")
        self.grid = Grid("Source cells")
        self.grid.setTabKeyNavigation(False)
        self.grid.setMinimumHeight(108)
        self.grid.moved.connect(self.selection)
        self.grid.activated.connect(lambda _: self.show_source())
        self.details = QCheckBox("Include details in the report")
        self.details.toggled.connect(self.calculate)
        self.message = wrap("")
        self.save = button("Save new HTML…", lambda: self.exchange(True), "Primary")
        self.check = button("Check file…", lambda: self.exchange(False))
        self.scroll, layout, footer = scrolling(self.output)
        layout.addWidget(self.heading)
        layout.addLayout(line(self.back, None, self.matches, self.search))
        layout.addWidget(self.summary, 11)
        layout.addLayout(line(self.caption, self.pair_button, self.original))
        layout.addWidget(self.grid, 9)
        footer.addWidget(self.details)
        footer.addWidget(self.message)
        footer.addLayout(line(self.check, None, self.save))
        self.waiting = QWidget()
        wait = QVBoxLayout(self.waiting)
        wait.addStretch()
        wait.addWidget(wrap("Preparing a local copy…", "ReviewTotals"))
        self.cancel = button("Cancel", self.stop)
        wait.addLayout(line(None, self.cancel, None))
        wait.addStretch()
        self.stack.addWidget(self.waiting)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.stack)

    def start(self, task: Callable, finish: Callable):
        if self.job is not None:
            return
        self.job = Work(self, task)
        self.finished = finish
        self.job.finished.connect(self.complete)
        self.cancelled = False
        self.stack.setCurrentWidget(self.waiting)
        self.cancel.setEnabled(True)
        self.cancel.setFocus()
        self.job.start()

    def stop(self):
        if self.job:
            # The bounded read or calculation may finish. Never install a cancelled result.
            self.cancelled = True
            self.cancel.setEnabled(False)

    def complete(self):
        job, self.job = self.job, None
        self.stack.setCurrentWidget(self.editor)
        if self.cancelled:
            self.reset()
            self.editor.notice.setText("Cancelled. Your input copies and column choices are unchanged.")
        elif job.error:
            self.reset()
            self.editor.notice.setText(job.error)
        else:
            self.finished(job.result)
        job.deleteLater()

    def reset(self):
        self.stack.setCurrentWidget(self.editor)
        self.result = None
        self.visible = ()
        self.original.setEnabled(False)
        self.pair_button.setEnabled(False)
        self.summary.show_rows()
        self.grid.show_rows()
        self.search.clear()
        self.heading.clear()
        self.caption.clear()
        self.message.clear()
        with QSignalBlocker(self.details):
            self.details.setChecked(False)
        self.editor.review.setFocus()

    def calculate(self, details: bool):
        source = self.editor
        blend, limit = (round(w.value() * 100) for w in (source.blend, source.limit))
        tables, rates = source.sources, source.rates
        self.start(lambda: forms.prepare(tables, rates=rates, blend=blend, limit=limit, details=details),
                   self.display)

    def display(self, result: forms.Review):
        selected = (self.summary.currentIndex().row(), self.grid.currentIndex().row())
        self.result = result
        self.heading.setText(result.title)
        self.stack.setCurrentWidget(self.output)
        self.populate()
        row, evidence = selected
        if 0 <= row < len(self.visible) and 0 <= evidence < len(self.visible[row].rows):
            self.summary.focus_cell(row, 0)
            self.grid.focus_cell(evidence, 0)
        self.scope()
        self.summary.setFocus()

    def scope(self, status: str = ""):
        if self.details.isChecked():
            note = "Includes identifiers, values, positions and table fingerprints. Check for private information."
        elif self.editor.rates:
            note = "Aggregate rates only. Group labels and source cells stay out of the file."
        else:
            note = "Counts only. Row labels, values and fingerprints stay out of the file."
        self.message.setText(f"{status} {note} Reports include every finding, even when filtered here.".strip())

    def populate(self):
        if self.result is None:
            return
        query = self.search.text().strip().casefold()
        self.visible = tuple(match for item in self.result.items if
                             (match := item.match(query, groups=self.editor.rates)) is not None)
        self.matches.setText(f"{len(self.visible)} of {len(self.result.items)}")
        self.summary.show_rows(self.result.columns, (item.overview for item in self.visible))
        if not self.visible:
            self.caption.setText("No matches. Clear the filter to see all findings.")
            self.grid.show_rows()
            self.original.setEnabled(False)
            self.pair_button.setEnabled(False)

    def inspect(self, row: int, _column: int):
        if self.result is not None and 0 <= row < len(self.visible):
            item = self.visible[row]
            self.caption.setText("Group shares and sources" if self.editor.rates else "Readings in edition order")
            self.grid.show_rows(self.result.evidence, item.rows)

    def origins(self) -> forms.Positions:
        i, j = self.summary.currentIndex().row(), self.grid.currentIndex().row()
        if self.result is not None and 0 <= i < len(self.visible) and 0 <= j < len(self.visible[i].origins):
            return self.visible[i].origins[j]
        return ()

    def selection(self, _row: int, _column: int):
        self.original.setEnabled(bool(self.origins()))
        self.pair_button.setEnabled(bool(self.pair_choices()[0]))

    def pair_choices(self) -> tuple[tuple[report_pairs.Pair, ...], int]:
        row = self.summary.currentIndex().row()
        if self.result is None or not 0 <= row < len(self.visible):
            return (), 0
        return report_pairs.choices(self.visible[row], self.grid.currentIndex().row(), rates=self.editor.rates)

    def compare_fields(self):
        pairs, selected = self.pair_choices()
        if not self.job and pairs and self.stack.currentWidget() == self.output:
            dialog = FieldComparison(self, self.editor.sources, pairs, selected, self.editor.rates)
            dialog.exec()
            dialog.deleteLater()

    def show_source(self):
        links = self.origins()
        if not self.job and links and self.stack.currentWidget() == self.output:
            rows = forms.inspect(self.editor.sources, links, rates=self.editor.rates)
            viewer = OriginalRows(self, rows)
            viewer.exec()
            viewer.deleteLater()

    def exchange(self, create: bool):
        result = self.result
        if self.job or result is None or self.stack.currentWidget() != self.output:
            return
        if create:
            name, _ = QFileDialog.getSaveFileName(self, "Save to a new HTML file", "", HTML,
                                                   options=QFileDialog.Option.DontConfirmOverwrite)
        else:
            name, _ = QFileDialog.getOpenFileName(self, "Check an existing HTML file", "", HTML)
        if not name or self.result is not result or self.job or not self.isVisible():
            return
        try:
            same = forms.compare_bytes(Path(name), result.html, create=create)
            if same:
                text = "Saved and verified." if create else "Exact match at the selected detail level."
            else:
                text = "The file differs from this report."
        except FileExistsError:
            text = "That name is in use. Choose a new file."
        except (ValueError, RuntimeError, OSError):
            text = FAILURE
        self.scope(text)


class Reports(ToolDialog):
    def __init__(self):
        super().__init__(None, "Table Reports · OctoBrowse 4.6", 1040, 785)
        self.setModal(False)
        self.setWindowIcon(QIcon(str(ROOT / "assets/octobrowse.ico")))
        self.tabs = QTabWidget()
        self.pages = (Workspace(False), Workspace(True))
        for title, page in zip(("Between editions", "Share shifts"), self.pages, strict=True):
            self.tabs.addTab(page, title)
        self.done_button = button("Close", self.close)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(17, 14, 17, 14)
        outer.addLayout(line(label("Table Reports", "ReadingTitle"), None, label("OctoBrowse  /  4.6")))
        outer.addWidget(self.tabs)
        outer.addLayout(line(label("Local copies only. Reopen to refresh."), None, self.done_button))
        self.set_theme(self.palette().window().color().lightness() < 128)

    def keyPressEvent(self, event: QKeyEvent):
        page = self.tabs.currentWidget()
        current = page.stack.currentWidget()
        keys = QKeySequence.StandardKey
        if event.key() == Qt.Key.Key_Escape and page.job:
            page.stop()
        elif event.key() == Qt.Key.Key_Escape and current is page.output:
            page.reset()
        elif current is page.output and event.matches(keys.Find):
            page.search.setFocus()
            page.search.selectAll()
        elif current is page.output and event.matches(keys.Save):
            page.save.click()
        elif current is page.editor and event.matches(keys.Open):
            page.editor.add.click()
        elif (current is page.editor and event.modifiers() == Qt.KeyboardModifier.ControlModifier
              and event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return)):
            page.editor.review.click()
        else:
            super().keyPressEvent(event)

    def set_theme(self, dark: bool):
        theme = colors(dark)
        self.setStyleSheet(stylesheet(theme, (ROOT / "assets/tab-close.svg").as_posix()) + f"""
            QScrollArea, QScrollArea > QWidget > QWidget {{ background: {theme.panel}; }}
            QTabWidget::pane {{ border: none; }}
            QTabBar::tab {{ min-width: 130px; padding: 9px; }}
            QTabBar::tab:selected {{ color: {theme.accent}; background: {theme.tint}; }}
            QDoubleSpinBox {{ padding: 7px; background: {theme.field}; border: 1px solid {theme.line};
                            color: {theme.text}; border-radius: 6px; }}
        """)

    def shutdown(self):
        for page in self.pages:
            if page.job is not None:
                page.stop()
                page.job.wait()

    def done(self, result: int):
        self.shutdown()
        super().done(result)


if __name__ == "__main__":
    app = QApplication([sys.argv[0]])
    window = Reports()
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    sys.exit(app.exec())
