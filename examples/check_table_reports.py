"""Exercise both visual report paths on synthetic, local inputs without opening a web page."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from time import monotonic
from unittest.mock import patch

from PyQt6.QtCore import QBuffer, QIODevice, QStandardPaths, Qt, QTimer
from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QScrollArea

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples import report_forms as forms, table_reports as ui  # noqa: E402
from examples import report_pairs, share_shifts, table_history  # noqa: E402
from octobrowse.table_files import pack  # noqa: E402
from octobrowse.tables import Table  # noqa: E402


def settle(page: ui.Workspace) -> None:
    deadline = monotonic() + 30
    while page.job is not None and monotonic() < deadline:
        QTest.qWait(10)
    assert page.job is None
    QTest.qWait(20)


def ready(page: ui.Workspace) -> forms.Review:
    settle(page)
    assert page.result is not None and page.stack.currentWidget() == page.output, page.editor.notice.text()
    return page.result


def add(page: ui.Workspace, files: list[Path], *, cancel: bool = False) -> None:
    with patch.object(QFileDialog, "getOpenFileNames", return_value=([str(p) for p in files], "")):
        page.editor.add.click()
        if cancel:
            assert page.job is not None
            page.cancel.click()
        settle(page)


def exchange(page: ui.Workspace, path: Path) -> None:
    data = page.result.html
    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
        QTest.keyClick(page.window(), Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        assert path.read_bytes() == data and "verified" in page.message.text()
        assert "every finding" in page.message.text()
        path.write_bytes(b"Changed")
        page.save.click()
        assert path.read_bytes() == b"Changed" and "in use" in page.message.text()
    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
        page.check.click()
        assert "differs" in page.message.text()
        path.write_bytes(data)
        page.check.click()
        assert "Exact match" in page.message.text()
        path.write_bytes(data + b"\n")
        page.check.click()
        assert "differs" in page.message.text()


def inspect(page: ui.Workspace, expected: str, count: int) -> None:
    """Use the actual modal dialog, then Escape back to the same evidence row."""
    seen = []
    before = page.origins()

    def examine():
        viewer = QApplication.activeModalWidget()
        if isinstance(viewer, ui.OriginalRows):
            seen.append((viewer.field.toPlainText(), viewer.values.sheet.rows))
            QTest.keyClick(viewer.values, Qt.Key.Key_Escape)
        elif viewer:
            viewer.close()

    assert page.original.isEnabled() and before
    QTimer.singleShot(70, examine)
    page.original.click()
    (reading, values), = seen
    assert reading == expected and len(values) == count and page.origins() == before
    assert values == forms.inspect(page.editor.sources, before, rates=page.editor.rates)


def capture(window: ui.Reports, dest: Path | None, name: str) -> None:
    QTest.qWait(50)
    if dest is not None:
        path = dest / f"{name}.png"
        assert path.resolve() == path and not path.exists()
        buffer = QBuffer()
        assert buffer.open(QIODevice.OpenModeFlag.WriteOnly) and window.grab().save(buffer, "PNG")
        assert buffer.size() > 3000
        with path.open("xb") as file:
            file.write(buffer.data())


def compare_fields(page: ui.Workspace, dest: Path | None, label: str) -> int:
    before, html = page.origins(), page.result.html
    rates = page.editor.rates
    seen, errors = [], []

    def examine():
        viewer = QApplication.activeModalWidget()
        try:
            assert isinstance(viewer, ui.FieldComparison)
            assert viewer.picker.currentIndex() == 0
            assert viewer.picker.count() == (1 if rates else 3)
            rows = viewer.current
            assert all(r.address_a and r.address_b for r in rows)
            assert len(rows) == (3 if rates else 6)
            first, second = (v.toPlainText() for v in viewer.readings)
            if rates:
                assert first.endswith("\n96") and second.endswith("\n72")
                assert [r.delta for r in rows] == ["", "−24", "−40"]
            else:
                assert first.endswith("row 4, cell 4\n800 g") and second.endswith("row 10, cell 4\n0.95 kg")
                assert rows[4].basis == "Heading" and rows[4].delta == "+5 min" and rows[3].delta == "+150 g"
            capture(viewer, dest, label + "-pair")
            QTest.keyClick(viewer.only, Qt.Key.Key_Space)
            assert len(viewer.current) == 2 and all(r.attention for r in viewer.current)
            if not rates:
                QTest.keyClick(viewer.picker, Qt.Key.Key_Down)
                assert all(r.state == "Check A" and not r.address_b for r in viewer.current)
                assert len(viewer.current) == 2 and "No paired field" in viewer.readings[1].toPlainText()
                viewer.only.click()
                assert viewer.current[3].state == "Same amount" and viewer.current[3].delta == "0 g"
                viewer.picker.setCurrentIndex(2)
                assert viewer.current[3].delta == "−150 g"
            seen.append(viewer.picker.count())
            QTest.keyClick(viewer.values, Qt.Key.Key_Escape)
        except Exception as exc:
            errors.append(exc)
        finally:
            if viewer is not None:
                viewer.close()

    assert page.pair_button.isEnabled() and before
    QTimer.singleShot(80, examine)
    page.pair_button.click()
    if errors:
        raise errors[0]
    assert page.origins() == before and page.result.html == html
    return seen[0]


def exercise(window: ui.Reports, folder: Path, dest: Path | None, rates: bool) -> dict:
    index = int(rates)
    window.tabs.setCurrentIndex(index)
    page = window.pages[index]
    scroll = page.editor.scroll
    assert isinstance(scroll, QScrollArea)
    edit = page.editor
    sample = forms.practice(rates)
    label = "shares" if rates else "editions"
    html = (ROOT / "docs/tables" / ("SHIFTS.html" if rates else "BETWEEN.html")).read_bytes()
    aggregate = forms.prepare(sample, rates=rates, details=False).html
    assert aggregate != html and all(s.table.fingerprint.encode() not in aggregate for s in sample)
    assert (b"Ridge" if rates else b"North") not in aggregate
    assert not edit.review.isEnabled()
    edit.example.setFocus()
    QTest.keyClick(edit.example, Qt.Key.Key_Space)
    assert edit.sources == sample and edit.review.isEnabled() and not edit.example.isEnabled()
    widths = [1040, 800, 680, 540, 1040]
    for w in widths:
        window.resize(w, 785 if w == 1040 else 575)
        QTest.qWait(30)
        assert window.width() == w, window.width()
        assert not scroll.horizontalScrollBar().maximum(), (w, scroll.horizontalScrollBar().maximum())
        assert edit.review.visibleRegion().boundingRect() == edit.review.rect()
        for box in edit.fields:
            assert box.width() >= 80 and box.isVisible() and box.accessibleName()
    capture(window, dest, label + "-inputs")
    edit.review.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert ready(page).html == aggregate and not page.details.isChecked()
    assert not page.summary.tabKeyNavigation() and not page.grid.tabKeyNavigation()
    assert page.grid.sheet.rows == page.result.items[0].rows
    QTest.keyClick(page.summary, Qt.Key.Key_Down)
    assert page.grid.sheet.rows == page.result.items[1].rows
    page.search.setText("not found in exercise")
    assert not page.visible and not page.grid.sheet.rows and not page.pair_button.isEnabled()
    QTest.keyClick(window, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
    assert page.search.hasSelectedText()
    page.search.setText("nearest tie" if rates else "returned")
    assert len(page.visible) == 1 and page.grid.sheet.rows == page.visible[0].rows
    rows = page.grid.sheet.rows
    if rates:
        assert page.visible[0].overview[1:3] == ("73.6%", "73.6%")
        assert [(r[0], r[2]) for r in rows] == [("Town", "44%"), ("Island", "40%"), ("Ridge", "16%")]
        page.search.setText("ridge")
        assert len(page.visible) == 4 and page.grid.sheet.rows == (page.visible[0].rows[0],)
        assert page.origins() == ((0, 2), (1, 0))
        inspect(page, "18", 6)
        page.search.setText("nearest tie")
    else:
        assert [r[2] for r in rows] == ["800 g", "0.95 kg", "0.8 kg"]
        assert [r[3] for r in rows] == ["row 4, cell 4", "row 10, cell 4", "row 2, cell 1"]
        page.grid.focus_cell(1, 2)
        assert page.origins() == ((1, 8),)
        inspect(page, "0.95 kg", sample[1].table.width)
    pairs = compare_fields(page, dest, label)
    exchange(page, folder / (label + "-public.html"))
    page.details.setFocus()
    page.grid.focus_cell(1, 2)
    origins = page.origins()
    QTest.keyClick(page.details, Qt.Key.Key_Space)
    assert ready(page).html == html and len(page.visible) == 1 and page.grid.sheet.rows == rows
    assert page.origins() == origins
    exchange(page, folder / (label + "-details.html"))
    page.search.clear()
    page.summary.focus_cell(2, 0)
    assert page.grid.sheet.rows == rows
    page.scope()
    for w in widths:
        window.resize(w, 785 if w == 1040 else 575)
        QTest.qWait(30)
        assert window.width() == w and not page.scroll.horizontalScrollBar().maximum()
        assert all(b.visibleRegion().boundingRect() == b.rect() for b in (page.save, page.check, page.details))
        assert page.pair_button.isEnabled() and page.pair_button.width() >= page.pair_button.sizeHint().width()
        if rates and w == 1040:
            assert not page.summary.verticalScrollBar().maximum()
        assert page.grid.sheet.rows == rows
    capture(window, dest, label + "-output")
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert page.result is None and not page.grid.sheet.rows and not page.details.isChecked()
    edit.clear.click()
    assert edit.sources == () and not edit.grid.sheet.rows and not edit.review.isEnabled()
    inputs = folder / label
    (share_shifts if rates else table_history).samples(inputs)
    paths = [inputs / s.name for s in sample]
    add(page, paths, cancel=True)
    assert not edit.sources and "Cancelled" in edit.notice.text()
    add(page, paths + [paths[0]] * 12)
    assert not edit.sources
    invalid = inputs / "invalid.csv"
    invalid.write_bytes(b"\xff")
    add(page, [paths[0], invalid])
    assert not edit.sources and not edit.grid.sheet.rows
    with patch.object(QFileDialog, "getOpenFileNames", return_value=([str(p) for p in paths[::-1]], "")):
        QTest.keyClick(window, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier)
    settle(page)
    assert [s.table for s in edit.sources] == [s.table for s in sample[::-1]]
    for i in range(len(sample)):
        edit.files.focus_cell(len(sample) - 1, 0)
        for _ in range(len(sample) - 1 - i):
            edit.previous.click()
    assert [s.table for s in edit.sources] == [s.table for s in sample]
    edit.files.focus_cell(0, 0)
    edit.next.click()
    edit.previous.click()
    assert [s.table for s in edit.sources] == [s.table for s in sample]
    edit.review.click()
    settle(page)
    assert page.result is None and "Key 1" in edit.notice.text()
    for choice, column in zip(edit.fields, sample[0].columns, strict=True):
        choice.setCurrentIndex(column + 1)
    edit.autofill.click()
    assert edit.sources == sample, [s.columns for s in edit.sources]
    edit.files.focus_cell(1, 0)
    edit.fields[-1].setCurrentIndex(sample[1].columns[0] + 1)
    edit.review.click()
    settle(page)
    assert page.result is None and "distinct" in edit.notice.text()
    edit.fields[-1].setCurrentIndex(sample[1].columns[-1] + 1)
    edit.review.click()
    assert ready(page).html == aggregate
    page.details.click()
    assert ready(page).html == html
    page.back.click()
    if rates:
        for value, title in ((5.99, "B stays higher"), (6, "Reachable tie, no switch"), (6.01, "The lead can switch")):
            edit.limit.setValue(value)
            edit.review.click()
            assert ready(page).title.startswith(title)
            assert ("outside limit" in page.result.items[2].overview[0]) == (value < 6)
            page.back.click()
    edit.files.focus_cell(0, 0)
    edit.remove.click()
    assert len(edit.sources) == len(sample) - 1 and not edit.review.isEnabled()
    snapshot = inputs / "copy.octotable"
    snapshot.write_bytes(pack(sample[0].table).encode())
    add(page, [snapshot])
    assert edit.sources[-1].table == sample[0].table
    edit.clear.click()
    assert edit.grid.sheet.rows == () and all(f.count() == 0 for f in edit.fields)
    edit.header.setChecked(False)
    add(page, [paths[0]])
    assert len(edit.sources[0].table.rows) == len(sample[0].table.rows) + 1
    edit.clear.click()
    return {"overview_sha256": hashlib.sha256(aggregate).hexdigest(),
            "detail_sha256": hashlib.sha256(html).hexdigest(), "widths": widths,
            "selected": len(rows), "cancelled": True, "modified_refused": True, "source_dialog": True, "keys": 5,
            "field_pairs": pairs}


def boundaries() -> None:
    sample = forms.practice(False)
    renamed = Table.flat([["Pier", "Shift", "Bag", "Weight"], ["North", "Dawn", "Gold", "1 kg"]])
    ambiguous = Table.flat([["Pier", "Shift", "Bag", "Mass", "Mass"], ["N", "D", "B", "3 g", "2 g"]])
    manual = forms.Source("not used", renamed, (1, -1, -1, 3)).fill_from(sample[0])
    assert manual.columns == (1, -1, 2, 3)
    missing = forms.Source("not used", ambiguous, (-1,) * 4).fill_from(sample[0])
    assert missing.columns == (0, 1, 2, -1)
    first = Table.flat([["Key", "Value"], ["", "<script>"], ["X", "1 g"], ["X", "2 g"]])
    second = Table.flat([["Key", "Value"], ["Y", "3"], ["X", "1 g"]])
    a = forms.Source("private file.csv", first, (0, -1, -1, 1))
    b = replace(a, table=second)
    review = forms.prepare((a, b, b), rates=False, details=True)
    assert "Incomplete key rows  1" in review.title and b"<script>" not in review.html
    assert b"private file" not in review.html and b"&lt;script&gt;" in review.html
    assert len(review.items[0].rows) == 4 and review.items[1].rows[0][3] == "No source row"
    assert review.items[1].origins[0] == () and review.items[0].origins[:2] == (((0, 1),), ((0, 2),))
    assert review.items[-1].overview[0] == "Incomplete"
    long = forms.prepare((b,) * 12, rates=False, details=True)
    assert len(long.items) == 2 and all(len(item.rows) == 12 for item in long.items)
    assert report_pairs.choices(review.items[0], 0, rates=False) == ((), 0)
    assert report_pairs.choices(review.items[0], 3, rates=False) == ((((1, 1), (2, 1)),), 0)
    assert report_pairs.choices(review.items[1], 0, rates=False) == ((), 0)
    assert report_pairs.choices(review.items[-1], 0, rates=False) == ((), 0)
    assert len(report_pairs.choices(long.items[0], 11, rates=False)[0]) == 66
    assert report_pairs.choices(long.items[0], 11, rates=False)[1] == 65
    for pair in (((0, 0), (1, 1)), ((0, 1), (1, 1)), ((0, 2), (1, 1)), ((1, 0), (2, 1))):
        try:
            report_pairs.compare((a, b, b), pair, rates=False)
        except ValueError:
            continue
        raise AssertionError("Blank, repeated or unrelated key was accepted.")
    before = Table.flat([["ID", "Mass", "X", "X", "Cost"], ["A", "1 g", "a", "b", "2 kg"]])
    after = Table.flat([["ID", "Load", "X", "Cost", "Mass"], ["A", "2 g", "a", "2 h", "1 g"]])
    diff = report_pairs.compare((replace(a, table=before), replace(b, table=after)), ((0, 0), (1, 0)), rates=False)
    assert [r.state for r in diff] == ["Same", "Changed", "Check units", "Check A", "Check A", "Check B", "Check B"]
    assert diff[1].name == "Mass → Load" and diff[1].basis == "Value" and diff[1].delta == "+1 g"
    assert len({r.address_a for r in diff if r.address_a}) == before.width
    assert len({r.address_b for r in diff if r.address_b}) == after.width
    # An unused field remains inspectable locally without silently expanding either export.
    marker = "SpareAnnotation-Z3F67Q"
    private = tuple(forms.Source(f"NonsharedLocalFilename{i}.csv", Table.flat([
        ["ID", "Hours", "Comment"], ["A", f"{i} h", marker + str(i)],
    ]), (0, -1, -1, 1)) for i in range(12))
    for details in (False, True):
        report = forms.prepare(private, rates=False, details=details)
        candidates, _ = report_pairs.choices(report.items[0], 0, rates=False)
        assert len(candidates) == 66
        for pair in candidates:
            field, = (f for f in report_pairs.compare(private, pair, rates=False) if f.name == "Comment")
            assert (field.a, field.b) == tuple(marker + str(i) for i, _ in pair)
        assert marker.encode() not in report.html and b"NonsharedLocalFilename" not in report.html


def check(dest: Path | None) -> dict:
    if dest:
        assert dest.absolute() == dest.resolve() and dest.parent.is_dir()
        dest.mkdir()
    boundaries()
    app = QApplication([sys.argv[0]])
    # The Windows offscreen backend can start without a font database. Use the system UI
    # font for this process alone so the layout test measures text and not placeholder boxes.
    if sys.platform == "win32" and app.platformName() == "offscreen" and not QFontDatabase.families():
        fonts = QStandardPaths.standardLocations(QStandardPaths.StandardLocation.FontsLocation)
        for name in ("segoeui.ttf", "seguisb.ttf", "segoeuib.ttf"):
            assert QFontDatabase.addApplicationFont(str(Path(fonts[0]) / name)) >= 0
        app.setFont(QFont("Segoe UI", 10))
    form = ui.Reports()
    form.show()
    try:
        with tempfile.TemporaryDirectory(prefix="report-") as loc:
            result = {}
            for is_rate, key in ((False, "history"), (True, "rates")):
                form.set_theme(is_rate)
                result[key] = exercise(form, Path(loc).resolve(), dest, is_rate)
            form.pages[1].editor.load_example()
            form.pages[1].editor.review.click()
            assert form.pages[1].job
            form.close()
            app.processEvents()
            settle(form.pages[1])
            assert form.pages[1].result is None
        assert not any(k.startswith("PyQt6.QtWebEngine") for k in sys.modules)
        return dict(result, no_web_engine=True, close_during_work=True, themes=2)
    finally:
        form.shutdown()
        form.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="Create a new folder with four fictional views.")
    print(json.dumps(check(parser.parse_args().screenshots)))
