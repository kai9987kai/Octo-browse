"""Read one foreground tab's native stack on demand. Only an explicit Go can navigate."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QBoxLayout, QComboBox, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from octobrowse.journey import MODES, STALE, Journey, Stop, direction, window
from .article_guard import public_title
from .reflow import fit_row
from .tab_search import Document
from .trail_tools import plain, single, standard, wrap
from .widgets import SearchField, ToolDialog, button, label

if TYPE_CHECKING:
    from main import OctoBrowse

UNAVAILABLE = "Choose a loaded public web page in a standard tab to inspect its Back and Forward entries."
ENCODED = QUrl.ComponentFormattingOption.FullyEncoded


def _read(history, index: int) -> Stop | None:
    item = history.itemAt(index)
    if not item.isValid():
        return None
    url, original = item.url(), item.originalUrl()
    if url.scheme() not in {"http", "https"} or not url.isValid() or url.userInfo():
        return None
    if not original.isEmpty() and original.adjusted(QUrl.UrlFormattingOption.RemoveFragment) != url.adjusted(
            QUrl.UrlFormattingOption.RemoveFragment):
        return None  # A redirect or generated page may go somewhere other than its displayed address.
    address = url.toString(ENCODED)
    title = item.title() or url.host()
    try:
        public_title(address, title)
        if not original.isEmpty() and original != url:
            public_title(original.toString(ENCODED), title)
        return Stop(index, address, title, item.lastVisited().toMSecsSinceEpoch())
    except (UnicodeError, ValueError):
        return None


def _active(browser: OctoBrowse, doc: Document) -> bool:
    return bool(standard(browser) and not browser.tabs.page_fullscreen and browser.current_browser() is doc.view
                and doc.view.isVisible() and doc.current(browser))


def capture(browser: OctoBrowse) -> tuple[Document, Journey]:
    if not standard(browser):
        raise ValueError(UNAVAILABLE)
    doc = Document.capture(browser.current_browser(), 0)
    if not _active(browser, doc):
        raise ValueError(UNAVAILABLE)
    history = doc.page.history()
    size, i = history.count(), history.currentItemIndex()
    stops = tuple(s for j in window(size, i) if (s := _read(history, j)) is not None)
    journey = Journey(size, i, stops)
    if journey.at(i).address != doc.view.url().toString(ENCODED):
        raise ValueError(STALE)
    return doc, journey


def travel(browser: OctoBrowse, doc: Document, original: Journey, target: int) -> bool:
    """Use the live item by index. Never issue a new URL load or reuse a retained history item."""
    try:
        if target == original.current or not _active(browser, doc):
            return False
        expected = original.at(target)
        now, current = capture(browser)
        if now.page is not doc.page or current != original:
            return False
        history = doc.page.history()
        if _read(history, target) != expected or not _active(browser, doc):
            return False
        history.goToItem(history.itemAt(target))
        return True
    except (RuntimeError, ValueError):
        return False


class PathBar(QWidget):
    """Each column occupies its original position, even when filtered or omitted."""
    chosen = pyqtSignal(int)

    def __init__(self, journey, colors):
        super().__init__()
        self.journey, self.colors = journey, colors
        self.visible: tuple[int, ...] = ()
        self.index: int | None = None
        self.setAccessibleName("Tab history positions")
        self.setAccessibleDescription("Left, Right, Home and End select visible stops without visiting them.")
        self.setToolTip("The circle is here. Select another location to review it. Gaps are unavailable stops.")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedHeight(64)

    def keyPressEvent(self, event):
        keys = (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End)
        if self.index in self.visible and not event.modifiers() and event.key() in keys:
            j = self.visible.index(self.index)
            n = len(self.visible)
            k = (max(j - 1, 0), min(j + 1, n - 1), 0, n - 1)[keys.index(event.key())]
            self.chosen.emit(self.visible[k])
            return
        super().keyPressEvent(event)

    def position(self, index: int) -> float:
        scope = self.journey.scope
        return 14 + (self.width() - 28) * ((index - scope.start + 0.5) / len(scope))

    def mousePressEvent(self, event):
        if self.visible and event.button() == Qt.MouseButton.LeftButton:
            target = min(self.visible, key=lambda i: abs(self.position(i) - event.position().x()))
            self.chosen.emit(target)
            self.setFocus()

    def paintEvent(self, event):
        c = self.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(c.field))
        p.setPen(QPen(QColor(c.accent if self.hasFocus() else c.line)))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)
        prev = None
        inset = min(40, max(2, (self.width() - 28) / len(self.journey.scope) * .44))
        for s in self.journey.stops:
            i, x = s.index, self.position(s.index)
            same = prev and prev.index + 1 == i and prev.origin == s.origin
            if same:
                p.setPen(QPen(QColor(c.line), 3))
                p.drawLine(QPointF(self.position(prev.index), 30), QPointF(x, 30))
            p.setPen(Qt.PenStyle.NoPen)
            ink = QColor(c.accent if i in self.visible else c.line)
            h = 16 if same else 26
            p.setBrush(ink)
            p.drawRoundedRect(QRectF(x - 2, 30 - h / 2, 4, h), 2, 2)
            if i == self.journey.current:
                p.setPen(QPen(QColor(c.field), 2))
                p.drawEllipse(QPointF(x, 30), 8, 8)
            if i == self.index:
                p.fillRect(QRectF(x - inset, 50, 2 * inset, 4), QColor(c.success))
            prev = s
        p.end()


class JourneyDialog(ToolDialog):
    def __init__(self, browser: OctoBrowse, doc: Document, journey: Journey, mode: str = "all"):
        super().__init__(browser, "Tab Journey", 775, 725)
        self.browser = browser
        self.doc = doc
        self.journey = journey
        self.target: int | None = None
        self.stale = False
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 14)
        box.setSpacing(9)
        head = QHBoxLayout()
        head.addWidget(label("This tab’s path", "PaletteTitle"), 1)
        self.count = label("")
        head.addWidget(self.count)
        box.addLayout(head)
        self.list = QListWidget()
        self.list.setAccessibleName("History entries in this tab")
        self.list.setUniformItemSizes(True)
        self.list.currentRowChanged.connect(self.update_stop)
        self.search = SearchField(self.list, "Find a title or address")
        self.search.setMaxLength(180)
        self.mode = QComboBox()
        self.mode.setAccessibleName("Filter history entries")
        for key, title in MODES.items():
            self.mode.addItem(title, key)
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        self.tools = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.tools.addWidget(self.search, 1)
        self.tools.addWidget(self.mode)
        box.addLayout(self.tools)
        self.bar = PathBar(journey, browser.colors)
        self.bar.chosen.connect(self.select)
        box.addWidget(self.bar)
        self.before = button("‹ Other origin", lambda: self.other(-1))
        self.after = button("Other origin ›", lambda: self.other(1))
        self.here = button("Here", self.reset)
        self.here.setToolTip("Clear filters and locate the current entry")
        self.before.setAccessibleName("Select an earlier result on another origin")
        self.after.setAccessibleName("Select a later result on another origin")
        self.hops = QHBoxLayout()
        self.hops.addWidget(self.before)
        self.hops.addWidget(self.here)
        self.hops.addWidget(self.after)
        box.addLayout(self.hops)
        box.addWidget(self.list, 1)
        self.info = wrap("")
        self.detail = plain("Exact address of the selected entry")
        self.detail.setFixedHeight(65)
        box.addWidget(self.info)
        box.addWidget(self.detail)
        self.hint = wrap("Select to preview. Go, Enter on a list item or a double-click can reload the site. "
                         "Up to 50 steps each way. Some entries are omitted.")
        box.addWidget(self.hint)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.go = button("Go", self.confirm, "Primary")
        buttons.addWidget(self.go)
        buttons.addWidget(button("Cancel", self.reject))
        box.addLayout(buttons)
        self.mode.currentIndexChanged.connect(self.filter)
        self.search.textChanged.connect(self.filter)
        self.list.itemActivated.connect(lambda *_: self.confirm())
        self.search.returnPressed.connect(self.list.setFocus)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.check)
        self.watch.start(300)
        self.finished.connect(self.watch.stop)
        for signal in (browser.tabs.currentChanged, doc.page.loadStarted, doc.page.urlChanged, doc.page.titleChanged,
                       doc.page.renderProcessTerminated, doc.page.lifecycleStateChanged):
            signal.connect(self.invalidate)
        self.filter()
        self.search.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "hops"):
            for row in (self.tools, self.hops):
                fit_row(row, self.width() - 42)

    def check(self):
        if self.stale:
            return
        try:
            if _active(self.browser, self.doc):
                native = self.doc.page.history()
                if (native.count(), native.currentItemIndex()) == (self.journey.size, self.journey.current):
                    return
        except RuntimeError:
            pass
        self.invalidate()

    def invalidate(self, *_):
        self.stale = True
        self.target = None
        self.hide()
        self.reject()

    def filter(self, *_):
        j = self.journey
        ids = j.results(self.search.text(), self.mode.currentData())
        keep = j.choose(ids, self.bar.index)
        self.bar.visible = ids
        with QSignalBlocker(self.list):
            self.list.clear()
            for i in ids:
                stop = j.at(i)
                name = f"{direction(i, j.current)}    ·    {single(stop.address, 68)}    /    {single(stop.title, 115)}"
                item = QListWidgetItem(name)
                item.setData(Qt.ItemDataRole.UserRole, i)
                item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{name}. {stop.address}")
                self.list.addItem(item)
            if keep is not None:
                self.list.setCurrentRow(ids.index(keep))
                self.list.scrollToItem(self.list.currentItem())
        self.count.setText(f"{len(ids)} shown   ·   {j.size - len(j.stops)} omitted")
        self.update_stop()

    def select(self, index):
        if index in self.bar.visible:
            self.list.setCurrentRow(self.bar.visible.index(index))

    def reset(self):
        with QSignalBlocker(self.search), QSignalBlocker(self.mode):
            self.mode.setCurrentIndex(0)
            self.search.clear()
        self.bar.index = self.journey.current
        self.filter()
        self.list.setFocus()

    def other(self, step):
        i = self.bar.index
        if i is not None:
            self.select(self.journey.edge(i, step, self.bar.visible))

    def update_stop(self, *_):
        i = self.list.currentItem()
        index = i.data(Qt.ItemDataRole.UserRole) if i else None
        self.bar.index = index
        self.bar.update()
        j = self.journey
        self.before.setEnabled(index is not None and j.edge(index, -1, self.bar.visible) is not None)
        self.after.setEnabled(index is not None and j.edge(index, 1, self.bar.visible) is not None)
        self.go.setEnabled(index is not None and index != j.current)
        if index is None:
            self.go.setText("Go")
            self.info.setText("No matching entries. Clear the filter or choose Here.")
            self.detail.clear()
            return
        stop = j.at(index)
        distance = direction(index, j.current)
        occurrence, total = j.occurrence(index)
        self.info.setText(f"{distance}   ·   Visit {occurrence} of {total} to this address   ·   {single(stop.title)}")
        self.detail.setPlainText(stop.address)
        self.go.setText("Go " + distance if self.go.isEnabled() else "Current page")

    def confirm(self):
        self.check()
        if not self.stale and self.go.isEnabled() and self.bar.index in self.bar.visible:
            self.target = self.bar.index
            self.accept()


def show_journey(browser: OctoBrowse, mode: str = "all") -> bool:
    try:
        doc, journey = capture(browser)
    except (RuntimeError, ValueError):
        browser.set_status(UNAVAILABLE)
        return False
    dialog = JourneyDialog(browser, doc, journey, mode)
    try:
        chosen = dialog.exec()
        if chosen and dialog.target is not None and travel(browser, doc, journey, dialog.target):
            return True
        if chosen or dialog.stale:
            browser.set_status(STALE)
        return False
    finally:
        dialog.deleteLater()
