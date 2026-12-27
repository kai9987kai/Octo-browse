"""Interactive comparison tour with disposable browser state and two local reports."""

from __future__ import annotations

import argparse
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, QUrl, Qt
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox, QToolBar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.field_reports import article
from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.page_archive import plan_restore, read_backup, write_backup
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages
from octobrowse.version import __version__
from octobrowse_ui.backups import BackupDialog
from octobrowse_ui.tab_search import TabSearch

WEST = ReadablePage(
    "At low tide, the survey team counted 57 sandpipers near the salt marsh.\n\n"
    "The birds fed in small groups along the waterline.",
    "West lagoon", "https://lagoon.example.test/survey",
)
NORTH = ReadablePage(
    "At low tide, the survey team counted 86 sandpipers beside the sandbar.\n\n"
    "The birds fed in small groups along the waterline.",
    "North inlet", "https://inlet.example.test/survey",
)


def sample_backup(browser: OctoBrowse, folder: Path) -> Path:
    """One exact match, an older version and a new source in a real backup."""
    path = folder / "Sample survey.octopages"
    browser.saved_pages.save(WEST, private=False, now=1700100000)
    with SavedPages(":memory:") as sample:
        sample.save(replace(WEST, text=WEST.text.replace("57", "42")), private=False, now=1700000000)
        sample.save(WEST, private=False, now=1700100000)
        sample.save(NORTH, private=False, now=1700200000)
        write_backup(sample, path)
    return path


class Tour(QToolBar):
    def __init__(self, browser: OctoBrowse, folder: Path) -> None:
        super().__init__("Comparison demo", browser)
        self.browser = browser
        self.backup = sample_backup(browser, folder)
        self.setMovable(False)
        self.setObjectName("ComparisonTour")
        self.setStyleSheet("""
            #ComparisonTour { background: #143d46; border: none; padding: 5px 12px; spacing: 6px; }
            #ComparisonTour QLabel { color: #f1fcfb; padding: 0 8px 0 2px; }
            #ComparisonTour QToolButton { color: white; background: #24525a; border: 1px solid #618389;
                border-radius: 5px; padding: 5px 9px; margin: 4px 3px; }
            #ComparisonTour QToolButton:hover, #ComparisonTour QToolButton:focus {
                background: #d2f6ed; color: #143d46; border-color: white; }
        """)
        self.addWidget(QLabel("<b>Temporary demo</b> &nbsp; Profile discarded on close"))
        self.search = self.addAction("Find sandpipers", self.find_samples)
        self.compare = self.addAction("Compare text", browser.compare_panes)
        self.preview = self.addAction("Try restore", self.restore_sample)
        self.addAction("Saved pages", browser.open_saved_pages)
        self.open_pair = self.addAction("New sample pair", self.new_pair)
        browser.insertToolBar(browser.toolbar, self)
        browser.insertToolBarBreak(browser.toolbar)
        self.new_pair()

    def new_pair(self) -> None:
        views = []
        for page in (WEST, NORTH):
            view = self.browser.add_tab(QUrl("about:blank"), page.title, private=False)
            view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
            view.setHtml(article(page == WEST), QUrl(page.url))
            views.append(view)
        if not self.browser.tabs.split(*views):
            self.browser.set_status("Exit page fullscreen to pair the sample tabs.")

    def find_samples(self) -> None:
        dialog = TabSearch(self.browser)
        dialog.search.setText("sandpipers")
        dialog.pair_only.setChecked(dialog.partner is not None)
        dialog.start()
        dialog.exec()
        dialog.deleteLater()

    def restore_sample(self) -> None:
        try:
            plan = plan_restore(self.browser.saved_pages.snapshot(), read_backup(self.backup))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Sample backup", str(exc))
            return
        dialog = BackupDialog(self.browser)
        dialog.show_plan(plan)
        dialog.exec()
        if dialog.changed:
            self.browser.refresh_current_dashboard()
        dialog.deleteLater()


def check_tour(tour: Tour, folder: Path) -> None:
    from tests.live_39_smoke import wait_for_report
    from tests.live_workflow_smoke import capture, inspect_modal, js, wait_until

    browser = tour.browser
    assert Path(browser.profile.persistentStoragePath()).resolve().is_relative_to(folder)
    assert Path(browser.profile.cachePath()).resolve().is_relative_to(folder)
    assert browser.store.directory == folder and not browser.openai_api_key
    pair = browser.tabs.active_pair
    assert pair
    for i, page in enumerate((WEST, NORTH)):
        view = pair.widget(i).view
        wait_until(
            lambda v=view, p=page: v.url() == QUrl(p.url) and v.property("document_generation")
            and v.property("load_ok") and not v.property("loading"), "sample loaded",
        )
        assert js(view, "document.title") == f"{page.title} · Field journal"
        wait_for_report(view)
    capture(browser, "comparison-tour")

    def search(dialog):
        wait_until(lambda: dialog.results.count() == 2, "both survey results")
        assert dialog.pair_only.isChecked()
        dialog.reject()

    def compare(dialog):
        wait_until(lambda: dialog.sections, "aligned sample articles")
        assert len(dialog.filtered) == 2
        assert all(count in dialog.body.toPlainText() for count in ("57", "86"))
        dialog.reject()

    def preview(dialog):
        assert sum(source.missing for source in dialog.plan.sources) == 2
        initial = browser.saved_pages.snapshot()
        assert len(initial) == 1 and initial[0].page.text == WEST.text
        dialog.select("all")
        dialog.restore.click()
        wait_until(lambda: dialog.job is None, "demo restore")
        assert browser.saved_pages.usage().copies == 3
        assert browser.saved_pages.latest(WEST.url) == initial[0]
        dialog.undo.click()
        wait_until(lambda: dialog.job is None, "demo undo")
        assert browser.saved_pages.snapshot() == initial
        dialog.accept()

    inspect_modal(tour.search.trigger, "Find Across Tabs", search)
    inspect_modal(tour.compare.trigger, "Compare Pane Text", compare)
    inspect_modal(tour.preview.trigger, "Saved Pages Backup", preview)
    tour.open_pair.trigger()
    assert browser.tabs.active_pair is not pair and browser.tabs.partner(pair.widget(0).view) is pair.widget(1).view
    print("Demo profile, two local articles, search, comparison, restore, undo and second pair passed.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Exercise the demo and exit.")
    args = parser.parse_args()
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("OctoBrowse comparison demo")
    app.setApplicationVersion(__version__)
    with tempfile.TemporaryDirectory(prefix="octobrowse-demo-", ignore_cleanup_errors=True) as state:
        folder = Path(state).resolve()
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(folder))
        try:
            browser.setWindowTitle(f"OctoBrowse {__version__}  ·  Temporary demo")
            if args.check:
                browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
                browser.move(-4000, -4000)
            browser.resize(1280, 850)
            tour = Tour(browser, folder)
            browser.show()
            if args.check:
                check_tour(tour, folder)
                return 0
            return app.exec()
        finally:
            if not browser.shutting_down:
                browser.close()
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    raise SystemExit(main())
