"""Exercise the native picker and research worker at the actual Saved Pages limits.

Runs with a temporary SQLite library, real Qt controls and a stub window that has no network
surface. It never opens a browser profile. These are end-to-end timings, separate from the
frozen 64-item ranking benchmark.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sqlite3
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt, QTimer, qVersion
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog

from octobrowse.cortex.budget import MAX_CANDIDATES, MAX_SCAN, MAX_TOTAL
from octobrowse.cortex.sources import Document
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, SavedPages
from octobrowse_ui.cortex.lab import ResearchLab
from octobrowse_ui.cortex.views import SavedPicker
from tests.test_cortex_ui import Window

QUESTION = "How many nests did the coastal survey report in May?"
SIZE = MAX_TOTAL_CHARS // MAX_COPIES
CHOSEN = MAX_TOTAL // SIZE


def page(number: int) -> ReadablePage:
    first = f"Station {number} · Málaga. The coastal survey reported {30 + number % 42} nests in May 2026."
    para = f"\n\nSection {number}. Counts at the jetty came from the early tide survey on the outer shore."
    body = first + para * ((SIZE - len(first) - 80) // len(para))
    text = body + "\n\n" + "a" * (SIZE - len(body) - 2)
    return ReadablePage(text, f"Survey {number:03} · coast", f"https://atlas.example.test/field/{number // 2}")


def elapsed(start: float) -> float:
    return round(1000 * (time.perf_counter() - start), 3)


def check(lab: ResearchLab, saved: SavedPages) -> dict:
    usage = saved.usage()
    assert usage.copies == MAX_COPIES and usage.characters == MAX_TOTAL_CHARS
    initial = saved.revision_token()
    start = time.perf_counter()
    tracemalloc.start()
    hits = saved.version_catalog()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert len(hits) == MAX_COPIES and all(not hit.snippet for hit in hits)
    report = {"copies": usage.copies, "characters": usage.characters, "catalog_traced_peak_bytes": peak,
              "catalog_traced_ms": elapsed(start)}
    start = time.perf_counter()

    def select(dialog: SavedPicker, count: int = CHOSEN) -> QDialog.DialogCode:
        report["picker_construct_ms"] = elapsed(start)
        assert dialog.list.count() == MAX_COPIES
        dialog.filter.setText("Survey 249")
        assert dialog.list.count() == 1
        dialog.filter.clear()
        dialog.pair.click()
        assert len(dialog.selected()) == 2
        for index in range(count):
            dialog.list.item(index).setSelected(True)
        assert dialog.choose.isEnabled() and len(dialog.selected()) == CHOSEN
        assert not read.called
        return QDialog.DialogCode.Accepted

    with patch.object(saved, "get", wraps=saved.get) as read, patch.object(SavedPicker, "exec", select):
        lab.choose_saved()
        report["choose_ms"] = elapsed(start)
        assert read.call_count == CHOSEN
        docs = lab.selection.documents
        assert len(docs) == CHOSEN and sum(len(d.text) for d in docs) == MAX_TOTAL
        assert [d.generation for d in docs] == [h.id for h in hits[:CHOSEN]]
        assert all(isinstance(d, Document) for d in docs)
        report.update(selected=len(docs), selected_characters=MAX_TOTAL, body_reads_before_confirmation=0,
                      body_reads_on_accept=read.call_count)
        for _ in range(20):
            lab.audit_saved()
        assert read.call_count == CHOSEN
        report["unchanged_audit_reads_20"] = read.call_count - CHOSEN

    lab.explore.order.setCurrentIndex(1)
    lab.explore.query.setText(QUESTION)
    beats = [time.perf_counter()]
    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(lambda: beats.append(time.perf_counter()))
    timer.start()
    start = time.perf_counter()
    lab.search()
    report["search_dispatch_ms"] = elapsed(start)
    while lab.queue.active and time.perf_counter() - start < 18:
        QTest.qWait(5)
    timer.stop()
    beats.append(time.perf_counter())
    report["worker_and_render_ms"] = elapsed(start)
    report["largest_timer_interval_ms"] = round(max(b - a for a, b in zip(beats, beats[1:], strict=False)) * 1000, 3)
    report["ticks"] = len(beats) - 2
    result = lab.result
    assert result and result.scanned == MAX_SCAN and result.clipped and len(result.ranked) == MAX_CANDIDATES
    assert all(lab.selection.resolves(r.part) for r in result.ranked)
    report.update(scanned=result.scanned, ranked=len(result.ranked), clipped=result.clipped,
                  identities_sha256=hashlib.sha256("".join(r.part.source.fingerprint + str(r.part.start)
                                                  for r in result.ranked).encode()).hexdigest())
    previous = lab.selection
    with patch.object(SavedPicker, "exec", lambda d: (d.list.setCurrentRow(CHOSEN), QDialog.DialogCode.Accepted)[1]):
        lab.choose_saved()
    assert lab.selection == previous and lab.result is result and "exceeds" in lab.status.text()
    report["capacity_failure_preserved_result"] = True
    assert saved.revision_token() == initial
    report["writes_by_lab"] = 0
    lab.search()
    lab.cancel()
    start = time.perf_counter()
    while lab.queue.active and elapsed(start) < 5000:
        QTest.qWait(5)
    assert not lab.queue.active and not lab.result and lab.selection == previous
    report["cancel_to_quiescence_ms"] = elapsed(start)
    return report


def run(fts: bool) -> dict:
    with tempfile.TemporaryDirectory(prefix="octo-capacity-") as name:
        root = Path(name)
        window = Window(root)
        window.saved_pages.close()
        saved = window.saved_pages = SavedPages(root / "pages.sqlite", enable_fts=fts)
        lab = ResearchLab(window)
        window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, lab)
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        window.move(-4000, -4000)
        window.resize(1050, 760)
        window.show()
        lab.present()
        lab.enable()
        try:
            started = time.perf_counter()
            for n in range(MAX_COPIES):
                saved.save(page(n), private=False, now=1_800_000_000 + n)
            seconds = elapsed(started)
            QApplication.processEvents()
            report = check(lab, saved)
            return {**report, "fts5": saved.fts_enabled, "populate_ms": seconds}
        finally:
            window.shutting_down = True
            lab.shutdown()
            if lab.queue.active:
                assert lab.queue.active.wait(15000)
            saved.close()
            window.close()
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    if sys.flags.optimize:
        raise ValueError("Run with assertions enabled.")
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("output", type=Path)
    options = arguments.parse_args()
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["capacity"])
    app.setQuitOnLastWindowClosed(False)
    receipt = {"python": platform.python_version(), "os": platform.platform(), "qt": qVersion(),
               "platform": app.platformName(), "sqlite": sqlite3.sqlite_version, "fts_requested": run(True),
               "fts_disabled": run(False)}
    assert receipt["fts_requested"]["identities_sha256"] == receipt["fts_disabled"]["identities_sha256"]
    with options.output.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(json.dumps(receipt, indent=2) + "\n")
    print("Both catalogs and maximum-size selections passed.")
