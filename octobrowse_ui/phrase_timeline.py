"""On-demand, profile-bound search of the wording of saved editions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from octobrowse.evidence import capture_quote_anchor
from octobrowse.phrase_report import citation
from octobrowse.phrase_timeline import Timeline, scan, scan_file
from octobrowse.saved_pages import SavedPage, source_key
from octobrowse.trail_lesson import lesson

from .backups import ArchiveJob
from .phrase_export import ReportDialog
from .phrase_query import QueryBar
from .phrase_results import Results
from .phrase_widgets import Passage
from .reflow import fit_scroll
from .saved import STORAGE_ERRORS
from .trail_tools import TrailWindow, standard, wrap
from .widgets import button, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse


class TimelineDialog(TrailWindow):
    def __init__(self, browser: OctoBrowse, source: SavedPage | None = None, initial: str = "") -> None:
        super().__init__(browser, "Phrase Timeline", 1080, 755)
        self.search = QueryBar(source, initial)
        self.content.addWidget(self.search)
        self.intro = wrap(
            "Follow a word or phrase through saved text. Add B to compare two expressions. "
            "Only saved copies are searched. No live pages are opened.", "EmptyState",
        )
        self.content.addWidget(self.intro, 1)
        self.results = Results(self.colors)
        self.content.addWidget(self.results, 1)
        self.report = button("Report…", self.export)
        self.report.setAccessibleName("Review timeline report")
        self.report.setToolTip("Review the report before copying or saving it.")
        self.report.setEnabled(False)
        self.transfer = button("Try transfer…", self.transfer_example)
        self.transfer.setToolTip("Explore which copies would keep the fictional tram board’s changes.")
        self.transfer.hide()
        self.bar.insertWidget(1, self.transfer)
        self.bar.insertWidget(1, self.report)
        self.results.available.connect(self.report.setEnabled)
        self.results.requested.connect(self.schedule)
        self.results.chosen.connect(self.act)
        self.search.edited.connect(self.reset)
        self.search.submitted.connect(self.run)
        self._store = browser.saved_pages
        self.route: SavedPage | None = None
        self._token: tuple[int, int, int] | None = None
        self._example: dict[int, SavedPage] = {}
        self._reading: ArchiveJob | None = None
        self._review: ReportDialog | None = None
        self._pending = False
        self._finish: int | None = None
        self._ticket = 0
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.timeout.connect(self.read)
        self._watch = QTimer(self)
        self._watch.setInterval(550)
        self._watch.timeout.connect(self.fresh)
        self.finished.connect(self._watch.stop)
        shortcut(self, "Ctrl+F", self.search.first.setFocus)
        self.search.first.setFocus()
        if self.search.first.text():
            self.search.first.selectAll()
            QTimer.singleShot(0, self.run)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "results"):
            width = event.size().width() - 64
            self.search.fit(width)
            self.results.fit(width)
            fit_scroll(self.scroll, self.search, *self.results.sides, self.results.details, self.results)

    def reset(self) -> None:
        self._ticket += 1
        self._watch.stop()
        self._delay.stop()
        self._pending = False
        if self._review:
            self._review.reject()
        if self._reading:
            self._reading.requestInterruption()
        self.results.clear()
        self.intro.show()
        self._example.clear()
        self.transfer.hide()
        self.status.clear()

    def fresh(self) -> bool:
        if not self.guard() or self._finish is not None:
            return False
        if self._example:
            return True
        try:
            if self._store is self.browser.saved_pages and self._token == self._store.revision_token():
                return True
        except STORAGE_ERRORS:
            pass
        self.reset()
        self.status.setText("Saved Pages changed. Search again to review the current versions.")
        return False

    def run(self) -> None:
        if self.job or not self.guard() or self._finish is not None:
            return
        self.reset()
        source = self.search.scope.currentData()
        try:
            query = self.search.query()
            pages = None
            if source is None:
                pages = lesson()[1]
                self._example = {p.id: p for p in pages}
            else:
                self._store = self.browser.saved_pages
                self._store.usage()
                self._token = self._store.revision_token()
                if self._store.path == ":memory:":
                    pages = tuple(p for p in self._store.snapshot() if not source
                                  or source_key(p.page.url) == source_key(source))
        except STORAGE_ERRORS as exc:
            self.status.setText(str(exc))
            return
        path = self._store.path
        ticket = self._ticket

        def compute(check):
            if pages is not None:
                return scan(pages, query, check=check)
            return scan_file(path, query, url=source, check=check)

        def loaded(data: Timeline) -> None:
            if ticket != self._ticket or not self.fresh():
                return
            if not data.sources:
                self.status.setText("No saved copies in this scope. Save readable text or try the tram example.")
                return
            self.intro.hide()
            prefix = "Fictional example   ·   " if self._example else ""
            self.status.setText(f"{prefix}{data.copies} copies checked across {len(data.sources)} sources. "
                                "Changes in counts do not establish a correction.")
            self.results.load(data, bool(self._example))
            self.transfer.setVisible(bool(self._example))
            if not self._example:
                self._watch.start()

        self.work("Checking saved text in version order…", compute, loaded)

    def schedule(self) -> None:
        self._ticket += 1
        self._pending = False
        if self._reading:
            self._reading.requestInterruption()
        for side in self.results.sides:
            side.clear()
        self._delay.start(28)

    def page(self, side: Passage) -> SavedPage:
        version = side.version
        if version is None:
            raise ValueError("Choose a version.")
        copy = self._example.get(version.copy_id) if self._example else self._store.get(version.copy_id)
        return version.verify(copy)

    def read(self) -> None:
        """Only one task may be running and one newer selection waiting."""
        data = self.results.data
        if not data or not self.results.history or not self.fresh():
            return
        if self._reading:
            self._pending = True
            return
        self._pending = False
        ticket = self._ticket
        try:
            choices = tuple((s.version, self.page(s), s.term.currentData(), s.number.value())
                            for s in self.results.sides)
        except STORAGE_ERRORS as exc:
            self.reset()
            self.status.setText(str(exc))
            return

        def compute(check):
            found = []
            for edition, copy, which, number in choices:
                check()
                span = None if which is None else edition.locate(copy, data.query, which, number, check=check)
                found.append((copy, span))
            return found

        self._reading = job = ArchiveJob(compute, self)
        self.browser.archive_workers.append(job)
        job.finished.connect(lambda: self._render(ticket))
        job.start()

    def _render(self, ticket: int) -> None:
        job, self._reading = self._reading, None
        self.browser.archive_workers.remove(job)
        job.deleteLater()
        if self._finish is not None:
            self.done(self._finish)
        elif self._pending:
            self.read()
        elif ticket == self._ticket and self.results.history and self.fresh():
            if job.problem:
                self.status.setText(job.problem)
            elif job.result:
                for side, (page, span) in zip(self.results.sides, job.result, strict=True):
                    side.display(page, span)

    def act(self, side: Passage, action: str) -> None:
        if not self.fresh() or not self.results.history or not side.page or side not in self.results.sides:
            return
        try:
            page = self.page(side)
            if page != side.page:
                raise ValueError("The saved copy changed. Search again.")
        except STORAGE_ERRORS as exc:
            self.reset()
            self.status.setText(str(exc))
            return
        if action == "read" and not self._example:
            self.route = page
            self.accept()
            return
        if not side.span or not side.version:
            return
        if action == "copy":
            prefix = "Fictional example\n" if self._example else ""
            QApplication.clipboard().setText(prefix + citation(side.version, page, side.span))
            self.status.setText("Copied the quotation, source address, version, offsets and text hash.")
        elif action == "note" and not self._example and side.note.isEnabled():
            text = page.page.text
            match = text[side.span.start:side.span.end]
            # Research Notes strip their boundaries. Keep the chosen occurrence
            # even when the literal phrase includes spaces at either end.
            offset = side.span.start + len(match) - len(match.lstrip())
            quote = match.strip()
            anchor = capture_quote_anchor(text, quote, offset=offset)
            self.browser.open_research_capture_dialog(
                None, quote=quote, saved_copy=page, anchors=[anchor.to_dict()] if anchor else None,
            )

    def transfer_example(self) -> None:
        if self.job or not self._example or not self.guard():
            return
        from octobrowse.trail_pack import plan
        from octobrowse.trail_transfer import prepare

        from .trail_exchange import send_board

        def compute(check):
            library, pages = lesson()
            data = prepare(library.boards.current, library, pages, check)
            return data, plan(data.scan, check=check)

        def display(pair):
            if self._example and self.guard():
                send_board(self.browser, pair[0], True, pair[1])
                self.status.setText("Fictional example   ·   No copies added to your library.")

        self.work("Preparing the fictional tram board…", compute, display)

    def export(self) -> None:
        if self.job or not self.results.history or not self.results.data or not self.fresh():
            return
        dialog = ReportDialog(self, self.results.history, self.results.data.query, bool(self._example), self.fresh)
        self._review = dialog
        self.browser.tabs.currentChanged.connect(dialog.reject)
        self.finished.connect(dialog.reject)
        try:
            dialog.exec()
        finally:
            self._review = None
            dialog.deleteLater()

    def done(self, result: int) -> None:
        self._delay.stop()
        if self._reading:
            self._finish = result
            self._reading.requestInterruption()
            return
        super().done(result)


def show_timeline(browser: OctoBrowse, source: SavedPage | None = None, initial: str = "",
                  *, example: bool = False) -> bool:
    if not standard(browser):
        browser.set_status("Phrase Timeline is available in a standard tab.")
        return False
    multiline = any(c in initial for c in "\r\n\t")
    phrase = " ".join(initial.split()) if multiline else initial
    dialog = TimelineDialog(browser, None if example else source, phrase)
    if example:
        dialog.search.scope.setCurrentIndex(dialog.search.scope.count() - 1)
        dialog.search.scope.setEnabled(False)
    if multiline:
        dialog.search.space.setChecked(True)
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
            browser.set_status("That saved copy changed. Run the search again.")
        return False
    finally:
        dialog.deleteLater()
