"""Real WebEngine research workflow, private isolation, offline export and protected restore."""

from __future__ import annotations

import faulthandler
import json
import secrets
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QStandardPaths, QUrl, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMenu, QMessageBox, QPlainTextEdit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.boards import ResearchBoards
from octobrowse.page_archive import read_backup
from octobrowse_ui.backups import BackupPasswordDialog
from octobrowse_ui.demo import COUNT, INLET, LAGOON, start
from octobrowse_ui.highlights import CURRENT
from tests.live_39_smoke import tab
from tests.live_workflow_smoke import click, inspect_modal, js, load, wait_until

QA = Path(__file__).resolve().parents[1] / "build" / "qa40" / "live"
SECRET = "PRIVATE_40_CANARY"
DRAFT = "DRAFT_40_CANARY"
LIVE = "https://live.example.test/survey"
SELECTION = "Counts reached 42 in May 🌊."
FIXTURE = f"""<!doctype html><html><title>April and May</title>
<style>body {{max-width:640px;margin:24px;font:18px/1.5 sans-serif}}</style>
<article><p>🌱 First draft. {SELECTION}</p>
<p>Revised count. <span id="target">Counts <em>reached 42</em> in May 🌊.</span> At the lagoon.</p>
<div hidden>{DRAFT}</div><div style="display:none">{DRAFT}</div>
<textarea>{DRAFT}</textarea><div contenteditable id="editor">{DRAFT}</div>
<form><span id="form">{DRAFT}</span></form><p id="change">No changes yet.</p></article></html>"""


def snap(widget, name: str) -> None:
    QA.mkdir(parents=True, exist_ok=True)
    QTest.qWait(100)
    assert widget.grab().save(str(QA / f"{name}.png"))


def selected(view, selector: str) -> str:
    text = js(view, f"""(() => {{
        const range = document.createRange();
        range.selectNodeContents(document.querySelector({json.dumps(selector)}));
        const s = window.getSelection();
        s.removeAllRanges();
        s.addRange(range);
        return s.toString();
    }})()""")
    wait_until(lambda: view.page().selectedText() == text, "selection to reach Qt")
    return text


def marks(view):
    return js(view, """Array.from(CSS.highlights.entries()).filter(([name]) => name.startsWith("octo-"))
        .flatMap(([name, set]) => Array.from(set, r => [r.toString(),
            r.startContainer.parentElement.closest('#target')?.id || '', name.endsWith('-focus')]))""")


def first_open_checks(browser: OctoBrowse) -> None:
    """A fresh dashboard and normal notes should not build a hidden board."""
    assert "board_panel" not in vars(browser)
    assert any(cmd.label == "Review research board" for cmd in browser.available_commands())
    browser.set_theme("dark", persist=False)
    browser.toggle_panel(browser.notes_sidebar)
    assert browser.notes_sidebar.isVisible()
    note = browser.save_research_note(url=LIVE, title="First tab", quote=SELECTION, add_to_board=True)
    assert browser.store.load()[0].boards.current.cards[0].note_id == note["id"]
    assert "board_panel" not in vars(browser)
    action = browser._rail_actions["boards"]
    action.trigger()
    panel = browser.board_panel
    assert action.isChecked() and panel.isVisible() and not browser.notes_sidebar.isVisible()
    assert panel.cards.count() == 1 and panel.selected_id == note["id"]
    assert panel.cards.delegate.colors == browser.colors
    assert browser.splitter.indexOf(panel) == browser.splitter.indexOf(browser.notes_sidebar) + 1
    action.trigger()
    assert not action.isChecked() and panel.isHidden()
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        assert browser.delete_research_note(note["id"])
    assert browser.settings.boards == ResearchBoards() and not browser.notes
    browser.set_theme("default", persist=False)
    assert panel.cards.delegate.colors == browser.colors and browser.side_panels.count(panel) == 1
    print("Deferred boards, first open from another panel, theme switching and original links passed.")


def board_checks(browser, root: Path) -> None:
    shortcuts = [key.toString() for action in browser.findChildren(QAction) for key in action.shortcuts()]
    for sequence in ("Ctrl+Alt+H", "Ctrl+Alt+R", "Ctrl+Alt+N", "Ctrl+Alt+B"):
        assert shortcuts.count(sequence) == 1, sequence
    panel = browser.board_panel
    browser.resize(1330, 904)
    view = start(browser)
    wait_until(lambda: panel.isEnabled() and "3 of 3" in panel.message.text(), "demo highlights")
    assert len(marks(view)) == 3 and len(browser.notes) == 4
    assert browser.store.load()[0].boards == panel.library
    if QApplication.platformName() == "windows":
        wait_until(lambda: abs(js(view, "innerWidth") - view.width()) < 3, "rendered article width")

        def painted():
            point = js(view, """(() => {
                const r = document.querySelector('figure svg').getBoundingClientRect();
                return [r.x + .1*r.width, r.y + .88*r.height];
            })()""")
            image = view.grab().toImage()
            x, y = (int(v * image.devicePixelRatio()) for v in point)
            return image.pixelColor(x, y).saturation() > 100

        wait_until(painted, "article compositor")
    snap(browser, "research-boards")
    panel.here.click()
    assert panel.cards.count() == 3
    panel.search.setText("arrival")
    assert panel.cards.count() == 0 and panel.empty.isVisible()
    panel.search.setText("before tide")
    assert panel.cards.count() == 1
    panel.search.clear()
    panel.here.click()
    panel.cards.setCurrentRow(0)

    def history(dialog):
        wait_until(lambda: len(dialog.results) == 3, "saved quote history")
        assert [r.status for r in dialog.results] == ["exact", "normalized", "missing"]
        assert dialog.context.textCursor().selectedText() == COUNT
        snap(dialog, "quote-history")
        dialog.timeline.setCurrentRow(1)
        assert dialog.context.textCursor().hasSelection()
        dialog.timeline.setCurrentRow(2)
        assert not dialog.context.textCursor().hasSelection()

    inspect_modal(panel.history.click, "Quote History", history)

    def review(dialog):
        wait_until(lambda: dialog.copy.isEnabled(), "board review")
        assert [row.current.status for row in dialog.findings] == ["exact", "exact", "exact", "missing"]
        assert dialog.findings[3].lost_match
        dialog.table.setCurrentIndex(dialog.model.index(3, 1))
        assert dialog.selected.item.title == "Repeat the survey"
        snap(dialog, "board-review")
        dialog.kind.setCurrentIndex(dialog.kind.findData("lost"))
        assert dialog.model.rowCount() == 1
        dialog.show_card.click()

    inspect_modal(panel.review.click, "Review Research Board", review)
    assert panel.cards.currentRow() == 3
    panel.cards.setCurrentRow(0)
    export_checks(browser, root)
    panel.visible_marks.click()
    wait_until(lambda: not marks(view), "disabled marks")
    assert not browser.store.load()[0].board_highlights
    assert panel.source.text() == "Locate once"
    panel.source.click()
    wait_until(lambda: len(marks(view)) == 1, "only one card marked")
    assert marks(view)[0][0] == COUNT and not browser.store.load()[0].board_highlights
    browser.toggle_boards()
    wait_until(lambda: not marks(view), "temporary highlight cleared")
    browser.toggle_boards()
    assert not panel.visible_marks.isChecked() and not panel.marks.timer.isActive()
    panel.visible_marks.click()
    wait_until(lambda: len(marks(view)) == 3, "repainting")
    assert browser.store.load()[0].board_highlights and "board_highlights" not in json.loads(
        browser.store.path.read_text(encoding="utf-8")
    )
    panel.cards.setCurrentRow(2)
    panel.source.click()
    west = browser.current_browser()
    assert west.url() == QUrl(LAGOON)
    wait_until(lambda: len(marks(west)) == 1 and not marks(view), "source switch")
    panel.cards.setCurrentRow(0)
    panel.source.click()
    wait_until(lambda: len(marks(view)) == 3 and not marks(west), "return to North Inlet")
    assert browser.current_browser() is view
    assert any(focus and quote == COUNT for quote, _, focus in marks(view))
    browser.toggle_boards()
    wait_until(lambda: not marks(view), "panel close")
    assert browser.handle_octo_command("octo:boards") and panel.isVisible()
    assert browser.tabs.count() == 3
    with patch.object(QInputDialog, "getText", return_value=("Next season", True)):
        panel.new.click()
    assert not panel.board.cards and len(browser.notes) == 4
    print("Four linked cards, filters, timeline, source reuse, highlight controls and board creation passed.")


def export_checks(browser: OctoBrowse, root: Path) -> None:
    path = root / "Field notes 旅.html"
    markdown = root / "Field notes.md"

    def save(dialog):
        assert not dialog.include_notes.isChecked()
        dialog.list.item(2).setCheckState(Qt.CheckState.Unchecked)
        assert "3 cards" in dialog.summary.text()
        snap(dialog, "board-export")
        with patch.object(QFileDialog, "getSaveFileName", side_effect=[(str(path), ""), (str(markdown), "")]):
            dialog.html.click()
            dialog.include_notes.click()
            dialog.md.click()

    inspect_modal(browser.board_panel.export.click, "Export Research Board", save)
    body = path.read_text(encoding="utf-8")
    assert INLET in body and LAGOON not in body and "<script" not in body
    assert "Compare this count" not in body and "Compare this count" in markdown.read_text(encoding="utf-8")
    attempts = []

    class LocalOnly(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):
            if info.requestUrl().scheme() not in ("file", "data", "about"):
                attempts.append(info.requestUrl().toString())
                info.block(True)

    viewer = QWebEngineView()
    viewer.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    viewer.move(-4000, -4000)
    viewer.resize(975, 850)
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
        wait_until(lambda: ready, "board document")
        assert ready[-1] and js(viewer, "document.querySelectorAll('article').length") == 3
        assert js(viewer, "document.querySelector('blockquote').textContent") == COUNT
        assert js(viewer, "document.documentElement.scrollWidth <= innerWidth")
        assert js(viewer, "document.querySelectorAll('script,form,iframe,img,object').length") == 0
        QTest.qWait(300)
        snap(viewer, "exported-board")
        viewer.resize(380, 720)
        wait_until(lambda: js(viewer, "innerWidth < 400"), "phone viewport")
        assert js(viewer, "document.documentElement.scrollWidth <= innerWidth")
        pdf = []
        page.printToPdf(pdf.append)
        wait_until(lambda: pdf, "board PDF")
        data = bytes(pdf[0])
        assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF") and len(data) > 5000
        assert not attempts, attempts
        (QA / "sample-board.html").write_bytes(path.read_bytes())
        (QA / "sample-board.pdf").write_bytes(data)
        print("Selective export rendered at desktop and phone sizes and printed to PDF without remote requests.")
    finally:
        viewer.close()
        viewer.deleteLater()


def capture_checks(browser: OctoBrowse) -> None:
    panel = browser.board_panel
    browser.toggle_boards()
    view = tab(browser, "live", FIXTURE)
    assert view.url() == QUrl(LIVE)
    before = js(view, "document.body.innerHTML")
    # A site can already use CSS highlights. Preserve its range and style.
    js(view, """(() => {
        const r = document.createRange();
        r.selectNodeContents(document.querySelector('p'));
        CSS.highlights.set('publisher', new Highlight(r));
    })()""")
    assert selected(view, "#target") == SELECTION
    browser.highlight_to_board()
    wait_until(lambda: len(panel.board.cards) == 1 and len(marks(view)) == 1, "selection and highlight")
    saved = browser.notes[-1]
    assert saved["quote"] == SELECTION and saved["url"] == LIVE
    assert DRAFT not in str(saved)
    assert "Revised count" in saved["anchors"][0]["prefix"]
    assert marks(view) == [[SELECTION, "target", False]]
    assert js(view, "document.body.innerHTML") == before
    assert js(view, "CSS.highlights.has('publisher')")
    page_results = []
    view.page().runJavaScript("typeof globalThis.__octoBoard", 0, page_results.append)
    wait_until(lambda: page_results, "main world isolation")
    assert page_results == ["undefined"]
    selected(view, "#target")
    browser.highlight_to_board()
    wait_until(lambda: "Already highlighted" in browser.status_state.text(), "duplicate handling")
    assert len(panel.board.cards) == 1 and len(browser.notes) == 5
    for selector in ("#editor", "#form"):
        assert selected(view, selector) == DRAFT
        browser.set_status("Checking")
        browser.highlight_to_board()
        wait_until(lambda: "visible article" in browser.status_state.text(), "reject edited or form content")
    assert len(browser.notes) == 5
    js(view, "document.getElementById('change').textContent = 'A live update'")
    wait_until(lambda: not js(view, CURRENT) and not marks(view), "invalidated document")
    assert js(view, "CSS.highlights.has('publisher')")
    wait_until(lambda: "Page changed" in panel.message.text(), "stale status")
    panel.refresh_marks.click()
    wait_until(lambda: "No unique" in panel.message.text(), "changed suffix prevents ambiguous relocation")
    assert not marks(view)
    js(view, "document.getElementById('change').textContent = 'No changes yet.'")
    panel.refresh_marks.click()
    wait_until(lambda: len(marks(view)) == 1, "manual refresh after original context returns")
    selected(view, "#target")
    browser.highlight_to_board()
    browser.tabs.setCurrentIndex(1)
    browser.tabs.setCurrentWidget(view)
    wait_until(lambda: "changed" in browser.status_state.text(), "capture cancelled across tab switch")
    assert len(browser.notes) == 5
    wait_until(lambda: len(marks(view)) == 1, "marks after tab switch")
    load(view, FIXTURE, LIVE + "?edition=2")
    wait_until(lambda: "No quotes" in panel.message.text(), "different query")
    assert not marks(view)
    load(view, FIXTURE, LIVE + "#changed")
    wait_until(lambda: len(marks(view)) == 1, "fragment match after reload")
    load(view, FIXTURE.replace("Revised count.", "Different context."), LIVE)
    wait_until(lambda: "No unique" in panel.message.text(), "ambiguous revision")
    assert not marks(view)
    assert panel.cards.delegate.labels[saved["id"]] == "Repeated"
    load(view, FIXTURE, LIVE)
    wait_until(lambda: len(marks(view)) == 1, "restored context")
    print("Live selection, Unicode offsets, repeated passages, forms, stale content and navigation checks passed.")
    context_checks(browser, view)
    private = tab(browser, "live", f"<p id='secret'>{SECRET}</p>", private=True)
    assert selected(private, "#secret") == SECRET
    assert not panel.capture.isEnabled()
    browser.highlight_to_board()
    assert len(browser.notes) == 5 and not marks(private)
    assert SECRET not in str(browser.library_entries())
    assert js(private, "typeof globalThis.__octoBoard") == "undefined"
    browser.tabs.setCurrentWidget(view)
    wait_until(lambda: len(marks(view)) == 1, "marks on return from private")
    browser.close_tab(browser.tabs.indexOf(private))
    print("Same-address private content never entered a board, the library, or the page scan.")


def context_checks(browser: OctoBrowse, view) -> None:
    view.setFocus()
    QTest.qWait(180)
    # After a same-text reload Chromium may suppress Qt's selectionChanged
    # signal. Exercise the verified DOM range even with an empty Qt cache.
    js(view, """(() => {
        const r = document.createRange();
        r.selectNodeContents(document.getElementById('target'));
        getSelection().removeAllRanges();
        getSelection().addRange(r);
    })()""")
    browser.set_status("Reselecting")
    browser.highlight_to_board()
    wait_until(lambda: "Already highlighted" in browser.status_state.text(), "same-text capture after reload")
    js(view, "getSelection().removeAllRanges()")
    QTest.qWait(75)
    assert selected(view, "#target") == SELECTION
    point = js(view, """(() => {
        let r = document.querySelector('#target').getClientRects()[0];
        return [r.left + 10, r.top + r.height / 2];
    })()""")
    QTest.qWait(250)
    menus = []
    with patch.object(QMenu, "popup", lambda menu, *_: menus.append(menu)):
        QTest.mouseClick(
            view.focusProxy(), Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, QPoint(*map(int, point)),
        )
        wait_until(lambda: menus, "selected text context menu")
    menu = menus[0]
    actions = [a for a in menu.actions() if "Highlight on Research Board" in a.text()]
    assert len(actions) == 1 and len(menu.actions()) > 2
    browser.set_status("Testing the context menu")
    actions[0].trigger()
    wait_until(lambda: "Already highlighted" in browser.status_state.text(), "context menu duplicate check")
    menu.deleteLater()
    print("Native selection menu preserved standard actions and recognized an existing highlight.")


def note_checks(browser: OctoBrowse) -> None:
    panel = browser.board_panel

    def edit(dialog):
        editable = [field for field in dialog.findChildren(QPlainTextEdit) if not field.isReadOnly()]
        assert len(editable) == 1
        editable[0].setPlainText("Follow up in June.")
        click(dialog, "Update Note")

    inspect_modal(panel.edit, "Edit Research Note", edit)
    assert panel.isVisible() and browser.notes[-1]["body"] == "Follow up in June."
    assert browser.notes[-1]["anchors"][0]["exact"] == SELECTION
    panel.remove_card()
    assert len(browser.notes) == 5 and not panel.board.cards
    panel.undo.click()
    assert len(panel.board.cards) == 1

    def library(dialog):
        dialog.kind.setCurrentIndex(dialog.kind.findData("Note"))
        dialog.filter_entries("sandbar")
        assert dialog.results.count() == 1
        assert dialog.board.text() == "Add to board"
        dialog.board.click()
        assert dialog.board.text() == "Show on board"
        assert dialog.isVisible()
        dialog.board.click()

    inspect_modal(browser.open_library_search, "Library Search", library)
    assert panel.cards.count() == 2 and panel.selected_id == browser.notes[0]["id"]
    assert browser.notes[0]["id"] in {card.note_id for card in panel.library.boards[0].cards}
    before = panel.library
    with patch.object(browser.store, "save", side_effect=OSError("simulated disk full")), \
            patch.object(QMessageBox, "warning") as warning:
        panel.remove_card()
        warning.assert_called_once()
        assert panel.library == before == browser.store.load()[0].boards

    def search_board(dialog):
        dialog.kind.setCurrentIndex(dialog.kind.findData("Board"))
        dialog.filter_entries("migration")
        assert dialog.results.count() == 1
        dialog.open_selected()

    inspect_modal(browser.open_library_search, "Library Search", search_board)
    assert panel.board.name == "Spring migration"
    assert browser.store.load()[0].boards.current == panel.board
    assert browser.library_index.search("migration", kind="Board")
    panel.picker.setCurrentIndex(1)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        assert browser.delete_research_note(browser.notes[-1]["id"])
    assert len(browser.notes) == 4 and panel.cards.count() == 1
    assert panel.library == browser.store.load()[0].boards
    print("Note edit, removal, undo, shared cards, Library Search, save failure and deletion passed.")


def protected_checks(browser: OctoBrowse, root: Path) -> None:
    path = root / "Survey 旅.octopagesx"
    secret = secrets.token_urlsafe(24)
    saved = browser.saved_pages
    initial = saved.snapshot()

    def backup(dialog):
        dialog.protect.click()
        snap(dialog, "protected-backup")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")), \
                patch.object(BackupPasswordDialog, "ask", return_value=secret):
            dialog.save.click()
        wait_until(lambda: dialog.job is None, "protected backup", seconds=30)
        assert "verified 4" in dialog.status.text(), dialog.status.text()
        assert path.exists() and INLET.encode() not in path.read_bytes()
        assert len(read_backup(path, password=secret)) == 4
        saved.delete(initial[0].id)
        before = saved.snapshot()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), \
                patch.object(BackupPasswordDialog, "ask", side_effect=[secret + "!", secret]):
            dialog.choose.click()
            wait_until(lambda: not dialog.job, "reject wrong password", seconds=30)
            assert "password" in dialog.status.text() and not dialog.plan and saved.snapshot() == before
            dialog.choose.click()
            wait_until(lambda: not dialog.job, "protected preview", seconds=30)
        assert dialog.plan and len(dialog.plan.incoming) == 4 and len(dialog.plan.local) == 3
        dialog.select("all")
        dialog.restore.click()
        wait_until(lambda: not dialog.job, "restore encrypted copy")
        assert [v.page for v in saved.snapshot()] == [v.page for v in initial]
        dialog.undo.click()
        wait_until(lambda: not dialog.job, "undo protected restore")
        assert saved.snapshot() == before
        dialog.accept()

    inspect_modal(browser.open_page_backups, "Saved Pages Backup", backup, timeout=60)
    assert secret not in browser.store.path.read_text(encoding="utf-8")
    print("Protected export and preview, rejection, selective restore, undo and settings exclusion passed.")


def research_transfer(browser: OctoBrowse, root: Path) -> None:
    path = root / "研究.octoresearch"
    secret = secrets.token_urlsafe(24)
    pages = browser.saved_pages.snapshot()
    tabs = browser.tabs.count()
    original = browser.notes[0]
    edited = "Check how much of the sandbar was visible in June."

    def transfer(dialog):
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")), \
                patch.object(BackupPasswordDialog, "ask", return_value=secret):
            dialog.save.click()
        wait_until(lambda: not dialog.job, "verified research archive", seconds=40)
        assert "verified 4" in dialog.status.text(), dialog.status.text()
        assert path.is_file() and b"Spring migration" not in path.read_bytes()
        assert browser.save_research_note(
            url=original["url"], title=original["title"], quote=original["quote"], body=edited,
            kind=original["kind"], note_id=original["id"], anchors=original.get("anchors"),
        )
        before = dialog.snapshot()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), \
                patch.object(BackupPasswordDialog, "ask", return_value=secret):
            dialog.choose.click()
        wait_until(lambda: not dialog.job, "research restore preview", seconds=40)
        assert dialog.plan and len(dialog.plan.conflicts) == 1 and len(dialog.plan.additions) == 1
        assert dialog.groups.count() == 2 and dialog.selection() == {0, 1}
        assert "1 note and 2 boards" in dialog.total.text()
        dialog.notes.setCurrentIndex(dialog.notes.findData(next(iter(dialog.plan.conflicts))))
        assert dialog.compare.isVisible() and edited not in dialog.text.toPlainText()
        snap(dialog, "research-backup")
        dialog.compare.click()
        assert edited in dialog.text.toPlainText()
        dialog.groups.item(1).setCheckState(Qt.CheckState.Unchecked)
        assert dialog.snapshot() == before
        dialog.restore.click()
        assert dialog.undo.isVisible() and len(browser.notes) == 5
        settings = browser.store.load()
        assert settings[3] == browser.notes and settings[0].boards == browser.settings.boards
        assert settings[0].boards.boards[-1].name == "Spring migration (2)"
        assert browser.notes[0]["body"] == edited and browser.notes[-1]["body"] == original["body"]
        assert len(browser.library_index.search("migration", kind="Board")) == 2
        dialog.undo.click()
        assert dialog.snapshot() == before and not dialog.undo.isVisible()
        assert browser.store.load()[3] == browser.notes and len(browser.notes) == 4
        assert len(browser.library_index.search("migration", kind="Board")) == 1
        dialog.accept()

    inspect_modal(browser.open_research_backup, "Research Backup", transfer, timeout=80)
    assert not browser.archive_workers and secret not in browser.store.path.read_text(encoding="utf-8")
    assert pages == browser.saved_pages.snapshot() and browser.tabs.count() == tabs
    print("Encrypted board backup, two edits, shared note, selective restore, index updates and undo passed.")


def dashboard_checks(browser: OctoBrowse) -> None:
    panel = browser.board_panel
    if panel.isVisible():
        browser.toggle_boards()
    browser.resize(1200, 800)
    browser.open_dashboard()
    dashboard = browser.current_browser()
    wait_until(
        lambda: not dashboard.property("loading") and dashboard.property("load_ok") and
        js(dashboard, "document.querySelector('a.board small')?.innerText.includes('Next season')"), "board dashboard"
    )
    wait_until(lambda: abs(js(dashboard, "innerWidth") - dashboard.width()) < 3, "wide viewport")
    assert not panel.capture.isEnabled() or not panel.isVisible()
    assert js(dashboard, "document.documentElement.scrollWidth <= innerWidth")
    if QApplication.platformName() == "windows":
        def board_painted():
            point = js(dashboard, """(() => {
                const r = document.querySelector('a.board svg').getBoundingClientRect();
                return [r.x + .5*r.width, r.y + .2*r.height];
            })()""")
            frame = dashboard.grab().toImage()
            x, y = (int(v * frame.devicePixelRatio()) for v in point)
            color = frame.pixelColor(x, y)
            return color.red() > 220 and color.green() > 185 and color.blue() < 185

        wait_until(board_painted, "painted board link in the dashboard")
    snap(browser, "dashboard")
    point = js(dashboard, """(() => {
        const a = document.querySelector('a[href="octo:boards"]');
        const r = a.getBoundingClientRect();
        return [r.x + r.width / 2, r.y + r.height / 2];
    })()""")
    QTest.mouseClick(
        dashboard.focusProxy(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(*map(int, point)),
    )
    wait_until(lambda: panel.isVisible() and not dashboard.property("loading"), "dashboard research boards")
    assert not panel.capture.isEnabled() and dashboard.property("load_ok")
    browser.set_theme("dark", persist=False)
    browser.resize(840, 650)
    browser.toggle_compact_rail()
    QTest.qWait(500)
    assert panel.isVisible() and browser.workspace_rail.width() < 90
    assert all(browser.workspace_rail.widgetForAction(a).isVisible() for a in browser._rail_actions.values())
    assert js(dashboard, "document.documentElement.scrollWidth <= innerWidth")
    snap(browser, "compact")
    print("Dashboard board link, responsive layout, standard-only capture and compact dark rail passed.")


def command_checks(browser: OctoBrowse, *, dark: bool) -> None:
    shortcuts = {key.toString(): a for a in browser.findChildren(QAction) for key in a.shortcuts()}
    before = browser.bookmarks.copy()

    def palette(dialog):
        if dark:
            assert dialog.reference and dialog.pins == ("Research boards",)
            assert {item.key for item in dialog.guide} == set(shortcuts)
            dialog.category.setCurrentText("Research")
            snap(dialog, "shortcut-guide")
            dialog.search.setText("Ctrl+Alt+R")
            assert dialog.results.count() == 1 and dialog.run.isEnabled()
            dialog.run_selected()
            return
        assert len(dialog.catalog) == len(browser.available_commands()) >= 83
        for index, cmd in enumerate(browser.available_commands()):
            dialog.filter_commands(cmd.label)
            assert dialog.results.currentItem().data(Qt.ItemDataRole.UserRole) == index or (
                cmd.label == "Summarize page" and "on device" in dialog.results.currentItem().text()
            ), cmd.label
        dialog.search.setText("borads")
        assert dialog.suggesting
        QTest.keyClick(dialog.search, Qt.Key.Key_Return)
        assert dialog.search.text() == "Research boards" and dialog.isVisible()
        QTest.keyClick(dialog.search, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
        assert dialog.pins == ("Research boards",), (
            dialog.pins, dialog.isActiveWindow(), dialog.search.hasFocus(), dialog.pin.isEnabled(),
            dialog.results.currentItem().text(), dialog.feedback.text(),
        )
        assert browser.store.load()[0].pinned_commands == dialog.pins
        dialog.search.clear()
        dialog.category.setCurrentText("Research")
        snap(dialog, "command-palette")
        dialog.modes.button(1).click()
        assert dialog.results.count() == 1 and "Research boards" in dialog.results.currentItem().text()
        dialog.search.setText("NEVER_STORE_COMMAND_QUERY")
        assert not dialog.results.count() and not dialog.run.isEnabled()
        dialog.reject()

    inspect_modal(shortcuts["F1" if dark else "Ctrl+K"].trigger, "Keyboard Shortcuts" if dark else "Command Palette",
                  palette)
    assert browser.bookmarks == before and "NEVER_STORE_COMMAND_QUERY" not in browser.store.path.read_text("utf-8")
    if dark:
        assert not browser.board_panel.isVisible()
        print("Ranked commands, typo confirmation, pins, live shortcut reference and dark-mode routing passed.")


def main() -> None:
    faulthandler.dump_traceback_later(155, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setApplicationName("OctoBrowse 4.0 workflow test")
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octobrowse-40-", ignore_cleanup_errors=True) as state:
        root = Path(state)
        with patch.object(OctoBrowse, "apply_browser_chrome_style", autospec=True,
                          side_effect=OctoBrowse.apply_browser_chrome_style) as style:
            browser = OctoBrowse(settings_store=IsolatedSettingsStore(root))
            style.assert_called_once_with(browser)
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        browser.show()
        try:
            assert browser.settings.boards == ResearchBoards()
            first_open_checks(browser)
            board_checks(browser, root)
            capture_checks(browser)
            note_checks(browser)
            protected_checks(browser, root)
            research_transfer(browser, root)
            command_checks(browser, dark=False)
            dashboard_checks(browser)
            command_checks(browser, dark=True)
            expected = browser.settings.boards
        finally:
            browser.close()
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            faulthandler.cancel_dump_traceback_later()
        store = IsolatedSettingsStore(root)
        assert store.load()[0].boards == expected
        assert store.load()[0].pinned_commands == ("Research boards",)
        data = store.path.read_text(encoding="utf-8")
        assert SECRET not in data and DRAFT not in data
        print("Board selection, order, note links and profile boundaries survived reopening the settings.")


if __name__ == "__main__":
    main()
