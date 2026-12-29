"""Native Lab controls with deterministic signals for races, sleeping pages and failed storage.

The separate live_cortex_smoke.py runs the same surfaces in actual Qt WebEngine.
"""

from __future__ import annotations

import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QCoreApplication, QEvent, QObject, Qt, QUrl, pyqtSignal
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QMainWindow, QMessageBox

from octobrowse.cortex.budget import MAX_DOCUMENTS
from octobrowse.cortex.feedback import Cue, Reward, Vote
from octobrowse.cortex.inference import Diagnostics
from octobrowse.cortex.ranking import Order, Request, analyze
from octobrowse.cortex.sources import Document, Kind, Selection, SourceType
from octobrowse.cortex.storage import Ledger
from octobrowse.cortex.tutorial import QUESTION, REPORT_A, REPORT_B, tutorial
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPages
from octobrowse_ui.chrome import colors
from octobrowse_ui.cortex.lab import ResearchLab
from octobrowse_ui.cortex.pairing import mark_words
from octobrowse_ui.cortex.views import SavedPicker
from octobrowse_ui.highlights import WORLD

URL = "https://journal.example.test/atlas"


class Tab(QObject):
    urlChanged = pyqtSignal(object)
    loadStarted = pyqtSignal()
    renderProcessTerminated = pyqtSignal(int, int)

    def __init__(self, profile, title="Field log", url=URL):
        super().__init__()
        self.name, self.address = title, url
        self.setProperty("private", False)
        self.setProperty("load_ok", True)
        self.setProperty("document_generation", 12)
        self.adapter = Mock()
        self.adapter.profile.return_value = profile
        self.adapter.lifecycleState.return_value = QWebEnginePage.LifecycleState.Active
        self.callbacks = []
        self.scripts = []
        self.adapter.runJavaScript.side_effect = self.receive

    def receive(self, script, world, callback=None):
        assert world == WORLD
        self.scripts.append(script)
        if callback:
            self.callbacks.append(callback)

    def resolve(self, reply):
        self.callbacks.pop(0)(reply)

    def url(self):
        return QUrl(self.address)

    def title(self):
        return self.name

    def page(self):
        return self.adapter


class Tabs(QObject):
    currentChanged = pyqtSignal(int)
    page_fullscreen = False

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.partner = Mock(return_value=None)
        self.split = Mock(return_value=True)
        self.views = [Tab(window.profile), Tab(window.profile, "Dispatch", URL + "/two")]

    def indexOf(self, view):
        return self.views.index(view) if view in self.views else -1

    def setCurrentWidget(self, view):
        self.setCurrentIndex(self.indexOf(view))

    def setCurrentIndex(self, index):
        if self.window.active != index:
            self.window.active = index
            self.currentChanged.emit(index)


class Window(QMainWindow):
    def __init__(self, directory):
        super().__init__()
        self.shutting_down = False
        self.profile = object()
        self.store = SimpleNamespace(directory=directory)
        self.colors = colors(False)
        self.tabs = Tabs(self)
        self.active = 0
        self.saved_pages = SavedPages(enable_fts=False)
        self.is_internal_url = Mock(return_value=False)
        self.profile_for_tab = Mock(return_value=self.profile)
        self.compare_panes = Mock()
        self.open_saved_pages = Mock()
        self.workspaces = [{"id": "public-1", "name": "Group one"}, {"id": "public-2", "name": "Group two"}]

    def current_browser(self):
        return self.tabs.views[self.active]


class LabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["lab-controls"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.window = Window(self.folder)
        self.view = self.window.current_browser()
        self.lab = ResearchLab(self.window)
        self.window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.lab)
        self.lab.present()
        self.lab.enable()

    def tearDown(self):
        self.window.shutting_down = True
        self.lab.shutdown()
        if self.lab.queue.active:
            self.assertTrue(self.lab.queue.active.wait(5000))
        self.window.saved_pages.close()
        self.window.close()
        self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def wait(self):
        deadline = time.monotonic() + 6
        while self.lab.queue.active and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertIsNone(self.lab.queue.active)

    def lesson(self):
        self.lab.lesson()
        self.wait()
        self.assertIsNotNone(self.lab.result, self.lab.status.text())

    def capture(self, text=REPORT_A):
        tab = self.window.current_browser()
        self.lab.capture()
        binding = self.lab.captures.pending
        self.assertIsNotNone(binding)
        tab.resolve({"tag": binding.tag, "text": text, "clipped": False})
        return binding

    def live_result(self):
        self.capture()
        self.lab.explore.query.setText(QUESTION)
        self.lab.search()
        self.wait()
        self.assertIsNone(self.lab.result)
        self.view.resolve(True)
        self.assertIsNotNone(self.lab.result)

    def test_opt_in_private_entry_and_cleanup(self):
        lab = self.lab
        self.assertEqual([lab.tabs.tabText(i) for i in range(lab.tabs.count())],
                         ["Explore", "Compare", "Next evidence", "Learning", "Visual preview", "Model lab"])
        lab.disable()
        self.assertFalse(lab.enabled)
        self.assertFalse(lab.guard.isActive())
        self.assertFalse(lab.learning.sync.isActive())
        self.assertFalse(lab.captures.timer.isActive())
        self.assertEqual(list(self.folder.iterdir()), [])
        self.view.setProperty("private", True)
        lab.enable()
        lab.capture()
        lab.lesson()
        lab.probe()
        self.assertFalse(lab.enabled)
        self.assertFalse(self.view.scripts)
        self.view.setProperty("private", False)
        self.lesson()
        old_owner = lab.selection.owner
        lab.tabs.setCurrentWidget(lab.compare)
        lab.compare.entry.setText("non-persistent annotation")
        lab.compare.annotate()
        self.view.setProperty("private", True)
        lab.tab_changed()
        self.assertNotEqual(lab.selection.owner, old_owner)
        self.assertFalse(lab.explore.query.isUndoAvailable())
        self.assertFalse(lab.compare.entry.isUndoAvailable())
        self.assertFalse(lab.compare.notes)
        self.assertFalse(lab.isVisible())
        self.assertFalse(lab.enabled)
        self.assertFalse(lab.learning.ledger.entries)

    def test_query_replacement_cancellation_and_stale_results(self):
        lab = self.lab
        lab.search()
        self.assertIn("Select a source", lab.status.text())
        self.lesson()
        previous = lab.result
        lab.explore.query.setText("api_key: TOPSECRET")
        lab.search()
        self.assertNotIn("TOPSECRET", lab.status.text())
        self.assertFalse(lab.result)
        lab.received(previous.request, previous, "")
        self.assertFalse(lab.result)
        lab.explore.query.setText("how many")
        lab.search()
        self.wait()
        self.assertFalse(lab.result)
        self.assertIn("specific", lab.status.text())
        lab.explore.query.setText("counted")
        lab.search()
        lab.cancel()
        self.wait()
        self.assertIsNone(lab.result)
        lab.search()
        self.wait()
        self.assertIsNotNone(lab.result)
        lab.close()
        self.assertFalse(lab.enabled)

    def test_order_whole_context_and_model_check(self):
        self.lesson()
        lab = self.lab
        original = lab.result.original
        lab.explore.jump.click()
        self.assertTrue(lab.explore.context.isChecked())
        self.assertEqual(lab.explore.quote.toPlainText(), lab.current().part.source.text)
        lab.explore.order.setCurrentIndex(1)
        self.wait()
        self.assertEqual(lab.result.original, original)
        lab.tabs.setCurrentWidget(lab.model_panel)
        previous = lab.result
        lab.probe()
        self.wait()
        self.assertIs(lab.result, previous)
        self.assertIn("Model verified", lab.model_panel.output.toPlainText())
        lab.model_panel.display(Diagnostics("", 0, 0, False, "Unavailable", 0, None, None))
        self.assertIn("missing or invalid", lab.model_panel.output.toPlainText())
        lab.preview_source()
        self.assertIn("example", lab.status.text())
        lab.remove()
        self.assertEqual(len(lab.selection.documents), 2)
        self.assertFalse(lab.result)

    def test_capture_restrictions_do_not_wake_or_read_private_tabs(self):
        for key, value in (("private", True), ("loading", True), ("load_ok", False), ("generated_page", True)):
            old = self.view.property(key)
            self.view.setProperty(key, value)
            self.lab.capture()
            self.view.setProperty(key, old)
        self.view.address = URL + "/checkout"
        self.lab.capture()
        self.view.address = URL
        self.view.page().lifecycleState.return_value = QWebEnginePage.LifecycleState.Discarded
        self.lab.capture()
        self.view.page().setLifecycleState.assert_not_called()
        self.assertFalse(self.view.scripts)
        self.assertFalse(self.lab.selection.documents)
        self.assertFalse(self.lab.captures.pending)

    def test_sensitive_titles_and_routes_block_before_reading(self):
        for title in ("Sign in to continue", "PAYMENT", "My account", "Enter passcode", "Verify identity"):
            self.view.name = title
            self.lab.capture()
        self.view.name = "News"
        for query in ("?step=check%2520out", "?route=sign+in", "?page=oauth2"):
            self.view.address = URL + query
            self.lab.capture()
        self.assertFalse(self.view.scripts)
        self.assertFalse(self.lab.captures.pending)
        self.assertFalse(self.lab.selection.documents)

    def test_heading_changed_during_capture_cannot_relabel_an_article(self):
        self.lab.capture()
        token = self.lab.captures.pending.tag
        self.view.name = "Different article"
        self.view.resolve({"tag": token, "text": REPORT_A})
        self.assertFalse(self.lab.selection.documents)
        self.assertFalse(self.lab.captures.links)

    def test_highlight_in_context_uses_qt_line_breaks_and_unicode(self):
        prefix = "🐦 Birds\r\nRésumé\r\n"
        body = prefix + "🌊 Estuary reports 42 nests.\r\nNext section."
        self.capture(body)
        self.lab.explore.query.setText("Estuary nests")
        self.lab.search()
        self.wait()
        self.view.resolve(True)
        self.lab.explore.context.click()
        part = self.lab.current().part
        self.assertEqual(part.start, len(prefix))
        self.assertEqual(part.quote, "🌊 Estuary reports 42 nests.")
        self.assertEqual(self.lab.explore.quote.extraSelections()[0].cursor.selectedText(), part.quote)

    def test_late_capture_ignored_on_tab_switch_and_timeout(self):
        lab = self.lab
        lab.capture()
        pending = lab.captures.pending
        self.window.tabs.setCurrentIndex(1)
        self.assertFalse(lab.captures.pending)
        self.view.resolve({"tag": pending.tag, "text": REPORT_A})
        self.assertFalse(lab.selection.documents)
        self.window.tabs.setCurrentIndex(0)
        lab.capture()
        pending = lab.captures.pending
        lab.captures.expired()
        self.assertFalse(lab.explore.cancel.isEnabled())
        self.view.resolve({"tag": pending.tag, "text": REPORT_B})
        self.assertFalse(lab.selection.documents)
        lab.capture()
        self.view.resolve({"tag": "forged", "text": REPORT_A})
        self.assertFalse(lab.selection.documents)
        self.capture("Password: CANARY")
        self.assertFalse(lab.selection.documents)

    def test_live_binding_profile_swap_sleep_and_generation_race(self):
        lab = self.lab
        self.live_result()
        self.assertTrue(lab.captures.timer.isActive())
        lab.jump()
        self.assertIn("jump(", self.view.scripts[-1])
        self.assertNotIn(QUESTION, "".join(self.view.scripts))
        self.view.resolve(True)
        self.view.page().profile.return_value = object()
        lab.captures.audit()
        self.assertFalse(lab.result)
        self.view.page().profile.return_value = self.window.profile
        self.capture()
        self.view.setProperty("document_generation", 13)
        lab.captures.audit()
        self.assertFalse(lab.selection.documents)
        self.capture()
        self.view.page().lifecycleState.return_value = QWebEnginePage.LifecycleState.Frozen
        count = len(self.view.scripts)
        lab.captures.audit()
        self.assertEqual(len(self.view.scripts), count)
        self.assertFalse(lab.selection.documents)

    def test_crashed_or_navigated_renderer_drops_all_dependent_state(self):
        for signal, payload in (("renderProcessTerminated", (1, 137)), ("urlChanged", (QUrl(URL + "?changed"),)),
                                ("loadStarted", ())):
            self.live_result()
            self.lab.tabs.setCurrentWidget(self.lab.forge)
            self.lab.forge.create()
            self.view.resolve(True)
            self.assertIsNotNone(self.lab.forge.preview)
            getattr(self.view, signal).emit(*payload)
            self.assertIsNone(self.lab.result)
            self.assertIsNone(self.lab.forge.preview)
            self.assertFalse(self.lab.captures.listeners)
            self.assertFalse(self.lab.captures.links)
            self.assertFalse(self.lab.forge.after.toPlainText())
            self.lab.tabs.setCurrentWidget(self.lab.explore)

    def test_unresponsive_live_source_and_old_audit_callback(self):
        link = self.capture()
        self.lab.captures.audit()
        self.lab.captures.audit()
        self.assertEqual(len(self.view.callbacks), 1)
        self.lab.captures.polling[link.tag] = -1.0
        self.lab.captures.audit()
        self.assertFalse(self.lab.selection.documents)
        callback = self.view.callbacks.pop()
        replacement = self.capture()
        callback(False)
        self.assertIn(replacement.key, self.lab.captures.links)
        self.lab.captures.audit()
        self.view.resolve(False)
        self.assertFalse(self.lab.selection.documents)

    def test_freshness_gate_while_background_result_waits(self):
        lab = self.lab
        self.capture()
        lab.explore.query.setText("survey")
        lab.search()
        self.wait()
        self.assertTrue(self.view.callbacks)
        self.view.resolve(False)
        self.assertFalse(lab.result)
        self.assertFalse(lab.selection.documents)

    def test_saved_picker_empty_filter_and_label(self):
        lab = self.lab
        saved = self.window.saved_pages
        initial = SavedPicker(lab)
        self.assertFalse(initial.choose.isEnabled())
        initial.close()
        item, _ = saved.save(ReadablePage(REPORT_A, "Notes 🚲", URL), private=False)
        picker = SavedPicker(lab)
        picker.filter.setText("other")
        self.assertEqual(picker.list.count(), 0)
        picker.filter.setText("NOTES")
        self.assertEqual(picker.list.count(), 1)
        picker.close()
        with patch.object(SavedPicker, "exec", return_value=QDialog.DialogCode.Accepted):
            lab.choose_saved()
        self.assertTrue(lab.guard.isActive())
        self.assertEqual(lab.selection.documents[0].generation, item.id)
        lab.explore.label.setCurrentText(SourceType.PRIMARY.value)
        lab.assign_label()
        self.assertEqual(lab.selection.documents[0].label, SourceType.PRIMARY)
        lab.explore.query.setText("harbor")
        lab.search()
        self.wait()
        lab.jump()
        self.window.open_saved_pages.assert_called_once_with(copy_id=item.id)
        lab.audit_saved()
        with patch.object(saved, "get", side_effect=AssertionError("unexpected body read")):
            lab.audit_saved()
        saved.delete(item.id)
        lab.audit_saved()
        self.assertFalse(lab.guard.isActive())
        self.assertFalse(lab.result)
        self.assertFalse(lab.selection.documents)

    def test_saved_freshness_checks_compare_every_identity_field_without_reextracting(self):
        lab, saved = self.lab, self.window.saved_pages
        item, _ = saved.save(ReadablePage(REPORT_A, "Original", URL), private=False, now=700)
        with patch.object(SavedPicker, "exec", return_value=QDialog.DialogCode.Accepted):
            lab.choose_saved()
        original = lab.selection
        self.assertEqual(original.documents[0].generation, item.id)
        with patch.object(Document, "saved", side_effect=AssertionError("re-extracted")):
            self.assertTrue(lab.check_saved())
        same_length = REPORT_A.replace("42", "43")
        self.assertNotEqual(same_length, REPORT_A)
        for changed in (
            replace(item, id=item.id + 1),
            replace(item, saved_at=701),
            replace(item, page=replace(item.page, title="Replaced")),
            replace(item, page=replace(item.page, url=URL + "/elsewhere")),
            replace(item, page=replace(item.page, url=URL + "#access_token=restricted")),
            replace(item, page=replace(item.page, text=same_length)),
            None,
        ):
            with self.subTest(item=changed), patch.object(saved, "get", return_value=changed):
                lab.selection = original
                self.assertFalse(lab.check_saved())
                self.assertFalse(lab.selection.documents)
                self.assertNotIn("restricted", lab.status.text())

    def test_saved_deletion_during_live_validation_invalidates_pending_results(self):
        lab, saved = self.lab, self.window.saved_pages
        self.capture()
        item, _ = saved.save(ReadablePage(REPORT_B, "Second source", URL + "/two"), private=False)
        with patch.object(SavedPicker, "exec", return_value=QDialog.DialogCode.Accepted):
            lab.choose_saved()
        self.assertEqual(len(lab.selection.documents), 2)
        lab.explore.query.setText(QUESTION)
        lab.search()
        self.wait()
        self.assertTrue(self.view.callbacks)
        self.assertIsNone(lab.result)
        saved.delete(item.id)
        self.view.resolve(True)
        self.assertIsNone(lab.result)
        self.assertEqual([doc.kind for doc in lab.selection.documents], [Kind.LIVE])
        self.assertEqual(lab.explore.hits.count(), 0)
        self.assertFalse(lab.explore.cancel.isEnabled())

    def test_metadata_only_picker_and_previous_version_use_logical_order(self):
        saved = self.window.saved_pages
        a, _ = saved.save(ReadablePage(REPORT_A, "First title", URL), private=False, now=700)
        saved.save(ReadablePage(REPORT_B, "Unrelated", URL + "/other"), private=False, now=450)
        b, _ = saved.save(ReadablePage(REPORT_B, "Newer title", URL), private=False, now=100)
        with patch.object(saved, "get", side_effect=AssertionError("body fetched")):
            picker = SavedPicker(self.lab)
            self.assertTrue(all(not h.snippet for h in picker.hits))
            self.assertEqual([h.id for h in picker.selected()], [b.id])
            self.assertTrue(picker.pair.isEnabled())
            picker.pair.click()
            self.assertEqual([h.id for h in picker.selected()], [b.id, a.id])
            picker.filter.setText("Newer")
            self.assertFalse(picker.pair.isEnabled())
            self.assertEqual([h.id for h in picker.selected()], [b.id])
            picker.close()

        def add_pair(dialog):
            dialog.pair.click()
            return QDialog.DialogCode.Accepted

        with patch.object(SavedPicker, "exec", add_pair):
            self.lab.choose_saved()
        self.assertEqual([d.generation for d in self.lab.selection.documents], [b.id, a.id])
        self.lab.explore.query.setText(QUESTION)
        self.lab.search()
        self.wait()
        self.assertTrue(self.lab.result.graph.differences)
        self.assertTrue(self.lab.result.current(self.lab.serial, self.lab.selection))
        self.assertIsNone(self.lab.picker)

    def test_batch_rejects_changed_or_unsafe_copy_without_dropping_current_research(self):
        self.lesson()
        lab = self.lab
        previous = lab.result
        saved = self.window.saved_pages
        bad, _ = saved.save(ReadablePage("secret: unsafe", "Restricted", URL), private=False)
        saved.save(ReadablePage(REPORT_A, "Allowed", URL), private=False)
        saved.save(ReadablePage(REPORT_B, "Sign in", URL + "/login"), private=False)

        def select_both(dialog):
            self.assertEqual(len(dialog.hits), 2)
            self.assertEqual(dialog.hidden_count, 1)
            dialog.pair.click()
            return QDialog.DialogCode.Accepted

        with patch.object(SavedPicker, "exec", select_both):
            lab.choose_saved()
        self.assertIs(lab.result, previous)
        self.assertNotIn("secret", lab.status.text())

        def deleted(dialog):
            select_both(dialog)
            saved.delete(bad.id)
            return QDialog.DialogCode.Accepted

        with patch.object(SavedPicker, "exec", deleted):
            lab.choose_saved()
        self.assertIs(lab.result, previous)
        self.assertEqual(lab.selection, previous.request.selection)
        self.assertIn("changed", lab.status.text())

    def test_bulk_cap_and_private_switch_during_modal(self):
        saved = self.window.saved_pages
        for n in range(MAX_DOCUMENTS + 1):
            saved.save(ReadablePage(REPORT_A, "Doc", URL + f"/{n}"), private=False)

        def interrupt(dialog):
            dialog.list.selectAll()
            self.assertFalse(dialog.choose.isEnabled())
            self.assertIn("Limit", dialog.status.text())
            self.assertIs(self.lab.picker, dialog)
            self.view.setProperty("private", True)
            self.lab.tab_changed()
            return QDialog.DialogCode.Accepted

        with patch.object(SavedPicker, "exec", interrupt), patch.object(saved, "get") as get:
            self.lab.choose_saved()
            get.assert_not_called()
        self.assertIsNone(self.lab.picker)
        self.assertFalse(self.lab.selection.documents)
        self.assertFalse(self.lab.enabled)

    def test_cap_on_sources_and_no_implicit_lesson_replacement(self):
        lab = self.lab
        doc = tutorial(lab.selection.owner).documents[0]
        for i in range(MAX_DOCUMENTS):
            lab.add(replace(doc, kind=Kind.SAVED, generation=i + 1, key=str(i)))
        lab.add(replace(doc, key="extra"))
        self.assertEqual(len(lab.selection.documents), MAX_DOCUMENTS)
        self.assertFalse(lab.explore.lesson.isEnabled())
        lab.lesson()
        self.assertEqual(len(lab.selection.documents), MAX_DOCUMENTS)
        self.assertIn("up to", lab.status.text())

    def test_compare_filter_annotation_and_no_rich_text(self):
        self.lesson()
        lab = self.lab
        view = lab.compare
        lab.tabs.setCurrentWidget(view)
        view.kind.setCurrentIndex(1)
        self.assertEqual(view.items.count(), 1)
        self.assertFalse(view.split.isEnabled())
        self.assertIn("Candidate difference", view.hint.text())
        view.entry.setText("password: top-secret")
        view.annotate()
        self.assertFalse(view.notes)
        view.entry.setText("Check current units.")
        view.annotate()
        self.assertTrue(view.notes)
        view.layer.setCurrentIndex(2)
        self.assertFalse(view.entry.text())
        view.layer.setCurrentIndex(0)
        self.assertEqual(view.entry.text(), "Check current units.")
        view.entry.clear()
        view.annotate()
        self.assertFalse(view.notes)
        view.kind.setCurrentIndex(4)
        self.assertIn("SHA-256", view.timeline.toPlainText())
        self.assertEqual(view.items.count(), 3)
        view.kind.setCurrentIndex(0)
        view.b.open.click()
        self.assertIs(lab.tabs.currentWidget(), lab.explore)
        self.assertEqual(view.b.part, lab.current().part)
        self.assertEqual(lab.explore.title.textFormat(), Qt.TextFormat.PlainText)

    def test_manual_pair_works_when_detector_has_no_link_and_ranking_abstains(self):
        lab = self.lab
        articles = ("雪が降る。The mountain path reopened.", "Chaque navire reste ancré.")
        docs = tuple(Document(lab.selection.owner, f"plain-{i}", Kind.EXAMPLE, i, f"Article {i}",
                              URL, body, 10) for i, body in enumerate(articles))
        lab.selection = Selection(lab.selection.owner, docs)
        lab.explore.sync()
        lab.explore.query.setText("unrelated equatorial rainfall")
        lab.search()
        self.wait()
        result, view = lab.result, lab.compare
        self.assertTrue(result.insufficient)
        self.assertFalse(view.edges)
        self.assertFalse(lab.inspection.offer)
        self.assertIn("Choose two", view.hint.text())
        lab.explore.pair.click()
        self.assertIs(lab.tabs.currentWidget(), view)
        self.assertEqual(view.a.part, lab.current().part)
        self.assertFalse(view.add_note.isEnabled())
        self.assertIsNone(view.b.part)
        self.assertEqual(view.manual.items.count(), 1)
        view.manual.items.setCurrentRow(0)
        self.assertEqual({view.a.part.quote, view.b.part.quote}, set(articles))
        self.assertTrue(all(lab.selection.resolves(card.part) for card in (view.a, view.b)))
        self.assertTrue(view.add_note.isEnabled())
        self.assertIn("Your pairing", view.hint.text())
        self.assertIs(lab.result, result)
        self.assertFalse(view.edges)
        self.assertFalse(lab.inspection.offer)
        self.assertFalse(view.split.isEnabled())

    def test_manual_filter_swap_comments_and_exact_jump(self):
        self.lesson()
        lab, view = self.lab, self.lab.compare
        lab.explore.pair.click()
        picker = view.manual
        first = view.a.part
        self.assertNotIn(first, picker.choices)
        picker.filter.setText("UNMATCHED")
        self.assertFalse(picker.choices)
        self.assertIn("No match", picker.empty.text())
        picker.filter.setText("correction")
        self.assertEqual(picker.items.count(), 2)
        picker.items.setCurrentRow(0)
        second = view.b.part
        self.assertIn("correction", second.quote)
        view.entry.setText("Find the original publication.")
        view.add_note.click()
        picker.swap.click()
        self.assertEqual((view.a.part, view.b.part), (second, first))
        self.assertFalse(view.entry.text())
        self.assertFalse(picker.filter.text())
        picker.swap.click()
        self.assertEqual(view.entry.text(), "Find the original publication.")
        view.kind.setCurrentIndex(4)
        self.assertIn("SHA-256", view.timeline.toPlainText())
        view.kind.setCurrentText("Choose two passages")
        self.assertEqual((view.a.part, view.b.part), (first, second))
        picker.left.click()
        self.assertNotIn(second, picker.choices)
        picker.filter.setText("station.example.test")
        self.assertEqual(picker.items.count(), 3)
        picker.items.setCurrentRow(2)
        self.assertNotEqual(view.a.part, first)
        self.assertEqual(view.b.part, second)
        view.b.open.click()
        self.assertEqual(lab.current().part, second)
        lab.explore.pair.click()
        self.assertEqual(view.a.part, second)
        self.assertIsNone(view.b.part)

    def test_manual_choice_drops_on_change_or_private_switch(self):
        self.lesson()
        lab, view = self.lab, self.lab.compare
        view.kind.setCurrentText("Choose two passages")
        self.assertIsNotNone(view.a.part)
        view.manual.items.setCurrentRow(0)
        view.words.click()
        view.manual.filter.setText("newsletter")
        lab.explore.query.setText("new question")
        self.assertFalse(view.manual.choices)
        self.assertIsNone(view.manual.a)
        self.assertIsNone(view.manual.b)
        self.assertFalse(view.manual.filter.text())
        self.assertFalse(view.manual.filter.isUndoAvailable())
        self.assertFalse(view.words.isChecked())
        self.assertFalse(lab.explore.pair.isEnabled())
        self.assertFalse(view.a.quote.extraSelections())
        lab.search()
        self.wait()
        view.manual.items.setCurrentRow(0)
        self.assertIsNotNone(view.b.part)
        self.view.setProperty("private", True)
        lab.tab_changed()
        self.assertFalse(lab.enabled)
        self.assertFalse(view.manual.choices)
        self.assertFalse(view.a.quote.toPlainText())
        self.assertFalse(view.b.quote.toPlainText())
        self.assertEqual(view.kind.currentIndex(), 0)

    def test_manual_pair_within_one_article_never_opens_a_second_tab(self):
        self.capture()
        lab, view = self.lab, self.lab.compare
        lab.explore.query.setText(QUESTION)
        lab.search()
        self.wait()
        self.view.resolve(True)
        lab.explore.pair.click()
        view.manual.items.setCurrentRow(0)
        self.assertIsNotNone(view.b.part)
        self.assertNotEqual(view.a.part.identifier, view.b.part.identifier)
        self.assertEqual(view.a.part.source.key, view.b.part.source.key)
        self.assertIn("Same source", view.hint.text())
        self.assertFalse(view.split.isEnabled())
        view.live_compare()
        self.assertFalse(self.view.callbacks)
        self.view.loadStarted.emit()
        self.assertFalse(view.manual.choices)
        self.assertIsNone(view.a.part)
        self.assertIsNone(view.b.part)

    def test_word_differences_preserve_quotes_and_unicode_cursor_positions(self):
        self.lesson()
        view = self.lab.compare
        a, b = view.a.quote, view.b.quote
        before = (a.toPlainText(), b.toPlainText())
        view.entry.setText("Pending comment")
        view.words.click()
        self.assertIn("42", [s.cursor.selectedText() for s in a.extraSelections()])
        self.assertIn("37", [s.cursor.selectedText() for s in b.extraSelections()])
        self.assertNotIn("May", [s.cursor.selectedText() for s in a.extraSelections()])
        self.assertEqual((a.toPlainText(), b.toPlainText()), before)
        self.assertEqual(view.entry.text(), "Pending comment")
        a.setPlainText("🦉\r\nCafe\u0301 Straße 42 冬 🗺 alpha")
        b.setPlainText("CAFÉ STRASSE 37 春 🗺 ALPHA")
        mark_words(a, b, True)
        self.assertEqual([s.cursor.selectedText() for s in a.extraSelections()], ["42", "冬"])
        self.assertEqual([s.cursor.selectedText() for s in b.extraSelections()], ["37", "春"])
        self.assertIn("2 highlighted", a.accessibleDescription())
        view.words.click()
        self.assertFalse(a.extraSelections() or b.extraSelections() or b.accessibleDescription())

    def test_many_comparison_edges_page_without_losing_citations(self):
        lab = self.lab
        docs = tuple(Document(lab.selection.owner, f"source-{i}", Kind.EXAMPLE, i, f"Source {i}",
                              URL, "\n".join(f"Harbor station counted {i * 10 + j} nests." for j in range(8)), 10)
                     for i in range(8))
        lab.selection = Selection(lab.selection.owner, docs)
        lab.explore.sync()
        lab.explore.query.setText("harbor station")
        lab.search()
        self.wait()
        self.assertTrue(lab.compare.more.isEnabled())
        lab.compare.turn(1)
        self.assertEqual(lab.compare.page, 1)
        self.assertEqual(lab.compare.a.part, lab.result.graph.pair(lab.compare.edges[40])[0])
        lab.compare.turn(-1)
        self.assertFalse(lab.compare.prev.isEnabled())

    def test_budgeted_inspection_reset_and_undo(self):
        self.lesson()
        panel = self.lab.inspection
        self.lab.tabs.setCurrentWidget(panel)
        panel.limit.setCurrentIndex(1)
        panel.inspect()
        self.assertIn("42 nests", panel.quote.toPlainText())
        panel.inspect()
        self.assertIn("37 nests", panel.quote.toPlainText())
        self.assertFalse(panel.go.isEnabled())
        panel.limit.setCurrentIndex(0)
        self.assertEqual(panel.limit.currentIndex(), 1)
        panel.undo()
        self.assertTrue(panel.go.isEnabled())
        panel.reveal()
        self.assertEqual(self.lab.current().part, panel.current())
        panel.reset()
        self.assertFalse(panel.current())
        self.lab.explore.query.setText("asteroid belt")
        self.lab.search()
        self.wait()
        self.assertIn("Insufficient", panel.target.text())
        self.assertFalse(panel.go.isEnabled())

    def test_forge_undo_defaults_and_no_adoption_by_another_tab(self):
        self.lesson()
        forge = self.lab.forge
        self.lab.tabs.setCurrentWidget(forge)
        self.assertFalse(forge.preview)
        forge.create()
        self.assertIsNotNone(forge.preview)
        self.assertEqual(forge.after.toPlainText(), forge.before.toPlainText())
        self.assertFalse(forge.before.acceptRichText())
        self.assertFalse(forge.after.acceptDrops())
        forge.contrast.setCurrentIndex(2)
        self.assertTrue(forge.undo.isEnabled())
        forge.revert()
        self.assertEqual(forge.contrast.currentIndex(), 0)
        forge.face.setCurrentIndex(2)
        forge.reset()
        forge.page(1)
        self.assertEqual(forge.face.currentIndex(), 0)
        self.window.tabs.setCurrentIndex(1)
        self.assertFalse(forge.preview)
        self.assertFalse(forge.after.toPlainText())
        self.assertTrue(self.lab.result)

    def test_profile_session_workspace_clear_and_export(self):
        self.lesson()
        panel = self.lab.learning
        self.lab.tabs.setCurrentWidget(panel)
        self.assertFalse(panel.up.isEnabled())
        panel.opt_in.click()
        self.assertTrue(panel.up.isEnabled())
        panel.paused.click()
        self.assertFalse(panel.receipt)
        panel.paused.click()
        panel.vote(Vote.HELPFUL)
        panel.vote(Vote.UNHELPFUL)
        self.assertEqual(panel.session.state(0).count, 1)
        self.assertFalse(panel.store.path.exists())
        panel.move(1)
        panel.vote(Vote.DISMISS)
        self.assertEqual(panel.session.state(0).count, 1)
        panel.scope.setCurrentIndex(1)
        group = panel.scope_id
        self.assertNotEqual(group, 0)
        self.assertFalse(panel.ledger.state(group).count)
        panel.remember.click()
        panel.vote(Vote.UNHELPFUL)
        self.assertTrue(panel.store.path.exists())
        self.assertEqual(panel.store.read().state(group).count, 1)
        self.assertEqual(panel.store.read().state(0).count, 0)
        self.assertNotIn("public-1", panel.store.path.read_text())
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.folder)):
            panel.export_counts()
        self.assertEqual(len(list(self.folder.glob("OctoBrowse-Cortex-diagnostics-*"))), 1)
        panel.rule.setCurrentIndex(2)
        self.assertTrue(panel.adjustment(Order.PICO))
        self.assertFalse(panel.adjustment(Order.ORIGINAL))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            panel.reset_all()
        self.assertTrue(panel.store.path.exists())
        panel.reset_scope()
        self.assertFalse(panel.store.path.exists())
        panel.vote(Vote.HELPFUL)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            panel.reset_all()
        self.assertFalse(panel.store.path.exists())
        self.assertFalse(panel.opt_in.isChecked())
        self.assertFalse(panel.session.entries)

    def test_concurrent_reset_invalidates_previous_preference_and_receipt(self):
        self.lesson()
        panel = self.lab.learning
        self.lab.tabs.setCurrentWidget(panel)
        panel.opt_in.click()
        panel.remember.click()
        before = Ledger()
        panel.store.replace(before, before.update(0, Reward(Cue.DATE, Vote.HELPFUL, 0)))
        self.assertFalse(panel.current_disk())
        self.assertFalse(panel.opt_in.isChecked())
        self.assertFalse(panel.remember.isChecked())
        self.assertFalse(panel.receipt)
        self.assertIsNone(self.lab.result)
        self.assertEqual(panel.store.read().state(0).count, 1)

    def test_late_explicit_vote_rejected_after_pause_or_page_change(self):
        self.live_result()
        panel = self.lab.learning
        self.lab.tabs.setCurrentWidget(panel)
        panel.opt_in.click()
        panel.remember.click()
        panel.up.click()
        self.assertTrue(panel.waiting)
        panel.paused.click()
        self.view.resolve(True)
        self.assertFalse(panel.ledger.entries)
        panel.paused.click()
        panel.up.click()
        self.view.loadStarted.emit()
        self.view.resolve(True)
        self.assertFalse(panel.ledger.entries)
        self.assertFalse(panel.store.path.exists())
        self.assertFalse(panel.receipt)

    def test_live_comparison_never_replaces_an_existing_pair(self):
        lab = self.lab
        one, two = self.window.tabs.views
        self.capture()
        self.window.tabs.setCurrentIndex(1)
        one.resolve(True)
        self.capture(REPORT_B)
        lab.explore.query.setText(QUESTION)
        lab.search()
        self.wait()
        one.resolve(True)
        two.resolve(True)
        lab.tabs.setCurrentWidget(lab.compare)
        self.assertTrue(lab.compare.split.isEnabled())
        self.window.tabs.split.return_value = False
        lab.compare.live_compare()
        one.resolve(True)
        two.resolve(True)
        QTest.qWait(20)
        self.window.compare_panes.assert_not_called()
        self.assertIn("existing pair", lab.status.text())

    def test_replacement_results_never_accept_the_wrong_session(self):
        self.lesson()
        lab = self.lab
        other = analyze(Request(lab.serial, tutorial("other"), QUESTION))
        expected = lab.result
        lab.received(other.request, other, "")
        self.assertIs(lab.result, expected)
        lab.toggled(False)
        self.assertFalse(lab.enabled)

    def test_delayed_comparison_cancelled_if_user_moves_away(self):
        lab = self.lab
        one, two = self.window.tabs.views
        self.capture()
        self.window.tabs.setCurrentIndex(1)
        one.resolve(True)
        self.capture(REPORT_B)
        lab.explore.query.setText(QUESTION)
        lab.search()
        self.wait()
        one.resolve(True)
        two.resolve(True)
        lab.tabs.setCurrentWidget(lab.compare)
        lab.compare.live_compare()
        one.resolve(True)
        lab.tabs.setCurrentWidget(lab.explore)
        two.resolve(True)
        QTest.qWait(30)
        self.window.tabs.split.assert_not_called()
        self.window.compare_panes.assert_not_called()

    def test_scorecard_reads_no_data_and_does_not_replace_the_current_analysis(self):
        self.lesson()
        lab = self.lab
        lab.tabs.setCurrentWidget(lab.model_panel)
        panel = lab.model_panel
        previous = lab.result
        for index in range(1, 5):
            panel.report.setCurrentIndex(index)
            self.assertEqual(panel.pages.currentWidget(), panel.card)
            self.assertTrue(panel.card.name.text())
            self.assertTrue(all(0 < bar.value() <= 1000 for bar, _ in panel.card.bars))
        panel.report.setCurrentIndex(5)
        self.assertIn("false alarms", panel.pages.currentWidget().toPlainText())
        self.assertIs(lab.result, previous)
        self.assertIsNone(lab.queue.active)
        self.assertEqual(list(self.folder.iterdir()), [])
        lab.disable()
        self.assertIs(panel.pages.currentWidget(), panel.output)
        self.assertFalse(lab.explore.context.isChecked())

    def test_selector_is_optional_uses_a_worker_and_obeys_replacement(self):
        from threading import current_thread, main_thread

        from octobrowse_ui.cortex import advisor

        self.lesson()
        lab, panel = self.lab, self.lab.inspection
        lab.tabs.setCurrentWidget(panel)
        standard = panel.offer
        panel.mode.setCurrentText(advisor.TRIAL)
        self.assertEqual(standard, panel.offer)
        self.assertIn("needs native PICO", panel.why.text())
        self.assertIsNone(panel.pending)
        # Provide valid PICO score metadata even when the optional DLL is absent on CI.
        lab.result = replace(lab.result, scores=(0.5,) * len(lab.result.ranked))
        thread_records = []

        def trial(task, check):
            thread_records.append(current_thread() is main_thread())
            return advisor.choose(task, check)

        with patch("octobrowse_ui.cortex.tasks.choose", trial):
            panel.render()
            self.assertFalse(panel.go.isEnabled())
            self.wait()
            self.assertIn("C1 trial", panel.why.text())
            self.assertEqual(thread_records, [False])
            self.assertEqual(panel.trail.visited, ())
            panel.inspect()
            pending = panel.pending
            panel.mode.setCurrentIndex(0)
            previous = panel.offer
            self.assertIsNone(panel.pending)
            self.wait()
            panel.deliver(pending, advisor.choose(pending))
            self.assertEqual(panel.offer, previous)
            self.assertFalse(lab.explore.cancel.isEnabled())
        with patch.object(advisor, "PATH", self.folder / "unavailable.json"):
            panel.mode.setCurrentText(advisor.TRIAL)
            self.wait()
            self.assertIn("C1 unavailable", panel.why.text())
            self.assertEqual(panel.offer, previous)
        panel.limit.setCurrentIndex(5)
        self.wait()
        for _ in range(3):
            panel.inspect()
            self.wait()
        # The lesson contains only three distinct matching passages. A
        # repeated excerpt is still available through unfiltered Original.
        self.assertEqual(len(panel.trail.visited), 3)
        self.assertFalse(panel.go.isEnabled())
        self.assertIn("No further distinct", panel.target.text())
        panel.mode.setCurrentText("Original")
        panel.inspect()
        panel.mode.setCurrentText(advisor.TRIAL)
        self.assertEqual(len(panel.trail.visited), 4)
        self.assertIn("four inspections", panel.why.text())
        panel.reset()
        lab.disable()
        self.wait()
        self.assertFalse(panel.pending)
        self.assertFalse(panel.trail.visited)

    def test_local_text_fields_and_sample_labels(self):
        self.lesson()
        lab = self.lab
        self.assertFalse(lab.explore.label.isEnabled())
        self.assertEqual(lab.explore.label.currentText(), "Primary")
        for field in lab.explore.query, lab.compare.entry:
            self.assertTrue(field.inputMethodHints() & Qt.InputMethodHint.ImhSensitiveData)
            self.assertTrue(field.inputMethodHints() & Qt.InputMethodHint.ImhNoPredictiveText)
        self.assertTrue(lab.explore.quote.tabChangesFocus())
        lab.disable()
        self.assertIn("Select a page", lab.explore.title.text())
