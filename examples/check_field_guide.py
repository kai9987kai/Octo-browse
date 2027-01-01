"""Test the local examples menu, its four filters, keyboard controls and actual Back navigation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PyQt6.QtCore import QEvent, QStandardPaths, Qt, QUrl
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.check_map_guide import LocalOnly, wait_for  # noqa: E402
from examples.field_guide import GROUPS, HOME, PAGES, guide  # noqa: E402

WIDTHS = (1320, 960, 865, 864, 863, 768, 721, 720, 719, 390, 360, 320)
FILTERS = ("all", "try", "report", "study")
# Visits follow the stations in the menu. The third station combines two folders.
ORDER = ("RIDGE", "STOPS", "RETURN", "ORDER", "PAUSES", "ISLAND", "CROSSING", "BETWEEN",
         "TIMELINE", "TRAM", "REPORT", "BACKUPS", "TRANSFERS")

# Run only in the test's isolated world. The HTML files have no scripts.
READ = r"""(() => {
    const nodes=q=>[...document.querySelectorAll(q)].filter(n=>n.getClientRects().length);
    const result=[];
    for(const key of ['all','try','report','study']){
        document.getElementById(key).click();
        const bad=nodes("html,header,h1,h2,p,fieldset,label span,.route,a,.routes,footer,.note,code")
              .find(n=>n.clientWidth && n.scrollWidth>n.clientWidth+1);
        if(bad)return ['overflow',key,bad.outerHTML.slice(0,160)];
        const links=nodes('a');
        const small=links.some(n=>n.offsetWidth<43 || n.offsetHeight<43);
        const label=nodes('label span').some(n=>n.offsetHeight<43);
        if(small||label)return ['small',key];
        const empty=nodes('.route').some(n=>![...n.querySelectorAll('a')].some(a=>a.offsetHeight));
        if(empty)return ['empty',key];
        result.push([key,links.map(n=>n.pathname.split('/').pop().split('.')[0])]);
    }
    document.getElementById('all').click();
    return result;
})()"""


def inspect(app, companion: Path | None, output: Path | None):
    source = companion / HOME.name if companion else HOME
    pages = {k: companion / p.name if companion else p for k, p in PAGES.items()}
    assert source.resolve(strict=True) == source and source.read_bytes() == guide(portable=bool(companion))
    for key, page_path in pages.items():
        assert page_path.resolve(strict=True) == page_path and page_path.stat().st_size < 2 << 20
        assert page_path.read_bytes() == PAGES[key].read_bytes()

    url = QUrl.fromLocalFile(str(source))
    policy = LocalOnly(url)
    profile = QWebEngineProfile(app)
    assert profile.isOffTheRecord()
    profile.setUrlRequestInterceptor(policy)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4000, -4000)
    view.resize(1320, 1280)
    view.show()
    loaded = []
    view.loadFinished.connect(loaded.append)

    def run(script):
        result = []
        page.runJavaScript(script, 1, result.append)
        wait_for(lambda: bool(result), "No response from the field guide.")
        return result[0]

    def visit(destination, action):
        loaded.clear()
        policy.source = destination
        action()
        wait_for(lambda: loaded, "Local navigation did not finish.")
        assert loaded == [True] and view.url() == destination and policy.blocked == 0
        assert run("document.title.length>0 && document.body.innerText.length>100 && !document.querySelector('script')")

    def picture(width):
        run("scrollTo(0,0)")
        samples = run("""['.hero','.route h2','#all+span'].map(selector=>{
          const el=document.querySelector(selector), r=el.getBoundingClientRect();
          return [r.x+14,r.y+12,getComputedStyle(el).backgroundColor.match(/\\d+/g).slice(0,3).map(Number)];
        })""")

        def painted():
            frame = view.grab()
            image = frame.toImage()
            scale = image.width() / view.width()
            for x, y, color in samples:
                if list(image.pixelColor(round(x * scale), round(y * scale)).getRgb())[:3] != color:
                    return False
            if output:
                assert frame.save(str(output / f"guide-{width}.png"))
            return True

        wait_for(painted, f"Guide colors at {width}.")

    try:
        visit(url, lambda: view.load(url))
        assert not run("!!document.querySelector('iframe,object,img,form,link,[onclick]')")
        assert set(ORDER) == pages.keys()
        expected = [["all", list(ORDER)], *[[group, list(stems)] for group, stems in GROUPS.items()]]
        offset = run("innerWidth") - view.width()
        assert abs(offset) < 4
        for width in WIDTHS:
            view.resize(width - offset, 1280)
            wait_for(lambda w=width: run("innerWidth") == w, f"Window at {width}.")
            run("document.querySelector('details').open=true")
            results = run(READ)
            assert results == expected, (width, results)
            run("document.querySelector('details').open=false")
            if width in (1320, 768, 390):
                picture(width)

        view.resize(960 - offset, 1280)
        wait_for(lambda: run("innerWidth") == 960, "Reset the viewport.")
        run("document.querySelector('#all').focus()")
        for group in ("try", "report", "study", "all"):
            QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
            wait_for(lambda g=group: run("document.querySelector('input:checked').id") == g, "Filter with arrow keys.")
        run("document.querySelector('summary').focus()")
        QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Return)
        wait_for(lambda: run("document.querySelector('details').open"), "Open the desktop instructions.")
        for group in FILTERS:
            run(f"document.querySelector('#{group}').click()")
            pdf = []
            page.printToPdf(pdf.append)
            wait_for(lambda out=pdf: out, f"Print {group}.")
            data = bytes(pdf[0])
            assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF") and len(data) > 5000
            if output:
                with (output / f"guide-{group}.pdf").open("xb") as stream:
                    stream.write(data)
        assert policy.requests == 1 and policy.blocked == 0

        for index, name in enumerate(ORDER):
            path = pages[name]
            run("document.querySelector('#all').click()")
            target = QUrl.fromLocalFile(str(path))
            assert QUrl(run(f"document.links[{index}].href")) == target
            run(f"document.links[{index}].focus()")
            visit(target, lambda: QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Return))
            assert page.history().canGoBack()
            visit(url, view.back)
        assert 14 <= policy.requests <= 27 and policy.blocked == 0
        return dict(widths=WIDTHS, links=len(pages), returns=len(pages), keyboard=5, prints=4,
                    groups=[len(items) for _, items in expected], local_requests=policy.requests, other_requests=0)
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python with assertions.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--beside", type=Path, help="Check the prepared local companion folder.")
    cli.add_argument("--screenshots", type=Path, help="Write three viewport sizes and four printouts to a new folder.")
    args = cli.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    print(json.dumps(inspect(QApplication([sys.argv[0]]), args.beside.absolute() if args.beside else None,
                             args.screenshots)))
