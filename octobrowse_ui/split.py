"""Side-by-side browsing without duplicating pages or changing tab identity.

Each tab owns a stable slot. Paired views move once into a shared splitter,
above the two empty slots. Focusing the other side changes the real current
tab without rebuilding the layout, navigating or reparenting either view.
"""

from __future__ import annotations

import html
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QResizeEvent, QShowEvent
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QPushButton, QSizePolicy, QSplitter, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from .icons import icon
from .linked_scroll import ScrollLink


class _Slot(QWidget):
    def __init__(self, view: QWidget) -> None:
        super().__init__()
        self.view = view
        self.pair: SplitPair | None = None
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.attach()

    def attach(self) -> None:
        self.pair = None
        self.box.addWidget(self.view)
        self.setFocusProxy(self.view)
        self.view.show()


class _Address(QPushButton):
    """A keyboard-focusable origin indicator, independent of page-controlled titles."""

    def __init__(self, activate: Callable) -> None:
        super().__init__()
        self.setObjectName("PaneAddress")
        self.setCheckable(True)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.clicked.connect(activate)
        self.caption = ""

    def display(self, view: QWidget, selected: bool) -> None:
        url = view.url()
        internal = view.property("internal_page")
        if internal:
            address = "octo:" + str(internal)
        elif url.scheme() in ("http", "https"):
            address = url.adjusted(
                QUrl.UrlFormattingOption.RemoveUserInfo | QUrl.UrlFormattingOption.RemovePath
                | QUrl.UrlFormattingOption.RemoveQuery | QUrl.UrlFormattingOption.RemoveFragment
            ).toString(QUrl.ComponentFormattingOption.FullyEncoded)
        else:
            address = {"file": "Local file", "data": "Embedded page"}.get(url.scheme(), "Browser page")
        self.caption = ("Private  ·  " if view.property("private") else "") + address
        self.setChecked(selected)
        self.setToolTip(html.escape(self.caption) + "  ·  Select pane")
        self.setAccessibleName(("Active pane " if selected else "Select pane ") + self.caption)
        self._elide()

    def _elide(self) -> None:
        text = self.fontMetrics().elidedText(self.caption, Qt.TextElideMode.ElideRight, max(0, self.width() - 26))
        self.setText(text.replace("&", "&&"))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._elide()


class _Pane(QWidget):
    def __init__(self, pair: SplitPair, slot: _Slot) -> None:
        super().__init__()
        self.view = slot.view
        self.pair = pair
        slot.setFocusProxy(None)
        slot.pair = pair
        self.setMinimumSize(160, 96)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.header = QWidget()
        self.header.setObjectName("PaneHeader")
        self.row = QHBoxLayout(self.header)
        self.row.setContentsMargins(5, 3, 5, 3)
        self.row.setSpacing(3)
        self.address = _Address(lambda: pair.focus(self.view))
        self.row.addWidget(self.address, 1)
        box.addWidget(self.header)
        box.addWidget(self.view, 1)
        self.view.show()
        self.view.installEventFilter(self)
        self.view.page().scrollPositionChanged.connect(self._scrolled)
        self.view.page().loadStarted.connect(self._navigating)

    def _scrolled(self) -> None:
        self.pair.scroll.schedule(self.view)

    def _navigating(self) -> None:
        self.pair.link_button.setChecked(False)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        # A Chromium surface may already hold keyboard focus when the pair
        # becomes visible. In that case a click emits no focusChanged signal.
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.TouchBegin) and self.isVisible():
            self.pair.tabs.setCurrentWidget(self.view)
        if event.type() in (
            QEvent.Type.MouseButtonPress, QEvent.Type.Wheel, QEvent.Type.TouchBegin, QEvent.Type.KeyPress
        ) and self.isVisible():
            self.pair.scroll.driver(self.view)
        return False

    def tool(self, title: str, callback: Callable | None = None) -> QToolButton:
        control = QToolButton()
        control.setToolTip(title)
        control.setAccessibleName(title)
        control.setIconSize(QSize(16, 16))
        if callback:
            control.clicked.connect(callback)
        self.row.addWidget(control)
        return control


class SplitPair(QSplitter):
    def __init__(self, tabs: BrowserTabs, first: _Slot, second: _Slot) -> None:
        super().__init__(Qt.Orientation.Horizontal, tabs)
        self.tabs = tabs
        self.setObjectName("SplitPair")
        self.setChildrenCollapsible(False)
        self.setHandleWidth(6)
        self.scroll = ScrollLink(self)
        self.panes = (_Pane(self, first), _Pane(self, second))
        for pane in self.panes:
            self.addWidget(pane)
        self.swap_button = self.panes[0].tool("Swap panes", self.swap)
        self.balance_button = self.panes[0].tool("Equal widths or heights", self.balance)
        self.compare_button = self.panes[0].tool(
            "Compare readable text in these panes (Ctrl+Shift+X)", lambda: tabs.compareRequested.emit(),
        )
        self.rotate_button = self.panes[1].tool("Stack vertically", self.rotate)
        self.link_button = self.panes[1].tool("Link vertical scrolling until navigation")
        self.link_button.setCheckable(True)
        self.link_button.toggled.connect(self._toggle_link)
        self.link_button.toggled.connect(self.scroll.set_enabled)
        self.close_button = self.panes[1].tool("End split and keep both tabs (Ctrl+Shift+E)", tabs.end_split)
        self.automatic = True
        self.share = 500
        self.splitterMoved.connect(self._remember_share)
        self.refresh()
        self.balance()

    def _toggle_link(self) -> None:
        title = "Unlink scrolling" if self.link_button.isChecked() else "Link vertical scrolling until navigation"
        self.link_button.setAccessibleName(title)
        self.link_button.setToolTip(title)

    def other(self, view: QWidget) -> QWidget:
        return self.panes[1].view if self.panes[0].view is view else self.panes[0].view

    def focus(self, view: QWidget) -> None:
        self.tabs.setCurrentWidget(view)
        view.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.refresh()

    def swap(self) -> None:
        sizes = self.sizes()
        self.insertWidget(0, self.widget(1))
        self.setSizes(sizes)
        self.focus(self.tabs.currentWidget())

    def balance(self) -> None:
        self.share = 500
        self._apply_share()

    def _remember_share(self) -> None:
        first, second = self.sizes()
        if first and second:
            self.share = max(1, min(999, round(1000 * first / (first + second))))

    def _apply_share(self) -> None:
        if not self.tabs.page_fullscreen:
            self.setSizes([self.share * 100, (1000 - self.share) * 100])

    def layout_record(self, partner: int) -> dict[str, Any]:
        direction = "rows" if self.orientation() == Qt.Orientation.Vertical else "columns"
        return {"partner": partner, "layout": "auto" if self.automatic else direction, "share": self.share}

    def configure(self, record: dict[str, Any]) -> None:
        self.automatic = record["layout"] == "auto"
        self.share = record["share"]
        self._orient(record["layout"] == "rows")
        self._apply_share()

    def rotate(self) -> None:
        self.automatic = False
        self._orient(self.orientation() == Qt.Orientation.Horizontal)

    def _orient(self, vertical: bool) -> None:
        direction = Qt.Orientation.Vertical if vertical else Qt.Orientation.Horizontal
        if self.orientation() != direction:
            self.setOrientation(direction)
            self._apply_share()
        title = "Show side by side" if vertical else "Stack vertically"
        self.rotate_button.setToolTip(title)
        self.rotate_button.setAccessibleName(title)
        self.rotate_button.setIcon(icon("split" if vertical else "stack", self.tabs.ink))

    def fit(self) -> None:
        slot = self.tabs.current_slot()
        if slot is not None and slot.pair is self:
            self.move(slot.mapTo(self.tabs, QPoint()))
            self.resize(slot.size())
            if self.automatic:
                self._orient(self.width() < 760 and self.height() >= 330)
            self._apply_share()

    def refresh(self) -> None:
        current = self.tabs.currentWidget()
        for pane in self.panes:
            active = current is pane.view
            if proxy := pane.view.focusProxy():
                proxy.installEventFilter(pane)
            pane.address.display(pane.view, active)
            pane.header.setVisible(not self.tabs.page_fullscreen)
            pane.setVisible(active or not self.tabs.page_fullscreen)
        for control, name in (
            (self.swap_button, "swap"), (self.balance_button, "balance"), (self.close_button, "close"),
            (self.link_button, "link"),
            (self.compare_button, "compare"),
        ):
            control.setIcon(icon(name, self.tabs.ink))
        self._orient(self.orientation() == Qt.Orientation.Vertical)


class BrowserTabs(QTabWidget):
    """Keep the QTabWidget view API for commands, workspaces and automation."""

    companionChanged = pyqtSignal(object)
    compareRequested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.ink = "#576681"
        self.page_fullscreen = False
        self._slots: dict[QWidget, _Slot] = {}
        self.active_pair: SplitPair | None = None
        self.currentChanged.connect(self._sync)
        QApplication.instance().focusChanged.connect(self._focused)

    def addTab(self, view: QWidget, *args) -> int:
        return self.insertTab(-1, view, *args)

    def insertTab(self, index: int, view: QWidget, *args) -> int:
        slot = self._slots[view] = _Slot(view)
        return super().insertTab(index, slot, *args)

    def clear(self) -> None:
        for index in reversed(range(self.count())):
            self.removeTab(index)

    def widget(self, index: int) -> QWidget | None:
        slot = super().widget(index)
        return slot.view if slot is not None else None

    def current_slot(self) -> _Slot | None:
        return super().currentWidget()

    def currentWidget(self) -> QWidget | None:
        return self.widget(self.currentIndex())

    def indexOf(self, view: QWidget) -> int:
        slot = self._slots.get(view)
        return super().indexOf(slot) if slot is not None else -1

    def setCurrentWidget(self, view: QWidget) -> None:
        if (slot := self._slots.get(view)) is not None:
            super().setCurrentWidget(slot)

    def removeTab(self, index: int) -> None:
        slot = super().widget(index)
        if slot is None:
            return
        if slot.pair:
            if self.currentWidget() is slot.view:
                self.setCurrentWidget(slot.pair.other(slot.view))
            self._detach(slot.pair)
        super().removeTab(index)
        self._slots.pop(slot.view, None)
        slot.view.hide()
        slot.view.setParent(self)
        slot.deleteLater()

    def partner(self, view: QWidget) -> QWidget | None:
        slot = self._slots.get(view)
        return slot.pair.other(view) if slot and slot.pair else None

    def can_pair(self, first: QWidget, second: QWidget) -> bool:
        if first is second or first not in self._slots or second not in self._slots:
            return False
        return (
            not self.partner(first) and not self.partner(second)
            and first.property("private") is second.property("private")
            and first.page().profile() is second.page().profile()
        )

    def split(self, first: QWidget, second: QWidget) -> bool:
        if self.page_fullscreen or not self.can_pair(first, second):
            return False
        self.setCurrentWidget(first)
        SplitPair(self, self._slots[first], self._slots[second])
        self._sync()
        self.active_pair.balance()
        self.active_pair.focus(first)
        return True

    def capture_layouts(self, views: list[QWidget], records: list[dict[str, Any]]) -> None:
        """Annotate only complete pairs surviving the caller's profile and URL filters."""
        positions = {view: i for i, view in enumerate(views) if view.property("private") is False}
        for view, i in positions.items():
            pair = self._slots[view].pair
            if pair and pair.widget(0).view is view and pair.other(view) in positions:
                records[i]["split"] = pair.layout_record(positions[pair.other(view)])

    def restore_layouts(self, records: list[dict[str, Any]], views: dict[int, QWidget]) -> None:
        """Restore normalized records without activating every pair or reloading a URL."""
        self._install_layouts(records, views)
        self._sync()

    def pair_background(self, records: list[dict[str, Any]], views: dict[int, QWidget]) -> None:
        """Install pairs on new tabs only. Keep the active pane and its linked scroll driver."""
        if self.currentWidget() in views.values():
            raise ValueError("Only new background tabs can be paired here.")
        self._install_layouts(records, views)

    def _install_layouts(self, records: list[dict[str, Any]], views: dict[int, QWidget]) -> None:
        for index, first in views.items():
            record = records[index].get("split")
            if record is None:
                continue
            second = views.get(record["partner"])
            if second is not None and not first.property("private") and self.can_pair(first, second):
                pair = SplitPair(self, self._slots[first], self._slots[second])
                pair.configure(record)

    def end_split(self) -> None:
        if self.active_pair and not self.page_fullscreen:
            self._detach(self.active_pair)
            self.currentWidget().setFocus()

    def _detach(self, pair: SplitPair) -> None:
        pair.scroll.cancel()
        pair.hide()
        for pane in pair.panes:
            self._slots[pane.view].attach()
        pair.deleteLater()
        if pair is self.active_pair:
            self._sync()

    def focus_other(self) -> None:
        if self.active_pair and not self.page_fullscreen:
            self.active_pair.focus(self.partner(self.currentWidget()))

    def _sync(self) -> None:
        slot = self.current_slot()
        pair = slot.pair if slot else None
        if self.active_pair and self.active_pair is not pair:
            self.active_pair.scroll.cancel()
            self.active_pair.hide()
        self.active_pair = pair
        if pair:
            pair.scroll.driver(slot.view)
            pair.fit()
            pair.refresh()
            pair.show()
            pair.raise_()
            # Both views remain visible. A tab-strip or keyboard selection
            # must not leave keystrokes going to the previously active page.
            focused = QApplication.focusWidget()
            other = pair.other(slot.view)
            if focused is other or (focused is not None and other.isAncestorOf(focused)):
                slot.view.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.companionChanged.emit(pair.other(slot.view) if pair else None)

    def _focused(self, _old: QWidget | None, current: QWidget | None) -> None:
        if self.active_pair and current and not self.page_fullscreen:
            for pane in self.active_pair.panes:
                if current is pane.view or pane.view.isAncestorOf(current):
                    self.setCurrentWidget(pane.view)
                    break

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.active_pair:
            self.active_pair.fit()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self.active_pair:
            self.active_pair.fit()

    def refresh_split(self) -> None:
        if self.active_pair:
            if self.page_fullscreen:
                self.active_pair.scroll.cancel()
            elif self.active_pair.scroll.sender_view is None:
                self.active_pair.scroll.driver(self.currentWidget())
            self.active_pair.fit()
            self.active_pair.refresh()
