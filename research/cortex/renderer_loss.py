"""Windows-only recovery check using a new, disposable QtWebEngine instance.

This intentionally stops only the direct renderer child created here for
one synthetic page. It accepts no process, browser or profile selection.
Requires the desktop dependencies and the optional psutil research dependency.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path


def exercise(*, review: bool = False) -> dict:
    if sys.platform != "win32" or sys.flags.optimize:
        raise RuntimeError("Use a Windows test interpreter with assertions enabled.")
    import psutil
    from PyQt6.QtCore import QCoreApplication, QEvent, QLibraryInfo, QStandardPaths, qVersion
    from PyQt6.QtWebEngineCore import QWebEnginePage
    from PyQt6.QtWidgets import QApplication

    from octobrowse.cortex.storage import NAME
    from octobrowse.cortex.tutorial import QUESTION, REPORT_A, REPORT_B
    from tests.live_cortex_lifecycle import URL, article, window
    from tests.live_cortex_smoke import wait_result
    from tests.live_workflow_smoke import load, wait_until

    if QApplication.instance() is not None or os.environ.get("QTWEBENGINEPROCESS_PATH"):
        raise RuntimeError("Start with a fresh test process using the standard Qt installation.")
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["cortex-renderer-check"])
    app.setQuitOnLastWindowClosed(False)
    parent = psutil.Process()
    qt = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.LibraryExecutablesPath))
    expected = (qt / "QtWebEngineProcess.exe").resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="octo-recovery-", ignore_cleanup_errors=True) as temp:
        root = Path(temp).resolve()
        browser = window(root)
        try:
            storage = Path(browser.profile.persistentStoragePath()).resolve(strict=True)
            if not storage.is_relative_to(root):
                raise RuntimeError("Expected the temporary test profile.")
            browser.open_cortex()
            lab = browser._cortex_dock
            lab.enable()
            view = article(browser, REPORT_A.replace("\n\n", "</p><p>"))
            lab.explore.query.setText(QUESTION + " || Who counted nesting pairs at sunrise?" if review else QUESTION)
            lab.search()
            original = wait_result(lab)
            assert len(original.ranked) == 3
            old = original.ranked[0].part
            panel = lab.inspection
            if review:
                lab.explore.check_parts.click()
                panel.two.run.click()
                wait_until(lambda: panel.two.plan and panel.go.isEnabled(), "confirmed questions")
                panel.go.click()
                assert len(panel.trail.visited) == 1 and panel.two.parts.toPlainText()
                lab.tabs.setCurrentWidget(lab.explore)
            lab.explore.pair.click()
            lab.compare.manual.items.setCurrentRow(0)
            assert lab.compare.manual.a and lab.compare.manual.b
            lab.compare.entry.setText("Review this tally.")
            lab.compare.add_note.click()
            lab.tabs.setCurrentWidget(lab.forge)
            lab.forge.start.click()
            wait_until(lambda: lab.forge.preview, "bound reading copy")
            assert lab.compare.notes and lab.forge.after.toPlainText()
            dialog = None
            if review:
                lab.tabs.setCurrentWidget(lab.explore)
                lab.explore.rankings.click()
                dialog = lab.rankings
                assert dialog
                wait_until(lambda: dialog.positions and not dialog.pending, "comparison of live positions")
                assert dialog.quote.toPlainText() and dialog.table.rowCount() == 3
                assert lab.forge.preview and panel.two.plan and panel.trail.visited and lab.compare.notes
            pid = view.page().renderProcessPid()
            targets = [child for child in parent.children(recursive=False) if child.pid == pid]
            if len(targets) != 1:
                raise RuntimeError("No dedicated child for this test page.")
            child = targets[0]
            if (child.ppid() != os.getpid() or not child.is_running()
                    or not expected.samefile(child.exe()) or "--type=renderer" not in child.cmdline()
                    or child.create_time() < parent.create_time() or view.url().toString() != URL
                    or view.page().profile() != browser.profile or view.page().renderProcessPid() != child.pid):
                raise RuntimeError("Child identity or test fixture changed.")
            exits = []
            view.renderProcessTerminated.connect(lambda status, code: exits.append(status))
            # Use the browser's existing repeat-failure path so it never reloads the synthetic HTTPS address.
            view.setProperty("last_crash", time.time())
            child.terminate()
            wait_until(lambda: bool(exits) and lab.result is None and not lab.selection.documents,
                       "renderer exit and citation invalidation", seconds=30)
            assert exits[0] != QWebEnginePage.RenderProcessTerminationStatus.NormalTerminationStatus
            assert not lab.forge.preview and not lab.forge.after.toPlainText()
            assert not lab.compare.notes and not lab.compare.manual.choices and not lab.captures.links
            assert not lab.learning.receipt and not lab.explore.hits.count() and not (root / NAME).exists()
            invalidated = ["citations", "manual pair", "comments", "preview", "live binding"]
            if review:
                assert dialog and not lab.rankings
                assert not dialog.positions and not dialog.pending and not dialog.indices
                assert not panel.trail.visited and not panel.two.plan and not panel.two.pending
                assert not panel.quote.toPlainText() and not panel.two.parts.toPlainText()
                invalidated.extend(["ranking comparison", "two-question plan", "inspection trail"])
            load(view, "<title>Daily survey</title><article><p>" + REPORT_B + "</p></article>", URL)
            assert not lab.selection.documents and not lab.result and not lab.forge.preview
            lab.capture()
            wait_until(lambda: bool(lab.selection.documents), "explicit recapture")
            if review:
                lab.explore.query.setText(QUESTION)
            lab.search()
            current = wait_result(lab)
            assert current.ranked[0].part.source.generation != old.source.generation
            assert not lab.selection.resolves(old) and all(lab.selection.resolves(row.part) for row in current.ranked)
            assert "37 nests" in current.ranked[0].part.quote and not lab.forge.preview
            if review:
                assert not lab.rankings and not panel.trail.visited and not panel.two.plan
            assert not browser.guard.external and not (root / NAME).exists()
            return {
                "python": platform.python_version(), "qt": qVersion(), "qpa": app.platformName(),
                "owned_direct_renderer": True, "exit": exits[0].name, "automatic_retry": "repeat-failure guard",
                "invalidated": invalidated,
                "same_url_new_generation": True, "recapture": "explicit", "stale_resolves": False,
                "external_requests": browser.guard.external, "preference_files": 0,
            }
        finally:
            browser.close()
            wait_until(lambda: not browser.isVisible(), "test window close")
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", action="store_true", help="Keep a ranking comparison and inspection in progress.")
    parser.add_argument("--output", type=Path, required=True, help="A new file to receive the check results.")
    options = parser.parse_args()
    if options.output.exists() or not options.output.parent.is_dir():
        parser.error("Use a new output file in an existing folder.")
    results = exercise(review=options.review)
    with options.output.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(json.dumps(results, indent=2) + "\n")
    print("The Lab cleared stale data on renderer loss and required an explicit recapture.")
