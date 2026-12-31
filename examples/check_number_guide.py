"""Exercise the original script-free ferry guide and report in a disposable, network-blocked browser."""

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
sys.path.insert(0, str(ROOT / "examples"))
from check_trail_guide import LocalOnly, wait_for  # noqa: E402

WIDTHS = (1320, 1080, 901, 900, 899, 768, 741, 740, 739, 541, 471, 470, 469, 390, 360, 320)
READINGS = ["1.5 h", "90 min", "75 min", "No field", "2 fields", "60 minutes", "55 min"]
CHANGES = ["First reading", "Equivalent value", "−15 min", "No field", "Repeated label", "After a gap", "−5 min"]
CHECK = """
(() => {
  const all = q => Array.from(document.querySelectorAll(q));
  // The 6.8 renderer returns geometry even for display:none SVG groups.
  const visible = q => all(q).filter(x=>x.getClientRects().length && getComputedStyle(x).display!=='none');
  function room() {
    const items = visible('html,main,section,.hero,.deck,.measure,.route,.pick,label,.quote,li,article,.pair');
    return items.filter(el => el.scrollWidth > el.clientWidth+1).map(el => el.className || el.tagName);
  }
  const result={editions:[],limits:[],lists:[]};
  for (let i=0; i<7; i++) {
    document.getElementById('edition'+i).click();
    const articles = visible('article');
    const focus = visible('g.layer');
    if(articles.length!==1 || focus.length!==1 || !focus[0].classList.contains('edition'+i)) return 'selection'+i;
    const article=articles[0];
    const details=article.querySelector('details');
    details.open=true;
    result.editions.push([+article.dataset.edition, article.querySelector('.reading').innerText,
      article.querySelector('.delta').innerText, visible('article mark').map(el=>el.innerText)]);
    if (room().length) return {overflow:room(), edition:i};
    details.open=false;
  }
  for (let i=0; i<3; i++) {
    document.getElementById('limit'+i).click();
    const info = visible('[data-limit]');
    const line = visible('.threshold');
    if(info.length!==1 || line.length!==1 || !line[0].classList.contains('limit'+i)) return 'limit'+i;
    result.limits.push([+info[0].dataset.limit,parseInt(info[0].innerText),
      info[0].innerText.includes('Edition 3 crosses'), line[0].getAttribute('d')]);
    document.getElementById('list'+i).click();
    const lists=visible('[data-list]');
    if(lists.length!==1) return 'list'+i;
    const rows = visible('li');
    result.lists.push([+lists[0].dataset.list, rows.length, rows.filter(el=>el.innerText.includes('Included')).length,
      lists[0].innerText.includes('utm_source=paper'),lists[0].innerText.includes('×2')]);
    if (room().length) return {overflow:room(), list:i};
  }
  if (all('.dot').length!==5 || all('.gap').length!==2 || all('.series').length!==3 ||
      !document.querySelector('.pair').innerText.includes('+5 min')) return 'chart';
  for (const id of ['edition2','limit1','list0']) document.getElementById(id).click();
  return result;
})()
"""
EXPECTED = {
    "editions": [
        [i + 1, raw, CHANGES[i], ["Crossing time: " + value for value in (
            [] if i == 3 else ["65 min", "80 min"] if i == 4 else [raw])]]
        for i, raw in enumerate(READINGS)
    ],
    "limits": [[60, 2, False, "M44 145H574"], [75, 3, True, "M44 85H574"], [90, 5, False, "M44 25H574"]],
    "lists": [[0, 4, 4, True, False], [1, 3, 3, False, True], [2, 3, 2, False, True]],
}
TABLE = """
(() => {
  const root=document.documentElement;
  if (root.scrollWidth > root.clientWidth+1 || document.querySelector('input') ||
      document.body.innerText.includes('https://') || document.querySelectorAll('svg circle').length!==5 ||
      document.querySelectorAll('th[scope=row]').length!==7) return [];
  return Array.from(document.querySelectorAll('tbody tr'),row => [row.cells[0].innerText,
      row.cells[2].innerText, row.cells[4].innerText]);
})()
"""


BETWEEN = """
(() => {
  const all = q => Array.from(document.querySelectorAll(q));
  const layout = all('html,main,section,ul,li,ol,small,.value,details,summary');
  if (layout.some(el => el.scrollWidth > el.clientWidth + 1)) return 'overflow';
  if (document.body.innerText.includes('https://') || all('input,[onclick]').length) return 'unexpected data';
  return [all('ul b').map(n=>n.innerText),all('section').map(card=>[
    card.querySelector('.state').innerText,card.querySelector('details').open,
    Array.from(card.querySelectorAll('strong'),n=>n.innerText),
    Array.from(card.querySelectorAll('li b'),n=>n.innerText)])];
})()
"""
EXPECTED_BETWEEN = [["2", "2", "2", "3"], [
    ["B continues A", True, ["75 min", "55 min"], ["No field", "Repeated label", "After a gap", "−5 min"]],
    ["B continues A", True, ["50 min", "1 h"], ["+10 min"]],
]]


def inspect(app: QApplication, report: bool, output: Path | None, *, between: bool = False):
    name = "BETWEEN.html" if between else "CROSSING.html" if report else "ISLAND.html"
    path = ROOT / "docs/numbers" / name
    if path.resolve(strict=True) != path:
        raise ValueError("Use the included fixture.")
    url = QUrl.fromLocalFile(str(path))
    guard = LocalOnly(url)
    profile = QWebEngineProfile(app)
    if not profile.isOffTheRecord():
        raise ValueError("Expected a temporary profile.")
    profile.setUrlRequestInterceptor(guard)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4100, -4100)
    view.resize(1320, 1080)
    view.show()

    def run(script):
        result = []
        page.runJavaScript(script, 1, result.append)
        wait_for(lambda: result, "No answer from the ferry fixture")
        return result[0]

    def paint(width: int) -> None:
        # Chromium can finish layout before the Qt surface has painted a single frame.
        run("scrollTo(0,0)")
        expected = ("#f2f5f3", "#d6ebe5") if report else ("#faf8f1", "#00665e")
        selector = ".sheet" if report else "#edition2+span"
        if between:
            expected = ("#faf8f1", "#e1ede9")
            selector = "ul"
        left, right, top = run(f"""(() => {{
          const r=document.querySelector('{selector}').getBoundingClientRect();
          return [r.left,r.right,r.top];
        }})()""")

        def painted():
            frame = view.grab()
            raster = frame.toImage()
            ratio = raster.width() / view.width()

            def pixel(x, y):
                return raster.pixelColor(round(x * ratio), round(y * ratio)).name()

            if pixel(5, 5) != expected[0]:
                return False
            if any(pixel(x, top + 8) != expected[1] for x in (left + 7, right - 7)):
                return False
            if any(pixel(x, top + 8) == expected[1] for x in (left - 4, right + 4)):
                return False
            if output and not frame.save(str(output / f"{path.stem.lower()}-{width}.png")):
                raise OSError("Could not capture the original fixture.")
            return True

        wait_for(painted, f"Waiting for the painted {path.name} selection at {width}px")

    try:
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Could not load the ferry fixture")
        if loaded != [True] or run("!!document.querySelector('img,script,a,iframe,form,link,object')"):
            raise ValueError("Unexpected resource or active content.")
        offset = run("innerWidth") - view.width()
        if abs(offset) > 3:
            raise ValueError("Unexpected viewport size.")
        for width in WIDTHS:
            view.resize(width - offset, 1080)
            wait_for(lambda w=width: run("innerWidth") == w, f"Expected {width}px viewport")
            if between:
                result, expected = run(BETWEEN), EXPECTED_BETWEEN
            else:
                result = run(TABLE if report else CHECK)
                expected = [[f"v{i+1}", v, CHANGES[i]] for i, v in enumerate(READINGS)] if report else EXPECTED
            if result != expected:
                raise ValueError((width, result))
            if width in (1320, 768, 390):
                paint(width)
        if between:
            for index in range(2):
                details = f"document.querySelectorAll('details')[{index}]"
                run(f"{details}.querySelector('summary').focus()")
                QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Return)
                wait_for(lambda d=details: run(f"!{d}.open"), "Close the steps")
                QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Space)
                wait_for(lambda d=details: run(f"{d}.open"), "Reopen the steps")
        elif not report:
            for key in ("edition", "limit", "list"):
                run(f"document.getElementById('{key}0').click();document.getElementById('{key}0').focus()")
                QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
                wait_for(lambda k=key: run(f"document.getElementById('{k}1').checked"), "Radio navigation")
            run("document.querySelector('article.edition1 summary').focus()")
            QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Return)
            wait_for(lambda: run("document.querySelector('article.edition1 details').open"), "Open the cited text")
        pdf = []
        page.printToPdf(pdf.append)
        wait_for(lambda: pdf, "The fixture did not print.")
        raw = bytes(pdf[0])
        if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF") or len(raw) < 5000:
            raise ValueError("Invalid PDF output.")
        if guard.requests != 1 or guard.blocked:
            raise ValueError("Only the selected local document should load.")
        return dict(file=path.name, widths=WIDTHS, checks=len(WIDTHS) * (5 if between else 7 if report else 13),
                    keyboard_groups=2 if between else 0 if report else 3, local_requests=1, other_requests=0, pdf=True,
                    painted=[1320, 768, 390])
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--screenshots", type=Path, help="Save images of the fictional guide only in a new folder.")
    cli.add_argument("--between", action="store_true", help="Exercise just the comparison of two backups.")
    args = cli.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    qt = QApplication(["OctoBrowseFerryCheck"])
    qt.setQuitOnLastWindowClosed(False)
    selected = (False,) if args.between else (False, True)
    print(json.dumps([inspect(qt, report, args.screenshots, between=args.between) for report in selected]))
