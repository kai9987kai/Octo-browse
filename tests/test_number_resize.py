"""Number Trails must fit a newly discovered list before the next user action."""

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtTest import QTest

from octobrowse_ui.chrome import colors, stylesheet
from octobrowse_ui.number_trails import NumberDialog
from tests.test_number_ui import finish
from tests.test_trail_view import Frame, wait


class FieldListResize(Frame):
    def open_fields(self):
        dialog = NumberDialog(self.w, example=True)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        wait(lambda: dialog.results.data is not None)
        finish(dialog)
        dialog.search.find.click()
        finish(dialog)
        self.assertEqual(dialog.index.table.rowCount(), 4)
        self.assertTrue(dialog.index.isVisible())
        return dialog

    def test_width_on_first_event_after_switching_to_discovered_fields(self):
        dialog = self.open_fields()

        def geometry():
            return (dialog.scroll.horizontalScrollBar().maximum(),
                    dialog.body.width() - dialog.scroll.viewport().width())

        first = []
        QTimer.singleShot(0, lambda: first.append(geometry()))
        dialog.resize(480, 550)
        # Resizing can settle the list, but must not run unrelated queued work.
        self.assertFalse(first)
        self.assertEqual(geometry(), (0, 0))
        wait(lambda: bool(first))
        self.assertEqual(first, [(0, 0)])
        self.assertEqual(geometry(), (0, 0))
        dialog.reject()

    def check_palette(self, dark):
        self.w.colors = colors(dark)
        self.w.setStyleSheet(stylesheet(self.w.colors, "assets/close.svg"))
        dialog = self.open_fields()
        dialog.index.changed.click()
        dialog.index.table.setCurrentCell(1, 0)
        self.assertEqual(dialog.search.field.currentText(), "Last departure")
        for width in (480, 780, 606, 1150, 640, 480):
            dialog.resize(width, 550)
            QTest.qWait(40)
            self.assertEqual(dialog.scroll.horizontalScrollBar().maximum(), 0, width)
            self.assertEqual(dialog.index.table.currentRow(), 1)
            self.assertEqual(dialog.search.field.currentText(), "Last departure")
            self.assertTrue(dialog.index.trace.isEnabled())
        dialog.index.trace.click()
        finish(dialog)
        self.assertEqual(dialog.results.data.label, "Last departure")
        self.assertEqual(dialog.results.chart.plot.low.kind, "Clock")
        dialog.reject()

    def test_shrink_and_expand_preserve_selection_in_light_theme(self):
        self.check_palette(False)

    def test_shrink_and_expand_preserve_selection_in_dark_theme(self):
        self.check_palette(True)
