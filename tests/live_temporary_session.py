"""Try a real two-file transfer in an empty temporary session and verify its whole lifetime."""

from __future__ import annotations

import faulthandler
import hashlib
import os
import secrets
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main as app
from octobrowse.trail_transfer import write_pair
from octobrowse_ui.temporary import TemporarySession
from tests.live_cortex_smoke import Offline
from tests.live_trails_smoke import ready, receive, snap
from tests.live_workflow_smoke import inspect_modal, wait_until
from tests.test_trail_transfer import selected


def drive(session: TemporarySession, folder: Path, password: str) -> None:
    window = session.browser
    assert isinstance(window.store, app.IsolatedSettingsStore)
    assert not (window.settings.openai_api_key or window.settings.news_api_key or window.settings.weather_api_key)
    assert session.badge.isVisible() and "Temporary session" in window.windowTitle()
    start = session.panel
    assert start and start.isVisible() and start.counts == (0, 0, 0, 0)
    snap(start, "temporary")
    receive(window, folder, password, trigger=start.transfer.click)
    assert session.panel is None
    session.badge.click()
    assert session.panel.counts[:2] == (6, 2)

    def read(d):
        ready(d)
        assert not d.example and "5 of 6 quotes" in d.summary.text()

    inspect_modal(session.panel.trails.click, "Evidence Trails", read)
    assert session.panel is None
    assert not window.close() and window.isVisible() and session.panel and session.panel.closing
    assert session.panel.counts[:2] == (6, 2)
    snap(session.panel, "before-closing")
    QTest.keyClick(session.panel.keep, Qt.Key.Key_Escape)
    assert window.isVisible() and not session.ending and not session.panel
    assert len(window.notes) == 6 and window.saved_pages.usage().copies == 2
    assert not window.close()
    session.panel.end.click()
    assert session.ending


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions for browser verification.")
    faulthandler.dump_traceback_later(130, exit=True)
    profiles, errors, passed = [], [], []
    password = secrets.token_hex(20)

    def install(browser):
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        session = TemporarySession(browser)
        profiles.append(browser.store.directory)
        guard = Offline(browser)
        browser.profile.setUrlRequestInterceptor(guard)

        def run():
            try:
                wait_until(lambda: session.panel and not browser.current_browser().property("loading"), "welcome")
                drive(session, folder, password)
                assert not guard.external
                passed.append(True)
            except BaseException as error:
                errors.append(error)
                session.ending = True
                if widget := QApplication.activeModalWidget():
                    widget.reject()
                browser.close()

        QTimer.singleShot(100, run)
        return session

    with tempfile.TemporaryDirectory(prefix="review-") as root:
        folder = write_pair(selected(), Path(root), password)

        def exports():
            return {p.name: hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()}

        before = exports()
        keys = dict.fromkeys(("OPENAI_API_KEY", "OPENWEATHER_API_KEY", "NEWS_API_KEY"), "unused_test_key")
        with (
            patch.dict(os.environ, keys),
            patch.object(sys, "argv", ["OctoBrowse", "--temporary"]),
            patch.object(app.SettingsStore, "__init__", side_effect=AssertionError("regular store opened")),
            patch.object(app.CredentialStore, "get", side_effect=AssertionError("vault access")),
            patch.object(app.CredentialStore, "set", side_effect=AssertionError("vault change")),
            patch("octobrowse_ui.temporary.TemporarySession", side_effect=install),
            patch("octobrowse_ui.temporary.cleanup_warning") as warned,
        ):
            status = app.main()
        if errors:
            raise errors[0]
        assert not status and not warned.called and passed == [True]
        assert len(profiles) == 1 and not profiles[0].exists()
        assert len(before) == 2 and exports() == before
    faulthandler.cancel_dump_traceback_later()
    print("Temporary transfer, trails, canceled close and final cleanup passed. Both protected files stayed identical.")
    print("No standard settings, vault reads, inherited API keys or external page requests.")


if __name__ == "__main__":
    main()
