"""Named workspaces with an on-demand, local review of saved sources."""

from __future__ import annotations

import time
from collections import deque
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox, QVBoxLayout,
)

from octobrowse.saved_pages import SavedPage

from .saved import STORAGE_ERRORS
from .widgets import SearchField, ToolDialog, button, label

if TYPE_CHECKING:
    from main import OctoBrowse
    from octobrowse.workspace_review import QuoteTally, ReviewSource, WorkspaceReview


class _Signals(QObject):
    ready = pyqtSignal(int, object)


class _CheckSource(QRunnable):
    """Run pure comparison work only. SQLite and widgets stay on the GUI thread."""

    def __init__(self, ticket: int, source: ReviewSource, copy: SavedPage) -> None:
        super().__init__()
        self.ticket = ticket
        self.source = source
        self.copy = copy
        self.signals = _Signals()

    @pyqtSlot()
    def run(self) -> None:
        try:
            result = self.source.check(self.copy)
        except Exception as exc:
            self.signals.ready.emit(self.ticket, str(exc))
        else:
            self.signals.ready.emit(self.ticket, result)


class WorkspaceDialog(ToolDialog):
    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser, "Research Workspaces", 1020, 640)
        self.browser = browser
        self.review: WorkspaceReview | None = None
        self.tallies: dict[int, QuoteTally] = {}
        self.pending: deque[ReviewSource] = deque()
        self.ticket = 0
        self.running = False
        self.finished.connect(self._stop)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(label("Research Workspaces", "PaletteTitle"))
        header.addStretch()
        self.open_missing = button("Open missing tabs…", self._plan)
        header.addWidget(self.open_missing)
        self.export_reader = button("Export offline reader…", self._export_reader)
        self.export_reader.setToolTip("Choose saved versions and optional notes for a printable, offline HTML file.")
        header.addWidget(self.export_reader)
        header.addWidget(button("Save Current Tabs", self._save, "Primary"))
        layout.addLayout(header)
        intro = label("Save standard tabs with their pins and split layouts. Private tabs stay out of workspaces.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        columns = QHBoxLayout()
        columns.setSpacing(18)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setAccessibleName("Named workspaces")
        self.search = SearchField(self.list, "Search workspaces")
        self.search.textChanged.connect(self.refresh)
        self.search.returnPressed.connect(self._focus_sources)
        self.list.currentRowChanged.connect(self._select)
        self.list.itemDoubleClicked.connect(lambda _item: self._open(False))
        left.addWidget(self.search)
        left.addWidget(self.list, 1)
        self.basket = button("Review in Link Basket…", self._basket)
        self.basket.setToolTip("Combine these addresses with other lists without changing this workspace.")
        left.addWidget(self.basket)
        columns.addLayout(left, 2)
        right = QVBoxLayout()
        self.title = label("", "ReadingTitle")
        self.title.setWordWrap(True)
        self.title.setMaximumHeight(52)
        right.addWidget(self.title)
        self.coverage = label("")
        self.coverage.setWordWrap(True)
        right.addWidget(self.coverage)
        self.sources = QListWidget()
        self.sources.setAccessibleName("Offline workspace coverage")
        self.sources.setObjectName("SearchResults")
        self.sources.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sources.currentRowChanged.connect(self._sync_read)
        self.sources.itemActivated.connect(lambda _item: self._read())
        right.addWidget(self.sources, 1)
        actions = QHBoxLayout()
        self.read = button("Read saved copy", self._read)
        self.check = button("Check workspace quotes", self._check)
        self.copy = button("Copy report", self._copy)
        self.copy.setToolTip("Copies source addresses, version counts and check results. Page and note text stay here.")
        for control in (self.read, self.check, self.copy):
            actions.addWidget(control)
        actions.addStretch()
        right.addLayout(actions)
        columns.addLayout(right, 3)
        layout.addLayout(columns, 1)
        self.status = label("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        controls = QHBoxLayout()
        self.manage = [
            button("Open Alongside", lambda: self._open(False)),
            button("Replace Ordinary Tabs", lambda: self._open(True)),
            button("Export Markdown", lambda: self._export(False)),
            button("Export Research Pack", lambda: self._export(True)),
            button("Delete", self._delete, "Danger"),
        ]
        for control in self.manage:
            controls.addWidget(control)
        controls.addStretch()
        controls.addWidget(button("Close", self.accept))
        layout.addLayout(controls)
        self.refresh()
        self.search.setFocus()

    def selected(self) -> dict | None:
        item = self.list.currentItem()
        key = item.data(Qt.ItemDataRole.UserRole) if item else None
        return self.browser.workspace_by_id(key) if key else None

    def refresh(self) -> None:
        self.list.blockSignals(True)
        try:
            self.list.clear()
            terms = self.search.text().casefold().split()
            for record in sorted(self.browser.workspaces, key=lambda item: item["updated_at"], reverse=True):
                if not all(term in record["name"].casefold() for term in terms):
                    continue
                stamp = time.strftime("%d %b %Y, %H:%M", time.localtime(record["updated_at"]))
                count = len(record["tabs"])
                pairs = sum("split" in tab for tab in record["tabs"])
                layout = f"  ·  {pairs} split{'s' if pairs != 1 else ''}" if pairs else ""
                item = QListWidgetItem(f"{record['name']}\n{count} tab{'s' if count != 1 else ''}{layout}  ·  {stamp}")
                item.setData(Qt.ItemDataRole.UserRole, record["id"])
                self.list.addItem(item)
            if self.list.count():
                self.list.setCurrentRow(0)
        finally:
            self.list.blockSignals(False)
        self._select()

    def _select(self) -> None:
        from octobrowse.workspace_review import build_review

        self._stop()
        self.review = None
        self.tallies.clear()
        self.sources.clear()
        self.check.setEnabled(False)
        self.copy.setEnabled(False)
        self.read.setEnabled(False)
        self.export_reader.setEnabled(False)
        workspace = self.selected()
        self.open_missing.setEnabled(workspace is not None)
        self.basket.setEnabled(workspace is not None)
        for control in self.manage:
            control.setEnabled(workspace is not None)
        if workspace is None:
            self.title.setText("No matching workspaces" if self.search.text() else "No saved workspaces yet")
            self.coverage.setText("Choose Save Current Tabs to collect your open web pages.")
            self.status.clear()
            return
        self.title.setText(workspace["name"])
        try:
            self.review = build_review(workspace, self.browser.notes, self.browser.saved_pages.search())
        except STORAGE_ERRORS as exc:
            self.coverage.setText("Saved Pages is unavailable.")
            self.status.setText(str(exc))
            return
        self.coverage.setText(self.review.coverage)
        self.export_reader.setEnabled(any(source.versions for source in self.review.sources))
        self.check.setEnabled(any(source.checkable for source in self.review.sources))
        self.copy.setEnabled(bool(self.review.sources))
        self._update_sources()
        if self.review.sources:
            self.sources.setCurrentRow(0)
        self.status.setText(
            "Check quotations in the latest saved text without visiting the sites. A match only shows text presence."
            if self.check.isEnabled() else
            "Use Ctrl+Alt+S on a standard web page to save text. Select a passage to add a source-linked quote."
        )

    def _update_sources(self) -> None:
        if self.review is None:
            return
        for i, source in enumerate(self.review.sources):
            item = self.sources.item(i)
            if item is None:
                item = QListWidgetItem()
                self.sources.addItem(item)
            positions = ", ".join(map(str, source.tab_numbers))
            text = f"{positions}     {source.title}\n{source.url}\n{source.description}"
            if source.copy_id and (result := self.tallies.get(source.copy_id)):
                text += f"\nCopy #{result.copy_id}  ·  {result.summary}"
            item.setText(text)

    def _focus_sources(self) -> None:
        if self.sources.count():
            self.sources.setFocus()

    def _selected_copy(self) -> int | None:
        row = self.sources.currentRow()
        if self.review and 0 <= row < len(self.review.sources):
            return self.review.sources[row].copy_id
        return None

    def _sync_read(self) -> None:
        self.read.setEnabled(not self.running and self._selected_copy() is not None)

    def _read(self) -> None:
        copy_id = self._selected_copy()
        if not self.running and copy_id is not None:
            self.browser.open_saved_pages(copy_id=copy_id)
            row = self.sources.currentRow()
            self._select()
            self.sources.setCurrentRow(row)

    def _export_reader(self) -> None:
        from .reader_export import ReaderExportDialog

        if self.running or not self.review or not any(source.versions for source in self.review.sources):
            return
        dialog = ReaderExportDialog(
            self, self.browser.saved_pages, self.review, self.browser.notes, self._selected_copy(),
        )
        if dialog.exec():
            self.status.setText("Saved an offline HTML reader. You can open it in a browser or print it.")
        dialog.deleteLater()

    def _stop(self) -> None:
        # At most one bounded check is in flight. A late worker cannot update
        # a different workspace, a restarted review, or a closed dialog.
        self.ticket += 1
        self.pending.clear()
        self.running = False
        self.check.setText("Check workspace quotes")
        self._sync_read()
        self.export_reader.setEnabled(bool(self.review and any(source.versions for source in self.review.sources)))
        self.copy.setEnabled(bool(self.review and self.review.sources))

    def _check(self) -> None:
        if self.running:
            self._stop()
            self.status.setText("Stopped. Unchecked sources are identified in the report.")
            return
        self._select()
        if not self.review:
            return
        self.pending.extend(source for source in self.review.sources if source.checkable)
        if self.pending:
            self.running = True
            self.check.setText("Stop checks")
            self.read.setEnabled(False)
            self.export_reader.setEnabled(False)
            self.copy.setEnabled(False)
            self._next()

    def _next(self) -> None:
        if not self.pending:
            self._stop()
            checked = len(self.tallies)
            self.status.setText(
                f"Checked {checked} saved source{'s' if checked != 1 else ''}. "
                "Review missing or ambiguous quotes in the saved copy. Extraction limits can affect matches."
            )
            return
        total = len(self.pending) + len(self.tallies)
        self.status.setText(f"Checking source {len(self.tallies) + 1} of {total} on this device…")
        source = self.pending.popleft()
        try:
            copy = self.browser.saved_pages.get(source.copy_id)
            if not copy:
                raise ValueError("The saved copy has been removed. Restart the review to update the list.")
        except STORAGE_ERRORS as exc:
            self._stop()
            self.status.setText(str(exc))
            return
        job = _CheckSource(self.ticket, source, copy)
        job.signals.ready.connect(self._received, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    @pyqtSlot(int, object)
    def _received(self, ticket: int, result: object) -> None:
        from octobrowse.workspace_review import QuoteTally

        if ticket != self.ticket or not self.running:
            return
        if not isinstance(result, QuoteTally):
            self._stop()
            self.status.setText(f"Could not check this workspace. {result}")
            return
        self.tallies[result.copy_id] = result
        self._update_sources()
        self._next()

    def _copy(self) -> None:
        if self.review and not self.running:
            QApplication.clipboard().setText(self.review.report(self.tallies))
            self.status.setText("Copied the report with source addresses and counts. Page and note text were omitted.")

    def _save(self) -> None:
        self.browser.save_current_workspace()
        self.search.clear()
        self.refresh()

    def _open(self, replace: bool) -> None:
        if record := self.selected():
            self.browser.restore_workspace(record, replace=replace)

    def _plan(self) -> None:
        from .workspace_plan import show_plan

        if record := self.selected():
            if show_plan(self.browser, record["id"]):
                self.accept()

    def _basket(self) -> None:
        from .link_basket import show_basket

        if record := self.selected():
            if show_basket(self.browser, record["id"]):
                self.accept()
            else:
                self.refresh()

    def _export(self, research: bool) -> None:
        if record := self.selected():
            if research:
                self.browser.export_workspace_research(record)
            else:
                self.browser.export_workspace(record)

    def _delete(self) -> None:
        record = self.selected()
        if not record:
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle("Delete Workspace")
        confirm.setTextFormat(Qt.TextFormat.PlainText)
        confirm.setText(f"Delete '{record['name']}'? Saved pages and notes will stay.")
        confirm.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        confirm.setDefaultButton(QMessageBox.StandardButton.No)
        if confirm.exec() == QMessageBox.StandardButton.Yes:
            self.browser.workspaces = [item for item in self.browser.workspaces if item["id"] != record["id"]]
            self.browser.save_settings()
            self.refresh()
        confirm.deleteLater()
