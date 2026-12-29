"""Check that existing board highlights and Cortex observe the same edit independently."""

from __future__ import annotations

import faulthandler
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import IsolatedSettingsStore, OctoBrowse
from tests.live_39_smoke import tab
from tests.live_40_smoke import FIXTURE, SELECTION, marks, selected
from tests.live_cortex_smoke import Offline, wait_result
from tests.live_workflow_smoke import js, wait_until


def exercise(browser):
    offline = Offline(browser)
    browser.profile.setUrlRequestInterceptor(offline)
    browser.toggle_boards()
    panel = browser.board_panel
    view = tab(browser, "live", FIXTURE)
    assert selected(view, "#target") == SELECTION
    browser.highlight_to_board()
    wait_until(lambda: panel.marks.watch.isActive() and marks(view), "first mark")
    note_id = panel.selected_id
    for mode in ("off", "active", "closed"):
        if mode == "off":
            assert "_cortex_dock" not in vars(browser)
        elif mode == "active":
            browser.open_cortex()
            lab = browser._cortex_dock
            lab.enable()
            lab.capture()
            wait_until(lambda dock=lab: dock.selection.documents, "selected article")
            lab.explore.query.setText("counts in May")
            lab.search()
            wait_result(lab)
            lab.tabs.setCurrentWidget(lab.forge)
            lab.forge.start.click()
            wait_until(lambda dock=lab: dock.forge.preview is not None, "read-only preview")
        else:
            lab.close()
            assert not lab.enabled

        assert selected(view, "#target") == SELECTION
        browser.set_status("Checking duplicate")
        serial = panel.marks.serial
        browser.highlight_to_board()
        wait_until(lambda: "Already highlighted" in browser.status_state.text(), "duplicate capture")
        assert panel.marks.serial == serial and not panel.marks.timer.isActive()
        assert panel.selected_id == note_id and len(panel.board.cards) == 1
        assert marks(view) == [[SELECTION, "target", False]]
        js(view, "document.getElementById('change').textContent='Live update'")
        wait_until(lambda: "Page changed" in panel.message.text(), "watch retained on duplicate")
        assert not marks(view)
        if mode == "active":
            wait_until(lambda dock=lab: not dock.selection.documents, "Lab observation")
            assert not lab.forge.preview and not lab.result
        js(view, "document.getElementById('change').textContent='No changes yet.'")
        panel.refresh_marks.click()
        wait_until(lambda: panel.marks.watch.isActive() and marks(view), "explicit refresh")
        print("Cortex", mode, "· duplicate kept the watch, edit invalidated marks, refresh restored them.")
    assert not offline.external
    assert len(browser.notes) == 1 and browser.notes[0]["quote"] == SELECTION


def main() -> None:
    faulthandler.dump_traceback_later(110, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-board-watch-", ignore_cleanup_errors=True) as tmp:
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(Path(tmp)))
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        browser.show()
        try:
            exercise(browser)
        finally:
            browser.close()
            wait_until(lambda: not browser.isVisible(), "close")
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
