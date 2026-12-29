"""Exercise actual WebEngine page lifecycles, rapid replacement, multiple windows and logical revisions."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.cortex.tutorial import QUESTION, REPORT_A, REPORT_B
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages
from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline, wait_result
from tests.live_workflow_smoke import inspect_modal, js, wait_until

STATE = QWebEnginePage.LifecycleState
URL = "https://duplicate.example.test/survey"


def window(root: Path) -> OctoBrowse:
    browser = OctoBrowse(settings_store=IsolatedSettingsStore(root))
    browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    browser.move(-4000, -4000)
    browser.resize(1170, 820)
    browser.guard = Offline(browser)
    browser.profile.setUrlRequestInterceptor(browser.guard)
    browser.show()
    wait_until(lambda: browser.security_badge.text() == "Octo", "safe dashboard", seconds=30)
    return browser


def article(browser, text: str):
    view = tab(browser, "duplicate", "<title>Daily survey</title><main><article><p>" + text + "</p></article></main>")
    lab = browser._cortex_dock
    lab.capture()
    wait_until(lambda: lab.captures.pending is None, "capture")
    assert lab.selection.documents and lab.selection.documents[-1].url == URL
    return view


def lifecycle(first, other) -> None:
    for browser in (first, other):
        browser.open_cortex()
        browser._cortex_dock.enable()
    a, b = first._cortex_dock, other._cortex_dock
    one = article(first, REPORT_A)
    two = article(first, REPORT_B)
    assert len(a.selection.documents) == 2
    assert len({d.key for d in a.selection.documents}) == 2
    assert not b.selection.documents and a.selection.owner != b.selection.owner
    b.lesson()
    wait_result(b)
    b.tabs.setCurrentWidget(b.learning)
    b.learning.remember.click()
    b.learning.opt_in.click()
    b.learning.up.click()
    assert b.learning.store.path.is_file() and not a.learning.store.path.exists()
    other_result = b.result
    assert first.profile is not other.profile
    assert a.learning.store.path != b.learning.store.path
    for i in range(20):
        a.explore.query.setText(QUESTION + f" run {i}")
        a.search()
    a.explore.query.setText(QUESTION)
    a.search()
    result = wait_result(a)
    assert result.graph.differences and result.request.query == QUESTION
    assert result.current(a.serial, a.selection) and a.queue.pending is None
    assert all(not b.selection.resolves(row.part) for row in result.ranked)
    print("Same-address tabs, different windows, profile isolation and 21 rapid analysis requests passed.")

    a.tabs.setCurrentWidget(a.forge)
    a.forge.pick.setCurrentIndex(1)
    a.forge.start.click()
    wait_until(lambda: a.forge.preview, "active preview")
    wait_until(lambda: not one.page().isVisible(), "background view")
    one.page().setLifecycleState(STATE.Frozen)
    wait_until(lambda: one.page().lifecycleState() == STATE.Frozen, "real frozen page")
    a.captures.audit()
    wait_until(lambda: len(a.selection.documents) == 1, "frozen source retired")
    assert not a.result and not a.forge.preview and a.selection.documents[0].text.startswith("The harbor")
    assert one.page().lifecycleState() == STATE.Frozen and first.current_browser() is two
    a.tabs.setCurrentWidget(a.explore)
    a.search()
    wait_result(a)
    assert one.page().lifecycleState() == STATE.Frozen
    one.page().setLifecycleState(STATE.Discarded)
    wait_until(lambda: one.page().lifecycleState() == STATE.Discarded, "renderer discarded")
    js(two, "document.head.appendChild(document.createElement('style')).textContent='article{display:none}'")
    a.captures.audit()
    wait_until(lambda: not a.selection.documents, "stylesheet invalidation")
    assert one.page().lifecycleState() == STATE.Discarded
    assert first.current_browser() is two and other._cortex_dock.result is other_result
    assert not a.result and not a.captures.links
    print("Real frozen and discarded renderer stayed asleep. A style change retired the second source.")

    js(two, "document.head.querySelector('style:last-child').remove()")
    for _ in range(5):
        a.capture()
        first.tabs.setCurrentIndex(0)
        first.tabs.setCurrentWidget(two)
    QTest.qWait(150)
    assert not a.captures.pending and not a.selection.documents
    assert one.page().lifecycleState() == STATE.Discarded and b.result is other_result
    a.lesson()
    wait_result(a)
    a.tabs.setCurrentWidget(a.learning)
    a.learning.remember.click()
    assert not a.learning.ledger.entries
    a.disable()
    assert b.result is other_result and b.learning.ledger.state(0).count == 1
    print("Late capture cancellation and independent window preferences passed.")


def versions(browser) -> None:
    lab = browser._cortex_dock
    lab.enable()
    store = browser.saved_pages
    first, _ = store.save(ReadablePage(REPORT_A, "Survey 1", URL), private=False, now=240)
    store.save(ReadablePage("Unrelated report", "Other", URL + "/extra"), private=False, now=100)
    last, _ = store.save(ReadablePage(REPORT_B, "Survey 2", URL), private=False, now=60)

    def select(dialog):
        dialog.filter.setText("Survey")
        assert dialog.pair.isEnabled()
        dialog.pair.click()
        assert [row.id for row in dialog.selected()] == [last.id, first.id]
        dialog.choose.click()

    inspect_modal(lab.choose_saved, "Choose a saved version", select)
    assert [d.generation for d in lab.selection.documents] == [last.id, first.id]
    lab.explore.query.setText(QUESTION)
    lab.search()
    result = wait_result(lab)
    assert result.graph.differences
    lab.tabs.setCurrentWidget(lab.forge)
    lab.forge.start.click()
    assert lab.forge.preview
    with SavedPages(browser.store.directory / "saved-pages.sqlite", enable_fts=False) as other:
        other.delete(first.id)
    wait_until(lambda: not lab.result and len(lab.selection.documents) == 1, "other connection changed")
    assert not lab.forge.preview and not lab.forge.before.toPlainText()
    assert lab.selection.documents[0].generation == last.id
    print("Multi-version selection, logical order and deletion from a second SQLite connection passed.")


def main() -> None:
    faulthandler.dump_traceback_later(140, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-lifecycle-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        a, b = window(root / "one"), window(root / "two")
        try:
            lifecycle(a, b)
            versions(a)
            assert not a.guard.external and not b.guard.external
        finally:
            for browser in (a, b):
                browser.close()
                wait_until(lambda w=browser: not w.isVisible(), "safe close")
                browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
