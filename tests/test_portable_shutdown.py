"""Release the portable Qt owner before the bootstrap tries to remove its runtime."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import Mock, call, patch

from PyQt6.QtCore import QEvent

import main


class PortableShutdown(unittest.TestCase):
    def setUp(self):
        self.qt = Mock()
        self.app = Mock()
        self.qt.instance.return_value = self.app
        self.window = Mock()
        self.sip = Mock()
        self.sip.isdeleted.return_value = False
        self.events = Mock()
        self.events.attach_mock(self.window.deleteLater, "window")
        self.events.attach_mock(self.qt.sendPostedEvents, "flush")
        self.events.attach_mock(self.sip.delete, "app")

    def finish(self, *, platform="win32", frozen=True, root="Temp/_MEI123"):
        with (
            patch.object(main, "QCoreApplication", self.qt),
            patch("PyQt6.sip", self.sip),
            patch.object(sys, "platform", platform),
            patch.object(sys, "frozen", frozen, create=True),
            patch.object(sys, "_MEIPASS", root, create=True),
        ):
            main._finish_portable(self.app, self.window)

    def test_leave_source_and_other_platforms_alone(self):
        self.finish(frozen=False)
        self.finish(platform="linux")
        self.qt.instance.assert_not_called()
        self.assertFalse(self.events.mock_calls)

    def test_leave_installed_and_unknown_layouts_alone(self):
        self.finish(root="OctoBrowse/_internal")
        self.finish(root="")
        self.qt.instance.assert_not_called()
        self.assertFalse(self.events.mock_calls)

    def test_never_delete_a_different_application(self):
        self.qt.instance.return_value = Mock()
        self.finish()
        self.assertFalse(self.events.mock_calls)

    def test_flush_window_before_application(self):
        self.finish()
        self.assertEqual(self.events.mock_calls, [
            call.window(), call.flush(None, QEvent.Type.DeferredDelete), call.app(self.app),
        ])

    def test_temporary_storage_already_released(self):
        self.window = None
        self.finish()
        self.assertEqual(self.events.mock_calls, [call.app(self.app)])

    def test_window_already_released(self):
        self.sip.isdeleted.return_value = True
        self.finish()
        self.assertEqual(self.events.mock_calls, [call.app(self.app)])
