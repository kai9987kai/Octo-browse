"""Keyboard review, jumping to saved copies, conservative hints and private shutdown."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from octobrowse.trail_changes import changes
from octobrowse.trail_lesson import DEPARTURE, TICKETS
from octobrowse.trail_transfer import preview
from octobrowse_ui.chrome import colors, stylesheet
from octobrowse_ui.trail_exchange import ExchangeDialog, OpenDialog
from octobrowse_ui.trail_restore import ReviewDialog
from octobrowse_ui.trail_review import ChangeDialog, extract
from tests.test_trail_view import Frame, ready, wait
from tests.test_trails import scan


def loaded(dialog):
    wait(lambda: dialog.pairs and not dialog.job and dialog.left.show_version.isEnabled())


class ChangeReview(Frame):
    def review(self, row=0):
        scan = self.data.scan
        d = ChangeDialog(self.w, scan, changes(scan), row=row)
        d.show()
        loaded(d)
        return d

    def test_steps_back_and_forth_through_six_observations(self):
        d = self.review(None)
        self.assertFalse(d.previous.isEnabled())
        seen = []
        while True:
            loaded(d)
            pair = d.pairs[d.pair.currentIndex()]
            row = d.card.currentData()
            seen.append((pair.before, pair.after, row))
            self.assertIn(d.scan.tracks[row].item.quote, d.quote.toPlainText())
            self.assertEqual(d.address.text(), d.scan.tracks[row].item.url)
            self.assertFalse(d.retry.isVisible())
            if not d.following.isEnabled():
                break
            d.following.click()
        self.assertEqual(len(set(seen)), 6)
        self.assertEqual(len(seen), 6)
        self.assertEqual(d.quote.toPlainText(), TICKETS)
        for item in reversed(seen[:-1]):
            d.previous.click()
            loaded(d)
            pair = d.pairs[d.pair.currentIndex()]
            self.assertEqual((pair.before, pair.after, d.card.currentData()), item)
        QTest.keyClick(d.pair, Qt.Key.Key_Down)
        loaded(d)
        self.assertEqual(d.pair.currentIndex(), 1)
        d.close()

    def test_numerical_change_exact_offset_and_narrow_view(self):
        d = self.review()
        self.assertIn(DEPARTURE, d.left.excerpt.toPlainText())
        self.assertIn("23:15", d.right.excerpt.toPlainText())
        self.assertNotIn(DEPARTURE, d.right.excerpt.toPlainText())
        self.assertIn("different number", d.right.observation.text())
        self.assertIn("[16, 59)", d.left.observation.text())
        d.resize(570, 515)
        QTest.qWait(50)
        self.assertEqual(d.panes.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0)
        d.right.show_version.click()
        self.assertEqual(d.target, (0, 1))

    def test_filters_exclude_repeats_from_lost_and_found(self):
        d = self.review()
        for key, count, marker in (("repeated", 1, "Repeated 2"), ("spacing", 1, "Spacing changed"),
                                   ("found", 1, "Exact"), ("lost", 3, "Not found")):
            d.filter.setCurrentIndex(d.filter.findData(key))
            loaded(d)
            self.assertEqual(sum(t.rows(key).bit_count() for t in d.pairs), count)
            self.assertIn(marker, d.right.observation.text())
        d.close()

    def test_reopen_exact_pair_from_different_main_view_filter(self):
        trail = self.dialog()
        trail.search.setText("Late tickets")
        ready(trail)
        self.assertEqual(trail.cards.rows.rowCount(), 1)

        def choose(dialog):
            dialog.show()
            loaded(dialog)
            dialog.filter.setCurrentIndex(dialog.filter.findData("repeated"))
            loaded(dialog)
            dialog.right.show_version.click()
            return dialog.result()

        with patch.object(ChangeDialog, "exec", choose):
            trail.compare.click()
        ready(trail)
        self.assertEqual(trail.cards.position(), 4)
        self.assertEqual(trail.versions.position(), 4)
        self.assertIn("2 times", trail.observation.text())
        trail.close()

    def test_recheck_failure_can_retry_and_private_switch_exits(self):
        result = self.data.scan
        with patch("octobrowse_ui.trail_review.extract", side_effect=ValueError("Please retry")):
            d = ChangeDialog(self.w, result, changes(result))
            d.show()
            wait(lambda: "Please retry" in d.status.text())
            self.assertFalse(d.left.show_version.isEnabled())
            self.assertTrue(d.retry.isVisible())
        d.retry.click()
        loaded(d)
        self.w.tabs.setCurrentIndex(1)
        self.assertFalse(d.isVisible())
        self.assertIsNone(d.target)

    def test_no_changes_and_unchecked_cells_do_not_become_hints(self):
        data = scan([DEPARTURE, DEPARTURE])
        with self.assertRaises(ValueError):
            ChangeDialog(self.w, data, changes(data))
        pending = scan([DEPARTURE], check_limit=0)
        item = extract(pending, 0, 0, lambda: None)
        self.assertEqual((item.label, item.start, item.text), ("Unchecked", -1, ""))

    def test_keep_changes_tracks_only_checked_cards_and_reveals_partial_status(self):
        d = ExchangeDialog(self.w, example=True)
        d.display(self.data)
        d.show()
        s = d.selection
        s.none.click()
        self.assertFalse(s.keep_changes.isEnabled())
        s.notes.item(0).setCheckState(Qt.CheckState.Checked)
        s.keep_changes.click()
        wait(lambda: not d.job)
        self.assertEqual(s.pair().pages, tuple(self.pages[i] for i in (0, 1, 5)))
        original = self.data.scan
        incomplete = replace(original.tracks[0], checked=32, exact=0)
        d.display(replace(self.data, scan=replace(original, tracks=(incomplete, *original.tracks[1:]))))
        s.keep_changes.click()
        wait(lambda: not d.job)
        self.assertEqual(s.pair().pages, self.pages)
        self.assertIn("partially checked", d.status.text())
        d.close()

    def test_application_style_narrow_and_wide_layouts_in_both_palettes(self):
        icon = Path(__file__).resolve().parents[1] / "assets/tab-close.svg"
        for dark in (False, True):
            self.w.colors = colors(dark)
            self.w.setStyleSheet(stylesheet(self.w.colors, icon.as_posix()))
            board = self.dialog()
            compare = self.review()
            transfer = ExchangeDialog(self.w, example=True)
            transfer.display(self.data)
            review = ReviewDialog(self.w, preview(self.lib, (), self.pair))
            for d in (compare, board, transfer, review, OpenDialog(self.w)):
                d.show()
                for width in (980, 568, 510, 480, 980):
                    d.resize(width, 560)
                    QTest.qWait(30)
                    with self.subTest(dark=dark, width=width, dialog=type(d).__name__):
                        widths = [d.content.itemAt(i).minimumSize().width() for i in range(d.content.count())]
                        self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0, widths)
                        self.assertLessEqual(d.width(), width)
                        self.assertLessEqual(d.close_button.geometry().right(), d.width())
                d.close()
