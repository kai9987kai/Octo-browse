"""A temporary, keyboard-accessible navigator for the visible page or pair."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, QSize, Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDockWidget, QFrame, QHBoxLayout, QListWidget, QListWidgetItem,
    QPlainTextEdit, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .map_ribbon import Ribbon
from .map_session import MapSession
from .reflow import fit_row, fit_scroll
from .widgets import SearchField, button, label

if TYPE_CHECKING:
    from main import OctoBrowse

IDLE = "Read a standard page, or map a split pair. Closing clears the map, places and manual pairs."


def _row(*widgets: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(5)
    for w in widgets:
        row.addWidget(w)
    return row


class PageMap(QDockWidget):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__("Page Map", browser)
        self.browser = browser
        self.session = session = MapSession(browser, self)
        self.setObjectName("PageMap")
        self.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable
                         | QDockWidget.DockWidgetFeature.DockWidgetMovable)
        handle = QWidget(self)
        heading = QHBoxLayout(handle)
        heading.setContentsMargins(12, 6, 11, 0)
        heading.addWidget(label("Page Map", "PaletteTitle"), 1)
        self.help = button("Guide", self.guide)
        self.help.setCheckable(True)
        self.help.setAccessibleName("Show Page Map instructions")
        heading.addWidget(self.help)
        close = button("Close", self.close)
        close.setAccessibleName("Close and clear Page Map")
        heading.addWidget(close)
        self.setTitleBarWidget(handle)
        self.side = 0
        self.link_on_open = False
        self.pending: tuple[int, int] | None = None
        self.selection = [-1, -1]
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumWidth(285)
        panel = QWidget()
        self.scroll.setWidget(panel)
        self.setWidget(self.scroll)
        box = QVBoxLayout(panel)
        box.setContentsMargins(11, 8, 11, 10)
        box.setSpacing(7)
        self.read_tab = button("Read tab", lambda: self.read(False))
        self.read_both = button("Read both", lambda: self.read(True))
        self.reset = button("Clear", lambda: session.clear())
        self.actions = _row(self.read_tab, self.read_both, self.reset)
        box.addLayout(self.actions)
        self.tips = label(
            "Select a passage, then press Enter to jump. Here finds the current section. "
            "Back and Forward retrace map jumps. Pins last until you clear or leave the map.\n\n"
            "Use Read both in a split. Lines connect equal text in reading order. "
            "They can refer to different things. Use See pair or the ribbon arrows to check. "
            "Choose Pair… twice to join two passages. Two pairs can link different languages.\n\n"
            "Scrolling may load more content on a live site. A page edit can clear this map."
        )
        self.tips.setWordWrap(True)
        self.tips.setMinimumWidth(1)
        self.tips.hide()
        box.addWidget(self.tips)
        self.tools = QWidget()
        columns = QVBoxLayout(self.tools)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(7)
        self.pages = QComboBox()
        self.pages.setAccessibleName("Mapped page")
        self.pages.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.pages.setMinimumContentsLength(9)
        self.pages.currentIndexChanged.connect(self.choose_side)
        self.here = button("Here", self.locate)
        self.here.setToolTip("Select the passage at the reading line without scrolling the page")
        self.pages.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        columns.addLayout(_row(self.pages, self.here))
        self.ribbon = Ribbon(session)
        self.ribbon.selected.connect(self.reveal)
        self.ribbon.activated.connect(self.jump)
        columns.addWidget(self.ribbon)
        self.position = label("")
        self.position.setMinimumWidth(1)
        self.position.setWordWrap(True)
        self.position.setAccessibleName("Page progress and selection")
        columns.addWidget(self.position)
        self.list = QListWidget()
        self.list.setMinimumHeight(113)
        self.list.setAccessibleName("Map of headings and passages")
        self.list.setUniformItemSizes(True)
        self.list.currentRowChanged.connect(self._selected)
        self.list.itemActivated.connect(lambda _: self.jump())
        self.search = SearchField(self.list, "Filter passages")
        self.search.setMaxLength(180)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.jump)
        self.display = QComboBox()
        self.display.setAccessibleName("Passages to show")
        self.display.currentIndexChanged.connect(self.filter)
        columns.addLayout(_row(self.search, self.display))
        columns.addWidget(self.list, 1)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setTabChangesFocus(True)
        self.detail.setAccessibleName("Selected passage in the mapped document")
        self.detail.setFixedHeight(74)
        columns.addWidget(self.detail)
        self.back = button("Back", lambda: session.jump(self.side, history=-1))
        self.back.setToolTip("Return to the previous map jump in this pane")
        self.forward = button("Forward", lambda: session.jump(self.side, history=1))
        self.forward.setToolTip("Redo a map jump in this pane")
        self.pin = button("Pin", self.mark)
        self.pin.setToolTip("Keep this place until the map is closed or cleared")
        self.go = button("Jump", self.jump, "Primary")
        self.go.setToolTip("Scroll to this occurrence without activating links")
        self.jumps = _row(self.back, self.forward, self.pin, self.go)
        columns.addLayout(self.jumps)
        self.pair_tools = QWidget()
        pair = QVBoxLayout(self.pair_tools)
        pair.setContentsMargins(0, 2, 0, 0)
        pair.setSpacing(6)
        self.sync = button("Match scroll", session.link)
        self.sync.setCheckable(True)
        self.sync.setToolTip("Use common reading positions in place of percentage linking until the map closes")
        self.tie = button("Pair…", self.tie_here)
        self.tie.setToolTip("Connect this passage to another manually, even in different languages")
        self.undo = button("Undo pair", self.undo_pair)
        self.links = _row(self.sync, self.tie, self.undo)
        pair.addLayout(self.links)
        self.only = QCheckBox("Only my pairs")
        self.only.setToolTip("Ignore automatic text matches. Keep the pairs you chose in this map.")
        self.only.toggled.connect(self.manual_only)
        self.see = button("See pair", self.see_pair)
        self.see.setToolTip("Show this match on the other track without scrolling either page")
        self.controls = _row(self.only, self.see)
        pair.addLayout(self.controls)
        self.pause = QCheckBox("Pause at gaps")
        self.pause.setAccessibleName("Pause between uncertain matches")
        self.pause.setToolTip(
            "Hold the other pane at unmatched edges, reordered text or big changes in passage count or height"
        )
        self.pause.setChecked(True)
        self.pause.toggled.connect(self.caution)
        self.review = button("Review pairs…", self.review_pairs)
        self.review.setToolTip("Inspect order ties and other possible pairs without scrolling either page")
        self.inspection = _row(self.pause, self.review)
        pair.addLayout(self.inspection)
        columns.addWidget(self.pair_tools)
        box.addWidget(self.tools, 1)
        self.status = label("")
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(1)
        self.status.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        box.addWidget(self.status)
        self.empty = QWidget()
        self.empty.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        box.addWidget(self.empty)
        session.ready.connect(self._opened)
        session.cleared.connect(self._clear)
        session.state.connect(self._state)
        session.measured.connect(self._position)
        session.located.connect(self.reveal)
        self.reflow = QTimer(self)
        self.reflow.setSingleShot(True)
        self.reflow.timeout.connect(self.fit)
        self.visibilityChanged.connect(self._visibility)
        self._clear("")
        self.apply_colors()

    def sizeHint(self) -> QSize:
        return QSize(345, 680)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "reflow"):
            self.reflow.start(0)

    def fit(self):
        # Reserve the scrollbar up front so a row cannot oscillate between two widths.
        width = self.scroll.width() - self.scroll.verticalScrollBar().sizeHint().width() - 22
        for row in (self.actions, self.jumps, self.links, self.controls, self.inspection):
            fit_row(row, width)
        fit_scroll(self.scroll, self.pair_tools, self.tools)

    def guide(self, checked: bool) -> None:
        self.tips.setVisible(checked)
        if checked:
            self.scroll.verticalScrollBar().setValue(0)

    def apply_colors(self) -> None:
        c = self.browser.colors
        self.setStyleSheet(f"""
            QDockWidget#PageMap {{ color: {c.text}; font-weight: 600; }}
            QDockWidget#PageMap::title {{ background: {c.panel}; padding: 9px 12px; }}
            QDockWidget#PageMap QScrollArea, QDockWidget#PageMap QScrollArea > QWidget > QWidget {{
                background: {c.panel}; }}
            QDockWidget#PageMap QComboBox {{ color: {c.text}; padding: 5px; border: 1px solid {c.line};
                border-radius: 5px; background: {c.field}; }}
            QDockWidget#PageMap QComboBox:focus {{ border-color: {c.accent}; }}
            QDockWidget#PageMap QComboBox QAbstractItemView {{
                color: {c.text}; background: {c.field};
                selection-color: white; selection-background-color: {c.primary}; }}
            QDockWidget#PageMap QListWidget#SearchResults::item {{ padding: 6px 4px; }}
            QDockWidget#PageMap QPushButton {{ padding: 6px; min-width: 0; }}
            QDockWidget#PageMap QPushButton:checked {{ background: {c.tint}; color: {c.accent}; }}
        """)
        self.ribbon.update()

    def present(self, *, match: bool = False) -> None:
        self.show()
        self.raise_()
        if match and self.session.matches and self.session.valid():
            self.session.link(not self.session.linked)
        elif match or not self.session.valid():
            self.read(match, link=match)
        else:
            self.search.setFocus()
            self.search.selectAll()

    def read(self, both: bool, *, link: bool = False) -> None:
        self.link_on_open = link
        self.session.read(both)
        if self.session.busy == "read":
            self.status.setText("Mapping visible text…")
            self.reset.setEnabled(True)

    def _visibility(self, visible: bool) -> None:
        if not visible:
            self.session.clear()

    def _clear(self, reason: str) -> None:
        self.side = 0
        self.selection = [-1, -1]
        self.pending = None
        with QSignalBlocker(self.only), QSignalBlocker(self.pause):
            self.only.setChecked(False)
            self.pause.setChecked(True)
        self.tools.hide()
        self.empty.show()
        self.reset.setEnabled(False)
        self.pages.clear()
        self.search.clear()
        self.list.clear()
        self.detail.clear()
        self.position.clear()
        self.status.setText(reason or IDLE)

    def _opened(self) -> None:
        s = self.session
        self.side = s.driver
        with QSignalBlocker(self.pages), QSignalBlocker(self.display):
            for i, doc in enumerate(s.docs):
                prefix = f"{'AB'[i]}   ·   "
                host = doc.view.url().host()
                self.pages.addItem(prefix + host + "   /   " + doc.view.title()[:100])
            self.pages.setCurrentIndex(self.side)
            self.display.clear()
            self.display.addItems(("All text", "Headings", "Pins"))
            if s.matches:
                self.display.addItems(("Paired", "Other"))
            if sum(bool(b.level) for b in s.outlines[self.side].blocks) >= 2:
                self.display.setCurrentIndex(1)
        self.ribbon.setFixedHeight(76 if s.matches else 42)
        self.empty.hide()
        self.tools.show()
        self.pair_tools.setVisible(bool(s.matches))
        self.reset.setEnabled(True)
        self.filter()
        self._state()
        self.search.setFocus()
        if self.link_on_open and s.path:
            s.link(True)

    def choose_side(self, side: int) -> None:
        if 0 <= side < len(self.session.samples):
            self.side = side
            self.filter()

    def filter(self, *_args) -> None:
        s = self.session
        if not s.outlines:
            return
        choice = self.display.currentText()
        paired = {p[self.side] for p in s.matches.pairs} if s.matches else set()
        marked = self.ribbon.marks
        outline = s.outlines[self.side]
        indices = outline.find(self.search.text(), headings=choice == "Headings")
        selected = self.selection[self.side]
        current = s.samples[self.side]
        here = current.layout.current(current.top)
        with QSignalBlocker(self.list):
            self.list.clear()
            best = 0
            for i in indices:
                pinned = (self.side, i) in marked
                if ((choice == "Pins" and not pinned) or (choice == "Paired" and i not in paired)
                        or (choice == "Other" and i in paired)):
                    continue
                block = outline.blocks[i]
                name = (f"H{block.level}" if block.level else str(i + 1))
                marker = "● " if pinned else ""
                if i == selected or (selected == -1 and i <= here):
                    best = self.list.count()
                item = QListWidgetItem(f"{marker}{name}    {block.text[:180]}")
                item.setData(Qt.ItemDataRole.UserRole, i)
                if block.level:
                    font = item.font()
                    font.setWeight(QFont.Weight.DemiBold)
                    item.setFont(font)
                info = ("Pinned. " if pinned else "") + ("Paired. " if i in paired else "")
                item.setData(Qt.ItemDataRole.AccessibleTextRole, info + f"Passage {i + 1}. {block.text[:300]}")
                self.list.addItem(item)
            self.list.setCurrentRow(best if self.list.count() else -1)
        self._selected()

    def _selected(self, *_args) -> None:
        if not self.session.samples:
            return
        item = self.list.currentItem()
        row = item.data(Qt.ItemDataRole.UserRole) if item else -1
        self.selection[self.side] = row
        self.ribbon.show_row(self.side, row)
        self.detail.setPlainText(
            self.session.outlines[self.side].blocks[row].text if row >= 0 else
            "No matches. Change the filter or choose All text."
        )
        self._state()

    def _position(self) -> None:
        self.ribbon.update()
        s = self.session
        if not s.samples:
            return
        reading = s.samples[self.side]
        progress = 100 * reading.top / reading.layout.extent if reading.layout.extent else 100
        here = reading.layout.current(reading.top) + 1
        prefix = "Partial   ·   " if s.outlines[self.side].limited else ""
        self.position.setText(f"{prefix}{progress:.0f}%   ·   At {here} of {len(reading.layout.tops)}"
                              f"   ·   {self.list.count()} shown")

    def _state(self) -> None:
        self._position()
        self.reflow.start(0)
        s = self.session
        if not s.outlines:
            return
        row = self.selection[self.side]
        self.pin.setText("Unpin" if (self.side, row) in self.ribbon.marks else "Pin")
        self.pin.setEnabled(row >= 0)
        self.go.setEnabled(row >= 0)
        self.back.setEnabled(bool(s.past[self.side]))
        self.forward.setEnabled(bool(s.future[self.side]))
        if not s.matches:
            self.status.setText("Pins last until this map closes. Scrolling can load more content.")
            return
        count = len(s.path.anchors) if s.path else 0
        other = s.matches.other(self.side, row)
        self.see.setText("See pair" if other is None else f"See {'BA'[self.side]} · {other + 1}")
        self.see.setEnabled(other is not None)
        self.review.setText("Review · ties off" if s.automatic and s.skip_ties else "Review pairs…")
        self.review.setEnabled(bool(not self.pending and s.automatic and (s.matches.pairs or s.matches.excluded)))
        self.sync.setEnabled(bool(s.path))
        self.sync.setChecked(s.linked)
        self.sync.setText("Unlink" if s.linked else "Match scroll")
        self.undo.setText("Cancel" if self.pending else "Undo pair")
        self.undo.setEnabled(bool(self.pending or s.manual))
        self.tie.setText("Pair here" if self.pending else "Pair…")
        self.tie.setEnabled(row >= 0 and (not self.pending or self.pending[0] != self.side))
        if self.pending:
            side, index = self.pending
            text = f"Pair {'AB'[side]} · {index + 1} with a passage on {'BA'[side]}. Select it and press Pair here."
        elif any(o.limited for o in s.outlines):
            text = "Partial map. Only manual pairs can link scrolling."
        elif not s.path:
            text = "Need two ordered pairs away from the edges. Choose Pair… to match your own."
        elif s.paused:
            text = "Paused in a gap. Continue to the next match or turn off pausing."
        else:
            label = f"{'AB'[s.driver]} leads" if s.linked else "Ready"
            text = f"{label}  ·  {count} stops"
            if s.manual or not s.automatic:
                text += f"  ·  {len(s.manual)} manual"
            if s.automatic:
                if s.matches.repeated:
                    text += f"  ·  {s.matches.repeated} repeated"
                text += "\nEqual text can refer to different things."
            if s.matches.excluded:
                text += f"\n{len(s.matches.excluded)} outside the selected order."
        self.status.setText(text)

    def caution(self, checked: bool) -> None:
        self.session.cautious = checked
        self.session.schedule(sync=True)

    def manual_only(self, checked: bool) -> None:
        self.pending = None
        self.session.set_pairs(self.session.manual, automatic=not checked)
        self.filter()

    def review_pairs(self):
        from .pair_review import inspect_pairs

        inspect_pairs(self)

    def see_pair(self) -> None:
        if self.session.matches:
            other = self.session.matches.other(self.side, self.selection[self.side])
            if other is not None:
                self.reveal(1 - self.side, other)
                self.list.setFocus()

    def locate(self) -> None:
        self.session.locate(self.side)

    def reveal(self, side: int, index: int) -> None:
        if not self.session.outlines:
            return
        self.selection[side] = index
        self.side = side
        with QSignalBlocker(self.search), QSignalBlocker(self.display), QSignalBlocker(self.pages):
            self.pages.setCurrentIndex(side)
            self.search.clear()
            self.display.setCurrentIndex(0)
        self.filter()
        self.list.scrollToItem(self.list.currentItem())

    def jump(self) -> None:
        self.session.jump(self.side, self.selection[self.side])

    def mark(self) -> None:
        key = self.side, self.selection[self.side]
        if key[1] < 0 or not self.session.valid():
            return
        self.ribbon.marks.symmetric_difference_update((key,))
        self.filter()

    def tie_here(self) -> None:
        s = self.session
        index = self.selection[self.side]
        if index < 0 or not s.matches or not s.valid():
            return
        if not self.pending:
            self.pending = self.side, index
            partner = s.matches.other(self.side, index)
            other = 1 - self.side
            self.reveal(other, partner if partner is not None else max(0, self.selection[other]))
            self.list.setFocus()
            return
        side, idx = self.pending
        if side != self.side:
            pair = (idx, index) if side == 0 else (index, idx)
            try:
                s.set_pairs((*s.manual, pair))
            except ValueError as exc:
                self.status.setText(str(exc))
                return
            self.pending = None
            self.filter()

    def undo_pair(self) -> None:
        if self.pending:
            self.pending = None
        elif self.session.manual:
            self.session.set_pairs(self.session.manual[:-1])
        self.filter()


def show_map(browser: OctoBrowse, *, match: bool = False) -> None:
    view = browser.current_browser()
    if (view is None or view.property("private") is not False or browser.tabs.page_fullscreen
            or browser.shutting_down):
        browser.set_status("Page Map is available on standard pages outside fullscreen.")
        return
    if match and not browser.tabs.active_pair:
        browser.set_status("Split two standard web pages first (Ctrl+Shift+E).")
        return
    dock = vars(browser).get("_page_map")
    if dock is None:
        dock = browser._page_map = PageMap(browser)
        browser.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    dock.present(match=match)
