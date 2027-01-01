"""Render only a newly generated fictional Between editions report in a temporary, offline profile."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QEvent, QStandardPaths, Qt, QUrl
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples import history_page, table_history  # noqa: E402
from examples.check_trail_guide import LocalOnly, wait_for  # noqa: E402

WIDTHS = (1320, 1040, 821, 820, 768, 621, 540, 501, 500, 499, 412, 390, 360, 320)
FILTERS = {"all": 10, "returned": 1, "different": 1, "steady": 5, "review": 3}

TEST = """
(() => {
    const all = q => [...document.querySelectorAll(q)];
    const visible = q => all(q).filter(e => e.getClientRects().length);
    const states = {}, errors = [];
    for (let input of all('input')) {
        input.click();
        states[input.id] = visible('article').length;
        for (let row of visible('article')) {
            if (input.id !== 'all' && row.className.toLowerCase() !== input.id) errors.push(row.className);
        }
        const test = 'html,header,main,h1,h2,p,fieldset,article,.line,.series,.edition,.reading,.stats,.receipt';
        for (const el of visible(test)) {
            if (el.clientWidth && el.scrollWidth > el.clientWidth + 1)
                errors.push([input.id,el.tagName,el.className,el.scrollWidth,el.clientWidth]);
        }
    }
    document.getElementById('all').click();
    return [states, errors.slice(0,4)];
})()
"""


def check(app: QApplication, path: Path, output: Path | None) -> dict:
    path.write_bytes(history_page.render(table_history.example(), details=True))
    url = QUrl.fromLocalFile(str(path))
    guard = LocalOnly(url)
    profile = QWebEngineProfile(app)
    assert profile.isOffTheRecord()
    profile.setUrlRequestInterceptor(guard)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4100, -4100)
    view.resize(1320, 1020)
    view.show()

    def js(expression: str):
        result = []
        page.runJavaScript(expression, 1, result.append)
        wait_for(lambda: result, "Wait for local report")
        return result[0]

    def shot(name: str) -> None:
        # Layout can precede composition by several frames. Check two painted bands
        # rather than assuming a fixed delay makes the current viewport visible.
        top = name.startswith("history")
        query = ".stats .Returned,.stats .Different" if top else ".Returned .change,.Different .change"
        pixels = js(f"""[...document.querySelectorAll('{query}')].slice(0,2).map(el => {{
            const box = el.getBoundingClientRect();
            return [box.left + 24, box.top + 1.5,
                getComputedStyle(el).borderTopColor.match(/[0-9]+/g).slice(0,3).map(Number)];
        }})""")
        assert len(pixels) == 2

        def painted():
            frame = view.grab()
            image = frame.toImage()
            scale = image.width() / view.width()
            for x, y, color in pixels:
                if not 0 <= y < view.height():
                    return False
                if list(image.pixelColor(round(x * scale), round(y * scale)).getRgb())[:3] != color:
                    return False
            if output:
                assert frame.save(str(output / (name + ".png")))
            return True

        wait_for(painted, "No matching rendered frame for " + name)

    try:
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Open local example")
        assert loaded == [True]
        assert not js("!!document.querySelector('script,iframe,form,a,img,object,[onclick]')")
        assert js("[...document.querySelectorAll('dd')].map(e=>+e.textContent)") == [1, 1, 5, 3]
        assert js("[...document.querySelectorAll('.Returned .reading bdi')].map(e=>e.textContent)") == [
            "800 g", "0.95 kg", "0.8 kg"]
        assert js("[...document.querySelectorAll('.Returned .reading small:first-of-type')].map(e=>e.textContent)") == [
            "row 4, cell 4", "row 10, cell 4", "row 2, cell 1"]
        delta = js("innerWidth") - view.width()
        for width in WIDTHS:
            view.resize(width - delta, 1020)
            wait_for(lambda w=width: js("innerWidth") == w, "Set viewport width")
            result = js(TEST)
            assert result == [FILTERS, []], (width, result)
            if width in (1320, 768, 390):
                js("scrollTo(0,0)")
                shot(f"history-{width}")
                js("document.querySelector('fieldset').scrollIntoView()")
                shot(f"rows-{width}")
        js("document.getElementById('all').focus()")
        for name in ("returned", "different", "steady", "review", "all", "returned"):
            QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
            wait_for(lambda n=name: js("document.querySelector(':checked').id") == n, "Filter by " + name)
        assert js("[...document.querySelectorAll('article')].filter(e=>e.offsetWidth).length") == 1
        pdf = []
        page.printToPdf(pdf.append)
        wait_for(lambda: pdf, "Print while filtered")
        raw = bytes(pdf[0])
        assert raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF") and len(raw) >= 5000
        if output:
            with (output / "between.pdf").open("xb") as stream:
                stream.write(raw)
        assert guard.requests == 1 and not guard.blocked
        return dict(widths=WIDTHS, filters=FILTERS, keyboard=6, printed_while_filtered=True, painted=[1320, 768, 390],
                    local=1, external=0)
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--screenshots", type=Path, help="Save screenshots and a PDF in a new folder.")
    args = cli.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    qt = QApplication(["OctoBrowseHistoryCheck"])
    qt.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-history-") as folder:
        print(json.dumps(check(qt, Path(folder).resolve() / "Between.html", args.screenshots)))
