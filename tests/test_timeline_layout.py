"""The review dialogs must shrink after showing long labels, repeated phrases and Undo."""

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from octobrowse.readability import ReadablePage
from octobrowse.trail_pack import plan
from octobrowse.transfer_review import review
from octobrowse_ui.chrome import colors, stylesheet
from octobrowse_ui.phrase_export import ReportDialog
from octobrowse_ui.phrase_timeline import TimelineDialog
from octobrowse_ui.trail_exchange import ExchangeDialog
from octobrowse_ui.transfer_gaps import GapDialog
from tests.test_phrase_ui import ready
from tests.test_trail_view import Frame

ICON = (Path(__file__).resolve().parents[1] / "assets/tab-close.svg").as_posix()


class TimelineLayout(Frame):
    def exercise(self, d):
        d.show()
        for width in (1090, 980, 865, 568, 510, 480, 980):
            d.resize(width, 565)
            with self.subTest(dialog=type(d).__name__, width=width):
                self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0, "Stale width during resize")
                QTest.qWait(40)
                self.assertLessEqual(d.width(), width)
                self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0)
                self.assertLessEqual(d.close_button.geometry().right(), d.width())
                self.assertTrue(d.close_button.isVisibleTo(d))
        d.close()

    def test_repeated_occurrences_reports_and_example(self):
        for n in range(2):
            p = ReadablePage(str(n) + " " + ("word " * (10000 + n)), "Title" * 32, "https://fiction.example/a")
            self.w.saved_pages.save(p, private=False)
        for dark in (False, True):
            self.w.colors = colors(dark)
            self.w.setStyleSheet(stylesheet(self.w.colors, ICON))
            d = TimelineDialog(self.w, None, "word")
            d.show()
            ready(d)
            self.assertTrue(d.results.right.forward.isVisible())
            self.assertTrue(d.results.right.note.isVisible())
            report = ReportDialog(d, d.results.history, d.results.data.query, False, d.fresh)
            report.show()
            report.resize(480, 530)
            QTest.qWait(30)
            self.assertEqual(report.width(), 480)
            report.close()
            self.exercise(d)
            demo = TimelineDialog(self.w)
            demo.show()
            demo.search.try_example.click()
            ready(demo)
            self.assertTrue(demo.transfer.isVisible())
            self.exercise(demo)

    def test_incoming_and_outgoing_review_with_undo_visible(self):
        for dark in (False, True):
            self.w.colors = colors(dark)
            self.w.setStyleSheet(stylesheet(self.w.colors, ICON))
            selection = plan(self.data.scan)
            transfer = ExchangeDialog(self.w, example=True)
            transfer.display(self.data, selection)
            transfer.selection.include(frozenset({1, 4}))
            self.assertFalse(transfer.selection.undo_additions.isHidden())
            self.exercise(transfer)
            gaps = GapDialog(self.w, self.data.scan, review(self.data.scan, selection.selected), incoming=dark)
            gaps.suggest.click()
            self.exercise(gaps)
            gaps.resize(480, 550)
            gaps.show()
            QTest.qWait(35)
            self.assertEqual(gaps.split.orientation(), Qt.Orientation.Vertical)
            gaps.close()
