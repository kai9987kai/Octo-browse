"""A chart, an equivalent accessible table and an inspector for one saved field."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QHeaderView, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from octobrowse.measurements import Quantity
from octobrowse.number_series import Row, Series
from octobrowse.number_trails import Choice, Collection
from octobrowse.saved_pages import SavedPage

from .chrome import Colors
from .number_plot import NumberPlot
from .reflow import fit_row
from .trail_review import picker
from .trail_tools import context, highlight, plain, single, tooltip, wrap
from .widgets import button


def _line() -> QBoxLayout:
    layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
    layout.setSpacing(7)
    return layout


class Inspector(QWidget):
    requested = pyqtSignal(str)

    def __init__(self, colors: Colors) -> None:
        super().__init__()
        self.colors = colors
        self.row: Row | None = None
        self.page: SavedPage | None = None
        self.pin: Choice | None = None
        self.example = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        self.title = wrap("", "ReadingTitle")
        self.location = wrap("")
        self.sample = picker("Choose one occurrence of a repeated field")
        self.sample.currentIndexChanged.connect(self.display)
        self.excerpt = plain("Original saved text around the selected reading")
        self.excerpt.setMinimumHeight(98)
        self.comparison = wrap("", "ReviewTotals")
        for widget in (self.title, self.location, self.sample, self.excerpt, self.comparison):
            layout.addWidget(widget, int(widget is self.excerpt))
        self.primary = _line()
        self.mark = button("Pin reading", lambda: self.requested.emit("pin"))
        self.mark.setToolTip("Manually compare this occurrence with any other reading of this field.")
        self.unpin = button("Unpin", self.forget)
        self.pair = button("Copy pair", lambda: self.requested.emit("pair"))
        self.pair.setToolTip("Copy the manual comparison and both full citations, including source addresses.")
        for control in (self.mark, self.unpin, self.pair):
            self.primary.addWidget(control)
        layout.addLayout(self.primary)
        self.actions = _line()
        self.cite = button("Copy citation", lambda: self.requested.emit("copy"))
        self.cite.setToolTip("Copy this field, title, full address, saved version, offsets and text hash.")
        self.note = button("New note…", lambda: self.requested.emit("note"))
        self.read = button("Read offline", lambda: self.requested.emit("read"))
        for control in (self.cite, self.note, self.read):
            self.actions.addWidget(control)
        layout.addLayout(self.actions)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def fit(self, width: int) -> None:
        fit_row(self.primary, width)
        fit_row(self.actions, width)

    def clear(self) -> None:
        self.row = self.pin = self.page = None
        self.sample.clear()
        self.excerpt.clear()
        self.comparison.clear()
        self.title.clear()
        self.location.clear()

    def show_row(self, row: Row, page: SavedPage, example: bool) -> None:
        self.row = row
        self.page = page
        self.example = example
        reading = row.reading
        edition = reading.edition
        self.title.setText(f"#{edition.copy_id}   ·   {single(edition.title, 58)}")
        self.title.setToolTip(tooltip(edition.title))
        self.location.setText(f"{edition.stamp}   ·   {single(edition.url, 46)}")
        self.location.setToolTip(tooltip(edition.url))
        self.note.setVisible(not example)
        self.read.setVisible(not example)
        self.sample.blockSignals(True)
        self.sample.clear()
        if reading.count > 1:
            for i, item in enumerate(reading.samples, 1):
                value = item.raw if item.quantity else "Unrecognized"
                self.sample.addItem(f"Field {i} of {reading.count:,}   ·   {value}")
        self.sample.setVisible(reading.count > 1)
        self.sample.blockSignals(False)
        self.display()

    def choice(self) -> Choice | None:
        if not self.row or not self.row.reading.samples:
            return None
        choice = Choice(self.row.reading, max(0, self.sample.currentIndex()))
        try:
            _ = choice.field
        except ValueError:
            return None
        return choice

    def display(self) -> None:
        if not self.row or not self.page:
            return
        text = self.page.page.text
        reading = self.row.reading
        choice = self.choice()
        if choice:
            item = reading.inspect(self.page, choice.occurrence)
            spans = context(text, item.start, item.end, ((item.literal, True),))
            highlight(self.excerpt, spans, self.colors.accent, self.colors.tint)
        elif reading.samples:
            item = reading.samples[max(0, self.sample.currentIndex())]
            self.excerpt.setPlainText(text[max(0, item.start - 80):item.start + 320])
        else:
            self.excerpt.setPlainText(text[:400] + ("…" if len(text) > 400 else ""))
        self.cite.setEnabled(bool(choice))
        self.note.setEnabled(bool(choice) and not self.example)
        self.mark.setEnabled(bool(choice) and choice != self.pin)
        self.unpin.setVisible(bool(self.pin))
        self.pair.setVisible(bool(self.pin))
        self.pair.setEnabled(bool(choice) and choice != self.pin)
        if self.pin and choice and choice != self.pin:
            caption = self.pin.compare(choice)
        elif self.pin:
            caption = "Pinned   " + self.pin.describe() + "   ·   Choose another reading."
        elif reading.count > 1:
            limit = f" First {len(reading.samples)} shown." if reading.count > len(reading.samples) else ""
            caption = "Repeated label. Choose a field for a manual comparison." + limit
        elif reading.value:
            caption = f"{reading.value.display()}   ·   {self.row.compared.description}"
        else:
            caption = "Field missing in this edition." if not reading.count else "No supported amount in this field."
        self.comparison.setText(caption)

    def forget(self) -> None:
        self.pin = None
        self.display()


class Results(QWidget):
    selected = pyqtSignal(object)
    updated = pyqtSignal()

    def __init__(self, colors: Colors) -> None:
        super().__init__()
        self.data: Collection | None = None
        self.series: Series | None = None
        self.limit: Quantity | None = None
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(8)
        self.top = _line()
        self.source = picker("Choose a saved source or the latest edition of each")
        self.source.currentIndexChanged.connect(self.update_series)
        self.top.addWidget(self.source, 1)
        self.switch = button("Latest per source", self.switch_view)
        self.switch.setToolTip("Switch between the latest saved copies and the selected source’s history.")
        self.next_change = button("Next change", lambda: self.jump("change"))
        self.next_crossing = button("Next crossing", lambda: self.jump("crossing"))
        self.next_gap = button("Next gap", lambda: self.jump("gap"))
        self.options = _line()
        for control in (self.switch, self.next_change, self.next_crossing, self.next_gap):
            self.options.addWidget(control)
        self.top.addLayout(self.options)
        self.layout_box.addLayout(self.top)
        self.hint = wrap("")
        self.layout_box.addWidget(self.hint)
        self.chart = NumberPlot(colors)
        self.chart.chosen.connect(self.select)
        self.layout_box.addWidget(self.chart)
        self.panes = _line()
        self.panes.setSpacing(14)
        self.table = QTableWidget(0, 4)
        self.table.setObjectName("Review")
        self.table.setAccessibleName("Edition, observed value, change from preceding edition and upper limit")
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setTabKeyNavigation(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(max(36, self.fontMetrics().height() + 16))
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(196)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(62)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, max(73, self.fontMetrics().horizontalAdvance("At limit") + 26))
        self.table.currentCellChanged.connect(self.inspect)
        self.table.itemActivated.connect(self.open_history)
        self.detail = Inspector(colors)
        self.panes.addWidget(self.table, 6)
        self.panes.addWidget(self.detail, 5)
        self.layout_box.addLayout(self.panes, 1)
        self.hide()

    def fit(self, width: int) -> None:
        fit_row(self.options, width)
        fit_row(self.top, width, minimum=715)
        stacked = fit_row(self.panes, width, minimum=824)
        self.detail.fit(width if stacked else (width - 14) * 5 // 11)
        self.table.setMaximumHeight(290 if stacked else 16777215)

    def clear(self) -> None:
        self.series = self.data = None
        self.limit = None
        self.detail.clear()
        self.chart.load(None)
        self.table.setRowCount(0)
        self.source.clear()
        self.hide()

    def load(self, data: Collection, limit: Quantity | None) -> None:
        self.clear()
        self.data = data
        self.limit = limit
        self.source.blockSignals(True)
        matches = data.matches()
        for index, item in enumerate(data.sources):
            text = single(item.latest.title or item.latest.url, 46)
            self.source.addItem(f"{index + 1}   ·   {text}   ·   {item.summary()}", index)
            self.source.setItemData(index, tooltip(item.latest.url), Qt.ItemDataRole.ToolTipRole)
        self.source.addItem(f"Latest per source   ·   {len(data.sources)} total", -1)
        self.source.setCurrentIndex(data.sources.index(matches[0]) if matches else 0)
        self.source.blockSignals(False)
        self.show()
        self.update_series()

    def update_series(self) -> None:
        if self.data is None or self.source.currentIndex() < 0:
            return
        index = self.source.currentData()
        trail = self.data.sources[index] if index >= 0 else None
        series = self.series = Series.select(self.data, trail, self.limit)
        self.switch.setVisible(len(self.data.sources) > 1 or series.latest)
        self.switch.setText("Show history" if series.latest else "Latest per source")
        self.chart.load(series)
        plot = self.chart.plot
        legend = ("Changes refer to each source’s own history. Press Enter on a row to see it."
                  if series.latest else "Saved order. Dashes mark gaps.")
        if plot:
            legend += f"   ·   {plot.low.kind}   ·   {plot.low.display()} to {plot.high.display()}"
            if plot.low.kind == "Clock":
                legend += "   ·   Same-day clock differences only"
        if self.limit:
            if plot and plot.limit is not None:
                legend += f"   ·   Dashed line at {self.limit.display()}"
            else:
                legend += "   ·   No reading in the limit’s units"
        self.hint.setText(legend)
        self.next_change.setEnabled(bool(self.indices("change")))
        self.next_gap.setEnabled(bool(self.indices("gap")))
        self.next_crossing.setVisible(self.limit is not None and not series.latest)
        self.next_crossing.setEnabled(bool(self.indices("crossing")))
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setHorizontalHeaderLabels(("Source" if series.latest else "Edition", "Observed", "Change", "Limit"))
        self.table.setColumnHidden(3, not self.limit)
        self.table.setRowCount(len(series.rows))
        for i, row in enumerate(series.rows):
            edition = row.reading.edition
            label = (f"{row.number}  ·  {single(edition.title or edition.url, 64)}" if series.latest
                     else f"v{row.index + 1}  ·  {edition.stamp[:10]}")
            cells = (label, row.reading.display, row.compared.description, row.limit_status(self.limit))
            for j, cell in enumerate(cells):
                item = QTableWidgetItem(cell)
                hint = self.chart.describe(i)
                if series.latest:
                    hint = f"{edition.title}   ·   {edition.url}   ·   {hint}"
                item.setToolTip(tooltip(hint))
                self.table.setItem(i, j, item)
        self.table.setCurrentCell(-1, -1)
        self.table.blockSignals(False)
        self.updated.emit()
        self.select(0 if series.latest else len(series.rows) - 1)

    def open_history(self, item: QTableWidgetItem) -> None:
        if self.series and self.series.latest:
            self.source.setCurrentIndex(item.row())
            self.table.setFocus()

    def switch_view(self) -> None:
        if self.series is None:
            return
        if self.series.latest:
            if self.table.currentRow() >= 0:
                self.source.setCurrentIndex(self.table.currentRow())
        else:
            source = self.source.currentIndex()
            self.source.setCurrentIndex(self.source.findData(-1))
            self.select(source)
        self.table.setFocus()

    def select(self, index: int) -> None:
        if self.series and 0 <= index < len(self.series.rows):
            self.table.setCurrentCell(index, 0)

    def inspect(self, index: int) -> None:
        if self.series and 0 <= index < len(self.series.rows):
            self.chart.select(index)
            self.selected.emit(self.series.rows[index])

    def indices(self, which: str) -> tuple[int, ...]:
        if not self.series:
            return ()
        if which == "crossing":
            return self.series.crossings()
        if which == "gap":
            return tuple(i for i, row in enumerate(self.series.rows)
                         if not row.reading.value or row.compared.status == "Different units")
        return tuple(i for i, row in enumerate(self.series.rows) if row.compared.changed)

    def jump(self, which: str) -> None:
        if indices := self.indices(which):
            self.select(next((i for i in indices if i > self.table.currentRow()), indices[0]))
