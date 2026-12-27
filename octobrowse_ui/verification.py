"""An isolated, network-independent runtime check for frozen builds."""

from __future__ import annotations

import gc
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QTimer, QUrl, Qt
from PyQt6.QtWebEngineCore import QWebEngineScript

from octobrowse.offline_reader import Chapter
from octobrowse.page_archive import plan_restore, read_backup, write_backup
from octobrowse.page_changes import compare_pages
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages
from octobrowse.snapshots import verify_snapshot_bundle

from .library import LibrarySearchDialog
from .pane_compare import PaneComparison
from .reader_export import write_reader
from .saved import SavedPagesDialog
from .tab_search import TabSearch

if TYPE_CHECKING:
    from main import OctoBrowse

_URL = "https://runtime.example.test/local"
_HTML = """<!doctype html><title>Field log</title><link rel="icon" href="data:,">
<article><h1>Field log</h1><p>The tidepools sheltered a small group of sandpipers at low tide.</p>
<p>At midday the birds moved inland to the meadow beside the river.</p></article>"""


class WorkflowProbe(QObject):
    """Exercise WebEngine, extraction, version storage and routing in a temporary profile."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.view = browser.current_browser()
        self.stage = "dashboard"
        self.passed = False
        self.deadline = time.monotonic() + 30
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._advance)
        self.timer.start(75)

    def _finish(self, error: str = "") -> None:
        if self.browser.shutting_down:
            return
        self.timer.stop()
        self.passed = not error
        if sys.stderr is not None and error:
            print(f"Workflow smoke failed at {self.stage}. {error}", file=sys.stderr, flush=True)
        if sys.stdout is not None and not error:
            print("Dashboard, WebEngine, extraction, offline revisions and library routing passed.", flush=True)
            print("Backup, restore, undo, passage search, split layout and pane comparison passed.", flush=True)
            print("Offline snapshot, provenance and download cleanup passed.", flush=True)
        # A WebEngine callback must unwind before its view is destroyed.
        QTimer.singleShot(0, self.browser.close)

    def _advance(self) -> None:
        if self.browser.shutting_down:
            self.timer.stop()
            return
        if time.monotonic() > self.deadline:
            self._finish("Timed out.")
            return
        try:
            if self.view.property("loading") or not self.view.property("load_ok"):
                return
            if self.stage == "dashboard":
                if not self.view.property("generated_page") or self.view.url().host() != "octobrowse.local":
                    self._finish("Expected the isolated dashboard.")
                    return
                self.stage = "dashboard DOM"
                self.view.page().runJavaScript(
                    """document.querySelector('h1')?.innerText === 'OctoBrowse'
                       && Boolean(document.querySelector('a[href="octo:saved"]')?.offsetWidth)""",
                    QWebEngineScript.ScriptWorldId.ApplicationWorld.value,
                    self._dashboard_ready,
                )
            elif self.stage == "local fixture" and self.view.url() == QUrl(_URL):
                self.stage = "article extraction"
                self.browser.extract_readable_page(self.view, self._verify)
            elif self.stage == "second fixture" and self.view.url() == QUrl(_URL + "/other"):
                self.stage = "passage search"
                self.search = TabSearch(self.browser)
                self.search.search.setText("sandpipers")
                self.search.start()
            elif self.stage == "passage search" and not self.search.queue and not self.search.pending:
                if self.search.results.count() != 2:
                    raise ValueError("Expected two matching web documents.")
                self.stage = "split layout"
                self.search.results.selectAll()
                self.search.compare()
                self.search.deleteLater()
                pair = self.browser.tabs.active_pair
                if pair is None or not self.browser.tabs.partner(self.view):
                    raise ValueError("The two matches were not paired.")
                pair.swap()
                pair.rotate()
                snapshot = self.browser.get_session_snapshot()
                if len(snapshot["tabs"]) != 2 or not any("split" in t for t in snapshot["tabs"]):
                    raise ValueError("Missing session layout.")
                self.stage = "pane comparison"
                self.comparison = PaneComparison(self.browser)
            elif self.stage == "pane comparison" and self.comparison.sections:
                body = self.comparison.body.toPlainText()
                if "Second survey" not in body or "Field log" not in body:
                    raise ValueError("Missing differences in the aligned document.")
                self.comparison.mode.setCurrentIndex(1)
                if "sandpipers" not in self.comparison.body.toPlainText():
                    raise ValueError("Missing shared text in the aligned document.")
                self.comparison.reject()
                self.comparison.deleteLater()
                self.browser.tabs.end_split()
                self.stage = "offline snapshot"
                self.archive = self.browser.store.directory / "fixture.mhtml"
                self.browser.profile.downloadRequested.connect(lambda _: QTimer.singleShot(0, gc.collect))
                self.browser.start_offline_snapshot(self.view, str(self.archive))
            elif self.stage == "offline snapshot":
                if (
                    self.browser.pending_snapshot_saves or self.browser.snapshot_targets_in_progress
                    or self.browser.snapshot_workers or self.browser.downloads
                ):
                    return
                result = verify_snapshot_bundle(self.archive)
                source = (result.manifest or {}).get("source", {})
                if (
                    not result.valid or source.get("url") != _URL + "/other"
                    or source.get("private_capture") is not False
                ):
                    raise ValueError("The saved archive or its source did not verify.")
                if not any(
                    item.get("file") == str(self.archive) and item.get("status") == "complete"
                    for item in self.browser.downloads_history
                ):
                    raise ValueError("The completed snapshot is missing from download history.")
                self._finish()
        except Exception as exc:
            self._finish(str(exc) or type(exc).__name__)

    def _dashboard_ready(self, loaded: object) -> None:
        if self.browser.shutting_down:
            return
        if loaded is not True:
            self._finish("The dashboard did not render the saved pages link.")
            return
        try:
            self.stage = "local fixture"
            self.view = self.browser.add_tab(QUrl("about:blank"), "Local fixture", private=False)
            self.view.setHtml(_HTML, QUrl(_URL))
        except Exception as exc:
            self._finish(str(exc) or type(exc).__name__)

    def _verify(self, article: ReadablePage) -> None:
        if self.browser.shutting_down:
            return
        try:
            if article.url != _URL or "tidepools" not in article.text:
                raise ValueError("The synthetic article was not extracted.")
            self.stage = "offline storage"
            store = self.browser.saved_pages
            original, _ = store.save(article, private=False)
            updated, _ = store.save(replace(article, text="A revised report."), private=False)
            store.close()
            if store.latest(_URL) != updated or not compare_pages(original.page, updated.page):
                raise ValueError("Saved revisions did not survive a restart.")
            self.stage = "library routing"
            library = LibrarySearchDialog(self.browser)
            library.filter_entries("tidepools")
            if library.results.count() != 1:
                raise ValueError("The older version was not searchable.")
            route = library.results.item(0).data(Qt.ItemDataRole.UserRole)
            if route.get("copy_id") != original.id:
                raise ValueError("Library Search returned the wrong revision.")
            viewer = SavedPagesDialog(self.browser, copy_id=route["copy_id"], query=route["query"])
            if viewer.current != original or viewer.text.textCursor().selectedText() != "tidepools":
                raise ValueError("The reader did not select the expected passage.")
            library.deleteLater()
            viewer.deleteLater()
            self.stage = "printable reader"
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "reader.html"
                write_reader(str(path), "Field log", [Chapter(original)])
                html = path.read_text(encoding="utf-8")
                if "tidepools" not in html or "A revised report." in html or "<script" in html:
                    raise ValueError("The portable reader did not contain the selected copy.")
                self.stage = "verified backup and restore"
                archive = Path(directory) / "check.octopages"
                write_backup(store, archive)
                with SavedPages(Path(directory) / "restored.sqlite") as target:
                    plan = plan_restore(target.snapshot(), read_backup(archive))
                    receipt = target.restore(plan.local, plan.order({source.key for source in plan.sources}))
                    if target.snapshot() != store.snapshot() or len(target.search("tidepools")) != 1:
                        raise ValueError("The restored copies did not match.")
                    if target.undo_restore(receipt) != 2 or target.snapshot():
                        raise ValueError("Restore undo failed.")
            if store.clear() != 2 or store.search("tidepools"):
                raise ValueError("Saved copies were not cleared.")
            self.stage = "second fixture"
            self.view = self.browser.add_tab(QUrl("about:blank"), "Second fixture", private=False)
            self.view.setHtml(_HTML.replace("Field log", "Second survey"), QUrl(_URL + "/other"))
        except Exception as exc:
            self._finish(str(exc) or type(exc).__name__)
            return
