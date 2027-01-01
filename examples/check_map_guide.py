"""Exercise the three original offline examples in a disposable, local-file-only Qt browser."""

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

WIDTHS = (1320, 1080, 865, 864, 863, 768, 641, 640, 639, 390, 360, 320)
FACTS = (
    (1, 1, 0, 0, 1, 1),
    (0, 1, 1, 1, 0, 0),
    (1, 2, 2, 1, 1, 2),
    ("AB", "AB", "AB", "AB", "BA", "BA"),
)
EXPECTED_QUOTES = ("The glass carriage runs", "The paper lanterns", "Take a folded paper ticket",
                   "The upper gallery displays", "A glass case holds")

READ = """
(() => {
  const all = q => Array.from(document.querySelectorAll(q));
  const visible = q => all(q).filter(el => el.getClientRects().length);
  const wide = () => all('html,fieldset,h1,h2,h3,article,section,.board,.pick,.rail,label,span,blockquote,details,p')
        .find(el => el.clientWidth && el.scrollWidth > el.clientWidth+1);
  const out=[];
  const set = name => document.getElementById(name).click();
  for (let k=0;k<4;k++){
    set('t'+k);
    if(visible('.clue').length!==1 || !visible('.clue')[0].classList.contains('t'+k))return 'clue';
    const row=[];
    for (let i=1;i<=6;i++){
      set('v'+i);
      const article=visible('article'), where=visible('.where'), b=visible('.rail b');
      if (article.length!==1||where.length!==1||!article[0].classList.contains('v'+i)||b.length!==6) return 'edition';
      if(wide())return ['overflow', k,i,wide().outerHTML.slice(0,240)];
      const hits=visible('article mark').filter(el=>getComputedStyle(el).backgroundColor!=='rgba(0, 0, 0, 0)');
      row.push([b[i-1].innerText,hits.map(el=>el.innerText),hits.map(el=>el.parentNode.querySelector('small').innerText),
        where[0].innerText]);
    }
    out.push(row);
  }
  set('t0'); set('v3');
  return out;
})()
"""
TABLE = """
(() => {
  const all=q=>Array.from(document.querySelectorAll(q));
  const root=document.documentElement;
  if(root.scrollWidth > root.clientWidth+1 || document.querySelector('input'))return 'overflow or controls';
  return [all('tr.turn th').map(h=>h.innerText),all('tbody tr').map(
      tr=>Array.from(tr.cells).slice(1,-1).map(td=>td.innerText)),document.body.innerText];
})()
"""


def check_data(raw: list, width: int) -> None:
    if not isinstance(raw, list) or len(raw) != 4 or any(len(row) != 6 for row in raw):
        raise ValueError((width, str(raw)[:280]))
    for k, states in enumerate(raw):
        for i, (value, quotes, positions, description) in enumerate(states):
            fact = FACTS[k][i]
            order = [k] * fact if isinstance(fact, int) else [3, 4] if fact == "AB" else [4, 3]
            if (value != str(fact) or len(quotes) != len(order) or len(set(positions)) != len(order)
                    or any(not q.startswith(EXPECTED_QUOTES[x]) for q, x in zip(quotes, order, strict=True))
                    or any(n not in description for n in positions)
                    or (not quotes and "No copy" not in description)):
                raise ValueError((width, k, i, value, quotes, positions, description))


def check_table(raw: list, order: bool) -> None:
    turns, values, text = raw
    if order:
        if (turns != ["v4", "v5"] or values != [["1", "1"]] * 6
                or any(s not in text for s in (*EXPECTED_QUOTES[3:], "SHA-256", "https://ridge.example.test"))):
            raise ValueError("Order table or references changed.")
    elif (turns or values != [[str(n)] for n in FACTS[0]]
          or any(s in text for s in (*EXPECTED_QUOTES, "https://", "SHA-256", "Ridge Line · Museum"))):
        raise ValueError("Unexpected count table or disclosure.")


def inspect(app: QApplication, name: str, output: Path | None):
    path = ROOT / "docs/maps" / (name + ".html")
    if path.resolve(strict=True) != path:
        raise ValueError("Use the included exercise.")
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

    def run(script: str):
        result = []
        page.runJavaScript(script, 1, result.append)
        wait_for(lambda: result, "No answer from the fixture.")
        return result[0]

    def paint(width: int):
        run("scrollTo(0,0)")
        target = "#t0+span" if name == "RIDGE" else "thead"
        x, y, color = run(f"""(() => {{
          const el=document.querySelector('{target}');
          const r=el.getBoundingClientRect();
          return [r.left+9,r.top+8,getComputedStyle(el).backgroundColor.match(/\\d+/g).slice(0,3).map(Number)]
        }})()""")

        def painted():
            frame = view.grab()
            image = frame.toImage()
            scale = image.width() / view.width()
            if list(image.pixelColor(round(x * scale), round(y * scale)).getRgb())[:3] != color:
                return False
            if output and not frame.save(str(output / f"{name.lower()}-{width}.png")):
                raise OSError("Could not capture the example.")
            return True

        wait_for(painted, f"No frame for {name} at {width}px.")

    try:
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Could not load the exercise.")
        if loaded != [True] or run("!!document.querySelector('img,script,a,iframe,form,link,object,[onclick]')"):
            raise ValueError("Unexpected resource or active content.")
        offset = run("innerWidth") - view.width()
        if abs(offset) > 3:
            raise ValueError("Unexpected viewport size.")
        for width in WIDTHS:
            view.resize(width - offset, 1080)
            wait_for(lambda w=width: run("innerWidth") == w, f"Expected a {width}px viewport.")
            if name == "RIDGE":
                check_data(run(READ), width)
            else:
                check_table(run(TABLE), name == "ORDER")
            if width in (1320, 768, 390):
                paint(width)
        if name == "RIDGE":
            for start, end in (("t0", "t1"), ("v3", "v4")):
                run(f"document.querySelector('#{start}').focus()")
                QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
                wait_for(lambda e=end: run(f"document.querySelector('#{e}').checked"), "Arrow keys")
            run("document.querySelector('summary').focus()")
            QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Return)
            wait_for(lambda: run("document.querySelector('details').open"), "Open desktop instructions")
        pdf = []
        page.printToPdf(pdf.append)
        wait_for(lambda: pdf, "No print output.")
        raw = bytes(pdf[0])
        if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF") or len(raw) < 5000:
            raise ValueError("Invalid PDF output.")
        if guard.requests != 1 or guard.blocked:
            raise ValueError("Only the selected local document should load.")
        return dict(file=path.name, widths=WIDTHS, states=24 if name == "RIDGE" else 1,
                    keyboard_groups=3 if name == "RIDGE" else 0, local_requests=1, other_requests=0,
                    pdf=True, painted=[1320, 768, 390])
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--screenshots", type=Path, help="Capture only fictional examples to a new folder.")
    args = cli.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    qt = QApplication(["OctoBrowseRidgeCheck"])
    qt.setQuitOnLastWindowClosed(False)
    print(json.dumps([inspect(qt, item, args.screenshots) for item in ("RIDGE", "RETURN", "ORDER")]))
