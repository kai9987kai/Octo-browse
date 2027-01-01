"""Exercise opt-in Page Map and matched scrolling with two isolated Chromium documents."""

from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.live_39_smoke import tab
from tests.live_cortex_smoke import Offline
from tests.live_trails_smoke import actions, command, window
from tests.live_workflow_smoke import js, wait_until

PRIVATE = "PRIVATE_99117"
FIELD = "DRAFT_6593"
OCCURRENCE = "second-appearance"
HERE = "document.getElementById('%s').getBoundingClientRect().top-.18*innerHeight"
MOVE = "scrollBy(0,document.getElementById('%s').getBoundingClientRect().top-.18*innerHeight)"
HEADINGS = ("Crossing", "Lookout É", "Observatory", "Terraces", "Lookout É", "Museum", "Harbour")


def article(index):
    rows = [f"""<!doctype html><meta charset="utf-8"><title>North shore · {index}</title>
        <link rel="icon" href="data:,"><style>
        body {{font: 16px sans-serif; margin:16px; padding-bottom:1200px;}}
        h2 {{margin:0; padding:0; font-size:20px; height:54px;}} p {{margin:0;}}
        </style>
        <div style="height:{250 + index * 480}px">
        <input value="{FIELD}"><form><p>{FIELD}</p></form><p aria-hidden="true">{FIELD}</p>
        <i role="none SEARCHBOX"><p>{FIELD}</p></i><p contenteditable>{FIELD}</p>
        <div data-private><p>{FIELD}</p></div><p style="visibility:hidden">{FIELD}</p></div>"""]
    for i, name in enumerate(HEADINGS):
        identity = OCCURRENCE if i == 4 else str(i)
        height = 300 + (i * 43 % 125) + (530 if i % 3 == 1 and index else 0)
        rows.append(f'<h2 id="{identity}">{name}</h2><p style="height:{height}px">'
                    f'This section of the shore is labelled {i + 1} on both charts.</p>')
    return "".join(rows)


def shot(widget, name):
    if path := os.environ.get("OCTO_45_SHOTS"):
        QTest.qWait(100)
        assert widget.grab().save(str(Path(path) / (name + ".png")))


def ready(dock, count=1):
    s = dock.session
    wait_until(lambda: s.busy != "read", "Page Map capture")
    assert len(s.outlines) == count, dock.status.text()
    assert all(FIELD not in b.text and PRIVATE not in b.text for o in s.outlines for b in o.blocks)


def at(view, target):
    return abs(js(view, HERE % target)) < 2.1


def settled(session):
    """Wait for native layout *and* the asynchronous Chromium resize after a dock or swap."""
    # While Qt is inserting the dock, the view and JS reader can still agree
    # on the old size. Let the layout request run before comparing viewport sizes.
    QTest.qWait(90)

    def measured():
        if not session.samples:
            return False
        for sample, doc in zip(session.samples, session.docs, strict=True):
            inner, height = js(doc.view, "[innerHeight, document.scrollingElement.clientHeight]")
            if abs(doc.view.height() / doc.view.zoomFactor() - inner) >= 2 or sample.layout.viewport != height:
                return False
        return True

    session.schedule()
    wait_until(measured, "both renderers to reflect current sizes")


def jump_checks(browser, left):
    command(browser, "Page Map")()
    dock = browser._page_map
    ready(dock)
    s = dock.session
    assert dock.list.count() == 7 and len(s.outlines[0].blocks) == 14
    history = left.history().count()
    dock.search.setText("LOOKOUT é")
    assert dock.list.count() == 2
    dock.list.setCurrentRow(1)
    dock.pin.click()
    dock.display.setCurrentText("Pins")
    assert dock.list.count() == 1 and dock.detail.toPlainText() == "Lookout É"
    QTest.keyClick(dock.search, Qt.Key.Key_Return)
    wait_until(lambda: dock.back.isEnabled() and at(left, OCCURRENCE), "jump to second repeated heading")
    dock.back.click()
    wait_until(lambda: dock.forward.isEnabled() and js(left, "scrollY") < 2, "jump back")
    dock.forward.click()
    wait_until(lambda: not dock.forward.isEnabled() and at(left, OCCURRENCE), "jump forward")
    assert left.history().count() == history and js(left, "document.querySelector('input').value") == FIELD
    QTest.keyClick(dock.ribbon, Qt.Key.Key_Home)
    assert dock.selection[0] == 0
    dock.here.click()
    wait_until(lambda: dock.selection[0] == 8, "read the current position immediately after a jump")
    shot(dock, "single")
    dock.close()
    assert not s.docs and not dock.ribbon.marks and not dock.list.count() and not s.past


def link_checks(browser, left, right):
    tabs = browser.tabs
    tabs.setCurrentWidget(left)
    assert tabs.split(left, right)
    pair = tabs.active_pair
    tabs.setCurrentWidget(left)
    wait_until(lambda: all(v.isVisible() for v in (left, right)), "show split")
    command(browser, "Match Pane Scrolling")()
    dock = browser._page_map
    ready(dock, 2)
    s = dock.session
    assert s.linked and not pair.link_button.isChecked() and s.matches.repeated
    settled(s)
    assert s.driver == 0 and s.docs[0].view is left
    js(left, MOVE % 3)
    try:
        wait_until(lambda: at(left, 3) and at(right, 3), "bring Terraces into alignment")
    except AssertionError:
        print("Pane state", s.driver, s.linked, s.paused, s.busy, dock.status.text(), s.samples, flush=True)
        for view in (left, right):
            print("Rendered", js(view, "[scrollY,innerHeight,document.scrollingElement.clientHeight,"
                  "document.getElementById('3').getBoundingClientRect().top]"), flush=True)
        raise
    dock.here.click()
    wait_until(lambda: dock.selection[0] == 6, "locate Terraces")
    dock.pin.click()
    shot(browser, "pair")
    shot(dock, "matched")
    dock.reveal(0, 8)
    dock.tie.click()
    dock.reveal(1, 8)
    dock.tie.click()
    assert s.manual == ((8, 8),)
    dock.undo.click()
    assert s.manual == ()
    tabs.focus_other()
    wait_until(lambda: s.driver == 1, "reverse the leading pane")
    js(right, MOVE % 5)
    wait_until(lambda: at(left, 5), "reverse matched scrolling")
    previous = s.samples[1].revision
    pair.swap_button.click()
    pair.rotate_button.click()
    browser.resize(1050, 790)
    wait_until(lambda: len(s.samples) == 2 and s.samples[1].revision != previous, "measure after rotation")
    settled(s)
    assert s.driver == 1 and s.linked and pair.widget(0).view is right
    js(right, MOVE % 2)
    wait_until(lambda: at(left, 2), "follow after resize")
    pair.link_button.click()
    assert not s.linked and pair.link_button.isChecked()
    dock.sync.click()
    assert s.linked and not pair.link_button.isChecked()
    dock.close()
    assert not s.linked and pair.scroll.map_driver is None
    assert js(left, "document.querySelector('input').value") == FIELD
    assert js(right, "document.querySelector('input').value") == FIELD


def exercise(browser):
    assert "octobrowse_ui.page_map" not in sys.modules
    shortcuts = actions(browser)
    for title in ("Page Map", "Match Pane Scrolling"):
        assert any(a.text().startswith(title) for a in browser.findChildren(QAction))
    requests = Offline(browser)
    wire = browser._wire_browser

    def isolate(view):
        wire(view)
        view.page().setUrlRequestInterceptor(requests)

    with patch.object(browser, "_wire_browser", side_effect=isolate):
        private = tab(browser, "private", f"<p>{PRIVATE}</p>", private=True)
        command(browser, "Page Map")()
        assert "_page_map" not in vars(browser)
        left = tab(browser, "coast", article(0))
        jump_checks(browser, left)
        right = tab(browser, "shore", article(1))
        link_checks(browser, left, right)
        assert not requests.external and actions(browser) == shortcuts
        browser.tabs.setCurrentWidget(private)
        assert browser.current_browser() is private and browser.save_settings()
        assert not any(token in browser.store.path.read_text(encoding="utf-8") for token in (PRIVATE, FIELD))


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    faulthandler.dump_traceback_later(145, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-map-", ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        with window(root / "profile") as browser:
            exercise(browser)
    faulthandler.cancel_dump_traceback_later()
    print("Page Map, repeated heading, jump history and matched scrolling passed. Zero external requests.")


if __name__ == "__main__":
    main()
