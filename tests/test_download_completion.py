"""Download lifetime and the offline snapshot checks run by the packaged app."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from PyQt6.QtWebEngineCore import QWebEngineDownloadRequest

from main import DOWNLOAD_PATH_ROLE, DOWNLOAD_PRIVATE_ROLE, OctoBrowse
from octobrowse.snapshots import write_snapshot_manifest
from octobrowse.version import __version__
from octobrowse_ui.verification import WorkflowProbe


class DownloadCompletionTests(unittest.TestCase):
    def test_terminal_state_releases_only_the_matching_request(self):
        states = QWebEngineDownloadRequest.DownloadState
        for state in (states.DownloadCompleted, states.DownloadCancelled, states.DownloadInterrupted):
            with self.subTest(state=state):
                request, peer = Mock(), Mock()
                request.state.return_value = state
                request.downloadFileName.return_value = "shared.mhtml"
                request.id.return_value = peer.id.return_value = 1
                item = Mock()
                item.data.side_effect = {DOWNLOAD_PATH_ROLE: "shared.mhtml", DOWNLOAD_PRIVATE_ROLE: True}.get
                sibling = {"file": "shared.mhtml", "request": peer}
                browser = Mock(downloads=[{"file": "shared.mhtml", "request": request}, sibling], downloads_history=[])
                OctoBrowse.update_download_state(browser, request, item)
                self.assertEqual(browser.downloads, [sibling])
                self.assertEqual(browser.downloads_history, [])
                request.deleteLater.assert_called_once_with()
                peer.deleteLater.assert_not_called()


class SnapshotProbeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "fixture.mhtml"
        self.path.write_bytes(b"From: <Saved by Blink>\r\nContent-Type: text/html\r\n")
        self.browser = SimpleNamespace(
            shutting_down=False, pending_snapshot_saves={}, snapshot_targets_in_progress=set(),
            snapshot_workers=[], downloads=[], downloads_history=[{"file": str(self.path), "status": "complete"}],
        )
        self.probe = SimpleNamespace(
            browser=self.browser, view=SimpleNamespace(property=lambda key: key == "load_ok"),
            archive=self.path, stage="offline snapshot", deadline=float("inf"), _finish=Mock(),
        )

    def write_manifest(self, *, private=False, url="https://runtime.example.test/local/other"):
        write_snapshot_manifest(
            self.path, source_url=url, private_capture=private, source_title="Second survey",
            octobrowse_version=__version__, chromium_version="test",
        )

    def test_waits_for_each_stage_before_accepting_the_archive(self):
        self.write_manifest()
        for name in ("pending_snapshot_saves", "snapshot_targets_in_progress", "snapshot_workers", "downloads"):
            with self.subTest(name=name):
                original = getattr(self.browser, name)
                setattr(self.browser, name, [object()])
                WorkflowProbe._advance(self.probe)
                self.probe._finish.assert_not_called()
                setattr(self.browser, name, original)
        WorkflowProbe._advance(self.probe)
        self.probe._finish.assert_called_once_with()

    def test_invalid_content_private_source_and_different_page_are_rejected(self):
        for case, metadata in (
            ("private", {"private": True}),
            ("wrong page", {"url": "https://other.example.test/"}),
            ("modified archive", {}),
        ):
            with self.subTest(case=case):
                self.write_manifest(**metadata)
                if case == "modified archive":
                    self.path.write_bytes(b"changed")
                WorkflowProbe._advance(self.probe)
                self.probe._finish.assert_called_once_with("The saved archive or its source did not verify.")
                self.probe._finish.reset_mock()

    def test_archive_needs_a_matching_completed_history_entry(self):
        self.write_manifest()
        self.browser.downloads_history = [
            {"file": str(self.path), "status": "failed"},
            {"file": "other.mhtml", "status": "complete"},
        ]
        WorkflowProbe._advance(self.probe)
        self.probe._finish.assert_called_once_with("The completed snapshot is missing from download history.")
