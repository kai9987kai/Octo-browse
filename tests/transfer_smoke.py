"""Transfer both protected archives through the UI and reopen the destination.

Use --recipient-python to test a second trusted Python/Qt installation.
Only the platform file pickers and password prompts are replaced. Each
launch uses a fresh process and a profile below one temporary directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import secrets
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SECOND = "岸辺 · Rivage 🌊"


def snapshot(browser) -> dict:
    from octobrowse.board_review import citations, review

    boards = browser.settings.boards
    assert len(boards.boards) == 2 and boards.current.name == SECOND
    first, shared = boards.boards
    assert len(first.cards) == len(browser.notes) == 4
    assert len(shared.cards) == 1 and shared.cards[0].note_id == first.cards[0].note_id
    findings = list(review(citations(first, browser.notes), browser.saved_pages))
    assert sum(row.category == "present" for row in findings) == 3
    assert [row.item.title for row in findings if row.lost_match] == ["Repeat the survey"]
    copies = [(v.saved_at, asdict(v.page)) for v in browser.saved_pages.snapshot()]
    assert len(copies) == 4
    records = [browser.notes, boards.to_dict(), copies]
    return {
        "boards": 2, "card_links": 5, "notes": 4, "versions": 4, "present": 3, "lost": 1,
        "content_sha256": hashlib.sha256(json.dumps(records, sort_keys=True).encode("ascii")).hexdigest(),
    }


def transfer(browser, root: Path, password: str, *, exporting: bool, pages_first: bool) -> None:
    from PyQt6.QtWidgets import QFileDialog

    from octobrowse_ui.backups import BackupPasswordDialog
    from tests.live_workflow_smoke import inspect_modal, wait_until

    def handle(dialog, *, pages: bool, path: Path) -> None:
        if exporting and pages:
            dialog.protect.setChecked(True)
        picker = "getSaveFileName" if exporting else "getOpenFileName"
        with patch.object(QFileDialog, picker, return_value=(str(path), "")), \
                patch.object(BackupPasswordDialog, "ask", return_value=password):
            (dialog.save if exporting else dialog.choose).click()
            wait_until(lambda: not dialog.job, "archive operation", seconds=60)
        if exporting:
            assert "verified 4" in dialog.status.text(), dialog.status.text()
            assert path.is_file() and b"journal.example.test" not in path.read_bytes()
        else:
            assert dialog.plan is not None, dialog.status.text()
            if pages:
                dialog.select("all")
            assert dialog.restore.isEnabled()
            dialog.restore.click()
            wait_until(lambda: not dialog.job, "restore", seconds=60)
            assert dialog.undo.isVisible(), dialog.status.text()
        dialog.accept()

    for pages in (pages_first, not pages_first):
        if pages:
            title, opener, path = "Saved Pages Backup", browser.open_page_backups, root / "潮.octopagesx"
        else:
            title, opener, path = "Research Backup", browser.open_research_backup, root / "研究.octoresearch"
        inspect_modal(opener, title, lambda d, p=pages, f=path: handle(d, pages=p, path=f), timeout=130)
        assert not browser.archive_workers


def launch(root: Path, password: str, phase: str, pages_first: bool) -> dict:
    sys.path.insert(0, str(ROOT))
    from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt, qVersion
    from PyQt6.QtWidgets import QApplication

    from main import IsolatedSettingsStore, OctoBrowse
    from octobrowse_ui.demo import start
    from tests.live_workflow_smoke import wait_until

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["octobrowse-transfer-check"])
    app.setQuitOnLastWindowClosed(False)
    source = phase == "export"
    profile = root / ("source" if source else "destination")
    if phase != "reopen":
        profile.mkdir()
    browser = OctoBrowse(settings_store=IsolatedSettingsStore(profile))
    try:
        for folder in (browser.profile.persistentStoragePath(), browser.profile.cachePath()):
            assert Path(folder).resolve().is_relative_to(profile)
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        browser.show()
        if phase != "reopen":
            assert not browser.notes and not browser.saved_pages.usage().copies
            if source:
                start(browser)
                panel = browser.board_panel
                wait_until(lambda: "3 of 3" in panel.message.text() and panel.visible_marks.isEnabled(),
                           "both source tabs and their highlight controls", seconds=30)
                assert panel.visible_marks.isChecked()
                panel.visible_marks.click()
                assert not browser.store.load()[0].board_highlights
                boards = browser.settings.boards.create(SECOND)
                extra = boards.current.add([boards.boards[0].cards[0].note_id])
                browser.settings.boards = boards.update(extra)
                assert browser.save_settings()
            transfer(browser, root, password, exporting=source, pages_first=pages_first)
        assert browser.settings.board_highlights == (not source)
        assert password not in browser.store.path.read_text(encoding="utf-8")
        assert browser.tabs.count() == (3 if source else 1)
        return {"python": platform.python_version(), "qt": qVersion(), "data": snapshot(browser)}
    finally:
        browser.close()
        browser.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def verify(recipient: str, pages_first: bool) -> dict:
    password = secrets.token_urlsafe(24)
    results = {}
    with tempfile.TemporaryDirectory(prefix="octo-transfer-") as temp:
        for phase in ("export", "import", "reopen"):
            python = sys.executable if phase == "export" else recipient
            child = subprocess.run(
                [python, "-I", "-B", str(Path(__file__).resolve()), "--child"],
                input=json.dumps([str(Path(temp).resolve()), password, phase, pages_first]).encode("ascii"),
                cwd=ROOT, stdout=subprocess.PIPE, check=True, timeout=220,
            )
            results[phase] = json.loads(child.stdout.splitlines()[-1])
    data = results["export"]["data"]
    for outcome in results.values():
        assert outcome.pop("data") == data
    assert results["import"] == results["reopen"]
    return {"pages_first": pages_first, "runtimes": results, "verified_after_reopen": data}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipient-python", default=sys.executable)
    parser.add_argument("--pages-first", action="store_true")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        folder, secret, action, order = json.load(sys.stdin)
        workspace = Path(folder).resolve(strict=True)
        if (workspace.parent != Path(tempfile.gettempdir()).resolve() or not workspace.name.startswith("octo-transfer-")
                or action not in ("export", "import", "reopen")):
            raise ValueError("Expected an isolated transfer workspace.")
        print(json.dumps(launch(workspace, secret, action, order)))
    else:
        print(json.dumps(verify(args.recipient_python, args.pages_first), indent=2))
