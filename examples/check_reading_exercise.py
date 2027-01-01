"""Check every answer in the offline reading exercise using an isolated, local-file-only renderer."""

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
from examples.reading_exercise import EXERCISE, guide  # noqa: E402

WIDTHS = (1320, 960, 801, 800, 799, 768, 661, 660, 659, 390, 360, 320)
# These are the middle editions where the printed words cover each check.
# Independent of both the generator's masks and the desktop planner.
CLUES = {
    "all": ("23", "45", "34", "234", "4", "5"),
    "glass": ("34",),
    "ticket": ("23", "45"),
    "order": ("4", "5"),
}

# This code only runs in the test's isolated world. STOPS.html contains no script.
READ = r"""(() => {
  const visible = q => [...document.querySelectorAll(q)].filter(el=>el.getClientRects().length);
  const pick = key => document.getElementById(key).click();
  const out = [];
  for(const key of ['all','glass','ticket','order']){
    pick(key);
    for(let m=0;m<16;m++){
      for(let s=2;s<=5;s++){
        if(document.getElementById('s'+s).checked!==!!(m&(1<<(s-2)))) pick('s'+s);
      }
      const panels=visible('.panel'),scores=visible('.answer'), hints=visible('.hint');
      if(panels.length!==1 || panels[0].id!=='task-'+key || scores.length!==1 ||
          hints.length!==1 || !hints[0].classList.contains('route'+m))return ['state',key,m];
      const size='html,header,h1,h2,fieldset,.rail,.topics span,.answer,h3,p,.legend,.stops,.status,summary'
      const overflow=visible(size).find(n=>n.clientWidth && n.scrollWidth>n.clientWidth+1);
      if(overflow)return ['overflow',key,m,overflow.outerHTML.slice(0,180)];
      const checks=visible('.challenge').map(r=>{
        const cells=[...r.querySelectorAll('b')];
        const status=[...r.querySelectorAll('.status span')].filter(x=>x.offsetWidth);
        const used=cells.filter(x=>getComputedStyle(x).textDecorationLine.includes('underline'));
        return [cells.map(x=>x.innerText).join(''),used.map(x=>x.innerText).join(''),status.map(x=>x.textContent)];
      });
      const score=scores[0];
      const plans=[...panels[0].querySelectorAll('.routes li span')].map(s=>s.textContent.replace(/\D/g,''));
      out.push([key, +score.dataset.mask,score.querySelector('p').innerText.replace(/\D/g,''),
        score.querySelector('.caption').textContent, score.querySelectorAll('.lit').length,
        score.querySelector('strong').textContent,checks,plans]);
    }
  }
  for(const id of ['s2','s5','all'])pick(id);
  return out;
})()"""


def expected():
    results = []
    options = ["1" + "".join(str(i) for i in range(2, 6) if mask & 2**(i - 2)) + "6" for mask in range(16)]
    for key, clues in CLUES.items():
        valid = sorted(r for r in options if all(set(r).intersection(c) for c in clues))
        shortest = [r for r in valid if len(r) == min(map(len, valid))]
        for mask, route in enumerate(options):
            checks = []
            for clue in clues:
                used = "".join(n for n in clue if n in route)
                checks.append([clue, used, ["Covered" if used else "Missing"]])
            count = sum(bool(c[1]) for c in checks)
            if route in shortest:
                headline = "You found a shortest route"
            elif route in valid:
                headline = "All checks covered. Can you use fewer stops?"
            else:
                n = len(clues) - count
                headline = f"{n} more check{'s' if n > 1 else ''} to cover"
            results.append([key, mask, route, f"{len(route)} guides · {count} of {len(clues)} covered",
                            count, headline, checks, shortest])
    return results


def inspect(app, output):
    path = EXERCISE
    assert path.resolve(strict=True) == path and path.read_bytes() == guide().encode()
    url = QUrl.fromLocalFile(str(path))
    policy = LocalOnly(url)
    profile = QWebEngineProfile(app)
    assert profile.isOffTheRecord()
    profile.setUrlRequestInterceptor(policy)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4000, -4000)
    view.resize(1320, 1220)
    view.show()

    def run(code):
        reply = []
        page.runJavaScript(code, 1, reply.append)
        wait_for(lambda: bool(reply), "No response from the reading exercise.")
        return reply[0]

    def picture(width):
        run("scrollTo(0,0)")
        samples = run(r"""(() => {
          const samples=[];
          function point(q,x,y) {
            const el=document.querySelector(q), r=el.getBoundingClientRect();
            samples.push([r.left+x,r.top+y,getComputedStyle(el).backgroundColor.match(/\d+/g).slice(0,3).map(Number)]);
          }
          point('header',12,13);
          point('#s3+span',9,7);
          point('#s5+span',8,8);
          point('.panel.all .answer.route6',12,5);
          point('.panel.all .uses3 .stop3',5,6);
          return samples;
        })()""")

        def painted():
            frame = view.grab()
            image = frame.toImage()
            scale = image.width() / view.width()
            for x, y, color in samples:
                if list(image.pixelColor(round(x * scale), round(y * scale)).getRgb())[:3] != color:
                    return False
            if output:
                assert frame.save(str(output / f"stops-{width}.png"))
            return True

        wait_for(painted, f"Reading plan colors at {width}.")

    def keypress(css, key, condition):
        run(f"document.querySelector('{css}').focus()")
        QTest.keyClick(view.focusProxy() or view, key)
        wait_for(lambda: run(condition), f"Keyboard interaction at {css}.")

    try:
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Loading the local exercise.")
        assert loaded == [True]
        assert not run("!!document.querySelector('script,img,a,form,link,iframe,object,[onclick]')")
        assert run("[...document.querySelectorAll('input')].every(x=>['radio','checkbox'].includes(x.type))")
        rows = expected()
        offset = run("innerWidth") - view.width()
        assert abs(offset) < 4
        for width in WIDTHS:
            view.resize(width - offset, 1220)
            wait_for(lambda w=width: run("innerWidth") == w, f"Viewport {width}.")
            values = run(READ)
            if values != rows:
                if isinstance(values, list) and len(values) == len(rows):
                    raise ValueError((width, next((a, b) for a, b in zip(values, rows, strict=True) if a != b)))
                raise ValueError((width, str(values)[:500]))
            if width in (1320, 768, 390):
                picture(width)
        toggles = run("""(() => {
          const node = id => document.getElementById(id), status=[];
          const hidden = id => !node('task-'+id).offsetWidth;
          for (const id of ['glass','ticket','order','all']) {
            node(id).click();
            if (hidden(id)) return false;
            for (const control of node('task-'+id).querySelectorAll('.stops label')) {
              const field=node(control.htmlFor), before=field.checked;
              control.click();
              if (field.checked === before || !control.offsetWidth) return false;
              control.click();
              if (field.checked !== before) return false;
              status.push(control.textContent);
            }
          }
          return status.length;
        })()""")
        assert toggles == sum(len(clue) for hints in CLUES.values() for clue in hints)
        keypress("#all", Qt.Key.Key_Right, "document.getElementById('glass').checked")
        keypress("#glass", Qt.Key.Key_Left, "document.getElementById('all').checked")
        keypress("#s5", Qt.Key.Key_Space, "!!document.querySelector('#task-all .answer.route14.done').offsetWidth")
        for css in ("#task-all .hint.route14", "#task-all .explain", ".board>.explain"):
            keypress(css + " summary", Qt.Key.Key_Return, f"document.querySelector('{css}').open")
        pdf = []
        page.printToPdf(pdf.append)
        wait_for(lambda: pdf, "Print the selected plan.")
        blob = bytes(pdf[0])
        assert blob.startswith(b"%PDF-") and blob.rstrip().endswith(b"%%EOF") and len(blob) > 5000
        if output:
            with (output / "stops.pdf").open("xb") as stream:
                stream.write(blob)
        assert policy.requests == 1 and policy.blocked == 0
        return dict(widths=WIDTHS, plans=len(rows), checks_per_width=sum(len(r[6]) for r in rows),
                    shortest=sum(r[2] in r[7] for r in rows), keyboard=6, toggles=toggles,
                    pdf=True, local_requests=1, other_requests=0)
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python with assertions.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--screenshots", type=Path, help="Write three screen sizes and one printout in a new folder.")
    args = cli.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    print(json.dumps(inspect(QApplication([sys.argv[0]]), args.screenshots)))
