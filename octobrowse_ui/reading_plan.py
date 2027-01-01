"""Walk through the fewest saves that show a selected set of count histories and order changes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QLineF, QPointF, QRectF, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QHBoxLayout, QListWidget, QListWidgetItem, QSizePolicy, QVBoxLayout, QWidget,
)

from octobrowse.reading_plan import ReadingPlan
from .reflow import fit_row, fit_scroll
from .revision_detail import combo
from .trail_tools import TrailWindow, plain, wrap
from .widgets import button, label

if TYPE_CHECKING:
    from .revision_map import RevisionDialog


@dataclass(frozen=True, slots=True)
class Itinerary:
    """Two numeric plans, tied to one row of one map and its current filter."""

    group: ReadingPlan
    single: ReadingPlan
    row: int
    only: bool

    @property
    def active(self) -> ReadingPlan:
        return self.single if self.only else self.group

    def target(self, i: int) -> tuple[int, int, int | None]:
        plan = self.active
        why = plan.evidence(i)
        return (why.row if why else self.row, plan.stops[i],
                why.turn.before if why and why.turn else None)


class ReadingBar(QWidget):
    """Review a chosen plan without reopening it between stops."""

    requested = pyqtSignal(int)

    def __init__(self, end_plan):
        super().__init__()
        self.itinerary: Itinerary | None = None
        self.stop = combo("Reading plan stop")
        self.stop.activated.connect(self.requested)
        self.back = button("← Previous", lambda: self.requested.emit(self.stop.currentIndex() - 1))
        self.ahead = button("Next →", lambda: self.requested.emit(self.stop.currentIndex() + 1))
        self.back.setAccessibleName("Previous reading plan stop")
        self.ahead.setAccessibleName("Next reading plan stop")
        self.show_here = button("Show", lambda: self.requested.emit(self.stop.currentIndex()))
        self.show_here.setToolTip("Return to the current stop after inspecting another paragraph or version")
        self.show_here.setAccessibleName("Show current reading plan stop again")
        self.end = button("End plan", end_plan)
        self.buttons = QHBoxLayout()
        for w in (self.back, self.ahead, self.show_here, self.end):
            self.buttons.addWidget(w)
        self.line = QHBoxLayout(self)
        self.line.setContentsMargins(0, 0, 0, 0)
        self.line.addWidget(self.stop, 1)
        self.line.addLayout(self.buttons)
        self.hide()

    def fit(self, width):
        fit_row(self.line, width, minimum=670)

    def clear(self):
        self.itinerary = None
        self.stop.clear()
        self.hide()

    def begin(self, itinerary: Itinerary, i: int):
        self.itinerary = itinerary
        plan = itinerary.active
        self.stop.clear()
        n = len(plan.stops)
        for j, version in enumerate(plan.stops):
            if j == 0 or j == n - 1:
                reason = "First save" if j == 0 else "Last save"
            else:
                reason = plan.reasons[j - 1].describe()
            self.stop.addItem(f"Stop {j + 1} of {n}    ·    v{version + 1}    /    {reason}")
        self.point_to(i)
        self.show()

    def point_to(self, i: int):
        self.stop.setCurrentIndex(i)
        self.stop.setToolTip(self.stop.currentText())
        self.back.setEnabled(i > 0)
        self.ahead.setEnabled(i < self.stop.count() - 1)


class Stops(QWidget):
    """Selected editions and the available range for the current choice."""

    selected = pyqtSignal(int)
    moved = pyqtSignal(int)

    def __init__(self, colors):
        super().__init__()
        self.colors = colors
        self.plan: ReadingPlan | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Visits in save order")
        self.setToolTip("Select a solid stop or move the current one to a hollow circle. "
                        "Left and Right select stops. The menu below lists the alternatives.")
        self.setFixedHeight(78)

    def show_plan(self, plan: ReadingPlan, index: int):
        self.plan, self.index = plan, index
        self.setAccessibleDescription(
            f"Stop {index + 1} of {len(plan.stops)}, version {plan.stops[index] + 1}. Left or Right selects a stop."
        )
        self.update()

    def stop_x(self, version: int) -> float:
        return 28 + (self.width() - 56) * version / (self.plan.versions - 1)

    def keyPressEvent(self, event):
        if self.plan and not event.modifiers():
            end = len(self.plan.stops) - 1
            keys = {Qt.Key.Key_Home: 0, Qt.Key.Key_End: end, Qt.Key.Key_Left: max(self.index - 1, 0),
                    Qt.Key.Key_Right: min(self.index + 1, end)}
            if event.key() in keys:
                self.selected.emit(keys[event.key()])
                return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        plan = self.plan
        if plan and event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            x = event.position().x()
            target = min(range(plan.versions), key=lambda i: abs(x - self.stop_x(i)))
            if target in plan.stops:
                self.selected.emit(plan.stops.index(target))
            elif target in plan.options(self.index):
                self.moved.emit(target)

    def paintEvent(self, event):
        plan = self.plan
        if plan is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.colors
        p.setPen(QPen(QColor(c.accent if self.hasFocus() else c.line)))
        p.setBrush(QColor(c.base))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 9, 9)
        here = plan.stops[self.index]
        options = plan.options(self.index)
        step = self.stop_x(1) - self.stop_x(0)
        p.setPen(QPen(QColor(c.line), 2))
        p.drawLine(QLineF(self.stop_x(0), 38, self.stop_x(plan.versions - 1), 38))
        if len(options) > 1:
            p.setPen(QPen(QColor(c.success), 2, Qt.PenStyle.DotLine))
            p.drawLine(QLineF(self.stop_x(options[0]), 38, self.stop_x(options[-1]), 38))
        chosen = set(plan.stops)
        for i in range(plan.versions):
            x = self.stop_x(i)
            ink = c.accent if i in chosen else c.success if i in options else c.subtle
            p.setPen(QPen(QColor(ink), 2 if step >= 6 else 1))
            if i not in chosen and i not in options:
                p.drawLine(QLineF(x, 36, x, 40))
            elif step < 14:
                p.drawLine(QLineF(x, 28, x, 48 if i in chosen else 38))
            else:
                p.setBrush(QColor(ink if i in chosen else c.panel))
                p.drawEllipse(QPointF(x, 38), 5, 5)
            if step >= 49 or i in (0, plan.versions - 1):
                p.setPen(QColor(c.text if i in chosen else c.subtle))
                p.drawText(QRectF(x - 25, 49, 50, 24), Qt.AlignmentFlag.AlignCenter, f"v{i + 1}")
        x = self.stop_x(here)
        p.setPen(QPen(QColor(c.accent), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(x, 38), 10, 10)
        p.drawText(QRectF(x - 26, 2, 52, 24), Qt.AlignmentFlag.AlignCenter, f"v{here + 1}")
        p.end()


class ReadingDialog(TrailWindow):
    def __init__(self, parent: RevisionDialog, all_shown: ReadingPlan, one: ReadingPlan):
        super().__init__(parent.browser, "Reading plan", 865, 620)
        self.owner = parent
        self.chart = parent.data
        self.row = parent.detail.row
        self.route: tuple[int, int, int | None] | None = None
        self.all_shown = all_shown
        self.one = one
        header = QHBoxLayout()
        self.title = label("", "PaletteTitle")
        self.only = QCheckBox("This paragraph only")
        self.only.setToolTip(f"Limit the plan to row {self.row + 1}.")
        self.only.setVisible(all_shown.paragraphs > 1)
        self.only.toggled.connect(self.switch)
        header.addWidget(self.title, 1)
        header.addWidget(self.only)
        self.include = button("Include saves…", self.choose_saves)
        self.include.setToolTip("Find the shortest plan through one or more specific saves. Preview changes first.")
        self.include.setEnabled(all_shown.versions > 2)
        header.addWidget(self.include)
        self.header = header
        self.content.addLayout(header)
        self.scope = wrap("")
        self.content.addWidget(self.scope)
        self.strip = Stops(self.colors)
        self.content.addWidget(self.strip)
        self.columns = QHBoxLayout()
        self.columns.setSpacing(16)
        self.list = QListWidget()
        self.list.setAccessibleName("Selected saves and reasons")
        self.list.setUniformItemSizes(True)
        self.list.setMinimumSize(190, 132)
        self.list.currentRowChanged.connect(self.pick)
        self.strip.selected.connect(self.list.setCurrentRow)
        self.strip.moved.connect(self.move_stop)
        self.columns.addWidget(self.list, 4)
        self.detail = QWidget()
        right = QVBoxLayout(self.detail)
        right.setContentsMargins(0, 0, 0, 0)
        self.heading = wrap("", "ReadingTitle")
        self.reason = wrap("")
        self.quote = plain("Paragraph behind this choice")
        self.quote.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.quote.setMinimumHeight(110)
        self.choice = combo("Which edition to inspect at this stop")
        self.choice.currentIndexChanged.connect(self.change)
        self.hint = wrap("")
        for widget in (self.heading, self.reason, self.quote, self.choice, self.hint):
            right.addWidget(widget, int(widget is self.quote))
        self.columns.addWidget(self.detail, 6)
        self.content.addLayout(self.columns, 1)
        self.content.addWidget(wrap("Keep both ends and visit each uninterrupted count, including zero. "
                                    "When two paragraphs switch order in adjacent saves, inspect both saves. "
                                    "Other edits may lie outside this plan."))
        self.restore = button("Reset choices", self.reset)
        self.copy = button("Copy plan", self.copy_plan)
        self.copy.setToolTip("Copy local version numbers and reasons. No quotations, titles or addresses.")
        self.trace = button("Show in map →", self.show_stop, "Primary")
        for i, control in enumerate((self.restore, self.copy, self.trace), 1):
            self.bar.insertWidget(i, control)
        self.status.setText("Nothing will be changed in Saved Pages.")
        self.plan = self.all_shown
        self.reset()
        self.list.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "choice"):
            width = event.size().width() - 68
            fit_row(self.header, width)
            stacked = fit_row(self.columns, width, minimum=625)
            self.list.setMaximumHeight(183 if stacked else 16_777_215)
            fit_scroll(self.scroll, self.detail)
            fit_row(self.bar, event.size().width() - 38)

    def resume(self, itinerary: Itinerary, i: int):
        self.row = itinerary.row
        self.only.setText(f"Row {self.row + 1} only")
        self.only.setToolTip("The original paragraph you had selected when you started this plan.")
        with QSignalBlocker(self.only):
            self.only.setChecked(itinerary.only)
        self.plan = itinerary.active
        self.populate(i)

    def selection(self) -> Itinerary:
        if self.only.isChecked():
            return Itinerary(self.all_shown, self.plan, self.row, True)
        return Itinerary(self.plan, self.one, self.row, False)

    def switch(self, checked):
        if checked:
            self.all_shown = self.plan
        else:
            self.one = self.plan
        self.plan = self.one if self.only.isChecked() else self.all_shown
        self.populate(1 if len(self.plan.stops) > 2 else 0)

    def reset(self):
        self.status.setText("Nothing will be changed in Saved Pages.")
        self.plan = self.plan.reset()
        self.populate(1 if len(self.plan.stops) > 2 else 0)

    def choose_saves(self):
        from .reading_routes import RoutesDialog

        i = self.list.currentRow()
        if i < 0 or not self.valid():
            return
        dialog = RoutesDialog(self, self.plan.stops[i])
        self.finished.connect(dialog.reject)
        try:
            if dialog.exec() and dialog.original is self.plan and self.valid():
                self.plan = dialog.choices.preview
                v = dialog.list.currentRow()
                self.populate(min(range(len(self.plan.stops)), key=lambda j: abs(self.plan.stops[j] - v)))
                self.status.setText("Plan updated. Reset choices returns to the original stops.")
                self.list.setFocus()
        finally:
            dialog.deleteLater()

    def populate(self, index):
        plan = self.plan
        self.title.setText(f"Read {len(plan.stops)} of {plan.versions} saves")
        area = f"row {self.row + 1}" if self.only.isChecked() or plan.paragraphs == 1 else (
            f"all {plan.paragraphs:,} paragraphs in the current filter"
        )
        n = len(plan.included)
        extra = f" and {n} requested save{'s' if n != 1 else ''}" if n else ""
        self.scope.setText(f"Fewest saves that cover the count and order evidence for {area}{extra}.")
        with QSignalBlocker(self.list):
            self.list.clear()
            for i, stop in enumerate(plan.stops):
                if i in (0, len(plan.stops) - 1):
                    text = "First save" if not i else "Last save"
                else:
                    why = plan.evidence(i)
                    text = ("Requested" if why is None else "Order change" if why.turn else
                            "Absent" if not why.count else f"{why.count} occurrence{'s' if why.count != 1 else ''}")
                item = QListWidgetItem(f"{i + 1:02}    ·    v{stop + 1}    /    {text}")
                item.setData(Qt.ItemDataRole.AccessibleTextRole, f"Stop {i + 1}, version {stop + 1}. {text}")
                self.list.addItem(item)
            self.list.setCurrentRow(index)
        self.restore.setEnabled(bool(plan.included) or plan.stops != plan.suggested)
        self.pick(index)

    def pick(self, index):
        if index < 0:
            return
        plan = self.plan
        stop = plan.stops[index]
        self.strip.show_plan(plan, index)
        version = self.chart.versions[stop].edition
        self.heading.setText(f"v{stop + 1}    ·    #{version.copy_id}    ·    {version.stamp[:10]}")
        why = plan.evidence(index)
        row = why.row if why else self.row
        self.reason.setText(plan.reasons[index - 1].describe() if 0 < index < len(plan.stops) - 1
                            else "The plan always includes both ends of the interval.")
        track = self.chart.tracks[row]
        n = len(track.in_version(stop))
        state = f"{n} here" if n else "Absent here"

        def preview(value):
            return value if len(value) <= 1200 else value[:1180] + "… [shortened]"

        text = f"Row {row + 1}   ·   {state}\n\n{preview(track.text)}"
        if why and why.turn:
            other = why.turn.witness
            text += f"\n\nRow {other + 1}\n\n{preview(self.chart.tracks[other].text)}"
        self.quote.setPlainText(text)
        options = plan.options(index)
        with QSignalBlocker(self.choice):
            self.choice.clear()
            for i in options:
                edition = self.chart.versions[i].edition
                self.choice.addItem(f"v{i + 1}    ·    #{edition.copy_id}    ·    {edition.stamp[:10]}", i)
            self.choice.setCurrentIndex(stop - options.start)
        self.choice.setEnabled(len(options) > 1)
        if stop in plan.included:
            self.hint.setText("You requested this stop. Use Include saves to change the request.")
        elif len(options) > 1:
            self.hint.setText("Choose an alternative here or on the strip. Other stops stay fixed.")
        else:
            self.hint.setText("This stop is required with your current choices.")

    def change(self, index):
        if index >= 0:
            self.move_stop(self.choice.itemData(index))

    def move_stop(self, version):
        i = self.list.currentRow()
        if i >= 0 and version in self.plan.options(i):
            self.plan = self.plan.choose(i, version)
            self.populate(i)

    def valid(self):
        return self.guard() and self.owner.data is self.chart and self.owner.fresh()

    def copy_plan(self):
        if self.valid():
            QApplication.clipboard().setText(self.plan.text())
            self.status.setText("Copied version numbers and reasons without source text.")

    def show_stop(self):
        i = self.list.currentRow()
        if i >= 0 and self.valid():
            self.route = self.selection().target(i)
            self.accept()
