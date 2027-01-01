"""Render only the generated three-route Share shifts example, offline in a fresh WebEngine profile."""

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
from examples import share_shifts, shift_page  # noqa: E402
from examples.check_trail_guide import LocalOnly, wait_for  # noqa: E402

WIDTHS = (1320, 1040, 821, 801, 800, 799, 768, 621, 541, 540, 539, 412, 390, 360, 320)
STATES = [
    ["p0", "+3 pp", "50% → 50%", "10% → 10%"],
    ["p1", "−0.5 pp", "50% → 43%", "10% → 17%"],
    ["p2", "0 pp", "50% → 44%", "10% → 16%"],
    ["p3", "+6.5 pp", "50% → 57%", "10% → 3%"],
]
CHECK = """
(() => {
    const visible = q => [...document.querySelectorAll(q)].filter(el=>el.getClientRects().length);
    let states=[], overflow=[];
    for (const button of document.querySelectorAll('input')){
        button.click();
        const selector = 'html,body,header,main,h1,h2,p,legend,fieldset,article,.hero,.line,.range,'+
                         '.metrics,.group,.entry';
        for (const e of visible(selector)) {
            if (e.scrollWidth > e.clientWidth+1) overflow.push([button.id,e.tagName,e.className]);
        }
        const open = visible('article');
        const groups = visible('article .group > span:nth-child(3)');
        if(open.length!==1 || groups.length!==3) return ['panels',open.length,groups.length];
        states.push([open[0].id,visible('article .metrics b')[2].textContent,
                     groups[0].textContent,groups[2].textContent]);
    }
    document.querySelector('#s2').click();
    scrollTo(0,0);
    return [states,overflow.slice(0,5)];
})()
"""


def check(app: QApplication, path: Path, output: Path | None) -> dict:
    path.write_bytes(shift_page.render(share_shifts.example(), True))
    url = QUrl.fromLocalFile(str(path))
    guard = LocalOnly(url)
    profile = QWebEngineProfile(app)
    assert profile.isOffTheRecord()
    profile.setUrlRequestInterceptor(guard)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4200, -4200)
    view.resize(1320, 1110)
    view.show()

    def js(source):
        result = []
        page.runJavaScript(source, 1, result.append)
        wait_for(lambda: result, "Read the local exercise")
        return result[0]

    def paint(width: int):
        points = js("""['.hero','label[for=s2]'].map(name=>{
            const el=document.querySelector(name), box=el.getBoundingClientRect();
            const color=getComputedStyle(el).backgroundColor.match(/[0-9]+/g).map(Number);
            return [box.left+10,box.top+box.height/2,color];
        })""")

        def ready():
            frame = view.grab()
            image = frame.toImage()
            scale = image.width() / view.width()
            for x, y, expected in points:
                if not 0 <= y < view.height():
                    return False
                color = image.pixelColor(round(x * scale), round(y * scale))
                if max(abs(a - b) for a, b in zip(color.getRgb()[:3], expected, strict=True)) > 2:
                    return False
            if output:
                assert frame.save(str(output / f"shares-{width}.png"))
            return True

        wait_for(ready, f"Render selected tie at {width}")

    try:
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Open generated exercise")
        assert loaded == [True]
        assert not js("!!document.querySelector('script,iframe,form,a,img,object,[onclick]')")
        assert js("document.querySelector('.big').textContent") == "6%"
        delta = js("innerWidth") - view.width()
        for width in WIDTHS:
            view.resize(width - delta, 1110)
            wait_for(lambda w=width: js("innerWidth") == w, "Set report width")
            result = js(CHECK)
            assert result == [STATES, []], (width, result)
            if width in (1320, 768, 390):
                paint(width)
        js("document.querySelector('#s2').focus()")
        for n in (3, 0, 1, 2, 3, 0):
            QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
            wait_for(lambda i=n: js("document.querySelector(':checked').id") == f"s{i}", "Keyboard scenario")
        pdf = []
        page.printToPdf(pdf.append)
        wait_for(lambda: pdf, "Print from the starting scenario")
        raw = bytes(pdf[0])
        assert raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF") and len(raw) >= 5000
        if output:
            with (output / "shares.pdf").open("xb") as stream:
                stream.write(raw)
        assert guard.requests == 1 and not guard.blocked
        return dict(widths=WIDTHS, states=STATES, painted=[1320, 768, 390], keyboard=6, local=1, external=0, pdf=True)
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python without optimization.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--screenshots", type=Path, help="Save three screenshots and the print output in a new folder.")
    opts = cli.parse_args()
    if opts.screenshots:
        opts.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    qt = QApplication(["OctoBrowseSharesCheck"])
    qt.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="shares-") as tmp:
        print(json.dumps(check(qt, Path(tmp).resolve() / "Shares.html", opts.screenshots)))
