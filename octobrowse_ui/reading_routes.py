"""Preview coordinated changes to a reading plan before accepting any of them."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QLineF, QPointF, QRectF, QSignalBlocker, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QSizePolicy, QVBoxLayout, QWidget

from octobrowse.reading_routes import routes
from .reflow import fit_row, fit_scroll
from .trail_tools import TrailWindow, plain, tooltip, wrap
from .widgets import button

if TYPE_CHECKING:
    from .reading_plan import ReadingDialog


def numbers(versions) -> str:
    return ", ".join(f"v{v + 1}" for v in versions) or "None"


class SaveList(QListWidget):
    """Changing the current row only selects it. Include a save with an explicit action."""

    chosen = pyqtSignal()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space and not event.modifiers():
            if not event.isAutoRepeat():
                self.chosen.emit()
            return
        super().keyPressEvent(event)


class Changes(QWidget):
    """Before and after in the same scale. The list and text review provide keyboard equivalents."""

    selected = pyqtSignal(int)

    def __init__(self, colors, original):
        super().__init__()
        self.colors = colors
        self.original = self.preview = original
        self.index = 0
        self.setFixedHeight(95)
        self.setAccessibleName("Current and proposed visits")
        self.setToolTip("Choose a save to inspect it. A ring marks a save you asked to include.")

    def position(self, i):
        return 89 + (self.width() - 121) * i / (self.original.versions - 1)

    def mousePressEvent(self, event):
        x = event.position().x()
        if event.button() == Qt.MouseButton.LeftButton and x >= self.position(0) - 10:
            self.selected.emit(min(range(self.original.versions), key=lambda i: abs(x - self.position(i))))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.colors
        p.setPen(QColor(c.line))
        p.setBrush(QColor(c.base))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 9, 9)
        n = self.original.versions
        x = self.position(self.index)
        p.setPen(QPen(QColor(c.subtle), 1, Qt.PenStyle.DotLine))
        p.drawLine(QLineF(x, 21, x, 80))
        step = self.position(1) - self.position(0)
        for i in range(n):
            if i == self.index or step >= 48:
                p.setPen(QColor(c.accent if i == self.index else c.subtle))
                p.drawText(QRectF(self.position(i) - 25, 0, 50, 22), Qt.AlignmentFlag.AlignCenter, f"v{i + 1}")
        for y, title, plan, color in ((33, "Current", self.original, c.subtle),
                                      (68, "Preview", self.preview, c.accent)):
            p.setPen(QColor(c.text))
            p.drawText(QRectF(12, y - 12, 74, 24), Qt.AlignmentFlag.AlignVCenter, title)
            p.setPen(QPen(QColor(c.line), 2))
            p.drawLine(QLineF(self.position(0), y, self.position(n - 1), y))
            visits, requested = set(plan.stops), set(plan.included)
            for i in range(n):
                x = self.position(i)
                ink = QColor(color if i in visits else c.line)
                p.setPen(QPen(ink, 2 if step >= 6 else 1))
                if i not in visits:
                    p.drawLine(QLineF(x, y - 3, x, y + 3))
                elif step < 19:
                    radius = 12 if i in requested else 7
                    p.drawLine(QLineF(x, y - radius, x, y + radius))
                else:
                    p.setBrush(ink)
                    p.drawEllipse(QPointF(x, y), 4, 4)
                    if i in requested:
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.drawEllipse(QPointF(x, y), 8, 8)
        p.end()


class RoutesDialog(TrailWindow):
    def __init__(self, parent: ReadingDialog, focus: int):
        super().__init__(parent.browser, "Include saves", 880, 600)
        self.owner = parent
        self.original = parent.plan
        self.undo_stack: list[tuple[tuple[int, ...], int]] = []
        self.heading = wrap("", "PaletteTitle")
        self.switch = button("Review visits", self.flip)
        self.switch.setCheckable(True)
        self.narrow = False
        self.switch.hide()
        header = QHBoxLayout()
        header.addWidget(self.heading, 1)
        header.addWidget(self.switch)
        # Keep the view switch reachable even when keyboard focus scrolls to the end of a long plan.
        self.layout_box.insertLayout(0, header)
        self.intro = wrap("")
        self.content.addWidget(self.intro)
        self.chart = Changes(self.colors, self.original)
        self.content.addWidget(self.chart)
        self.columns = QHBoxLayout()
        self.columns.setSpacing(16)
        self.content.addLayout(self.columns, 1)
        self.list = SaveList()
        self.list.setAccessibleName("Saves and availability in shortest plans")
        self.list.setAccessibleDescription("Space adds or removes the selected save from your requests.")
        self.list.setMinimumSize(190, 118)
        self.list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.list.setUniformItemSizes(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.left = QWidget()
        choices = QVBoxLayout(self.left)
        choices.setContentsMargins(0, 0, 0, 0)
        choices.addWidget(self.list, 1)
        self.toggle = button("Include", self.change)
        choices.addWidget(self.toggle)
        self.columns.addWidget(self.left, 5)
        self.detail = QWidget()
        self.columns.addWidget(self.detail, 6)
        info = QVBoxLayout(self.detail)
        info.setContentsMargins(0, 0, 0, 0)
        self.title = wrap("", "ReadingTitle")
        self.hint = wrap("")
        self.preview = plain("Visits and changes from the current plan")
        self.preview.setMinimumHeight(122)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.preview.setLineWrapMode(self.preview.LineWrapMode.WidgetWidth)
        for w in (self.title, self.hint, self.preview):
            info.addWidget(w, int(w is self.preview))
        self.method = wrap("Keep as many current stops as possible. If several choices tie, "
                           "prefer the later date at the first difference.")
        self.content.addWidget(self.method)
        self.undo = button("Undo", self.back)
        self.clear = button("Clear choices", self.remove_all)
        self.apply = button("Use plan", self.confirm, "Primary")
        self.close_button.setText("Cancel")
        for i, control in enumerate((self.undo, self.clear, self.apply), 1):
            self.bar.insertWidget(i, control)
        self.list.currentRowChanged.connect(self.pick)
        self.list.chosen.connect(self.change)
        self.list.itemActivated.connect(self.change)
        self.chart.selected.connect(self.list.setCurrentRow)
        self.reveal = QTimer(self, singleShot=True)
        self.reveal.timeout.connect(self.reveal_current)
        self.show_view()
        self.show_choices(self.original.included, focus)
        self.list.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "reveal"):
            self.narrow = event.size().width() < 778
            self.show_view()
            fit_row(self.bar, event.size().width() - 38)

    def reveal_current(self):
        item = self.list.currentItem()
        if item and self.left.isVisible():
            self.list.scrollToItem(item)

    def flip(self):
        self.show_view()
        (self.preview if self.switch.isChecked() else self.list).setFocus()

    def show_view(self):
        review = self.narrow and self.switch.isChecked()
        self.switch.setVisible(self.narrow)
        self.switch.setText("Choose saves" if review else "Review visits")
        self.left.setVisible(not review)
        self.detail.setVisible(not self.narrow or review)
        self.method.setVisible(not self.narrow)
        self.intro.setVisible(not self.narrow)
        self.left.layout().setDirection(QBoxLayout.Direction.BottomToTop if self.narrow
                                        else QBoxLayout.Direction.TopToBottom)
        self.intro.setText("Both ends stay on the plan. Select a date and press Space to add or remove a request.")
        self.reveal.start(0)
        fit_scroll(self.scroll, self.left, self.detail)

    def valid(self):
        return self.guard() and self.owner.plan is self.original and self.owner.valid()

    def show_choices(self, included, focus):
        self.choices = routes(self.original, included)
        plan = self.choices.preview
        self.chart.preview = plan
        self.heading.setText(f"Read {len(plan.stops)} of {plan.versions} saves")
        n = len(plan.included)
        other = len(plan.stops) - 2 - n
        self.status.setText(f"{n} requested   ·   {other} other stop{'s' if other != 1 else ''} between the ends")
        before, after = set(self.original.stops), set(plan.stops)
        requested = set(plan.included)
        review = (f"Preview   ·   {numbers(plan.stops)}\n\n"
                  f"Added   ·   {numbers(sorted(after - before))}\n"
                  f"Left out   ·   {numbers(sorted(before - after))}\n"
                  f"Requested   ·   {numbers(plan.included)}")
        self.review = review
        self.chart.setAccessibleDescription(review)
        with QSignalBlocker(self.list):
            for v, entry in enumerate(self.owner.chart.versions):
                date = entry.edition.stamp[:10]
                state = "Requested" if v in requested else self.choices.label(v)
                text = f"v{v + 1}     {date}    /    {state}"
                row = self.list.item(v)
                if row is None:
                    row = QListWidgetItem(self.list)
                row.setText(text)
                row.setData(Qt.ItemDataRole.AccessibleTextRole, text)
                row.setToolTip(tooltip(text))
            self.list.setCurrentRow(focus)
        self.pick(focus)
        self.reveal.start(0)
        self.undo.setEnabled(bool(self.undo_stack))
        self.clear.setEnabled(bool(requested))
        self.apply.setEnabled(plan != self.original)

    def pick(self, v):
        if not 0 <= v < self.original.versions:
            return
        self.chart.index = v
        self.chart.update()
        result = self.choices
        amount = result.through[v]
        self.preview.setPlainText(f"Plans through v{v + 1}    ·    {amount:,} of {result.total:,}\n\n{self.review}")
        entry = self.owner.chart.versions[v].edition
        self.title.setText(f"v{v + 1}    ·    #{entry.copy_id}    ·    {entry.stamp[:10]}")
        fixed = v == 0 or v == self.original.versions - 1
        if fixed:
            text = "The first and last saves always belong to the plan."
        elif v in result.preview.included:
            text = "You asked to include this save. Removing the request may still leave it in the plan."
        elif amount == result.total:
            text = "Every shortest plan with your choices visits this save."
        elif amount:
            text = "This save fits without another visit. Other stops may need to move."
        else:
            text = "Including this save would add one visit to the preview."
        self.hint.setText(text)
        self.toggle.setEnabled(not fixed)
        self.toggle.setText("Required endpoint" if fixed else
                            f"Remove request for v{v + 1}" if v in result.preview.included else f"Include v{v + 1}")

    def change(self):
        if not self.valid():
            return
        v = self.list.currentRow()
        if 0 < v < self.original.versions - 1:
            current = self.choices.preview.included
            self.remember(current, v)
            self.show_choices(tuple(sorted(set(current) ^ {v})), v)

    def remember(self, current, v):
        self.undo_stack.append((current, v))
        del self.undo_stack[:-self.original.versions]

    def back(self):
        if self.undo_stack and self.valid():
            self.show_choices(*self.undo_stack.pop())

    def remove_all(self):
        current = self.choices.preview.included
        if current and self.valid():
            v = self.list.currentRow()
            self.remember(current, v)
            self.show_choices((), v)

    def confirm(self):
        if self.valid() and self.choices.preview != self.original:
            self.accept()
