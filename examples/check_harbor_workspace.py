"""Exercise the fourth Harbor Post puzzle in the actual browser on disposable files."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QEvent, QStandardPaths, Qt, QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QFileDialog

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.check_trail_guide import LocalOnly, wait_for  # noqa: E402
from examples.harbor_workspace import FIRST, KEYS, REPORT, SECOND, VALUE, create, verify  # noqa: E402
from tests.live_tables_smoke import active, shot  # noqa: E402
from tests.live_trails_smoke import command, window  # noqa: E402
from tests.live_workflow_smoke import inspect_modal  # noqa: E402

WIDTHS = (1200, 821, 820, 660, 540, 390, 320)


def inspect_page(app: QApplication, folder: Path, filename: str) -> None:
    url = QUrl.fromLocalFile(str(folder / filename))
    profile = QWebEngineProfile(app)
    assert profile.isOffTheRecord()
    guard = LocalOnly(url)
    profile.setUrlRequestInterceptor(guard)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4100, -4100)
    view.resize(1200, 940)
    view.show()

    def js(expression: str):
        result = []
        page.runJavaScript(expression, 1, result.append)
        wait_for(lambda: result, "HTML check")
        return result[0]

    try:
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Local workspace")
        assert loaded == [True]
        assert not js("!!document.querySelector('script,iframe,img,object,form,[onclick]')")
        links = js("[...document.querySelectorAll('a')].map(e=>e.getAttribute('href'))")
        assert links == ([REPORT, "Harbor-Post.html"] if filename == "OPEN-ME.html" else [])
        js("document.querySelectorAll('details').forEach(el=>el.open=true)")
        delta = js("innerWidth") - view.width()
        for width in WIDTHS:
            view.resize(width - delta, 940)
            wait_for(lambda w=width: js("innerWidth") == w, "Resize practice page")
            assert not js("""[...document.querySelectorAll('html,.card,h1,summary,details,p')]
                .some(el=>el.clientWidth && el.scrollWidth > el.clientWidth + 1)"""), (filename, width)
        assert guard.requests == 1 and not guard.blocked
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def practice(browser, folder: Path):
    dashboard = browser.current_browser()
    before = (dashboard.url(), dashboard.property("document_generation"), dashboard.history().count())
    command(browser, "Table Lens")()
    lens = active(browser)

    def choose(side, name):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(folder / name), "")):
            inspect_modal(lambda: lens.from_file(side), "Preview table", lambda d: d.use.click())
        assert not lens.session.docs and lens.source(side) and not lens.source(side).item

    for i, name in enumerate((FIRST, SECOND)):
        choose(i, name)

    def match(dialog):
        dialog.choose.setCurrentIndex(0)
        dialog._apply(0)
        for i, ((a, b), (left, right)) in enumerate(zip(KEYS, dialog.controls, strict=True)):
            left.setCurrentIndex(a + 1)
            right.setCurrentIndex(b + 1)
            assert dialog.match.counts["Paired"] == (8 if i == 2 else 0)
        dialog.use.click()

    inspect_modal(lens.keys.click, "Match rows", match)
    assert lens.join.keys == KEYS
    lens.tabs.setCurrentWidget(lens.changes)
    changes = lens.changes
    assert changes.data.matches == 8 and changes.data.differences == 4 and changes.data.affected == 2
    assert [f.a for f in changes.data.fields] == [3, 4, 5]
    changes.grid.focus_cell(0, 0)
    changes.detail.focus_cell(2, 0)
    shot(lens, "changes")
    changes.inspect.click()
    assert lens.tabs.currentWidget() is lens.compare and lens.compare.pair == VALUE
    assert "row 4, cell 4" in lens.compare.address.text() and "row 10, cell 4" in lens.compare.address.text()
    lens.tabs.setCurrentWidget(lens.totals)
    totals = lens.totals
    totals.fields.a.setCurrentIndex(1)
    assert totals.fields.pair == VALUE
    for index, expected in ((0, 5400), (1, 5500), (4, 5600)):
        totals.buttons[index].click()
        assert f"{expected} g" in totals.result.text()
    totals.grid.focus_cell(5, 0)
    shot(lens, "bags")
    totals.second.click()
    assert lens.side == 1 and lens.explore.position() == (3, 3)
    assert "0.45 kg" in lens.explore.note()
    lens.reset()
    for names in (("01-April", "01-May"), ("02-April", "02-May"), ("03-Morning", "03-Evening")):
        for i, name in enumerate(names):
            choose(i, name + ".octotable")
        lens.reset()
    lens.close()
    assert browser.current_browser() is dashboard
    assert (dashboard.url(), dashboard.property("document_generation"), dashboard.history().count()) == before
    assert not browser.saved_pages.usage().copies and not browser.notes


def check():
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["OctoBrowseHarborPractice"])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-workshop-", ignore_cleanup_errors=True) as folder:
        scratch = Path(folder).resolve()
        target = scratch / "Harbor Post · 港"
        result = create(target)
        for name in ("OPEN-ME.html", REPORT):
            inspect_page(app, target, name)
        with window(scratch / "profile") as browser:
            practice(browser, target)
        assert verify(target) == result
        return dict(result, html_pages=2, widths=WIDTHS, other_requests=0, previews=8, dashboard_unchanged=True)


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    print(json.dumps(check(), sort_keys=True))
