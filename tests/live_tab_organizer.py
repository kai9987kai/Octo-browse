"""Real QTabWidget moves across fixed slots with live forms, a split, and a sleeping renderer."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.tab_order import Order
from tests.live_39_smoke import tab
from tests.live_trails_smoke import actions, command, snap, window
from tests.live_workflow_smoke import inspect_modal, js, wait_until

PRIVATE = "ONLY_IN_PRIVATE_42"
ASLEEP = QWebEnginePage.LifecycleState.Discarded


def article(name: str) -> str:
    return (f"<title>{name}</title><main><h1>{name}</h1>"
            f"<input id='edit'><p>Survey results from two sites.</p><div style='height:3500px'></div></main>")


def strip(tabs):
    return [tabs.widget(i) for i in range(tabs.count())]


def exercise(browser):
    tabs = browser.tabs
    dashboard = browser.current_browser()
    a = tab(browser, "coast", article("Tern counts"))
    left = tab(browser, "left", article("Coastal survey"))
    b = tab(browser, "forest", article("Pine trees"))
    private = tab(browser, "private", article(PRIVATE), private=True)
    c = tab(browser, "coast", article("New tide tables"))
    pin = tab(browser, "pinned", article("Pinned bulletin"))
    browser.toggle_tab_pin(pin)
    asleep = tab(browser, "asleep", article("Sleeping copy"))
    right = tab(browser, "right", article("Inland comparison"))
    d = tab(browser, "river", article("Bridge timetable"))
    e = tab(browser, "forest", article("Canopy survey"))
    assert browser.save_research_note(url=d.url().toString(), title="River", quote="Survey", add_to_board=True)
    assert browser.save_research_note(url=a.url().toString(), title="Coast", quote="Survey", add_to_board=True)
    for view, text in ((a, "draft A"), (c, "draft C"), (left, "left"), (right, "right")):
        js(view, "document.querySelector('#edit').value = '" + text + "'")
    b.page().setAudioMuted(True)
    tabs.setCurrentWidget(left)
    assert tabs.split(left, right)
    pair = tabs.active_pair
    pair.swap()
    pair.link_button.click()
    browser.toggle_find_bar()
    browser.find_bar.setText("Survey")
    wait_until(lambda: "/" in browser.find_toolbar.count.text(), "independent Find")
    count = browser.find_toolbar.count.text()
    # WebEngine can report the match count before it reveals the selected
    # text. Give both visible panes a paint cycle after Find resizes the
    # split, then verify that the original scroll reached both pages.
    for pane in (left, right):
        js(pane, """requestAnimationFrame(() => requestAnimationFrame(() => {
            globalThis.readyForScroll = document.scrollingElement.scrollHeight - innerHeight > 325;
        }))""")
    wait_until(lambda: all(js(p, "globalThis.readyForScroll === true") for p in (left, right)), "both panes painted")
    js(left, "window.scrollTo(0, 325)")
    wait_until(lambda: abs(js(left, "window.scrollY") - 325) < 2, "scrolled source")
    wait_until(lambda: abs(js(right, "window.scrollY") - 325) < 2, "linked panes")
    assert browser.find_toolbar.count.text() == count
    asleep.page().setLifecycleState(ASLEEP)
    wait_until(lambda: asleep.page().lifecycleState() == ASLEEP, "discarded background renderer")
    QTest.qWait(160)
    original = [dashboard, a, left, b, private, c, pin, asleep, right, d, e]
    assert strip(tabs) == original
    original_pages = [(v.page(), v.property("document_generation"), v.history().count()) for v in original]
    active = browser.current_browser()
    shortcuts = actions(browser)
    inspector = command(browser, "Tab Organizer")
    switches = QSignalSpy(tabs.currentChanged)
    navigation = [QSignalSpy(v.loadStarted) for v in original]
    lifecycle = QSignalSpy(asleep.page().lifecycleStateChanged)
    before = browser.get_session_snapshot()
    after = [dashboard, a, left, c, private, b, pin, asleep, right, e, d]

    def check_state(order):
        assert strip(tabs) == order, "unexpected tab order"
        assert tabs.active_pair is pair and tabs.partner(left) is right and tabs.partner(right) is left
        assert left.isVisible() and right.isVisible() and pair.link_button.isChecked()
        assert browser.current_browser() is active and browser.find_bar.text() == "Survey"
        assert actions(browser) == shortcuts and not len(switches)
        assert [(v.page(), v.property("document_generation"), v.history().count()) for v in original] == original_pages
        assert b.page().isAudioMuted() and pin.property("pinned") and asleep.page().lifecycleState() == ASLEEP
        assert not any(len(spy) for spy in navigation) and not len(lifecycle)
        assert js(left, "window.scrollY") > 100 and js(right, "window.scrollY") > 100
        assert [js(v, "document.querySelector('#edit').value") for v in (a, c, left, right)] == [
            "draft A", "draft C", "left", "right",
        ]

    def reorder(dialog):
        model = dialog.model
        assert len(model.rows) == 5 and dialog.apply.isEnabled(), dialog.total.text()
        assert PRIVATE not in str(model.slots) and "private.example" not in str(model.slots)
        assert model.slots[tabs.indexOf(a)].card == 2 and model.slots[tabs.indexOf(c)].card == 2
        assert tuple(original[i] for i in model.preview.order) == tuple(after)
        dialog.search.setText("forest")
        dialog.matches.click()
        assert len(model.selected) == 2 and not dialog.apply.isEnabled()
        dialog.none.click()
        assert not model.selected
        dialog.search.clear()
        dialog.all.click()
        dialog.mode.setCurrentText(Order.BOARD.value)
        assert [original[i] for i in model.preview.order if original[i] in (a, c, b, d, e)] == [d, a, c, b, e]
        dialog.mode.setCurrentText(Order.SITE.value)
        dialog.table.setCurrentIndex(model.index(0, 0))
        QTest.keyClick(dialog.table, Qt.Key.Key_Space)
        assert len(model.selected) == 4
        QTest.keyClick(dialog.table, Qt.Key.Key_Space)
        assert len(model.selected) == 5
        snap(dialog, "organizer")
        dialog.preview.click()
        assert [original[i] for i in model.rows] == [a, c, b, e, d]
        assert not model.setData(model.index(0, 0), Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole)
        check_state(original)
        dialog.apply.click()
        assert dialog.undo.isEnabled(), dialog.status.text()
        check_state(after)

    inspect_modal(inspector, "Tab Organizer", reorder)
    assert PRIVATE not in str(browser.get_session_snapshot())
    assert browser.get_session_snapshot() != before
    assert "example.test" not in repr(browser._tab_order_undo)
    check_state(after)

    def revert(dialog):
        assert dialog.undo.isEnabled()
        dialog.undo.click()
        assert not dialog.undo.isEnabled()
        check_state(original)

    inspect_modal(inspector, "Tab Organizer", revert)
    assert before == browser.get_session_snapshot()

    def stale(dialog):
        browser.toggle_tab_pin(a)
        dialog.apply.click()
        assert "changed" in dialog.status.text()
        assert strip(tabs) == original
        browser.toggle_tab_pin(a)
        dialog.refresh.click()
        assert dialog.apply.isEnabled()
        dialog.mode.setCurrentText(Order.TITLE.value)
        dialog.apply.click()
        assert dialog.undo.isEnabled()
        browser.toggle_tab_pin(b)
        prior = strip(tabs)
        dialog.undo.click()
        assert "no longer available" in dialog.status.text() and strip(tabs) == prior

    inspect_modal(inspector, "Tab Organizer", stale)
    tabs.setCurrentWidget(private)
    inspector()
    assert QApplication.activeModalWidget() is None
    assert PRIVATE not in browser.store.path.read_text(encoding="utf-8")
    print("Preview, reorder, undo across dialogs and stale decisions verified on eleven actual tabs.")
    print("No navigation, activation or wake. Private, pinned and split slots, drafts, scroll and Find preserved.")


def main():
    faulthandler.dump_traceback_later(120, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-tabs-", ignore_cleanup_errors=True) as directory:
        with window(Path(directory)) as browser:
            exercise(browser)
    faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
