"""Exercise live 3.9 tools with real Chromium renderers and throwaway profiles."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QStandardPaths, QUrl, Qt
from PyQt6.QtGui import QAction, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMenu, QMessageBox

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.field_reports import article
from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.page_archive import read_backup
from octobrowse_ui.backups import BackupDialog
from octobrowse_ui.link_split import BrowserView
from octobrowse_ui.pane_compare import PaneComparison
from octobrowse_ui.tab_search import TabSearch
from tests.live_workflow_smoke import capture, inspect_modal, js, load, wait_until

SECRET = "PRIVATE_39_CANARY"


def tab(browser: OctoBrowse, name: str, html: str, *, private: bool = False):
    view = browser.add_tab(QUrl("about:blank"), "Fixture", private=private)
    wait_until(lambda: view.property("document_generation") and not view.property("loading"), "empty tab")
    load(view, html, f"https://{name}.example.test/survey")
    return view


def dashboard_checks(browser: OctoBrowse, dashboard) -> None:
    shortcuts = [key.toString() for action in browser.findChildren(QAction) for key in action.shortcuts()]
    for sequence in ("Ctrl+Shift+E", "Ctrl+Shift+Space", "Ctrl+Shift+X", "Ctrl+Alt+F", "Ctrl+Alt+B"):
        assert shortcuts.count(sequence) == 1, (sequence, shortcuts.count(sequence))
    for command, title in (
        ("findtabs", "Find Across Tabs"), ("split", "Split View"), ("backups", "Saved Pages Backup"),
    ):
        point = js(dashboard, f"""(() => {{
            const a = document.querySelector('a[href="octo:{command}"]');
            const r = a.getBoundingClientRect();
            return [r.x + r.width / 2, r.y + r.height / 2];
        }})()""")
        inspect_modal(
            lambda point=point: QTest.mouseClick(
                dashboard.focusProxy(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                QPoint(*map(int, point)),
            ), title, lambda dialog: dialog.reject(),
        )
        wait_until(lambda: not dashboard.property("loading"), "dashboard ready")
        assert dashboard.property("load_ok") and browser.current_browser() is dashboard
        assert not browser.split_action.isChecked()
    print("Dashboard links opened the correct tools. All five shortcuts have a single binding.")


def backup_checks(browser: OctoBrowse, root: Path, first, second) -> None:
    articles = []
    for view in (first, second):
        before = len(articles)
        browser.extract_readable_page(view, articles.append)
        wait_until(lambda before=before: len(articles) > before, "extracting survey for backup")
    archive = root / "Survey 旅.octopages"
    store = browser.saved_pages
    old, _ = store.save(articles[0], private=False, now=1700000000)
    current, _ = store.save(replace(articles[0], text="Updated observation."), private=False, now=1700010000)
    other, _ = store.save(articles[1], private=False, now=1700020000)

    def review(dialog: BackupDialog) -> None:
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(archive), "")):
            dialog.save.click()
        wait_until(lambda: not dialog.job, "creating backup")
        assert len(read_backup(archive)) == 3
        assert SECRET.encode() not in archive.read_bytes()
        store.delete(old.id)
        store.delete(other.id)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(archive), "")):
            dialog.choose.click()
        wait_until(lambda: not dialog.job, "previewing backup")
        assert store.snapshot() == (current,)
        assert dialog.plan and len(dialog.plan.sources) == 2
        assert dialog.sources.item(0).checkState() == Qt.CheckState.Unchecked
        assert dialog.sources.item(1).checkState() == Qt.CheckState.Checked
        dialog.versions.setCurrentIndex(1)
        dialog.select("all")
        capture(dialog, "restore-preview")
        dialog.compare.click()
        assert "Updated observation." in dialog.text.toPlainText() and "sandpipers" in dialog.text.toPlainText()
        capture(dialog, "backup-diff")
        dialog.compare.click()
        dialog.restore.click()
        wait_until(lambda: not dialog.job, "restoring archive")
        assert store.latest(articles[0].url) == current and len(store.search("sandpipers")) == 2
        assert store.latest(articles[1].url).page == other.page
        dialog.undo.click()
        wait_until(lambda: not dialog.job, "undoing restore")
        assert store.snapshot() == (current,) and not store.search("sandpipers")
        dialog.accept()

    inspect_modal(browser.open_page_backups, "Saved Pages Backup", review)
    print("Native export, verified preview, selective restore, current-version protection, search and undo passed.")


def link_checks(browser: OctoBrowse, private) -> None:
    """Exercise the real context request without a desktop popup or external navigation."""
    tabs = browser.tabs
    tabs.setCurrentWidget(private)
    target = "https://other.example.test/linked"
    # Forced hibernation above can leave a private renderer waking up.
    # Use a document-bound fixture and check the actual hit target.
    fixture = f"""<!doctype html><title>Private field notes</title>
        <a href="{target}" style="display:block;padding:25px">Read the second report</a>
        <p>{SECRET}</p>"""
    load(private, fixture, "https://hidden.example.test/context")
    wait_until(
        lambda: private.isVisible() and private.focusProxy() and js(
            private, "document.elementFromPoint(60, 30)?.href"
        ) == target, "private link under pointer",
    )
    private.setFocus()
    # A ready DOM can precede compositor hit testing after a lifecycle
    # transition. Wait for a real pointer event on the new document before
    # issuing the single right-click. Do not synthesize the context request.
    js(private, """
        window.probeTarget = '';
        document.addEventListener('mousemove', e => {
            if (e.isTrusted) window.probeTarget = e.target.closest('a')?.href || '';
        });
    """)
    point = QPoint(60, 30)

    def pointer_ready() -> bool:
        if js(private, "window.probeTarget") == target:
            return True
        point.setX(61 if point.x() == 60 else 60)
        # The native test window is outside the desktop. Send the move to
        # Qt directly so the user's physical cursor stays where it is.
        proxy = private.focusProxy()
        QCoreApplication.sendEvent(proxy, QMouseEvent(
            QEvent.Type.MouseMove, QPointF(point), QPointF(proxy.mapToGlobal(point)),
            Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        ))
        return False

    wait_until(pointer_ready, "Chromium pointer over the private link")
    menus = []
    with patch.object(QMenu, "popup", lambda menu, *_: menus.append(menu)):
        QTest.mouseClick(private.focusProxy(), Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, point)
        wait_until(lambda: menus, "web link context menu")
    menu = menus[0]
    assert menu.parent() is not None
    actions = [action for action in menu.actions() if "Private Split View" in action.text()]
    assert len(actions) == 1 and len(menu.actions()) > 3

    def load_fixture(view, url):
        assert url == QUrl(target) and view.page().profile() is private.page().profile()
        view.setHtml(article(False), url)

    with patch.object(BrowserView, "load", load_fixture):
        actions[0].trigger()
    menu.deleteLater()
    other = tabs.partner(private)
    assert other and other.property("private") and other is browser.current_browser()
    wait_until(lambda: other.url() == QUrl(target) and not other.property("loading"), "private partner")
    assert target not in str(browser.get_session_snapshot())
    browser.close_tab(tabs.indexOf(other))
    assert tabs.currentWidget() is private and not tabs.active_pair
    print("WebEngine link menu preserved standard actions and opened a private split in the same profile.")


def layout_checks(browser: OctoBrowse, root: Path, private) -> None:
    tabs = browser.tabs
    views = []
    for i in (0, 1):
        path = root / f"test article {i}.html"
        path.write_text(article(bool(i)), encoding="utf-8")
        url = QUrl.fromLocalFile(str(path))
        view = browser.add_tab(url, "Local source", private=False)
        wait_until(
            lambda view=view, url=url: view.url() == url and view.property("document_generation")
            and not view.property("loading"), "file fixture",
        )
        views.append(view)
    assert tabs.split(*views)
    pair = tabs.active_pair
    pair.rotate()
    pair.swap()
    pair.moveSplitter(210, 1)
    assert pair.share < 440
    second_private = tab(browser, "other", article(False), private=True)
    assert tabs.split(private, second_private)
    tabs.setCurrentWidget(views[0])
    with patch.object(QInputDialog, "getText", return_value=("Split fieldwork", True)):
        browser.save_current_workspace()
    _, _, _, _, _, session, *rest = browser.store.load()
    workspace = rest[-1][0]
    assert len(session["tabs"]) == 2 and len(workspace["tabs"]) == 2
    assert SECRET not in str(session) + str(workspace)
    assert session["tabs"][1]["split"] == workspace["tabs"][1]["split"] == {
        "layout": "rows", "partner": 0, "share": pair.share,
    }
    assert browser.restore_saved_tabs() == 2
    assert tabs.active_pair is not pair and tabs.active_pair.share == pair.share
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        browser.restore_workspace(workspace, replace=True)
    restored = tabs.active_pair
    assert restored and restored.orientation() == Qt.Orientation.Vertical
    active = browser.current_browser()
    assert active is restored.widget(1).view
    assert tabs.partner(private) is second_private and not private.isVisible()
    wait_until(
        lambda: all(p.view.property("document_generation") and not p.view.property("loading") for p in restored.panes),
        "restored web documents",
    )
    assert js(active, "document.title").startswith("North inlet")
    assert js(tabs.partner(active), "document.title").startswith("West lagoon")
    assert abs(restored.sizes()[0] / sum(restored.sizes()) - pair.share / 1000) < 0.015
    print("Saved session, workspace replace, split size, order, selection and private pair exclusion passed.")


def wait_for_report(view) -> None:
    wait_until(lambda: abs(js(view, "innerWidth") - view.width()) < 3, "rendered half width")
    if QApplication.platformName() != "windows":
        return

    def painted() -> bool:
        frame = view.grab().toImage()
        # Look for the last bar, which has the highest saturation.
        rect = js(view, """(() => {const r=document.querySelector('section div:last-child')
                 .getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]})()""")
        x, y = (int(value * frame.devicePixelRatio()) for value in rect)
        return frame.pixelColor(x, y).saturation() > 100

    wait_until(painted, "visible histogram in each pane")


def checks(browser: OctoBrowse, root: Path) -> None:
    browser.resize(1280, 824)
    dashboard = browser.current_browser()
    wait_until(lambda: dashboard.url().host() == "octobrowse.local" and not dashboard.property("loading"), "dashboard")
    QTest.qWait(150)
    dashboard_checks(browser, dashboard)
    left = tab(browser, "lagoon", article(True))
    right = tab(browser, "inlet", article(False))
    hidden = article(True).replace("West lagoon", "Field notes").replace("At dusk", SECRET)
    private = tab(browser, "hidden", hidden, private=True)
    tabs = browser.tabs
    tabs.setCurrentWidget(left)
    js(left, "document.querySelector('input').value = 'unsent text'")
    js(right, "document.querySelector('input').value = 'right-hand draft'")
    pages = (left.page(), right.page())
    original = [(v.property("document_generation"), v.history().count()) for v in (left, right)]
    assert not tabs.split(left, private)

    def choose(dialog) -> None:
        assert all(item.view is not private for item in dialog.choices)
        dialog.search.setText("inlet")
        assert len(dialog.choices) == 1 and dialog.selected().view is right
        dialog.activate()

    inspect_modal(browser.split_action.trigger, "Split View", choose)
    pair = tabs.active_pair
    assert pair and tabs.partner(left) is right
    assert left.isVisible() and right.isVisible() and not private.isVisible()
    assert browser.split_action.isChecked()
    summary = browser.build_dashboard_html()
    assert "2 web tabs" in summary and "1 pair" in summary and SECRET not in summary
    for view in (left, right):
        wait_for_report(view)
    capture(browser, "split-view")
    def compare(dialog: PaneComparison) -> None:
        wait_until(lambda: dialog.sections, "reading both panes")
        assert dialog.addresses[0].text() == left.url().toString()
        assert dialog.addresses[1].text() == right.url().toString()
        text = dialog.body.toPlainText()
        assert "57 sandpipers" in text and "86 sandpipers" in text and SECRET not in text
        assert "unsent text" not in text and "right-hand draft" not in text
        assert "high tide" not in text
        dialog.mode.setCurrentIndex(2)
        table = dialog.body.textCursor().currentTable()
        dialog.body.setTextCursor(table.cellAt(1, 0).firstCursorPosition())
        assert all(s.cursor.selectedText() == "Paragraph 2" for s in dialog.body.extraSelections())
        capture(dialog, "pane-comparison")
        dialog.mode.setCurrentIndex(1)
        assert "high tide" in dialog.body.toPlainText()
        dialog.search.setText("high tide")
        assert len(dialog.filtered) == 1
        dialog.accept()

    inspect_modal(pair.compare_button.click, "Compare Pane Text", compare)
    assert not browser.saved_pages.usage().copies
    print("Live comparison showed changed and shared paragraphs, excluded form drafts and saved nothing.")
    assert not pair.link_button.isChecked()
    js(right, "document.querySelector('main').style.paddingBottom='220vh'")
    js(left, "window.scrollTo(0, (document.documentElement.scrollHeight - innerHeight) * 0.7)")
    progress = "scrollY / (document.documentElement.scrollHeight - innerHeight)"
    wait_until(lambda: abs(js(left, progress) - 0.7) < 0.01, "independent scrolling")
    assert js(right, "scrollY") == 0
    pair.link_button.click()
    wait_until(lambda: abs(js(right, progress) - 0.7) < 0.01, "proportional scrolling on longer page")
    QTest.mouseClick(right.focusProxy(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(67, 95))
    wait_until(lambda: tabs.currentWidget() is right, "clicked right pane")
    assert browser.current_browser() is right and browser.url_bar.text() == right.url().toString()
    assert all(v.property("background_since") == 0 for v in (left, right))
    js(right, "window.scrollTo(0, (document.documentElement.scrollHeight - innerHeight) * 0.25)")
    wait_until(lambda: abs(js(left, progress) - 0.25) < 0.01, "proportional scrolling on shorter page")
    pair.link_button.click()
    js(right, "window.scrollTo(0, 0)")
    QTest.qWait(150)
    assert abs(js(left, progress) - 0.25) < 0.01
    print("Opt-in linked scrolling followed the active side in both directions on unequal pages.")
    browser.toggle_find_bar()
    browser.find_bar.setText("survey")
    wait_until(lambda: "/" in browser.find_toolbar.count.text(), "right pane Find")
    tabs.focus_other()
    assert browser.current_browser() is left and not browser.find_bar.isVisible()
    browser.toggle_mute_current_tab()
    assert left.page().isAudioMuted() and not right.page().isAudioMuted()
    pair.swap_button.click()
    assert pair.widget(0).view is right
    pair.rotate_button.click()
    assert pair.orientation() == Qt.Orientation.Vertical
    browser.resize(850, 720)
    QTest.qWait(140)
    assert abs(left.height() - right.height()) <= 2
    tabs.tabBar().moveTab(tabs.indexOf(right), 0)
    assert tabs.partner(left) is right and browser.current_browser() is left
    browser.hibernate_idle_tabs(force=True)
    assert all(page.isVisible() for page in pages)
    tabs.setCurrentWidget(private)
    assert not pair.isVisible() and not browser.split_action.isChecked()
    assert all(v.property("background_since") > 0 for v in (left, right))
    tabs.setCurrentWidget(right)
    assert all(v.property("background_since") == 0 for v in (left, right))
    assert browser.find_bar.text() == "survey"
    browser.toggle_find_bar()
    assert pair.isVisible()
    browser.toggle_split_view()
    assert tabs.active_pair is None and not left.isVisible() and right.isVisible()
    assert left.property("background_since") > 0 and right.property("background_since") == 0
    assert (left.page(), right.page()) == pages
    assert [(v.property("document_generation"), v.history().count()) for v in (left, right)] == original
    assert js(left, "document.querySelector('input').value") == "unsent text"
    assert js(right, "document.querySelector('input').value") == "right-hand draft"
    assert SECRET not in str(browser.get_session_snapshot())
    browser.save_settings()
    assert SECRET not in browser.store.path.read_text(encoding="utf-8")
    assert not (root / "saved-pages.sqlite").exists()
    print("Live split view, focus, swap, layout, reordering, profile isolation, form and navigation state passed.")
    browser.resize(1280, 824)
    def scan(dialog: TabSearch) -> None:
        dialog.search.setText("sandpipers")
        dialog.scan.click()
        wait_until(lambda: not dialog.queue and not dialog.pending, "both web documents scanned")
        assert {doc.view for doc in dialog.matches} == {left, right}
        assert dialog.read == 2 and len(dialog.more) == 0
        assert "high tide" in dialog.body.toPlainText() or "low tide" in dialog.body.toPlainText()
        assert SECRET not in dialog.body.toPlainText()
        dialog.results.item(0).setSelected(True)
        dialog.results.item(1).setSelected(True)
        assert dialog.side.isEnabled() and not dialog.open.isEnabled()
        capture(dialog, "tab-search")
        dialog.side.click()

    inspect_modal(browser.open_tab_search, "Find Across Tabs", scan)
    assert tabs.partner(left) is right
    for view in (left, right):
        wait_until(lambda view=view: "/" in (view.property("find_result") or ""), "live jump to phrase")
        assert view.property("find_text").lower() == "sandpipers"
        assert not view.property("find_result").endswith("/ 0")
    assert private.property("find_text") is None
    assert not browser.saved_pages.usage().copies
    assert not browser.library_index.search("sandpipers")
    tabs.setCurrentWidget(left)
    print("Two loaded pages searched locally, paired and highlighted. The private page and index stayed untouched.")
    pair = tabs.active_pair
    pair.moveSplitter(425, 1)
    share = pair.share

    def rescan(dialog: TabSearch) -> None:
        assert dialog.search.text().lower() == "sandpipers"
        dialog.pair_only.click()
        dialog.search.setText("low tide")
        QTest.keyClick(dialog.search, Qt.Key.Key_Return)
        wait_until(lambda: not dialog.queue and not dialog.pending, "pair-only search")
        assert dialog.read == 2 and not dialog.reasons and len(dialog.matches) == 2
        dialog.results.selectAll()
        assert dialog.side.text() == "Find in both"
        QTest.keyClick(dialog.search, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)

    inspect_modal(browser.open_tab_search, "Find Across Tabs", rescan)
    assert tabs.active_pair is pair and pair.share == share
    assert all(v.property("find_text").lower() == "low tide" for v in (left, right))
    print("Search scoped to an existing split highlighted both pages and preserved the divider.")
    browser.set_theme("dark", persist=False)

    def follow(dialog: PaneComparison) -> None:
        wait_until(lambda: dialog.sections, "aligning both pages in dark mode")
        assert len(dialog.filtered) == 2
        table = dialog.body.textCursor().currentTable()
        pos = table.cellAt(1, 0).firstCursorPosition()
        QTest.mouseClick(
            dialog.body.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
            dialog.body.cursorRect(pos).center(),
        )
        assert dialog.selected is dialog.filtered[1] and dialog.find.isEnabled()
        capture(dialog, "pane-comparison-dark")
        dialog.find.click()

    inspect_modal(browser.compare_panes, "Compare Pane Text", follow)
    for view, number in ((left, "57"), (right, "86")):
        assert number in view.property("find_text")
        wait_until(lambda view=view: "1 / 1" == view.property("find_result"), "jump to aligned text in both tabs")
    browser.set_theme("default", persist=False)
    print("Selected a difference and located its two distinct passages on the live pages.")
    backup_checks(browser, root, left, right)
    browser.close_tab(tabs.indexOf(right))
    assert tabs.partner(left) is None and left.isVisible()
    assert js(left, "document.querySelector('input').value") == "unsent text"
    browser.close_tab(tabs.indexOf(left))
    link_checks(browser, private)
    layout_checks(browser, root, private)
    print("Unpair on close and shutdown with a live pair exercised.")


def main() -> None:
    faulthandler.dump_traceback_later(90, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setApplicationName("OctoBrowse 3.9 workflow test")
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octobrowse-39-", ignore_cleanup_errors=True) as state:
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(state))
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        browser.show()
        try:
            checks(browser, Path(state))
        finally:
            browser.close()
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
