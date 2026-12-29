"""Boundary checks for imported text, operation handoff and the disposable lesson."""

from __future__ import annotations

import os
import tempfile
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt

from octobrowse import trail_transfer as transfer
from octobrowse.trail_lesson import lesson
from octobrowse_ui.trail_demo import DemoProbe, start
from octobrowse_ui.trail_exchange import ExchangeDialog
from octobrowse_ui.trail_tools import TrailWindow, standard
from tests.test_trail_transfer import copies
from tests.test_trail_view import Frame, ready, wait


class Boundaries(Frame):
    def test_no_rich_tooltip_even_with_imported_markup(self):
        payload = '<img src="file:///unreadable"><b>Ticket & text</b>'
        self.w.notes = list(deepcopy(self.lib.notes))
        for record in self.w.notes:
            record["title"] = payload
        pages = tuple(replace(p, page=replace(p.page, title=payload)) for p in self.pages)
        self.w.settings.boards = self.lib.boards
        copies(self.w.saved_pages, pages)
        d = self.dialog()
        for rows in (d.cards.rows, d.versions.rows):
            role = Qt.ItemDataRole
            self.assertIn(payload, rows.index(0).data(role.DisplayRole))
            self.assertNotIn("<img", rows.index(0).data(role.ToolTipRole))
            self.assertIn("&lt;img", rows.index(0).data(role.ToolTipRole))
        exchange = ExchangeDialog(self.w)
        exchange.display(d.data)
        for view in (exchange.selection.notes, exchange.selection.pages):
            self.assertIn(payload, view.item(0).text())
            self.assertNotIn("<img", view.item(0).toolTip())
        self.assertIn(payload, exchange.selection.record.toPlainText())
        exchange.close()
        d.close()

    def test_cancel_between_result_and_delivery_does_not_open_next_dialog(self):
        d = TrailWindow(self.w, "Read only")
        d.show()
        callback = Mock()
        d.work("reading", lambda check: 42, callback)
        self.assertTrue(d.job.wait(5000))
        d.close_button.click()  # Finished on worker thread. Delivery is still queued.
        wait(lambda: d.job is None)
        callback.assert_not_called()
        self.assertIn("Cancelled", d.status.text())
        self.assertTrue(d.isVisible())
        d.close()

    def test_finished_export_is_reported_even_when_cancel_arrives_too_late(self):
        d = ExchangeDialog(self.w, example=True)
        d.show()
        d.work("writing", lambda check: self.root, d.written, publishes_files=True)
        self.assertTrue(d.job.wait(5000))
        d.reject()
        wait(lambda: not d.job)
        self.assertEqual(d.saved, self.root)
        self.assertIn("verified", d.status.text())
        d.close()

    def test_profile_disappearing_does_not_reveal_a_pending_result(self):
        d = TrailWindow(self.w, "Test")
        d.show()
        self.w.current_browser().page.side_effect = RuntimeError("view closed")
        self.assertFalse(standard(self.w))
        self.assertFalse(d.guard())
        self.assertFalse(d.isVisible())

    def test_probe_uses_the_real_empty_temporary_window_and_controls(self):
        self.w.store.isolated = True
        self.w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        start(self.w)
        probe = DemoProbe(self.w)
        wait(lambda: not probe.timer.isActive())
        self.assertTrue(probe.passed)
        self.assertFalse(self.w.notes)
        self.assertFalse(self.w.saved_pages.usage().copies)

    def test_probe_fails_on_modified_lesson_or_broken_widget(self):
        self.w.store.isolated = True
        start(self.w)
        d = self.w._trails_demo
        ready(d)
        probe = DemoProbe(self.w)
        probe.timer.stop()
        d.quote.setPlainText("Wrong quote")
        self.assertIs(probe.step(), False)
        with patch.object(probe, "step", side_effect=RuntimeError):
            probe.check()
        self.assertFalse(probe.passed)
        self.assertFalse(d.isVisible())

    def test_no_notes_or_local_copies_added_when_opening_a_file_view(self):
        incoming = transfer.Pair(*lesson())
        d = ExchangeDialog(self.w, incoming=incoming)
        d.show()
        wait(lambda: d.selection.data is not None)
        d.selection.choose_latest()
        self.assertEqual(len(d.selection.pair().pages), len(d.selection.focus().sources))
        d.selection.none.click()
        self.assertFalse(d.transfer.isEnabled())
        self.assertEqual(d.selection.pages.count(), 0)
        d.selection.all_cards.click()
        self.assertFalse(d.transfer.isEnabled())
        d.selection.match.click()
        wait(lambda: d.job is None)
        self.assertTrue(d.transfer.isEnabled())
        self.assertEqual(len(d.selection.pair().pages), 2)
        d.close()
        self.assertFalse(self.w.notes)
        self.assertFalse(self.w.saved_pages.usage().copies)


class TransferPaths(unittest.TestCase):
    def test_hardlinked_files_are_rejected_before_reading_contents(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            a, b = root / transfer.NOTES, root / transfer.PAGES
            a.write_bytes(b"not an archive")
            os.link(a, b)
            with (patch.object(transfer.research_archive, "read_research") as read,
                  self.assertRaisesRegex(ValueError, "regular")):
                transfer.read_pair(a, b, "example only")
            read.assert_not_called()

    def test_reject_redirects_and_resolution_failure_as_input_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            file = root / transfer.NOTES
            file.write_bytes(b"")
            for result in (root / "other", RuntimeError("link loop")):
                with patch.object(Path, "resolve", side_effect=[result, result]):
                    with self.assertRaises(ValueError):
                        transfer._folder(root)
                    with self.assertRaises(ValueError):
                        transfer._file(file, (".octoresearch",))
