"""Follow a labelled reading through saved text without visiting any source."""

from __future__ import annotations

from contextlib import closing
from typing import TYPE_CHECKING

from PyQt6.QtCore import QCoreApplication, QEvent, QSignalBlocker, QTimer
from PyQt6.QtWidgets import QApplication

from octobrowse.evidence import capture_quote_anchor
from octobrowse.ferry_lesson import notices
from octobrowse.number_series import Row
from octobrowse.number_trails import Catalog, Choice, Collection, Reading, discover, scan
from octobrowse.phrase_report import citation
from octobrowse.saved_pages import SavedPage, SavedPages, source_key

from .field_index import FieldIndex
from .number_query import Query
from .number_report import NumberReport
from .number_results import Results
from .reflow import fit_scroll
from .saved import STORAGE_ERRORS
from .trail_tools import TrailWindow, standard, wrap
from .widgets import button, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse


class NumberDialog(TrailWindow):
    """An explicit, cancellable scan. No results, text or limits enter settings."""

    def __init__(self, browser: OctoBrowse, source: SavedPage | None = None, initial: str = "",
                 *, urls: tuple[str, ...] | None = None, example: bool = False) -> None:
        super().__init__(browser, "Number Trails", 1150, 785)
        self.search = Query(source, urls, example)
        self.content.addWidget(self.search)
        self.intro = wrap(
            "What changed across saved editions?\n\n"
            "Choose Find fields or enter the name before a number, such as Crossing time in “Crossing time: 90 min”. "
            "Add an optional upper limit to find crossings. Only the selected saved text is checked.\n\n"
            "Try the ferry example to compare different units, inspect a gap and pin a reading.", "EmptyState",
        )
        self.content.addWidget(self.intro, 1)
        self.index = FieldIndex()
        self.index.selected.connect(self.choose_field)
        self.index.requested.connect(self.run)
        self.content.addWidget(self.index, 1)
        self.results = Results(self.colors)
        self.content.addWidget(self.results, 1)
        self.report = button("Report…", self.export)
        self.report.setAccessibleName("Review, save or check the current number report")
        self.report.setEnabled(False)
        self.bar.insertWidget(1, self.report)
        self.route: SavedPage | None = None
        self._store = browser.saved_pages
        self._token: tuple[int, int, int] | None = None
        self._example: dict[int, SavedPage] | None = None
        # Only the last bounded trace and field index for this exact scope.
        # The cache contains no full page bodies and never leaves this dialog.
        self._catalog: Catalog | None = None
        self._trace: Collection | None = None
        self._revision: tuple | None = None
        self._review: NumberReport | None = None
        self._ticket = 0
        self._watch = QTimer(self)
        self._watch.setInterval(500)
        self._watch.timeout.connect(self.fresh)
        self.finished.connect(self._watch.stop)
        self.finished.connect(self.forget)
        self.results.selected.connect(self.inspect)
        self.results.detail.requested.connect(self.act)
        self.results.updated.connect(self.fit)
        self.search.edited.connect(self.reset)
        self.search.scope.currentIndexChanged.connect(self.forget)
        self.search.browse.connect(lambda: self.run(names=True))
        self.search.submitted.connect(self.run)
        self.search.field.setFocus()
        shortcut(self, "Ctrl+F", self.search.field.setFocus)
        if example:
            QTimer.singleShot(0, self.search.example)
        elif initial:
            self.search.set_initial(initial)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "results"):
            self.fit()
            if self.index.isVisible() and event.size().width() < event.oldSize().width():
                # Showing the vertical bar can leave the field list one scrollbar
                # wider than its viewport until a later layout pass. Settle that
                # width before returning, without dispatching unrelated events.
                self.search.layout().activate()
                self.index.layout().activate()
                self.content.activate()
                QCoreApplication.sendEvent(self.scroll, QEvent(QEvent.Type.LayoutRequest))

    def fit(self) -> None:
        width = self.width() - 66
        self.search.fit(width)
        self.index.fit(width)
        self.results.fit(width)
        fit_scroll(self.scroll, self.search, self.index, self.results.detail, self.results)

    def choose_field(self, name: str) -> None:
        with QSignalBlocker(self.search.field):
            self.search.field.setEditText(name)

    def forget(self) -> None:
        self._revision = self._catalog = self._trace = None

    def reset(self) -> None:
        self._ticket += 1
        self._watch.stop()
        if self._review:
            self._review.reject()
        self.report.setEnabled(False)
        self.index.clear()
        self.results.clear()
        self.intro.show()
        self.status.clear()
        self._example = self._token = None

    def stale(self) -> None:
        self.forget()
        self.reset()
        self.search.field.clear()
        self.status.setText("Saved Pages changed. Trace again to review the current versions.")

    def fresh(self) -> bool:
        if not self.guard():
            return False
        if self._example is not None:
            return True
        try:
            if self._store is self.browser.saved_pages and self._token == self._store.revision_token():
                return True
        except STORAGE_ERRORS:
            pass
        self.stale()
        return False

    def run(self, *, names: bool = False) -> None:
        if self.job or not self.guard():
            return
        self.reset()
        try:
            urls = self.search.selection()
            field, limit = ("", None) if names else self.search.inputs()
            example = self.search.scope.currentData() == "example"
            pages = None
            if example:
                pages = notices()
            else:
                self._store = self.browser.saved_pages
                self._store.usage()
                self._token = self._store.revision_token()
            revision = (example, urls, self._store, self._token)
            if revision != self._revision or (not example and self._token is None):
                if self._catalog:
                    with QSignalBlocker(self.search.field):
                        current = self.search.field.currentText()
                        self.search.field.clear()
                        self.search.field.setEditText(current)
                self.forget()
            cached = self._catalog if names else self._trace
            if isinstance(cached, Collection) and cached.label != field:
                cached = None
            if not example and cached is None and self._store.path == ":memory:":
                pages = self._store.snapshot()
            if pages is not None and urls is not None:
                keys = {source_key(url) for url in urls}
                pages = tuple(p for p in pages if source_key(p.page.url) in keys)
            if example:
                self._example = {p.id: p for p in pages}
        except STORAGE_ERRORS as exc:
            self.status.setText(str(exc))
            return
        ticket = self._ticket
        path = self._store.path

        def compute(check):
            def read(copies):
                if names:
                    return discover(copies, check=check)
                return scan(copies, field, check=check)

            if pages is not None:
                return read(pages)
            with closing(SavedPages.read_sources(path, urls)) as copies:
                return read(copies)

        def loaded(data) -> None:
            if self._ticket != ticket or not self.fresh():
                return
            self._revision = revision
            prefix = "Fictional example   ·   " if example else ""
            if isinstance(data, Catalog):
                self._catalog = data
                initial = self.search.field.currentText()
                self.search.show_labels(data)
                if data.labels:
                    self.intro.hide()
                    self.index.load(data, initial)
                    self.fit()
                    cap = " The list is limited. You can type another name." if data.limited else ""
                    self.status.setText(f"{prefix}Found {len(data.labels)} field names in {data.scanned} copies. "
                                        "Select a field to see its history." + cap)
                else:
                    self.status.setText("No recognized fields in this selection. Try a different scope or field.")
            elif not data.sources:
                self.status.setText("No saved editions in this selection. No websites were visited.")
            else:
                self._trace = data
                self.intro.hide()
                self.report.setEnabled(True)
                matches = len(data.matches())
                self.status.setText(
                    f"{prefix}{data.copies} copies checked. Field found in {matches} of {len(data.sources)} sources."
                    if matches else "No matching field. Choose Find fields to see recognized names."
                )
                self.results.load(data, limit)
            if not example and self._revision == revision:
                self._watch.start()

        if cached is not None:
            loaded(cached)
        else:
            self.work("Looking for fields…" if names else "Tracing saved readings…", compute, loaded)

    def page(self, reading: Reading) -> SavedPage:
        edition = reading.edition
        store = self._example if self._example is not None else self._store
        return edition.verify(store.get(edition.copy_id))

    def inspect(self, row: Row) -> None:
        if self.fresh():
            try:
                self.results.detail.show_row(row, self.page(row.reading), self._example is not None)
                self.fit()
            except STORAGE_ERRORS:
                self.stale()

    def cite(self, choice: Choice) -> str:
        page = self.page(choice.reading)
        field = choice.reading.inspect(page, choice.occurrence)
        return citation(choice.reading.edition, page, field.span)

    def act(self, action: str) -> None:
        detail = self.results.detail
        if self.job or not detail.row or not self.fresh():
            return
        example = self._example is not None
        try:
            page = self.page(detail.row.reading)
            if page != detail.page:
                self.stale()
                return
            if action == "read" and not example:
                self.route = page
                self.accept()
                return
            choice = detail.choice()
            if not choice:
                return
            field = choice.reading.inspect(page, choice.occurrence)
            if action == "pin":
                detail.pin = choice
                detail.display()
                self.fit()
                return
            if action == "note" and not example:
                anchor = capture_quote_anchor(page.page.text, field.literal, offset=field.start)
                self.browser.open_research_capture_dialog(
                    None, quote=field.literal, saved_copy=page, anchors=[anchor.to_dict()] if anchor else None,
                )
                return
            if action == "pair" and detail.pin and detail.pin != choice:
                text = "\n\n".join((detail.pin.compare(choice), self.cite(detail.pin), self.cite(choice)))
            elif action == "copy":
                text = self.cite(choice)
            else:
                return
        except STORAGE_ERRORS:
            self.stale()
            return
        if self.fresh():
            QApplication.clipboard().setText(("Fictional example\n" if example else "") + text)
            self.status.setText("Copied the selected evidence including source addresses, offsets and text hashes.")

    def export(self) -> None:
        if self.job or not self.results.series or not self.fresh():
            return
        dialog = NumberReport(self, self.results.series, self._example is not None, self.fresh)
        self._review = dialog
        self.browser.tabs.currentChanged.connect(dialog.reject)
        self.finished.connect(dialog.reject)
        try:
            dialog.exec()
        finally:
            self._review = None
            dialog.deleteLater()


def show_numbers(browser: OctoBrowse, source: SavedPage | None = None, initial: str = "",
                 *, urls: tuple[str, ...] | None = None, example: bool = False) -> bool:
    if not standard(browser):
        browser.set_status("Number Trails is available in a standard tab.")
        return False
    dialog = NumberDialog(browser, source, initial, urls=urls, example=example)
    try:
        if dialog.exec() and dialog.route and standard(browser):
            page = dialog.route
            try:
                if browser.saved_pages.get(page.id) == page:
                    origin = f"Offline copy #{page.id} saved {page.timestamp}"
                    browser.show_reader_tab(page.page, private=False, saved=origin)
                    return True
            except STORAGE_ERRORS:
                pass
            browser.set_status("That saved copy changed. Trace again.")
        return False
    finally:
        dialog.deleteLater()
