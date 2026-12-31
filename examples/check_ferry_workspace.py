"""Exercise the ferry workshop end to end using the actual dialogs and a disposable profile."""

from __future__ import annotations

import argparse
import faulthandler
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, Qt, QUrl
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.ferry_workspace import EARLY, FULL, LIST, REPORT, create  # noqa: E402
from octobrowse.ferry_lesson import FERRY, FIELD, PIER, SHUTTLE, notices  # noqa: E402
from tests.live_cortex_smoke import Offline  # noqa: E402
from tests.live_numbers_smoke import ready  # noqa: E402
from tests.live_trails_smoke import actions, window  # noqa: E402
from tests.live_workflow_smoke import inspect_modal, js, load, wait_until  # noqa: E402


def exercise(browser, folder: Path, shots: Path | None) -> None:
    guard = Offline(browser)
    original = actions(browser)
    store = browser.saved_pages
    assert not store.snapshot()
    browser.profile.setUrlRequestInterceptor(guard)
    view = browser.add_tab(QUrl("about:blank"), "Cedar Ferry")
    wait_until(lambda: view.property("document_generation") and not view.property("loading"), "blank tab")
    load(view, "<title>Cedar Ferry</title><p>Cedar Island</p><input value='Unsent draft'>", FERRY)
    generation = view.property("document_generation")

    def capture(widget, name: str) -> None:
        if shots:
            QTest.qWait(150)
            assert widget.grab().save(str(shots / (name + ".png")))

    def restore(dialog):
        def choose(name):
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(folder / name), "")):
                dialog.choose.click()
            wait_until(lambda: not dialog.job, "verify the fictional archive")
            assert dialog.plan and len(dialog.plan.sources) == 2
            dialog.select("all")

        def apply(count):
            assert dialog.restore.isEnabled()
            dialog.restore.click()
            wait_until(lambda: not dialog.job, "restore the checked copies")
            assert len(store.snapshot()) == count and dialog.undo.isVisible()

        choose(EARLY)
        apply(4)
        before = store.snapshot()
        choose(FULL)
        assert dialog.keep.isVisible() and dialog.keep.isChecked()
        apply(9)
        assert store.latest(FERRY) == before[-1]
        dialog.undo.click()
        wait_until(lambda: not dialog.job, "undo the five new copies")
        assert store.snapshot() == before
        choose(FULL)
        dialog.keep.click()
        apply(9)
        assert [(p.page, p.saved_at) for p in store.snapshot()] == [(p.page, p.saved_at) for p in notices()]
        dialog.accept()

    def paste(dialog):
        dialog.markdown.click()
        dialog.text.setPlainText((folder / LIST).read_text(encoding="utf-8"))
        dialog.collect()
        assert dialog.receipt.added == 3 and dialog.receipt.duplicates == 1

    def clean(dialog):
        assert dialog.list.count() == 1 and not dialog.apply.isEnabled()
        QTest.keyClick(dialog.list, Qt.Key.Key_Space)
        assert dialog.revision.removed == 1 and dialog.revision.grouped == 1
        capture(dialog, "tags")
        dialog.apply.click()

    def compare(dialog):
        assert not dialog.identify.isChecked()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(folder / REPORT), "")):
            dialog.compare()
        assert "Exact" in dialog.status.text(), dialog.status.text()

    def trace(dialog):
        assert dialog.search.selection() == (FERRY, SHUTTLE)
        dialog.search.field.setEditText(FIELD)
        dialog.search.trace.click()
        ready(dialog)
        result = dialog.results
        assert result.data.copies == 9 and result.detail.page.page.url == FERRY
        assert result.indices("change") == (2, 6) and result.indices("gap") == (3, 4)
        inspect_modal(dialog.report.click, "Number Trails report", compare)
        dialog.search.limit.setText("75 min")
        dialog.search.trace.click()
        ready(dialog)
        assert result.indices("crossing") == (2,)
        result.switch.click()
        assert result.table.rowCount() == 2

    def collect(dialog):
        dialog.tabs.click()
        assert dialog.basket.urls == (FERRY,)
        inspect_modal(dialog.paste.click, "Add addresses", paste)
        before = dialog.basket.urls
        assert before == (FERRY, SHUTTLE, FERRY + "?utm_source=paper", PIER)
        capture(dialog, "basket")
        inspect_modal(dialog.tags.click, "Review campaign tags", clean)
        assert dialog.basket.urls == (FERRY, SHUTTLE, PIER)
        dialog.list.undo.click()
        assert dialog.basket.urls == before
        dialog.list.redo.click()
        assert dialog.list.before.missing(dialog.basket) == (SHUTTLE, PIER)
        dialog.list.preset.setCurrentText("With saved copies")
        dialog.list.apply.click()
        assert dialog.basket.urls == (FERRY, SHUTTLE)
        inspect_modal(dialog.numbers.click, "Number Trails", trace, timeout=30)

    inspect_modal(browser.open_page_backups, "Saved Pages Backup", restore, timeout=40)
    inspect_modal(browser.open_link_basket, "Link Basket", collect, timeout=45)
    assert browser.current_browser() is view and view.property("document_generation") == generation
    assert js(view, "document.querySelector('input').value") == "Unsent draft"
    assert actions(browser) == original and not browser.workspaces and not browser.archive_workers
    assert not guard.external, guard.external
    browser.profile.setUrlRequestInterceptor(None)


def main() -> None:
    if not __debug__:
        raise ValueError("Run without Python optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="Save the fictional views in a new local directory.")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    faulthandler.dump_traceback_later(150, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-island-", ignore_cleanup_errors=True) as folder:
        root = Path(folder).resolve()
        create(root / "Ferry 旅")
        with window(root / "profile") as browser:
            exercise(browser, root / "Ferry 旅", args.screenshots)
    faulthandler.cancel_dump_traceback_later()
    print("Restored 4, added 5, undid 5, restored 9 total. Reviewed 4 links, grouped 1 and traced 2 sources.")
    print("Exact report match, one crossing, two gaps, draft retained and zero external requests.")


if __name__ == "__main__":
    main()
