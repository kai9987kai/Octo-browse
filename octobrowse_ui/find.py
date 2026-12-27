"""A separate find row with ephemeral per-tab search state."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, QSize, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWebEngineCore import QWebEngineFindTextResult, QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QCheckBox, QLineEdit, QToolBar

from .widgets import label

if TYPE_CHECKING:
    from main import OctoBrowse


class PageFindBar(QToolBar):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__("Find in page", browser)
        self.window_owner = browser
        self.setMovable(False)
        self.setObjectName("PageFind")
        self.setIconSize(QSize(16, 16))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.field = QLineEdit()
        self.field.setObjectName("FindBar")
        self.field.setPlaceholderText("Find in this tab")
        self.field.setAccessibleName("Find in this tab")
        self.field.setClearButtonEnabled(True)
        self.field.returnPressed.connect(self.search)
        self.field.textChanged.connect(self.search)
        self.addWidget(self.field)
        self.count = label("", "FindCount")
        self.count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count.setAccessibleName("Current match and total matches")
        self.addWidget(self.count)
        self.previous = self._action("Previous", "Shift+F3", lambda: self.search(backward=True))
        self.next_match = self._action("Next", "F3", self.search)
        self.case = QCheckBox("Match case")
        self.case.toggled.connect(self.search)
        self.addWidget(self.case)
        across = QAction("All tabs", self)
        across.setToolTip("Find across loaded tabs (Ctrl+Alt+F)")
        across.triggered.connect(lambda: browser.open_tab_search())
        self.addAction(across)
        self._action("Close", "Esc", self.toggle)
        self.hide()

    def _action(self, title: str, key: str, handler) -> QAction:
        action = QAction(title, self)
        action.setShortcut(key)
        action.setToolTip(f"{title} ({key})")
        action.triggered.connect(handler)
        self.addAction(action)
        return action

    def toggle(self) -> None:
        view = self.window_owner.current_browser()
        if view is None:
            return
        showing = self.isHidden()
        view.setProperty("find_open", showing)
        self.setVisible(showing)
        if showing:
            self.field.setFocus()
            self.field.selectAll()
            if self.field.text():
                self.search()
        else:
            self.count.clear()
            view.setProperty("find_result", "")
            view.page().findText("")
            view.setFocus()

    def sync(self, view: QWebEngineView) -> None:
        with QSignalBlocker(self.field), QSignalBlocker(self.case):
            self.field.setText(view.property("find_text") or "")
            self.case.setChecked(bool(view.property("find_case")))
        self.count.setText(view.property("find_result") or "")
        self.setVisible(bool(view.property("find_open")))

    def show_match(self, view: QWebEngineView, text: str, case: bool) -> None:
        """Route an explicit cross-tab result through the ordinary per-tab Find."""
        view.setProperty("find_open", True)
        view.setProperty("find_text", text)
        view.setProperty("find_case", case)
        view.setProperty("find_result", "")
        if view is self.window_owner.current_browser():
            self.sync(view)
        flags = QWebEnginePage.FindFlag.FindCaseSensitively if case else QWebEnginePage.FindFlag(0)
        view.page().findText(text, flags)

    def search(self, *_args, backward: bool = False) -> None:
        view = self.window_owner.current_browser()
        if view is None or self.window_owner.shutting_down:
            return
        text = self.field.text()
        view.setProperty("find_text", text)
        view.setProperty("find_case", self.case.isChecked())
        view.setProperty("find_result", "")
        self.count.clear()
        flags = QWebEnginePage.FindFlag(0)
        if backward:
            flags |= QWebEnginePage.FindFlag.FindBackward
        if self.case.isChecked():
            flags |= QWebEnginePage.FindFlag.FindCaseSensitively
        view.page().findText(text, flags)

    def result(self, view: QWebEngineView, result: QWebEngineFindTextResult) -> None:
        # findText's callback only reports a boolean. The page-scoped signal
        # supplies the ordinal and total, including for a now-background tab.
        if self.window_owner.shutting_down or not view.property("find_open") or not view.property("find_text"):
            return
        count = f"{result.activeMatch()} / {result.numberOfMatches()}"
        view.setProperty("find_result", count)
        if view is self.window_owner.current_browser():
            self.count.setText(count)
