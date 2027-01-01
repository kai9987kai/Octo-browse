"""The welcome example is entirely in memory. Opening Table Lens never reads a tab."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from octobrowse.post_lesson import rates
from .chrome import Colors
from .table_widgets import line
from .trail_tools import wrap
from .widgets import button, label


class Delivery(QWidget):
    def __init__(self, palette: Colors, side: int):
        super().__init__()
        self.p = palette
        self.setMinimumSize(214, 144)
        self.setMaximumHeight(176)
        table = rates()[side]
        self.title = table.caption.split(" · ")[1]
        self.samples = tuple((row[0], int(row[table.headings.index("On time")]),
                              int(row[table.headings.index("Sent")])) for row in sorted(table.rows, reverse=True))
        self.amount = str(sum(s[1] for s in self.samples)) + "%"
        self.setAccessibleName(f"{self.title}  ·  {self.amount} on time. "
                               + "  ·  ".join(f"{name} {h} of {n}" for name, h, n in self.samples))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.p.base))
        p.drawRoundedRect(QRectF(self.rect()), 9, 9)
        wide = self.width() >= 295
        step = min((self.width() - (166 if wide else 127)) / 10, (self.height() - 24) / 10)
        inset = max(13., (self.width() - 10 * step - 170) * .43)
        i = 0
        text_x = inset * 1.7 + 10 * step
        for group, (name, hits, count) in enumerate(self.samples):
            ink = QColor(self.p.accent if group == 0 else self.p.success)
            p.setPen(ink)
            p.drawText(QPointF(text_x, self.height() / 2 + 28 + group * 21), f"{name}   {hits} / {count}")
            p.setPen(Qt.PenStyle.NoPen)
            for n in range(count):
                p.setBrush(ink if n < hits else QColor(self.p.line))
                pos = QPointF(inset + (i % 10 + .5) * step, (self.height() - 10 * step) / 2 + (i // 10 + .5) * step)
                p.drawEllipse(pos, step * .36, step * .36)
                i += 1
        p.setPen(QColor(self.p.subtle))
        p.drawText(QPointF(text_x, self.height() / 2 - 42), self.title.upper())
        f = QFont(self.font())
        f.setPixelSize(33 if wide else 28)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(self.p.text))
        p.drawText(QPointF(text_x - 1, self.height() / 2 - 3), self.amount)
        p.end()


class Welcome(QWidget):
    example = pyqtSignal(int)

    def __init__(self, palette: Colors):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 14, 12, 14)
        box.setSpacing(12)
        box.addStretch()
        box.addWidget(wrap("HARBOR POST    /    FICTIONAL DATA", "LensAccent"))
        box.addWidget(wrap("Both routes improved. Why did fewer letters arrive on time?", "PaletteTitle"))
        box.addWidget(wrap("Both routes improved their on-time rate by 10 percentage points. "
                           "Try using the same share of each route for both months."))
        self.panels = line(Delivery(palette, 0), Delivery(palette, 1))
        box.addLayout(self.panels)
        box.addWidget(wrap("One dot per letter. Purple and green arrived on time. Gray arrived late."))
        self.start = button("Try Mix Check", lambda: self.example.emit(0), "Primary")
        self.cargo = button("Reconcile mail totals", lambda: self.example.emit(1))
        self.storm = button("Find a tie", lambda: self.example.emit(2))
        self.actions = line(self.start, self.cargo, self.storm)
        box.addLayout(self.actions)
        box.addStretch()
        box.addWidget(label("Use your own tables", "ReadingTitle"))
        box.addWidget(wrap("Read a public table in this tab or split two tabs with Ctrl+Shift+E first. "
                           "You can also open CSV, TSV or .octotable files in A and B. "
                           "Everything here stays in memory until you choose to save or copy."))
        box.addStretch()
