"""Scope, explicit authority and sample isolation across the two research dialogs."""

from unittest.mock import patch

from octobrowse.trail_lesson import DEPARTURE, NIGHT
from octobrowse_ui.phrase_timeline import TimelineDialog, show_timeline
from octobrowse_ui.timeline_demo import start
from tests.test_phrase_ui import ready
from tests.test_trail_view import Frame, wait


class TimelineRoutes(Frame):
    def test_selected_quote_uses_the_real_edition_and_rejects_stale_id(self):
        self.fill()
        d = self.dialog()
        self.assertFalse(d.example)
        self.assertTrue(d.timeline.isEnabled())
        cursor = d.quote.textCursor()
        cursor.setPosition(DEPARTURE.index("23:40"))
        cursor.setPosition(cursor.position() + 5, cursor.MoveMode.KeepAnchor)
        d.quote.setTextCursor(cursor)
        with patch("octobrowse_ui.phrase_timeline.show_timeline", return_value=False) as show:
            d.timeline.click()
            expected = d.data.scan.pages[d.versions.position()]
            show.assert_called_once_with(self.w, expected, "23:40", example=False)
            self.w.saved_pages.delete(expected.id)
            d.timeline.click()
            show.assert_called_once()
        self.assertIn("Refresh", d.status.text())
        self.assertTrue(d.isVisible())

    def test_example_and_empty_card_do_not_consult_saved_pages(self):
        d = self.dialog(example=True)
        with patch.object(self.w.saved_pages, "get", side_effect=AssertionError), \
                patch("octobrowse_ui.phrase_timeline.show_timeline", return_value=False) as show:
            d.timeline.click()
            self.assertEqual(show.call_args.args[-1], DEPARTURE)
            self.assertTrue(show.call_args.kwargs["example"])
            d.cards.select(5)
            self.assertFalse(d.timeline.isEnabled())
            d.timeline.click()
            show.assert_called_once()

    def test_isolated_sample_route_and_multiline_whitespace_conversion(self):
        def inspect(d):
            self.assertFalse(d.search.scope.isEnabled())
            self.assertIsNone(d.search.scope.currentData())
            self.assertTrue(d.search.space.isChecked())
            self.assertEqual(d.search.first.text(), "last tram")
            return 0

        with patch.object(TimelineDialog, "exec", inspect):
            self.assertFalse(show_timeline(self.w, self.pages[0], "last\ntram", example=True))

    def test_sample_transfer_never_selects_the_current_users_notes(self):
        self.fill()
        self.w.notes[0]["body"] = "unrelated user edit"
        d = TimelineDialog(self.w)
        d.show()
        with patch("octobrowse_ui.trail_exchange.send_board") as export:
            d.transfer_example()
            export.assert_not_called()
            d.search.try_example.click()
            ready(d)
            self.assertTrue(d.transfer.isVisible())
            d.transfer.click()
            wait(lambda: not d.job)
            owner, data, example, pack = export.call_args.args
            self.assertIs(owner, self.w)
            self.assertTrue(example)
            self.assertEqual(len(pack.selected), 2)
            self.assertNotIn("unrelated user edit", str(data.notes))
            self.assertEqual(data.scan.pages[0].page.url, NIGHT)
            d.search.first.clear()
            self.assertFalse(d.transfer.isVisible())
            d.transfer_example()
            export.assert_called_once()
        self.w.save_settings.assert_not_called()

    def test_demo_requires_empty_temporary_profile(self):
        with self.assertRaises(ValueError):
            start(self.w)
        self.w.store.isolated = True
        self.w.workspaces = [{"id": "preexisting"}]
        with self.assertRaises(ValueError):
            start(self.w)
        self.w.workspaces.clear()
        start(self.w)
        wait(lambda: self.w._timeline_demo.results.right.page is not None)
        self.assertFalse(self.w.notes or self.w.saved_pages.snapshot())
        self.w._timeline_demo.reject()
