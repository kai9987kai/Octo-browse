"""Coordinate foreground document checks with the research board's lifetime."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QObject, QTimer

from octobrowse.boards import web_key
from octobrowse.evidence import MAX_QUOTE_CHECKS
from octobrowse.readability import MAX_READABLE_CHARS
from octobrowse.research import MAX_NOTE_QUOTE_CHARS

from . import highlights
from .highlights import WORLD, LiveSource

if TYPE_CHECKING:
    from .boards import BoardPanel


class BoardMarks(QObject):
    def __init__(self, panel: BoardPanel) -> None:
        super().__init__(panel)
        self.panel = panel
        self.browser = panel.browser
        self.source: LiveSource | None = None
        self.serial = 0
        self.capture_serial = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._scan)
        self.watch = QTimer(self)
        self.watch.setSingleShot(True)
        self.watch.timeout.connect(self._check_visible)
        self.focus = ""

    def clear(self) -> None:
        self.serial += 1
        self.timer.stop()
        self.watch.stop()
        if self.source is not None:
            self.source.clear()
            self.source = None

    def refresh(self, focus: str = "") -> None:
        self.clear()
        self.focus = focus
        if not self.panel.isVisible():
            return
        view = self.browser.current_browser()
        self.panel.visible_marks.setEnabled(view is None or not view.property("private"))
        source = LiveSource.active(self.browser)
        self.panel.capture.setEnabled(source is not None)
        self.panel.refresh_marks.setEnabled(source is not None and self.panel.visible_marks.isChecked())
        if not source:
            self.panel.show_results("Highlights need a loaded standard web page.")
        elif not self.panel.visible_marks.isChecked():
            self.panel.show_results("Page highlights are off.")
        else:
            self.source = source
            self.panel.show_results("Checking this page…")
            self.timer.start(60)

    def _valid(self, serial: int) -> bool:
        return (serial == self.serial and self.source is not None and
                self.source == LiveSource.active(self.browser) and self.panel.isVisible())

    def _scan(self) -> None:
        source, serial, focus = self.source, self.serial, self.focus
        if not source or not self._valid(serial):
            return
        only = self.panel.preview_note
        items = highlights.targets(self.panel.board, self.browser.notes, source.address, only or focus)
        if only:
            items = [item for item in items if item.note_id == only]
        if not items:
            self.panel.show_results("No quotes from this page on the board.")
            return
        token, script = highlights.scan()

        def scanned(data: Any) -> None:
            if not self._valid(serial):
                return
            text = data.get("text") if isinstance(data, dict) else None
            if not isinstance(text, str) or len(text) > MAX_READABLE_CHARS:
                self.panel.show_results("Highlights unavailable here. Try Quote history.")
                return
            results = highlights.match(text, items)
            labels: dict[str, str] = {}
            for target, result in zip(items, results, strict=False):
                found = result.start >= 0
                if found or target.note_id not in labels:
                    labels[target.note_id] = "Marked" if found else (
                        "Repeated" if result.status == "ambiguous" else "Not found"
                    )

            def painted(count: Any) -> None:
                if not self._valid(serial):
                    return
                if type(count) is not int or count < 0:
                    self.panel.show_results(
                        "Highlights unavailable here." if count == -2 else "Page changed. Refresh to check again."
                    )
                    return
                message = f"{count} of {len(results)} quotes marked"
                if len(results) == 1:
                    message = "1 quote marked" if count else "No unique match"
                if len(items) > MAX_QUOTE_CHECKS or data.get("clipped"):
                    message += " · limited scan"
                if focus and labels.get(focus) in {"Repeated", "Not found"}:
                    message = f"{labels[focus]}. Try Quote history."
                self.panel.show_results(message, labels)
                if count:
                    self.watch.start(1500)

            source.page.runJavaScript(highlights.paint(token, items, results, focus), WORLD, painted)

        source.page.runJavaScript(script, WORLD, scanned)

    def _check_visible(self) -> None:
        source, serial = self.source, self.serial
        if not source or not self._valid(serial):
            return

        def checked(current: Any) -> None:
            if not self._valid(serial):
                return
            if current is True:
                self.watch.start(1500)
            else:
                self.clear()
                self.panel.show_results("Page changed. Refresh to check again.")

        source.page.runJavaScript(highlights.CURRENT, WORLD, checked)

    def capture(self) -> None:
        browser = self.browser
        source = LiveSource.active(browser)
        if not source:
            browser.set_status("Highlighting needs a loaded, standard HTTP or HTTPS tab.")
            return
        selected = source.page.selectedText().strip()
        if len(selected) > MAX_NOTE_QUOTE_CHARS:
            browser.set_status("Select 1 to 8,000 characters of page text to highlight.")
            return
        self.capture_serial += 1
        serial = self.capture_serial
        boards = browser.settings.boards
        tab_generation = browser._tab_generation

        def captured(data: Any) -> None:
            if serial != self.capture_serial or browser.shutting_down:
                return
            if (
                source != LiveSource.active(browser) or browser._tab_generation != tab_generation
                or boards != browser.settings.boards
            ):
                browser.set_status("Page, selection or board changed. Select the passage again.")
                return
            current = source.page.selectedText().strip()
            if selected and current != selected:
                browser.set_status("The selection changed. Highlight the passage again.")
                return
            anchor = highlights.selection_anchor(data, current)
            if anchor is None:
                browser.set_status("Select visible article text near the start of the page, outside forms and frames.")
                return
            key = web_key(source.address)
            for card, note in boards.current.entries(browser.notes):
                if web_key(note["url"]) == key and note["quote"] == anchor.exact and anchor.to_dict() in note.get(
                    "anchors", []
                ):
                    # Clearing an already painted duplicate would drop its mutation observer
                    # until the deferred scan, losing a page change in that interval.
                    if (self.source == source and self.panel.isVisible() and not self.focus
                            and not self.panel.preview_note and self.panel.visible_marks.isChecked()
                            and self.panel.cards.delegate.labels.get(card.note_id) == "Marked"):
                        self.panel.select_card(card.note_id)
                    else:
                        self.panel.reveal(card.note_id)
                    browser.set_status("Already highlighted on this board.")
                    return
            saved = browser.save_research_note(
                url=source.address, title=source.page.title() or source.address, kind="selection",
                quote=anchor.exact, anchors=[anchor.to_dict()], add_to_board=True,
            )
            if saved:
                self.panel.reveal(saved["id"])
                browser.set_status(
                    f"Highlighted in {boards.current.name} and saved to Notes." if self.panel.visible_marks.isChecked()
                    else f"Saved in {boards.current.name} and Notes. Page highlights are off."
                )

        source.page.runJavaScript(highlights.CAPTURE, WORLD, captured)
