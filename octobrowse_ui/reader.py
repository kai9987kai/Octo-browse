"""Per-document Reader controls. Only an explicit choice saves appearance defaults."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker, QTimer, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWebEngineCore import QWebEngineScript
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QProgressBar, QToolBar

from octobrowse.boards import web_key
from octobrowse.evidence import capture_quote_anchor
from octobrowse.reader import MAX_SIZE, MIN_SIZE, ReaderStyle
from octobrowse.research import MAX_NOTE_QUOTE_CHARS
from octobrowse.urls import is_trusted_internal_url

from .reader_script import INSTALL
from .widgets import label

if TYPE_CHECKING:
    from main import OctoBrowse

WORLD = QWebEngineScript.ScriptWorldId.ApplicationWorld.value


@dataclass(eq=False, slots=True)
class ReaderSession:
    passages: tuple[str, ...]
    style: ReaderStyle
    url: str = ""
    title: str = ""
    saved: str = ""
    guide: bool = False
    paragraph: int = 0

    def quote(self, boundaries: object) -> tuple[str, int]:
        """Map DOM code-point boundaries back to the same literal paragraphs."""
        if boundaries == []:
            return "", 0
        invalid = ValueError("Select text inside the article paragraphs.")
        if not isinstance(boundaries, list) or len(boundaries) != 4:
            raise invalid
        positions = []
        for row, col in (boundaries[:2], boundaries[2:]):
            if type(row) is not int or type(col) is not int or not 0 <= row < len(self.passages):
                raise invalid
            if not 0 <= col <= len(self.passages[row]):
                raise invalid
            positions.append(sum(len(p) + 2 for p in self.passages[:row]) + col)
        start, end = positions
        selected = "\n\n".join(self.passages)[start:end]
        if not selected.strip():
            raise invalid
        if len(selected.strip()) > MAX_NOTE_QUOTE_CHARS:
            raise ValueError("Select up to 8,000 characters for a note.")
        return selected.strip(), start + len(selected) - len(selected.lstrip())


def session(view: QWebEngineView | None) -> ReaderSession | None:
    if view is None or not view.property("generated_page") or view.property("internal_page"):
        return None
    state = view.property("reader")
    if isinstance(state, ReaderSession) and is_trusted_internal_url(view.url().toString()):
        return state
    return None


class ReaderBar(QToolBar):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__("Reader View", browser)
        self.browser = browser
        self.setObjectName("ReaderBar")
        self.setMovable(False)
        self.toggleViewAction().setVisible(False)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.position)
        self.choosing = False
        self.addWidget(label("Reader", "ReaderTitle"))
        self.appearance = self._action("Appearance…", "Page, typeface, width and spacing", self.configure)
        self.smaller = self._action("A−", "Decrease text size", lambda: self.resize_text(-1))
        self.size_px = label("", "ReaderSize")
        self.size_px.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.addWidget(self.size_px)
        self.larger = self._action("A+", "Increase text size", lambda: self.resize_text(1))
        self.addSeparator()
        self.guide = self._action("Guide", "Follow one paragraph at a time. Click a paragraph to focus it.", self.focus)
        self.guide.setCheckable(True)
        self.previous = self._action("Previous", "Previous passage", lambda: self.move_by(-1), "Alt+Up")
        self.following = self._action("Next", "Next passage", lambda: self.move_by(1), "Alt+Down")
        self.passages = self._action("Passages…", "Search and jump to a paragraph", self.choose)
        self.note = self._action("Note", "Create a note from the original source (Ctrl+Alt+N)", self.capture)
        self.addSeparator()
        self.meter = QProgressBar()
        self.meter.setObjectName("LoadProgress")
        self.meter.setAccessibleName("Reader scroll progress")
        self.meter.setTextVisible(False)
        self.addWidget(self.meter)
        self.percent = label("", "ReaderSize")
        self.addWidget(self.percent)
        self.sync(None)

    def _action(self, name: str, hint: str, handler, keys: str = "") -> QAction:
        action = QAction(name, self)
        if keys:
            action.setShortcut(keys)
            hint += f" ({keys})"
        action.setToolTip(hint)
        action.triggered.connect(handler)
        self.addAction(action)
        return action

    def loaded(self, view: QWebEngineView) -> None:
        if session(view) is None:
            return
        page = view.page()
        page.runJavaScript(INSTALL, WORLD)
        page.scrollPositionChanged.connect(self.schedule)
        page.contentsSizeChanged.connect(self.schedule)
        self.theme(view)

    def leave(self, view: QWebEngineView) -> None:
        """Dispose the captured text and controls before a new document can use the tab."""
        if view.property("reader") is None or view.property("generated_navigation_pending"):
            return
        view.setProperty("reader", None)
        page = view.page()
        for signal in (page.scrollPositionChanged, page.contentsSizeChanged):
            try:
                signal.disconnect(self.schedule)
            except (TypeError, RuntimeError):
                pass  # an interrupted load may never have connected
        if view is self.browser.current_browser():
            self.sync(None)

    def sync(self, view: QWebEngineView | None) -> None:
        state = session(view)
        active = state is not None and bool(view.property("load_ok")) and not view.property("loading")
        self.setEnabled(active)
        self.setVisible(active)
        self.timer.stop()
        self.percent.clear()
        self.meter.reset()
        if not active:
            return
        with QSignalBlocker(self.guide):
            self.guide.setChecked(state.guide)
        self.note.setEnabled(bool(state.url) and view.property("private") is False)
        self._size(state.style)
        self.schedule()

    def _size(self, style: ReaderStyle) -> None:
        self.smaller.setEnabled(style.size > MIN_SIZE)
        self.larger.setEnabled(style.size < MAX_SIZE)
        self.size_px.setText(f"{style.size} px")

    def schedule(self) -> None:
        if not self.isHidden() and not self.timer.isActive():
            self.timer.start(70)

    def position(self) -> None:
        if self.browser.shutting_down:
            return
        view = self.browser.current_browser()
        state = session(view)
        if state is None:
            return

        def ready(values) -> None:
            if not isinstance(values, list) or len(values) != 2 or self.browser.shutting_down:
                return
            if self.browser.current_browser() is not view or session(view) is not state:
                return
            index, percent = map(int, values)
            state.paragraph = index
            self.meter.setValue(100 if percent == -1 else percent)
            self.percent.setText("Fits" if percent == -1 else f"{percent}%")
            self.passages.setToolTip(f"Search passages · {index + 1:,} of {len(state.passages):,}")

        view.page().runJavaScript("globalThis.__octoReader?.position()", WORLD, ready)

    def theme(self, view: QWebEngineView) -> None:
        state = session(view)
        if state is not None:
            values = json.dumps(state.style.resolved(self.browser.dark_mode))
            view.page().runJavaScript(f"globalThis.__octoReader?.style({values})", WORLD)
            if view is self.browser.current_browser():
                self._size(state.style)
                self.schedule()

    def resize_text(self, step: int) -> None:
        view = self.browser.current_browser()
        state = session(view)
        if state is not None:
            size = max(MIN_SIZE, min(MAX_SIZE, state.style.size + step))
            state.style = replace(state.style, size=size)
            self.theme(view)

    def configure(self) -> None:
        from .reader_dialogs import AppearanceDialog

        view = self.browser.current_browser()
        state = session(view)
        if state is None:
            return
        original = state.style
        private = view.property("private") is not False

        def preview(style: ReaderStyle) -> None:
            if self.browser.current_browser() is view and session(view) is state:
                state.style = style
                self.theme(view)

        dialog = AppearanceDialog(self.browser, original, private, preview)
        applied = dialog.exec()
        remember = dialog.remember.isChecked()
        dialog.deleteLater()
        if not applied or self.browser.current_browser() is not view or session(view) is not state:
            state.style = original
            if any(self.browser.tabs.widget(i) is view for i in range(self.browser.tabs.count())):
                self.theme(view)
        elif remember and not private:
            old = self.browser.settings.reader_style
            self.browser.settings.reader_style = state.style
            if self.browser.save_settings() is False:
                self.browser.settings.reader_style = old

    def focus(self, on: bool) -> None:
        view = self.browser.current_browser()
        state = session(view)
        if state is not None:
            state.guide = on
            view.page().runJavaScript(f"globalThis.__octoReader?.guide({json.dumps(on)})", WORLD)
            self.schedule()

    def move_by(self, delta: int, target: int | None = None, match: tuple[int, int] | None = None) -> None:
        view = self.browser.current_browser()
        if session(view) is None:
            return
        if not self.guide.isChecked():
            self.guide.trigger()
        args = f"{delta},{json.dumps(target)}" + (f",{json.dumps(match)}" if match else "")
        view.page().runJavaScript(f"globalThis.__octoReader?.move({args})", WORLD)
        self.schedule()

    def choose(self) -> None:
        from .reader_dialogs import PassageDialog

        view = self.browser.current_browser()
        state = session(view)
        if state is None or self.choosing:
            return
        self.choosing = True
        generation = self.browser._tab_generation

        def current() -> bool:
            return (not self.browser.shutting_down and self.browser._tab_generation == generation and
                    self.browser.current_browser() is view and session(view) is state)

        def open_dialog(index: object) -> None:
            try:
                if not current():
                    return
                if type(index) is int and 0 <= index < len(state.passages):
                    state.paragraph = index
                dialog = PassageDialog(self.browser, state.passages, state.paragraph)
                if dialog.exec() and current():
                    self.move_by(0, dialog.chosen, dialog.match)
                dialog.deleteLater()
            finally:
                self.choosing = False

        # Clicking the guide can change the current paragraph without a scroll event.
        view.page().runJavaScript("globalThis.__octoReader?.position()[0]", WORLD, open_dialog)

    def capture(self) -> None:
        view = self.browser.current_browser()
        state = session(view)
        if state is None or not web_key(state.url) or view.property("private") is not False:
            self.browser.set_status("Reader notes require a standard web source.")
            return
        generation = self.browser._tab_generation

        def captured(boundaries) -> None:
            if self.browser.shutting_down or self.browser._tab_generation != generation:
                return
            if self.browser.current_browser() is not view or session(view) is not state:
                return
            try:
                quote, offset = state.quote(boundaries)
            except ValueError as exc:
                self.browser.set_status(str(exc))
                return
            anchor = capture_quote_anchor("\n\n".join(state.passages), quote, offset=offset) if quote else None
            self.browser.open_research_capture_dialog(
                view, quote=quote, anchors=[anchor.to_dict()] if anchor else None,
            )

        view.page().runJavaScript("globalThis.__octoReader?.selection()", WORLD, captured)
