"""Exercise the railway backups through Saved Pages, Revision Map and Number Trails in a temporary window."""

from __future__ import annotations

import faulthandler
import hashlib
import io
import json
import secrets
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, QUrl
from PyQt6.QtWidgets import QApplication, QFileDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.revision_map import run  # noqa: E402
from examples.ridge_workspace import ALL, ENDS, create  # noqa: E402
from octobrowse.page_archive import read_backup, write_backup  # noqa: E402
from octobrowse.ridge_lesson import GLASS, GLASS_NOTICE, RIDGE, TEMPORARY, guides  # noqa: E402
from octobrowse.saved_pages import SavedPages  # noqa: E402
from tests.live_cortex_smoke import Offline  # noqa: E402
from tests.live_numbers_smoke import ready as numbers_ready  # noqa: E402
from tests.live_revision_smoke import ready, select  # noqa: E402
from tests.live_trails_smoke import actions, window  # noqa: E402
from tests.live_workflow_smoke import inspect_modal, js, load, wait_until  # noqa: E402


def exercise(browser, root: Path) -> dict:
    guard = Offline(browser)
    browser.profile.setUrlRequestInterceptor(guard)
    initial = actions(browser)
    findings = {}
    store = browser.saved_pages
    assert not store.snapshot()
    view = browser.add_tab(QUrl("about:blank"), "Ridge Line")
    wait_until(lambda: view.property("document_generation") and not view.property("loading"), "local test tab")
    load(view, "<title>Ridge Line</title><p>Practice</p><input value='Keep the draft'>", RIDGE)
    generation = view.property("document_generation")
    source_files = {p: p.read_bytes() for p in root.iterdir()}
    phrase = secrets.token_urlsafe(21)
    protected = root / "Locked.octopagesx"
    with SavedPages() as temporary:
        for page in guides():
            temporary.save(page.page, private=False, now=page.saved_at)
        write_backup(temporary, protected, password=phrase)
    assert read_backup(protected, password=phrase) == read_backup(root / ALL)
    source_files[protected] = protected.read_bytes()
    report = root / "Counts.html"
    with redirect_stdout(io.StringIO()):
        assert run(["--backup", str(root / ALL), "--row", "4", "--html", str(report)]) == 0

    def choose(dialog, file, missing):
        def unlock(prompt):
            prompt.password.setText(phrase)
            prompt.proceed.click()

        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(file), "")):
            if file == protected:
                inspect_modal(dialog.choose.click, "Unlock backup", unlock)
            else:
                dialog.choose.click()
        wait_until(lambda: not dialog.job, "inspect the selected archive", 30)
        assert dialog.plan and len(dialog.plan.sources) == 1
        assert dialog.plan.sources[0].missing == missing
        findings["missing_after"] = dialog.plan.sources[0].missing
        assert dialog.keep.isChecked()
        dialog.select("all")
        assert dialog.restore.isEnabled() == bool(missing)

    def apply(dialog, count):
        dialog.restore.click()
        wait_until(lambda: not dialog.job, "restore selected editions", 30)
        assert len(store.snapshot()) == count and dialog.undo.isVisible()

    def first(dialog):
        choose(dialog, root / ENDS, 2)
        apply(dialog, 2)

    def endpoints(dialog):
        assert not dialog.scope.fictional and dialog.scope.url.text() == RIDGE
        dialog.scope.run.click()
        ready(dialog)
        assert len(dialog.data.versions) == 2
        select(dialog, "returned")
        assert not dialog.index.model.ids and not dialog.report.isEnabled()
        assert not dialog.data.select("all", TEMPORARY)
        select(dialog, "order")
        assert len(dialog.index.model.ids) == 2

    inspect_modal(browser.open_page_backups, "Saved Pages Backup", first, timeout=40)
    original = store.snapshot()
    inspect_modal(browser.open_revision_map, "Revision Map", endpoints, timeout=30)
    assert store.snapshot() == original

    def expand(dialog):
        choose(dialog, root / ALL, 4)
        assert dialog.keep.isVisible()
        apply(dialog, 6)
        restored = [(item.page, item.saved_at) for item in store.snapshot()]
        findings["added"] = len(restored) - len(original)
        assert restored == [(item.page, item.saved_at) for item in guides()]
        dialog.undo.click()
        wait_until(lambda: not dialog.job, "undo the four additions", 30)
        assert store.snapshot() == original
        findings["undone"] = len(restored) - len(store.snapshot())
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(protected), "")):
            inspect_modal(dialog.choose.click, "Unlock backup", lambda prompt: prompt.reject())
        assert store.snapshot() == original and not dialog.job
        choose(dialog, protected, 4)
        apply(dialog, 6)
        assert [(item.page, item.saved_at) for item in store.snapshot()] == restored
        choose(dialog, root / ALL, 0)

    def counts(dialog):
        assert not dialog.identify.isChecked() and GLASS not in dialog.preview.toPlainText()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(report), "")):
            dialog.compare()
            assert dialog.status.text().startswith("Exact document match"), dialog.status.text()
            dialog.identify.click()
            assert GLASS in dialog.preview.toPlainText()
            dialog.compare()
            assert dialog.status.text().startswith("Different file."), dialog.status.text()

    def compare(dialog):
        assert dialog.part.patterns == (1, 1, 2, 2, 3, 3)
        assert dialog.first.text.toPlainText() == GLASS
        assert dialog.second.text.toPlainText() == GLASS_NOTICE
        dialog.second.visit.click()

    def inspect(dialog):
        assert not dialog.scope.fictional
        dialog.scope.run.click()
        ready(dialog)
        select(dialog, "returned")
        assert dialog.detail.strip.counts == (1, 1, 0, 0, 1, 1)
        findings["counts"] = dialog.detail.strip.counts
        assert len(dialog.data.select("between", TEMPORARY)) == 1
        inspect_modal(dialog.report.click, "Revision Map report", counts)
        inspect_modal(dialog.compare.click, "Compare section", compare)
        assert GLASS_NOTICE in dialog.detail.quote.toPlainText()
        assert dialog.detail.page == final[2]

    def numbers(dialog):
        dialog.search.field.setEditText("Journey time")
        dialog.search.limit.setText("16 min")
        dialog.search.trace.click()
        numbers_ready(dialog)
        result = dialog.results
        assert result.data.copies == 6 and result.detail.page.page.url == RIDGE
        assert result.indices("change") == result.indices("crossing") == (4,) and not result.indices("gap")
        findings["crossing_version"] = result.indices("crossing")[0] + 1

    inspect_modal(browser.open_page_backups, "Saved Pages Backup", expand, timeout=60)
    final = store.snapshot()
    assert store.latest(RIDGE) == original[-1]
    inspect_modal(browser.open_revision_map, "Revision Map", inspect, timeout=45)
    inspect_modal(browser.open_number_trails, "Number Trails", numbers, timeout=30)
    assert store.snapshot() == final and all(p.read_bytes() == expected for p, expected in source_files.items())
    assert browser.current_browser() is view and view.property("document_generation") == generation
    findings["draft_preserved"] = js(view, "document.querySelector('input').value") == "Keep the draft"
    assert findings["draft_preserved"]
    assert not (guard.external or browser.archive_workers or browser.notes or browser.workspaces)
    assert actions(browser) == initial
    browser.profile.setUrlRequestInterceptor(None)
    return findings | dict(first=len(original), protected=len(final), preserved_inputs=len(source_files),
                           other_requests=guard.external, report_sha256=hashlib.sha256(report.read_bytes()).hexdigest())


def main():
    if not __debug__:
        raise SystemExit("Run without optimization.")
    faulthandler.dump_traceback_later(180, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-restore-", ignore_cleanup_errors=True) as folder:
        root = Path(folder).resolve()
        practice = root / "Six guides 六"
        create(practice)
        with window(root / "profile") as browser:
            result = exercise(browser, practice)
    faulthandler.cancel_dump_traceback_later()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
