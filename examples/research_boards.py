"""Try highlights and quote history in an isolated OctoBrowse window with local sample pages."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, QUrl, Qt
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import IsolatedSettingsStore, OctoBrowse
from octobrowse.version import __version__
from octobrowse_ui.demo import COUNT, LAGOON, start


def check(browser: OctoBrowse, view, folder: Path) -> None:
    from tests.live_workflow_smoke import inspect_modal, js, wait_until

    assert Path(browser.profile.persistentStoragePath()).resolve().is_relative_to(folder)
    assert Path(browser.profile.cachePath()).resolve().is_relative_to(folder)
    assert browser.store.directory == folder and not browser.openai_api_key
    panel = browser.board_panel
    wait_until(lambda: panel.isEnabled() and "3 of 3" in panel.message.text(), "both reports and highlights")
    assert js(view, "CSS.highlights.size") == 3
    assert panel.cards.count() == 4

    def inspect_history(dialog):
        wait_until(lambda: len(dialog.results) == 3, "three sample versions")
        assert [r.status for r in dialog.results] == ["exact", "normalized", "missing"]
        assert dialog.context.textCursor().selectedText() == COUNT
        dialog.reject()

    inspect_modal(panel.history.click, "Quote History", inspect_history)
    panel.cards.setCurrentRow(2)
    panel.source.click()
    wait_until(lambda: "1 quote marked" in panel.message.text(), "West lagoon highlight")
    assert browser.current_browser().url() == QUrl(LAGOON)
    panel.cards.setCurrentRow(0)
    panel.source.click()
    wait_until(lambda: "3 of 3" in panel.message.text(), "return to current page")
    assert browser.current_browser() is view
    print("Temporary profile, two reports, four cards, highlights, quote history and source switching passed.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Exercise the demo and exit.")
    args = parser.parse_args()
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("OctoBrowse research boards demo")
    app.setApplicationVersion(__version__)
    with tempfile.TemporaryDirectory(prefix="octobrowse-boards-demo-", ignore_cleanup_errors=True) as state:
        folder = Path(state).resolve()
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(folder))
        try:
            if args.check:
                browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
                browser.move(-4000, -4000)
            browser.resize(1320, 866)
            view = start(browser)
            browser.show()
            if args.check:
                check(browser, view, folder)
                return 0
            return app.exec()
        finally:
            if not browser.shutting_down:
                browser.close()
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    raise SystemExit(main())
