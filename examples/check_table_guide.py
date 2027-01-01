"""Exercise every Harbor Post answer with an offline, temporary QtWebEngine profile."""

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
from table_guide import GUIDE, build  # noqa: E402

WIDTHS = (1320, 1080, 900, 821, 820, 819, 768, 541, 540, 539, 412, 390, 360, 320)
# Independently calculated from the dispatches. The desktop calculation is not an oracle.
RATES = [[83, 93], [69, 79], [55, 65], [41, 51], [27, 37]]
STORM = [[60, 70], [60, 65], [60, 60], [60, 55], [60, 50]]
CHANGES = (-300, 0, 400, -400, 500)


def expected():
    return [4200 + sum(v for i, v in enumerate(CHANGES) if mask & 1 << i) for mask in range(32)]


PROBE = r"""
(() => {
  const id = name => document.getElementById(name);
  const all = q => [...document.querySelectorAll(q)];
  const visible = q => all(q).filter(el => el.getClientRects().length);
  const errors = [];
  function check(index, name) {
    const live = visible('section');
    if (live.length !== 1 || live[0].id !== 'chapter'+index) errors.push(name+': chapter');
    const sel='html,header,h1,h2,section,fieldset,.card,.panel,.entry,label,.switch,details,.data,table,.box';
    for (let el of visible(sel)) {
       if (el.clientWidth && el.scrollWidth > el.clientWidth + 1)
         errors.push([name, el.tagName, el.className, el.scrollWidth, el.clientWidth]);
    }
  }
  function trial(bits) {
    for(let k=0;k<5;k++) {
      const input=id('e'+k);
      if (input.checked !== !!(bits & (1<<k))) input.click();
    }
  }
  let answers=[], sums=[], calls=[];
  for(let i=0;i<3;i++) {
    id('story'+i).click();
    all('details').forEach(el=>el.open=true);
    if (visible('.data table').length !== 2) errors.push('sources');
    if (i !== 1) {
      const key = i===0?'post':'storm';
      for(let k=0;k<5;k++){
        id(key+k).click();
        check(i,key+k);
        const states=visible('.answer');
        if(states.length!==1 || states[0].id!==key+'result'+k)errors.push('rate visibility');
        calls.push(visible('.answer b').map(el=>el.textContent).join(''));
        answers.push(visible('.num').map(el=>Number.parseInt(el.textContent)));
        for(let el of visible('.meter i')) {
          const width=100*el.getBoundingClientRect().width/el.parentNode.getBoundingClientRect().width;
          if (Math.abs(width-parseInt(el.parentNode.parentNode.querySelector('.num').textContent))>.1)
            errors.push('bar width');
        }
      }
      id(key+(i===0?2:0)).click();
    } else {
      for(let k=0;k<32;k++){
        trial(k);
        check(i,'mass'+k);
        const states=visible('.out');
        if (states.length!==1 || states[0].id!=='sum'+k) {errors.push('mass visibility');continue;}
        sums.push(Number.parseInt(states[0].querySelector('b').textContent));
      }
      trial(7);
    }
    all('details').forEach(el=>el.open=false);
  }
  id('story0').click();
  return [answers,sums,calls,errors.slice(0,3)];
})()
"""


def validate(width: int, raw: list):
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError((width, "Missing answers"))
    answers, sums, calls, errors = raw
    expected_calls = ["May leads by 10 pp"] * 5 + [
        "Evening leads by 10 pp", "Evening leads by 5 pp", "The shifts tie",
        "Morning leads by 5 pp", "Morning leads by 10 pp",
    ]
    if (errors or answers != RATES + STORM or sums != expected() or calls != expected_calls):
        raise ValueError((width, errors, answers, sums, calls))


def check(app: QApplication, output: Path | None) -> dict:
    if GUIDE.resolve(strict=True) != GUIDE or GUIDE.read_bytes().replace(b"\r\n", b"\n") != build():
        raise ValueError("Use the included Harbor Post exercise.")
    url = QUrl.fromLocalFile(str(GUIDE))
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
        replies = []
        page.runJavaScript(script, 1, replies.append)
        wait_for(lambda: replies, "No answer from Harbor Post.")
        return replies[0]

    def paint(width: int, index: int):
        x, y, color = run(f"""(() => {{
          document.getElementById('story{index}').click();
          scrollTo(0,0);
          const el=document.querySelector('#story{index}+span');
          const r=el.getBoundingClientRect();
          return [r.left+10,r.top+8,getComputedStyle(el).backgroundColor.match(/[0-9]+/g).slice(0,3).map(Number)]
        }})()""")

        def painted():
            frame = view.grab()
            image = frame.toImage()
            scale = image.width() / view.width()
            if list(image.pixelColor(round(x * scale), round(y * scale)).getRgb())[:3] != color:
                return False
            if output and not frame.save(str(output / f"puzzle-{index + 1}-{width}.png")):
                raise OSError("Could not save the exercise.")
            return True

        wait_for(painted, f"Missing puzzle {index + 1} at {width}px.")

    def keyboard(target: str, key, condition: str):
        run(f"document.querySelector('{target}').focus()")
        QTest.keyClick(view.focusProxy() or view, key)
        wait_for(lambda: run(condition), "Keyboard navigation failed for " + target)

    try:
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Could not load Harbor Post.")
        if loaded != [True] or run("!!document.querySelector('img,script,a,iframe,form,link,object,[onclick]')"):
            raise ValueError("Unexpected resource or active content.")
        offset = run("innerWidth") - view.width()
        if abs(offset) > 3:
            raise ValueError("Unexpected viewport size.")
        for width in WIDTHS:
            view.resize(width - offset, 1080)
            wait_for(lambda w=width: run("innerWidth") == w, f"Expected a {width}px viewport.")
            validate(width, run(PROBE))
            if width in (1320, 768, 390):
                for i in range(3):
                    paint(width, i)
        keyboard("#post2", Qt.Key.Key_Right, "document.querySelector('#post3').checked")
        keyboard("#chapter0 summary", Qt.Key.Key_Return, "document.querySelector('#chapter0 details').open")
        keyboard("#story0", Qt.Key.Key_Right, "document.querySelector('#story1').checked")
        keyboard("#e3", Qt.Key.Key_Space, "document.querySelector('#sum15').offsetWidth>0")
        keyboard("#story1", Qt.Key.Key_Right, "document.querySelector('#story2').checked")
        keyboard("#storm0", Qt.Key.Key_Right, "document.querySelector('#storm1').checked")
        pdf = []
        page.printToPdf(pdf.append)
        wait_for(lambda: pdf, "No print output.")
        raw = bytes(pdf[0])
        if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF") or len(raw) < 5000:
            raise ValueError("Invalid PDF output.")
        if guard.requests != 1 or guard.blocked:
            raise ValueError("Only the selected local document should load.")
        return dict(file=GUIDE.name, widths=WIDTHS, states_per_width=42, keyboard_actions=6,
                    local_requests=1, other_requests=0, pdf=True, painted=[1320, 768, 390])
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--screenshots", type=Path, help="Capture fictional examples in a new folder.")
    args = cli.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    qt = QApplication(["OctoBrowseHarborCheck"])
    qt.setQuitOnLastWindowClosed(False)
    print(json.dumps(check(qt, args.screenshots)))
