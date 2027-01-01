"""Revision Map over an explicit interval of saved text. No live-page calls."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QBoxLayout

from octobrowse.evidence import capture_quote_anchor
from octobrowse.phrase_match import Span
from octobrowse.phrase_report import citation
from octobrowse.reading_plan import ReadingPlan, plan
from octobrowse.revision_map import STALE, RevisionMap, scan, scan_file
from octobrowse.revision_report import Report
from octobrowse.ridge_lesson import guides
from octobrowse.saved_pages import SavedPage, source_key
from octobrowse.section_history import Section, section
from .reading_plan import ReadingBar, ReadingDialog
from .reflow import fit_row, fit_scroll
from .revision_detail import Detail
from .revision_index import Index
from .revision_report import Review
from .revision_scope import Scope
from .saved import STORAGE_ERRORS
from .section_history import CompareSection
from .trail_tools import TrailWindow, standard, wrap
from .widgets import button, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse


class RevisionDialog(TrailWindow):
    def __init__(self, browser: OctoBrowse, source: SavedPage | None = None, query: str = ""):
        super().__init__(browser, "Revision Map", 1160, 806)
        self.scope = Scope()
        self.content.addWidget(self.scope)
        self.intro = wrap(
            "What changed between saves?\n\n"
            "Choose two or more versions of one saved source. Follow every exact paragraph, including "
            "text that left and came back. Compare relative order even when an introduction was added.\n\n"
            "Try Ridge Line to trace a glass carriage through six fictional museum guides. "
            "The example stays out of your library.", "EmptyState",
        )
        self.content.addWidget(self.intro, 1)
        self.summary = wrap("")
        self.content.addWidget(self.summary)
        self.columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.columns.setSpacing(16)
        self.index = Index(self.colors)
        self.detail = Detail(self.colors)
        self.empty = wrap("Nothing matches this filter. Try All paragraphs or change the search.", "EmptyState")
        self.columns.addWidget(self.index, 4)
        self.columns.addWidget(self.detail, 7)
        self.columns.addWidget(self.empty, 7)
        self.content.addLayout(self.columns, 1)
        self.compare = button("Compare section…", self.compare_section)
        self.compare.setToolTip("Compare text between two unchanged paragraphs and follow another wording")
        self.bar.insertWidget(1, self.compare)
        self.report = button("Report…", self.review)
        self.report.setAccessibleName("Review or check the current paragraph report")
        self.bar.insertWidget(2, self.report)
        self.planner = button("Reading plan…", self.reading_plan)
        self.planner.setToolTip("Find the fewest saves that show the count and order evidence for this filter")
        self.bar.insertWidget(1, self.planner)
        self.walk = ReadingBar(self.end_plan)
        self.layout_box.insertWidget(self.layout_box.indexOf(self.scroll) + 1, self.walk)
        self.walk.requested.connect(self.go_to_stop)
        self.reveal = QTimer(self)
        self.reveal.setSingleShot(True)
        self.reveal.timeout.connect(self.reveal_stop)
        self.index.model.modelAboutToBeReset.connect(self.walk.clear)
        self.index.search.textChanged.connect(self.walk.clear)
        self.finished.connect(self.walk.clear)
        self.data: RevisionMap | None = None
        self.route: SavedPage | None = None
        self.example: dict[int, SavedPage] | None = None
        self.initial = query if 0 < len(query) <= 200 else ""
        self.store = browser.saved_pages
        self.catalog_token = None
        self.token = None
        self.watch = QTimer(self)
        self.watch.setInterval(500)
        self.watch.timeout.connect(self.fresh)
        self._review: Review | None = None
        self._comparison: CompareSection | None = None
        self._plan: ReadingDialog | None = None
        self.finished.connect(self.watch.stop)
        self.finished.connect(self.index.stop)
        self.scope.edited.connect(self.reset)
        self.scope.submitted.connect(self.run)
        self.scope.requested.connect(self.refresh)
        self.index.selected.connect(self.choose)
        self.detail.inspected.connect(self.inspect)
        self.detail.requested.connect(self.act)
        shortcut(self, "Ctrl+F", self.focus_filter)
        self.refresh(source.page.url if source else "")
        self.scope.sources.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "detail"):
            self.fit()
            focus = self.focusWidget()
            if self.walk.itinerary and focus and (focus is self.detail.strip or self.walk.isAncestorOf(focus)):
                self.reveal.start(0)

    def fit(self):
        available = self.width() - 65
        self.scope.fit(available)
        stacked = fit_row(self.columns, available, minimum=850)
        self.index.list.setMaximumHeight(230 if stacked else 16_777_215)
        self.detail.fit(available if stacked else available * 7 // 11 - 16)
        fit_scroll(self.scroll, self.scope, self.index, self.detail)
        fit_row(self.bar, self.width() - 38)
        self.walk.fit(self.width() - 38)

    def focus_filter(self):
        if self.data and not self.job:
            self.index.search.setFocus()
            self.index.search.selectAll()

    def refresh(self, url: str = ""):
        if not self.job and self.guard():
            self.store = self.browser.saved_pages
            self.catalog_token = None
            try:
                key = source_key(url) if url else self.scope.sources.currentData()
                self.store.usage()
                token = self.store.revision_token()
                self.scope.fill(self.store, key)
                if self.store.revision_token() != token:
                    raise ValueError(STALE)
                self.catalog_token = token
            except STORAGE_ERRORS:
                self.scope.fill(None)
                self.status.setText("Could not read Saved Pages. Refresh to try again or use the example.")
            self.fit()

    def reset(self):
        if self._review:
            self._review.reject()
        if self._comparison:
            self._comparison.reject()
        if self._plan:
            self._plan.reject()
        self.watch.stop()
        self.data = self.example = self.token = None
        self.report.setEnabled(False)
        self.planner.setEnabled(False)
        self.compare.setEnabled(False)
        self.detail.show_row(None, -1)
        self.index.show_map(None)
        self.index.hide()
        self.empty.hide()
        self.summary.hide()
        self.summary.clear()
        self.intro.show()
        if not self.scope.run.isEnabled():
            self.status.setText("Choose at least two saves in order, or try Ridge Line.")
        elif self.scope.fictional:
            self.status.setText("Fictional example. No pages will be saved.")
        else:
            self.status.setText("Local saved text only. Dates can differ from save order.")

    def stale(self):
        self.reset()
        self.status.setText("Saved Pages changed. Refresh the list and map the versions again.")

    def fresh(self) -> bool:
        if not self.guard():
            return False
        if self.example is not None:
            return True
        try:
            if (self.token is not None and self.store is self.browser.saved_pages
                    and self.store.revision_token() == self.token):
                return True
        except STORAGE_ERRORS:
            pass
        self.stale()
        return False

    def run(self):
        if self.job or not self.guard():
            return
        self.reset()
        pages = None
        path = self.store.path
        try:
            url, ids = self.scope.selection()
            if self.scope.fictional:
                self.example = {c.id: c for c in guides()}
                pages = tuple(self.example[i] for i in ids)
            else:
                if self.store is not self.browser.saved_pages:
                    raise ValueError(STALE)
                self.store.usage()
                self.token = self.store.revision_token()
                if self.token is None or self.catalog_token != self.token:
                    raise ValueError(STALE)
                if path == ":memory:":
                    key = source_key(url)
                    candidates = [p for p in self.store.snapshot() if source_key(p.page.url) == key]
                    start = next((j for j, p in enumerate(candidates) if p.id == ids[0]), len(candidates))
                    pages = tuple(candidates[start:start + len(ids)])
                    if tuple(p.id for p in pages) != ids:
                        raise ValueError(STALE)
        except (KeyError, *STORAGE_ERRORS):
            self.stale()
            return

        def compute(check):
            chart = scan(pages, check=check) if pages is not None else scan_file(path, url, ids, check=check)
            counts = tuple(len(chart.select(mode, check=check)) for mode in ("changed", "hidden", "order"))
            return chart, counts

        def loaded(result):
            if not self.fresh():
                return
            chart, (count, hidden, moved) = result
            self.data = chart
            self.intro.hide()
            self.summary.show()
            self.index.show()
            title = "Fictional example" if self.example is not None else "Saved text"
            self.summary.setText(
                f"{title}   /   {len(chart.versions)} saves   ·   {count:,} of {len(chart.tracks):,} paragraphs changed"
                f"   ·   {hidden:,} varied despite equal end counts   ·   {moved:,} with an order reversal"
            )
            self.status.setText("Exact text only. Numbering starts at v1 for this interval. A dash means absent.")
            if self.example is None:
                self.watch.start()
            self.index.show_map(chart, self.initial if self.example is None else "")
            self.initial = ""
            self.focus_filter()
            self.fit()

        self.work("Mapping saved paragraphs…", compute, loaded)

    def choose(self, row: int):
        if self.data and self.fresh():
            self.empty.setText("Filtering saved text…" if self.index.pending else
                               "Nothing matches this filter. Try All paragraphs or change the search.")
            self.empty.setVisible(row < 0)
            self.report.setEnabled(row >= 0)
            self.planner.setEnabled(row >= 0)
            self.compare.setEnabled(row >= 0)
            self.detail.show_row(self.data, row)
            self.fit()

    def page(self, i: int) -> SavedPage:
        version = self.data.versions[i]
        store = self.example if self.example is not None else self.store
        return version.verify(store.get(version.edition.copy_id))

    def inspect(self):
        if self.data and self.fresh():
            try:
                self.detail.inspect(self.page(self.detail.version.currentIndex()), self.example is not None)
            except STORAGE_ERRORS:
                self.stale()

    def act(self, action: str):
        if self.job or self.data is None or self.detail.row < 0 or not self.fresh():
            return
        detail = self.detail
        i = detail.version.currentIndex()
        try:
            page = self.page(i)
            if page != detail.page:
                raise ValueError(STALE)
            if action == "read" and self.example is None:
                self.route = page
                self.accept()
                return
            if detail.place is None:
                return
            p = self.data.locate(page, detail.row, i, detail.occurrence.value())
            if action == "copy":
                text = citation(self.data.versions[i].edition, page, Span(p.start, p.end))
                if self.fresh():
                    prefix = "Fictional example\n" if self.example is not None else ""
                    QApplication.clipboard().setText(prefix + text)
                    self.status.setText("Copied the exact paragraph, address, offset and saved-text hash.")
            elif action == "note" and self.example is None:
                raw = page.page.text[p.start:p.end]
                quote = raw.strip()
                anchor = capture_quote_anchor(page.page.text, quote, offset=p.start + len(raw) - len(raw.lstrip()))
                if not anchor:
                    self.status.setText("This paragraph is too long for a note. Copy the citation or read it offline.")
                    return
                self.browser.open_research_capture_dialog(
                    None, quote=quote, saved_copy=page, anchors=[anchor.to_dict()],
                )
        except STORAGE_ERRORS:
            self.stale()

    def compare_section(self):
        if self.job or self.data is None or self.detail.row < 0 or not self.fresh():
            return
        chart, row = self.data, self.detail.row
        version, occurrence = self.detail.version.currentIndex(), self.detail.occurrence.value()

        def compute(check):
            return section(chart, row, version, occurrence, check=check)

        def done(part: Section):
            if self.data is not chart or not self.fresh():
                return
            self._comparison = dialog = CompareSection(self, part, version)
            self.finished.connect(dialog.reject)
            try:
                if dialog.exec() and dialog.route and self.data is chart and self.fresh():
                    line = dialog.route
                    i = line.place.version
                    try:
                        if chart.locate(self.page(i), line.row, i, line.occurrence) != line.place:
                            raise ValueError(STALE)
                    except STORAGE_ERRORS:
                        self.stale()
                        return
                    self.index.trace(line.row)
                    if self.data is chart and self.detail.row == line.row:
                        self.detail.version.setCurrentIndex(i)
                        self.detail.occurrence.setValue(line.occurrence)
                        self.detail.quote.setFocus()
                        self.scroll.ensureWidgetVisible(self.detail.quote)
                        self.status.setText("Showing the chosen occurrence. The paragraph filter was cleared.")
                elif self.data is chart:
                    self.status.setText("Select a paragraph to trace it through the saved text.")
            finally:
                self._comparison = None
                dialog.deleteLater()

        self.work("Finding unchanged boundaries…", compute, done)
        if self.job:
            self.walk.setEnabled(False)

    def _received(self):
        # The stop bar lives outside the scrolling body. Restore it even on cancellation or failure.
        self.walk.setEnabled(True)
        super()._received()

    def reading_plan(self):
        if self.job or not self.data or not self.fresh():
            return
        if self.index.timer.isActive():
            self.index.filter()
        if self.index.pending:
            self.status.setText("Wait for the paragraph filter to finish, then choose Reading plan.")
            return
        chart, rows, row = self.data, self.index.model.ids, self.detail.row
        if not chart or row not in rows:
            return
        current = self.walk.itinerary
        if current:
            self.choose_stops(current.group, current.single)
            return

        def compute(check):
            group = plan(chart, rows, check=check)
            return group, group if len(rows) == 1 else plan(chart, (row,), check=check)

        def done(result: tuple[ReadingPlan, ReadingPlan]):
            if (self.data is chart and self.index.model.ids is rows and self.detail.row == row
                    and not self.index.timer.isActive() and self.fresh()):
                self.choose_stops(*result)

        self.work("Finding the shortest reading plan…", compute, done)

    def choose_stops(self, group: ReadingPlan, single: ReadingPlan):
        chart, rows = self.data, self.index.model.ids
        self._plan = dialog = ReadingDialog(self, group, single)
        self.finished.connect(dialog.reject)
        if self.walk.itinerary:
            dialog.resume(self.walk.itinerary, self.walk.stop.currentIndex())
        try:
            if not dialog.exec() or not dialog.route:
                if self.data is chart:
                    self.status.setText("Reading plan closed. No saves changed.")
                return
            if (self.data is not chart or self.index.model.ids is not rows or self.index.timer.isActive()
                    or not self.fresh()):
                return
            i = dialog.list.currentRow()
            self.walk.begin(dialog.selection(), i)
            self.go_to_stop(i)
            if self.data is chart:
                self.detail.strip.setFocus()
        finally:
            self._plan = None
            dialog.deleteLater()

    def go_to_stop(self, i: int):
        itinerary = self.walk.itinerary
        if (not itinerary or not 0 <= i < len(itinerary.active.stops) or self.job or not self.data
                or not self.fresh()):
            return
        chart, rows = self.data, self.index.model.ids
        target, version, before = itinerary.target(i)
        if target not in rows:
            self.end_plan()
            return
        self.index.list.setCurrentIndex(self.index.model.index(rows.index(target)))
        if self.data is not chart or self.detail.row != target:
            return
        if before is not None:
            choices = self.detail.comparison
            for j in range(choices.count()):
                turn = choices.itemData(j)
                if (turn.before, turn.after) == (before, before + 1):
                    choices.setCurrentIndex(j)
                    break
        self.detail.version.setCurrentIndex(version)
        if self.data is chart and self.walk.itinerary is itinerary:
            self.walk.point_to(i)
            self.reveal.start(0)
            self.status.setText("Reading plan active. Changing the filter ends the plan.")

    def reveal_stop(self):
        if self.walk.itinerary and self.data and self.isVisible():
            self.scroll.ensureWidgetVisible(self.detail.strip, 10, 18)

    def end_plan(self):
        self.walk.clear()
        self.status.setText("Ended the reading plan. Your paragraph and version are unchanged.")

    def review(self):
        if self.job or self.data is None or self.detail.row < 0 or not self.fresh():
            return
        data = Report(self.data, self.detail.row, self.detail.turn(), example=self.example is not None)
        self._review = review = Review(self, data, self.fresh)
        self.browser.tabs.currentChanged.connect(review.reject)
        self.finished.connect(review.reject)
        try:
            review.exec()
        finally:
            self._review = None
            review.deleteLater()


def show_revisions(browser: OctoBrowse, source: SavedPage | None = None, query: str = "", *, example=False) -> bool:
    if not standard(browser):
        browser.set_status("Revision Map is available in a standard tab.")
        return False
    dialog = RevisionDialog(browser, source, query)
    if example:
        QTimer.singleShot(0, dialog.scope.example)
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
            browser.set_status(STALE)
        return False
    finally:
        dialog.deleteLater()
