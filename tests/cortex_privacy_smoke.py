"""Run two browser processes against one disposable test directory. Scan only synthetic data."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CANARIES = ("cortexprivate738", "cortexfield429", "cortexprivatecookie783", "cortexsession593",
            "cortexsecret882", "cortexquestion624", "cortexarticle903", "cortexhidden3604", "cortexnote128",
            "cortexfilter406")
MARKS = tuple(value.encode(encoding) for value in CANARIES for encoding in ("ascii", "utf-16-le", "utf-16-be"))


def clean(data: bytes) -> bool:
    return all(value not in data.lower() for value in MARKS)


def inventory(directory: Path) -> dict[Path, tuple[int, int]]:
    # Path.rglob can silently skip directories on access errors.
    def fail(error: OSError) -> None:
        raise error

    files = {}
    for base, directories, names in os.walk(directory, onerror=fail):
        for name in directories + names:
            path = Path(base) / name
            assert path.resolve(strict=True).is_relative_to(directory.resolve(strict=True))
            assert not path.is_symlink()
        for name in names:
            path = Path(base) / name
            info = path.stat()
            files[path] = info.st_size, info.st_mtime_ns
    return files


def inspect_files(directory: Path) -> int:
    files = inventory(directory)
    assert files, "Expected the disposable profile to contain test files."
    for path in files:
        # Include SQLite and its journals, WebEngine stores, exports, settings and the numeric sidecar.
        with path.open("rb") as file:
            tail = b""
            for chunk in iter(lambda: file.read(262144), b""):
                if not clean(tail + chunk):
                    raise AssertionError(f"Marker found in disposable {path.suffix or 'profile'} file.")
                tail = chunk[-96:]
    if files != inventory(directory):
        raise FileNotFoundError("A temporary profile file changed during inspection.")
    return len(files)


def after_exit(directory: Path, timeout: float = 6.0) -> int:
    # Chromium helpers can briefly outlive the application on Windows. Retry
    # the entire scan, never ignore a locked file or retry a marker failure.
    deadline = time.monotonic() + timeout
    while True:
        try:
            return inspect_files(directory)
        except (PermissionError, FileNotFoundError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def scanner_controls() -> None:
    with tempfile.TemporaryDirectory(prefix="octo-scan-control-") as tmp:
        root = Path(tmp)
        probe = root / "probe.db"
        for marker in MARKS[-3:]:
            probe.write_bytes(b"_" * (262144 - 5) + marker)
            try:
                after_exit(root)
            except AssertionError as error:
                assert "Marker found" in str(error)
            else:
                raise AssertionError("The cross-chunk positive control escaped inspection.")
        probe.write_bytes(b"clean")
        with patch(__name__ + ".inventory", side_effect=[PermissionError(), FileNotFoundError(),
                                                       inventory(root), inventory(root)]) as check:
            assert after_exit(root) == 1 and check.call_count == 4
        with patch(__name__ + ".inventory", side_effect=PermissionError()):
            try:
                after_exit(root, timeout=0)
            except PermissionError:
                pass
            else:
                raise AssertionError("An unreadable file must fail the scan.")


def process(root: Path, restart: bool) -> None:
    from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt
    from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

    from main import IsolatedSettingsStore, OctoBrowse
    from octobrowse.cortex.storage import Store
    from octobrowse.page_archive import write_backup
    from octobrowse.readability import ReadablePage
    from tests.live_39_smoke import tab
    from tests.live_cortex_smoke import Offline, wait_result
    from tests.live_workflow_smoke import js, load, wait_until

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["Cortex privacy checks"])
    app.setQuitOnLastWindowClosed(False)
    profile = root / "profile"
    out = root / "exports"
    preferences = Store(profile)
    window = OctoBrowse(settings_store=IsolatedSettingsStore(profile))
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    window.move(-4000, -4000)
    blocked = [Offline(window), Offline(window)]
    window.profile.setUrlRequestInterceptor(blocked[0])
    private_profile = window.profile_for_tab(True)
    private_profile.setUrlRequestInterceptor(blocked[1])
    assert private_profile.isOffTheRecord()
    window.show()
    try:
        wait_until(lambda: window.security_badge.text() == "Octo", "temporary dashboard", seconds=30)
        assert "_cortex_dock" not in vars(window)
        assert not window.openai_api_key and not window.settings.weather_api_key and not window.settings.news_api_key
        assert preferences.path.exists() == restart
        window.open_cortex()
        lab = window._cortex_dock
        state = lab.learning
        assert not lab.enabled and not state.remember.isChecked() and not state.ledger.entries
        if restart:
            assert len(window.saved_pages.snapshot()) == 1 and preferences.read().state(0).count == 1
            lab.enable_button.click()
            assert not state.opt_in.isChecked() and not state.ledger.entries
            assert not lab.selection.documents and not lab.explore.query.text()
            assert not lab.inspection.two.parts.toPlainText() and not lab.inspection.two.plan
            state.remember.click()
            assert state.ledger.state(0).count == 1 and not state.opt_in.isChecked()
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                state.erase_all.click()
            assert not preferences.path.exists()
            assert write_backup(window.saved_pages, out / "after.octopages") == 1
            assert (out / "before.octopages").read_bytes() == (out / "after.octopages").read_bytes()
        else:
            url = "https://survey.example.test/survey"
            window.saved_pages.save(ReadablePage("The station opened at dawn.", "Field record", url),
                                    private=False, now=122)
            assert write_backup(window.saved_pages, out / "before.octopages") == 1
            lab.enable_button.click()
            view = tab(window, "survey", f"""<title>Field record</title><main>
                <p>How many nests? The harbor survey counted 42 nests. {CANARIES[6]}</p>
                <form><label>{CANARIES[1]}</label><input value="{CANARIES[1]}"></form>
                <div role="  SEARCHBOX textbox">{CANARIES[1]}</div>
                <details><summary>{CANARIES[1]}</summary><p>{CANARIES[4]}</p></details>
                <p style="display:none">{CANARIES[4]}</p></main>""")
            lab.capture()
            wait_until(lambda: not lab.captures.pending, "bounded read")
            assert len(lab.selection.documents) == 1 and CANARIES[6] in lab.selection.documents[0].text
            assert all(mark not in lab.selection.documents[0].text for mark in (CANARIES[1], CANARIES[4]))
            lab.explore.query.setText(f"How many nests in the harbor survey? {CANARIES[5]}")
            lab.search()
            wait_result(lab)
            lab.tabs.setCurrentWidget(state)
            state.opt_in.click()
            state.remember.click()
            assert state.up.isEnabled()
            state.up.click()
            wait_until(lambda: preferences.path.exists(), "confirmed vote")
            expected = preferences.path.read_bytes()
            assert preferences.read().state(0).count == 1
            with patch.object(QFileDialog, "getExistingDirectory", return_value=str(out)):
                state.export.click()
            report = json.loads(next(out.glob("*.json")).read_bytes())
            assert report["votes"] == 1 and all(type(v) is int for v in report.values())
            load(view, f'<title>Gate</title><main>{CANARIES[4]}<input type="password"></main>', url)
            lab.capture()
            wait_until(lambda: not lab.captures.pending, "protected article")
            assert not lab.selection.documents
            lab.lesson()
            wait_result(lab)
            question = f"Who counted nesting pairs at dawn? Which newsletter lists a correction {CANARIES[5]}?"
            lab.explore.query.setText(question)
            lab.search()
            wait_result(lab)
            lab.explore.check_parts.click()
            review = lab.inspection.two
            assert lab.tabs.currentWidget() is lab.inspection and CANARIES[5] in review.parts.toPlainText()
            assert not review.plan and not review.pending
            review.run.click()
            wait_until(lambda: review.plan is not None, "explicit two-question review")
            assert not review.pending and not lab.inspection.trail.visited
            lab.tabs.setCurrentWidget(lab.compare)
            lab.compare.entry.setText(CANARIES[8])
            lab.compare.add_note.click()
            assert lab.compare.notes
            lab.tabs.setCurrentWidget(lab.explore)
            lab.explore.pair.click()
            manual = lab.compare.manual
            manual.items.setCurrentRow(0)
            assert manual.choices and manual.a and manual.b
            manual.filter.setText(CANARIES[9])
            assert review.plan and CANARIES[5] in review.parts.toPlainText()
            lab.tabs.setCurrentWidget(lab.explore)
            lab.explore.rankings.click()
            ranks = lab.rankings
            assert ranks
            wait_until(lambda: not ranks.pending, "private switch with comparison open")
            assert CANARIES[5] in ranks.question.text() and ranks.quote.toPlainText()
            private = tab(window, CANARIES[7], f"<title>{CANARIES[0]}</title><main>{CANARIES[0]}</main>", private=True)
            js(private, f"document.cookie='v={CANARIES[2]}'; sessionStorage.setItem('v','{CANARIES[3]}')")
            assert js(private, "sessionStorage.getItem('v')") == CANARIES[3]
            assert not lab.isVisible() and not lab.enabled and not state.receipt and not lab.compare.notes
            assert not lab.rankings and not ranks.positions and not ranks.indices and not ranks.pending
            assert review.plan is review.pending is None and not review.parts.toPlainText()
            assert not lab.explore.query.text() and not lab.explore.query.isUndoAvailable()
            assert not manual.choices and not manual.a and not manual.b
            assert not manual.filter.text() and not manual.filter.isUndoAvailable()
            window.open_cortex()
            lab.lesson()
            lab.capture()
            state.up.click()
            assert not lab.selection.documents and not state.ledger.entries
            assert preferences.path.read_bytes() == expected
            window.rebuild_library_index()
            window.save_settings()
            assert not window.library_index.search(CANARIES[0])
            window.close_tab(window.tabs.indexOf(private))
            assert preferences.path.read_bytes() == expected
            # Normal tabs are restored at startup. Close the HTTPS fixture so
            # a second process cannot try to revisit it before the test guard attaches.
            assert [item["url"] for item in window.get_session_snapshot()["tabs"]] == [url]
            window.close_tab(window.tabs.indexOf(view))
            assert not window.get_session_snapshot()["tabs"]
        window.rebuild_library_index()
        window.save_settings()
        assert not any(window.library_index.search(term) for term in CANARIES)
        assert not any(g.external for g in blocked)
    finally:
        window.close()
        wait_until(lambda: not window.isVisible(), "clean exit")
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def main() -> None:
    if sys.flags.optimize:
        raise RuntimeError("Use a Python interpreter with assertions enabled.")
    scanner_controls()
    child = ("import sys; sys.path.insert(0,sys.argv[1]); "
             "from tests.cortex_privacy_smoke import Path,process; "
             "process(Path(sys.argv[2]),sys.argv[3]=='restart')")
    with tempfile.TemporaryDirectory(prefix="octo-privacy-") as tmp:
        root = Path(tmp)
        for name in ("profile", "exports"):
            (root / name).mkdir()
        for phase in ("seed", "restart"):
            result = subprocess.run(
                [sys.executable, "-I", "-B", "-X", "faulthandler", "-c", child, str(ROOT), tmp, phase],
                capture_output=True, timeout=110, env={**os.environ, "TEMP": tmp, "TMP": tmp, "TMPDIR": tmp},
            )
            assert clean(result.stdout + result.stderr), "A marker reached a child process log."
            if result.returncode:
                raise AssertionError(result.stderr[-1400:].decode("utf-8", "replace"))
            print(phase, after_exit(root), "files checked after exit. No canary in files or child output.")
    print("Private teardown, numeric-only votes, fresh-process restart and exact backup preservation passed.")


if __name__ == "__main__":
    main()
