"""Drive the real browser on synthetic local documents and isolated profiles.

Run with python tests/live_workflow_smoke.py. No external sites or API keys
are needed. Only fixtures in this file appear in the saved UI screenshots.
"""

from __future__ import annotations

import faulthandler
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QStandardPaths, QTimer, QUrl, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QPlainTextEdit, QPushButton, QTextEdit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.workspaces import make_workspace
from octobrowse_ui.library import LibrarySearchDialog
from octobrowse_ui.reader_export import ReaderExportDialog
from octobrowse_ui.saved import ReviewPageDialog, SavedPagesDialog
from octobrowse_ui.tabs import TabSwitcher
from octobrowse_ui.workspaces import WorkspaceDialog

QA = Path(__file__).resolve().parents[1] / "build" / "qa"
SOURCE = "https://journal.example.test/migration?season=spring"
SECRET = "PRIVATE_WORKFLOW_CANARY"
QUOTE = "We counted 42 sandpipers at the northern inlet."
REVISED = "We counted 51 sandpipers at the northern inlet."
OLD_TEXT = "Previously unrecorded tidepools appeared along the western shore."
ARTICLE = """<!doctype html><html lang="en"><head>
<title>Shorebird survey • Field Journal</title></head><body>
<header><nav>Field Journal</nav></header><main><article>
<h1>Spring migration at North Inlet</h1>
<p>Our coastal survey follows the same stretch of shoreline each spring.
Observers walk from the salt marsh to the mouth of the inlet just after dawn.</p>
<p>{count} Most birds rested on a sandbar exposed by the outgoing tide.</p>
<p>{detail}</p>
<p>Sandpipers were easier to distinguish in the early light. A second team repeated the count
from the same location before high tide covered the sandbar.</p>
<footer><span rel="author">North Inlet Field Team</span></footer>
</article></main></body></html>"""


def wait_until(condition: Callable[[], Any], description: str, seconds: float = 12.0) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if condition():
            return
        QTest.qWait(12)
    raise AssertionError(f"Timed out waiting for {description}")


def inspect_modal(
    trigger: Callable, title: str, inspect: Callable[[Any], None], *, timeout: float = 8.0,
) -> None:
    """Relay nested Qt slot failures back to the test without hanging a modal."""
    finished = False
    errors: list[BaseException] = []
    deadline = time.monotonic() + timeout
    previous = QApplication.activeModalWidget()

    def poll() -> None:
        nonlocal finished
        dialog = QApplication.activeModalWidget()
        if dialog is None or dialog is previous:
            if time.monotonic() < deadline:
                QTimer.singleShot(20, poll)
            else:
                errors.append(AssertionError(f"No {title} dialog appeared"))
                finished = True
            return
        try:
            assert isinstance(dialog, QDialog)
            assert dialog.windowTitle() == title, f"Expected {title}, got {dialog.windowTitle()}"
            inspect(dialog)
        except BaseException as exc:
            errors.append(exc)
        finally:
            if dialog.isVisible():
                dialog.reject()
            finished = True

    QTimer.singleShot(30, poll)
    trigger()
    wait_until(lambda: finished, title, timeout + 1.0)
    if errors:
        raise errors[0]


def click(dialog: QDialog, text: str) -> None:
    for button in dialog.findChildren(QPushButton):
        if button.text() == text and button.isVisible():
            assert button.isEnabled(), f"{text} is disabled"
            button.click()
            return
    raise AssertionError(f"Missing button {text!r} in {dialog.windowTitle()}")


def capture(widget: Any, name: str) -> None:
    QA.mkdir(parents=True, exist_ok=True)
    QTest.qWait(45)
    if name.startswith("dashboard"):
        view = widget.current_browser()
        # WebEngine can signal loadFinished before the new compositor frame is
        # displayed. Exercise both the DOM layout and the native pixel output.
        wait_until(
            lambda: abs(js(view, "innerWidth * devicePixelRatio") - view.width() * view.devicePixelRatioF()) < 3,
            "dashboard viewport resize",
        )
        assert js(view, "document.documentElement.scrollWidth <= innerWidth")
        if QApplication.platformName() == "windows":
            def painted() -> bool:
                snapshot = view.grab().toImage()
                scale = snapshot.devicePixelRatio()
                # The hero's upper band is dark blue with margins on both sides.
                left = snapshot.pixelColor(int(58 * scale), int(50 * scale))
                right = snapshot.pixelColor(snapshot.width() - int(24 * scale), int(50 * scale))
                return left.blue() - left.red() > 45 and right.blue() - right.red() < 35

            wait_until(painted, "composited dashboard, including right margin")
    assert widget.grab().save(str(QA / f"{name}.png")), name


def js(view: Any, expression: str) -> Any:
    result = []
    view.page().runJavaScript(expression, 1, result.append)
    wait_until(lambda: result, "isolated document evaluation")
    return result[0]


def load(view: Any, html: str, url: str) -> None:
    # A synthetic HTTPS base URL should never cause a real favicon lookup.
    view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
    original = view.property("document_generation")
    view.setHtml(html, QUrl(url))
    wait_until(
        lambda: view.property("document_generation") > original and not view.property("loading")
        and view.property("load_ok") and view.url().toString() == url, f"fixture {url}",
    )


def check_export(browser: OctoBrowse, path: Path, expected: str) -> None:
    """Open and print the actual HTML with all network requests blocked and counted."""
    attempted = []

    class LocalOnly(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info) -> None:
            if info.requestUrl().scheme() not in ("file", "data", "about"):
                attempted.append(info.requestUrl().toString())
                info.block(True)

    html = path.read_text(encoding="utf-8")
    assert REVISED not in html and "/south" not in html and SECRET not in html
    viewer = QWebEngineView()
    viewer.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    viewer.move(-4000, -4000)
    viewer.resize(1080, 790)
    page = QWebEnginePage(browser.profile, viewer)
    guard = LocalOnly(page)
    page.setUrlRequestInterceptor(guard)
    viewer.setPage(page)
    viewer.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
    ready = []
    viewer.loadFinished.connect(ready.append)
    viewer.show()
    try:
        viewer.load(QUrl.fromLocalFile(str(path)))
        wait_until(lambda: ready, "HTML reader rendering", seconds=30)
        assert ready[-1]
        heading = js(viewer, "document.querySelector('h2').textContent")
        prose = js(viewer, "document.querySelector('.prose').textContent")
        assert heading + "\n\n" + prose == expected
        assert js(viewer, "document.querySelector('blockquote').textContent") == QUOTE
        assert js(viewer, "document.querySelectorAll('script,iframe,img,form').length") == 0
        assert js(viewer, "document.querySelectorAll('article').length") == 1
        assert js(viewer, "document.documentElement.scrollWidth <= innerWidth")
        QTest.qWait(200)
        capture(viewer, "reader-document")
        viewer.resize(390, 740)
        wait_until(lambda: js(viewer, "innerWidth <= 405"), "narrow HTML reader layout")
        assert js(viewer, "document.documentElement.scrollWidth <= innerWidth")
        pdf = []
        page.printToPdf(pdf.append)
        wait_until(lambda: pdf, "printable reader PDF", seconds=20)
        data = bytes(pdf[0])
        assert len(data) > 5000 and data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
        assert not attempted, attempted
        (QA / "offline-reader.html").write_bytes(path.read_bytes())
        (QA / "offline-reader.pdf").write_bytes(data)
    finally:
        viewer.close()
        viewer.deleteLater()
    print("Exported offline reader rendered and printed without external requests.", flush=True)


def checks(browser: OctoBrowse, root: Path) -> None:
    browser.resize(1200, 800)
    for _ in range(4):
        browser.open_dashboard()
    dashboard = browser.current_browser()
    wait_until(
        lambda: dashboard.url().host() == "octobrowse.local" and not dashboard.property("loading"),
        "first dashboard render",
    )
    assert browser.tabs.count() == 1 and browser.security_badge.text() == "Octo"
    assert not (root / "saved-pages.sqlite").exists()
    assert browser.url_bar.isVisible() and not browser.find_bar.isVisible()
    assert js(dashboard, "document.querySelector('h1').innerText") == "OctoBrowse"
    registered = {}
    for action in browser.findChildren(QAction):
        for shortcut in action.shortcuts():
            registered.setdefault(shortcut.toString(), []).append(action.text())
    for keys in (
        "Ctrl+T", "Ctrl+W", "Ctrl+L", "Ctrl+D", "Ctrl+K", "Ctrl+F", "F3", "Shift+F3", "Ctrl+Shift+T",
        "Ctrl+Shift+F", "Ctrl+Shift+S", "Ctrl+Alt+N", "Ctrl+Alt+S", "Ctrl+Shift+A", "Ctrl+Shift+Y", "Ctrl+Shift+B",
    ):
        assert len(registered.get(keys, [])) == 1, (keys, registered.get(keys))
    QTest.qWait(150)
    capture(browser, "dashboard")

    # A real gesture reaches the restricted internal bridge. It must not mark
    # a successfully loaded dashboard as a failed website navigation.
    point = js(dashboard, """(() => {
        const a = document.querySelector('a[href="octo:history"]');
        a.scrollIntoView({block:'center'});
        const r = a.getBoundingClientRect();
        return [r.x + r.width / 2, r.y + r.height / 2];
    })()""")
    QTest.qWait(80)
    QTest.mouseClick(
        dashboard.focusProxy(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(*map(int, point)),
    )
    wait_until(lambda: browser.history_sidebar.isVisible(), "dashboard history action")
    wait_until(lambda: not dashboard.property("loading"), "internal navigation completion")
    assert dashboard.property("load_ok") and browser.security_badge.text() == "Octo"
    browser.toggle_panel(browser.history_sidebar)
    browser.resize(840, 650)
    browser.toggle_compact_rail()
    QTest.qWait(150)
    assert browser.workspace_rail.width() < 90 and browser.url_bar.isVisible()
    for key, action in browser._rail_actions.items():
        assert browser.workspace_rail.widgetForAction(action).isVisible(), f"Hidden rail control: {key}"
    assert browser.store.load()[0].compact_rail
    assert js(dashboard, "document.documentElement.scrollWidth <= innerWidth")
    capture(browser, "dashboard-compact")
    browser.toggle_compact_rail()
    browser.resize(1200, 800)
    print("Dashboard, command bridge and compact navigation passed.", flush=True)

    article = browser.add_tab(QUrl("about:blank"), "Research", private=False)
    wait_until(lambda: article.url().toString() == "about:blank" and not article.property("loading"), "blank tab")
    load(article, ARTICLE.format(count=QUOTE, detail=OLD_TEXT), SOURCE)
    browser.toggle_find_bar()
    browser.find_bar.setText("sandpipers")
    wait_until(lambda: browser.find_count_label.text() == "1 / 2", "initial Find result")
    browser.find_next_action.trigger()
    wait_until(lambda: browser.find_count_label.text() == "2 / 2", "next match")
    browser.find_previous_action.trigger()
    wait_until(lambda: browser.find_count_label.text() == "1 / 2", "previous match")
    browser.find_toolbar.case.setChecked(True)
    wait_until(lambda: browser.find_count_label.text() == "1 / 1", "case-sensitive matches")
    private = browser.add_tab(QUrl("about:blank"), "Private fixture", private=True)
    wait_until(lambda: private.url().toString() == "about:blank" and not private.property("loading"), "private tab")
    load(private, f"<title>{SECRET}</title><p>{SECRET}</p>", "https://private.example.test/hidden")
    assert browser.find_bar.text() == "" and not browser.find_bar.isVisible()
    browser.save_page_text()
    assert not (root / "saved-pages.sqlite").exists()
    assert not any("private.example" in str(entry) for entry in browser.library_entries())
    private_switcher = TabSwitcher(browser)
    assert len(private_switcher.choices) == 1 and private_switcher.choices[0].view is private
    assert private_switcher.filter.findText("Recently closed") == -1
    private_switcher.deleteLater()
    browser.tabs.setCurrentWidget(article)
    assert browser.find_bar.isVisible() and browser.find_bar.text() == "sandpipers"
    assert browser.find_count_label.text() == "1 / 1" and browser.find_toolbar.case.isChecked()
    browser.toggle_find_bar()
    assert not browser.find_bar.isVisible()
    print("Find navigation, counts, case sensitivity and profile isolation passed.", flush=True)

    inspect_modal(browser.save_page_text, "Save Page Text", lambda dialog: click(dialog, "Cancel"))
    assert not (root / "saved-pages.sqlite").exists()

    def review(dialog: ReviewPageDialog) -> None:
        assert QUOTE in dialog.findChild(QPlainTextEdit).toPlainText()
        capture(dialog, "review-page")
        click(dialog, "Save copy")

    inspect_modal(browser.save_page_text, "Save Page Text", review)
    first = browser.saved_pages.latest(SOURCE)
    assert first and QUOTE in first.page.text and first.page.byline == "North Inlet Field Team"
    assert first.page.url == SOURCE
    assert browser.saved_pages.usage().copies == 1
    assert not browser.library_index.search("tidepools")
    assert not browser.store.path.exists() or OLD_TEXT not in browser.store.path.read_text(encoding="utf-8")

    def note(dialog: QDialog) -> None:
        assert dialog.findChildren(QPlainTextEdit)[0].toPlainText() == QUOTE
        click(dialog, "Save Note")

    def report_exact(dialog: QDialog) -> None:
        report = dialog.findChild(QPlainTextEdit).toPlainText()
        assert "EXACT" in report and first.timestamp in report and SOURCE in report

    def read_copy(dialog: SavedPagesDialog) -> None:
        assert dialog.current == first
        dialog.find.setText(QUOTE)
        dialog.find_next()
        inspect_modal(dialog.take_note, "Capture Research Note", note)
        inspect_modal(dialog.check_quotes, "Quote Check", report_exact)
        dialog.accept()

    inspect_modal(browser.open_saved_pages, "Saved Pages", read_copy)
    assert browser.notes[0]["quote"] == QUOTE and browser.notes[0]["anchors"][0]["exact"] == QUOTE
    assert browser.notes[0]["url"] == SOURCE
    browser.toggle_panel(browser.notes_sidebar)
    load(article, ARTICLE.format(count=REVISED, detail="The afternoon team logged a second group."), SOURCE)

    def differences(dialog: QDialog) -> None:
        text = dialog.findChild(QTextEdit).toPlainText()
        assert QUOTE in text and REVISED in text and "EXACT → MISSING" in text
        capture(dialog, "compare-pages")
        dialog.accept()

    def review_revision(dialog: ReviewPageDialog) -> None:
        inspect_modal(lambda: click(dialog, "Compare with last save"), "Compare Versions", differences)
        click(dialog, "Save new version")

    inspect_modal(browser.save_page_text, "Save Page Text", review_revision)
    second = browser.saved_pages.latest(SOURCE)
    assert second and second.id != first.id and REVISED in second.page.text
    assert browser.saved_pages.usage().copies == 2
    assert browser.saved_pages.usage().sources == 1
    print("Review, cancellation, two saved versions, selection note and change report passed.", flush=True)

    def inspect_summary(dialog: QDialog) -> None:
        summary = dialog.findChild(QPlainTextEdit).toPlainText()
        assert first.timestamp in summary and SOURCE in summary
        dialog.reject()

    def matched(dialog: SavedPagesDialog) -> None:
        assert dialog.current.id == first.id
        assert dialog.text.textCursor().selectedText().lower() == "tidepools"
        capture(dialog, "saved-pages")
        inspect_modal(dialog.summarize, "Saved Page Summary", inspect_summary)
        dialog.versions.setCurrentIndex(0)
        assert dialog.current == second and dialog.compare_button.isEnabled()
        inspect_modal(dialog.compare, "Compare Versions", differences)
        dialog.accept()

    def library(dialog: LibrarySearchDialog) -> None:
        dialog.kind.setCurrentIndex(dialog.kind.findData("Saved"))
        dialog.search.setText("tidepools")
        dialog.filter_entries(dialog.search.text())
        assert dialog.results.count() == 1
        capture(dialog, "library-search")
        inspect_modal(dialog.open_selected, "Saved Pages", matched)

    inspect_modal(browser.open_library_search, "Library Search", library)
    assert browser.current_browser() is article
    assert not browser.library_index.search("tidepools")
    assert not browser.library_index.search(SECRET)
    assert not any(SECRET in str(row) for row in browser.history)
    assert SECRET not in browser.store.path.read_text(encoding="utf-8")
    print("Library route to an older revision and offline summary passed.", flush=True)

    ordinary, selected = browser.current_workspace_tabs()
    assert len(ordinary) == 1 and ordinary[selected]["url"] == SOURCE
    ordinary.append({"title": "Spring survey at South Point", "url": "https://journal.example.test/south"})
    ordinary.append({"title": "Northern inlet taxonomy", "url": SOURCE + "#species"})
    browser.workspaces = [
        make_workspace("Shorebird survey", ordinary, selected),
        make_workspace(
            "Wetland maps", [{"title": "Spring map", "url": "https://maps.example.test/"}],
            now=time.time() - 86_400,
        ),
    ]
    browser.save_settings()
    assert SECRET not in browser.store.path.read_text(encoding="utf-8")
    previous_tabs = browser.tabs.count()
    reader_path = root / "example-reader.html"

    def export(dialog: ReaderExportDialog) -> None:
        assert dialog.list.count() == 1 and dialog.version.currentData() == second.id
        assert not dialog.with_notes.isChecked() and REVISED in dialog.preview.toPlainText()
        dialog.version.setCurrentIndex(1)
        assert dialog.version.currentData() == first.id
        dialog.with_notes.click()
        assert dialog.preview.toPlainText().count(QUOTE) == 2
        capture(dialog, "export-reader")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(reader_path), "")):
            dialog.save.click()
        assert reader_path.is_file() and dialog.result() == QDialog.DialogCode.Accepted

    def workspace(dialog: WorkspaceDialog) -> None:
        assert dialog.sources.count() == 2 and "1 of 2" in dialog.coverage.text()
        assert dialog.review.sources[0].tab_numbers == (1, 3)
        dialog.check.click()
        wait_until(lambda: not dialog.running, "background workspace check")
        assert dialog.tallies[second.id].missing == 1
        report = dialog.review.report(dialog.tallies)
        assert "1 missing" in report and "No saved text" in report and QUOTE not in report and SECRET not in report
        capture(dialog, "workspace-review")
        inspect_modal(dialog.export_reader.click, "Export Offline Reader", export)

        def check_open(saved: SavedPagesDialog) -> None:
            assert saved.current == second
            saved.accept()

        inspect_modal(dialog.read.click, "Saved Pages", check_open)
        dialog.check.click()
        dialog.list.setCurrentRow(1)
        assert not dialog.running and not dialog.tallies
        assert dialog.title.text() == "Wetland maps"
        assert not dialog.read.isEnabled() and not dialog.check.isEnabled()
        QTest.qWait(100)
        assert not dialog.tallies
        dialog.accept()

    inspect_modal(browser.open_workspace_manager, "Research Workspaces", workspace)
    assert browser.current_browser() is article and browser.tabs.count() == previous_tabs
    print("Workspace offline coverage, quote review, cancellation and private-tab exclusion passed.", flush=True)
    check_export(browser, reader_path, first.page.text)

    browser.tabs.setCurrentWidget(dashboard)

    def switch(dialog: TabSwitcher) -> None:
        assert all(choice.view is not private for choice in dialog.choices)
        dialog.search.setText("migration")
        assert dialog.selected().view is article
        dialog.toggle_pin()
        dialog.toggle_mute()
        assert article.page().isAudioMuted() and article.property("pinned")
        assert browser.current_browser() is dashboard
        dialog.search.clear()
        capture(dialog, "tab-switcher")
        dialog.search.setText("migration")
        dialog.activate()

    inspect_modal(browser.open_tab_switcher, "Switch Tabs", switch)
    assert browser.current_browser() is article
    browser.close_tab(browser.tabs.indexOf(private))
    assert not browser.closed_tabs
    browser.close_tab(browser.tabs.indexOf(article))
    assert len(browser.closed_tabs) == 1 and browser.closed_tabs[0]["pinned"] and browser.closed_tabs[0]["muted"]
    browser.set_theme("dark")
    browser.open_dashboard()
    wait_until(
        lambda: not dashboard.property("loading") and dashboard.property("load_ok")
        and dashboard.property("generated_page"), "dark dashboard",
    )
    QTest.qWait(250)
    capture(browser, "dashboard-dark")
    assert SECRET not in js(dashboard, "document.body.innerText")
    assert js(dashboard, "document.querySelector('a[href=\"octo:saved\"] strong').innerText") == "1"
    browser.saved_pages.close()
    assert browser.saved_pages.latest(SOURCE) == second
    browser.saved_pages.clear()
    assert not browser.saved_pages.search("tidepools")
    assert browser.library_index.search("sandpipers")
    print("Tab switching, pinning, mute, dark dashboard and independent deletion passed.", flush=True)
    restored_tabs(browser, root, dashboard)


def restored_tabs(browser: OctoBrowse, root: Path, dashboard: Any) -> None:
    source = root / "survey.html"
    source.write_text("<title>Survey notebook</title><p>Local tab recovery fixture.</p>", encoding="utf-8")
    url = QUrl.fromLocalFile(str(source))

    def new_tab():
        tab = browser.add_tab(url, "Local fixture", private=False)
        try:
            # The first file navigation can start a separate renderer. Require
            # a successful completed load even on busy Windows runners.
            wait_until(
                lambda: tab.property("document_generation") and not tab.property("loading")
                and tab.property("load_ok") and tab.url() == url, "local page load", seconds=35,
            )
        except AssertionError:
            print("Local page state", {
                "url": tab.url().toString()[:150], "expected": url.toString(), "file": source.is_file(),
                "loading": tab.property("loading"), "progress": tab.property("load_progress"),
                "generation": tab.property("document_generation"), "ok": tab.property("load_ok"),
                "renderer": tab.page().renderProcessPid(), "lifecycle": tab.page().lifecycleState().name,
            }, flush=True)
            raise
        return tab

    first = new_tab()
    duplicate = new_tab()
    target = next(row for row in browser.library_entries() if row.get("tab_index") == browser.tabs.indexOf(first))

    def duplicates(dialog: TabSwitcher) -> None:
        dialog.filter.setCurrentText("Duplicates")
        assert {choice.view for choice in dialog.choices} == {first, duplicate}
        assert dialog.selected().view is first
        browser.tabs.tabBar().moveTab(browser.tabs.indexOf(first), 0)
        dialog.activate()

    inspect_modal(browser.open_tab_switcher, "Switch Tabs", duplicates)
    assert browser.current_browser() is first
    browser.tabs.setCurrentWidget(duplicate)
    browser.open_library_entry(target)
    assert browser.current_browser() is first
    browser.toggle_tab_mute(first)
    browser.toggle_tab_pin(first)
    first.setZoomFactor(1.25)
    browser.close_tab(0)
    assert len(browser.closed_tabs) == 2 and browser.closed_tabs[-1]["position"] == 0
    browser.tabs.setCurrentWidget(dashboard)
    browser.open_library_entry(target)
    assert browser.current_browser() is dashboard
    assert "changed or closed" in browser.status_state.text()
    closed = browser.closed_tabs[-1]
    browser.tabs.setCurrentWidget(dashboard)

    def recent(dialog: TabSwitcher) -> None:
        dialog.filter.setCurrentText("Recently closed")
        assert len(dialog.choices) == 2
        dialog.search.setText("survey.html")
        assert len(dialog.choices) == 1 and dialog.selected().closed is closed
        assert dialog.pin.isHidden() and dialog.mute.isHidden()
        dialog.activate()

    inspect_modal(browser.open_tab_switcher, "Switch Tabs", recent)
    restored = browser.current_browser()
    assert restored is not duplicate and browser.tabs.indexOf(restored) == 0
    wait_until(
        lambda: restored.property("document_generation") and not restored.property("loading")
        and restored.property("load_ok") and restored.url() == url, "reopened local file", seconds=35,
    )
    assert restored.property("pinned") and restored.page().isAudioMuted()
    assert abs(restored.zoomFactor() - 1.25) < 0.001
    assert len(browser.closed_tabs) == 1
    browser.reopen_closed_tab(entry=closed)
    assert browser.current_browser() is restored and len(browser.closed_tabs) == 1
    inspect_modal(browser.clear_history, "History Cleared", lambda dialog: dialog.accept())
    assert not browser.history and not browser.closed_tabs
    assert not browser.library_index.search("", kind="History")
    assert browser.library_index.search("sandpipers", kind="Note")
    print("Duplicates, reordered selection, recently closed restore and history clearing passed.", flush=True)


def main() -> int:
    faulthandler.dump_traceback_later(80, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    damaged = "--damaged-cache" in sys.argv
    app = QApplication([arg for arg in sys.argv if arg != "--damaged-cache"])
    app.setApplicationName("OctoBrowse Workflow Test")
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octobrowse-workflow-", ignore_cleanup_errors=True) as state:
        cache = Path(state) / "library.sqlite"
        if damaged:
            cache.write_bytes(b"damaged metadata cache fixture")
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(state))
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        browser.show()
        try:
            checks(browser, Path(state))
            if damaged:
                assert cache.read_bytes() == b"damaged metadata cache fixture"
                assert browser.library_index.path == ":memory:"
                print("Damaged metadata cache kept intact and session fallback exercised.", flush=True)
        finally:
            browser.close()
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            faulthandler.cancel_dump_traceback_later()
    return 0


if __name__ == "__main__":
    sys.exit(main())
