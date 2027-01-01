"""Exercise the keyboard, controls, print layout and every plotted value of PAUSES.html."""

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

from examples.check_map_guide import WIDTHS, LocalOnly, wait_for  # noqa: E402
from examples.pause_guide import guide  # noqa: E402
from examples.pause_report import CASES, DISPLAYS, DOCS, check, error, read  # noqa: E402

# Run only in this test's isolated world, never embedded in the exercise.
READ = """(() => {
  const charts = [...document.querySelectorAll('article')], out = [];
  const show = name => document.getElementById(name).click();
  for (const article of charts) {
    const [_, display, layout, way] = article.id.split('-');
    show(display); show(layout); show(way);
    if (charts.filter(x => x.offsetWidth).length !== 1 || !article.offsetWidth) return article.id;
    const rows = [...article.querySelectorAll('tbody tr')].map(r => [
      r.dataset.key, ...[...r.querySelectorAll('.num')].map(n => n.textContent)]);
    const overflow = [...document.querySelectorAll('label span,article td,.num,.lead,h2,summary')]
      .some(n => n.offsetWidth && n.scrollWidth > n.clientWidth + 1);
    if (overflow || document.documentElement.scrollWidth > innerWidth + 1) return [article.id, 'overflow'];
    out.push([article.id, rows]);
  }
  show('windows'); show('swapped'); show('way0');
  return out;
})()"""


def expected():
    result = []
    for display in DISPLAYS:
        data = check(read(DOCS / f"pauses-{display}.json"))
        for family in CASES:
            for way in (0, 1):
                records = [(k, r) for (f, reverse, k), r in data.items() if f == family and reverse == way]
                rows = []
                for key, triple in sorted(records, key=lambda r: r[1]["default"]["source"]["y"]):
                    cells = [key]
                    for mode in ("fraction", "matched", "default"):
                        reading = triple[mode]
                        cells.append("Held" if reading["paused"] else f"{error(reading['target']):,.1f} px")
                    rows.append(cells)
                result.append([f"plot-{display}-{family}-way{way}", rows])
    return result


def inspect(app, folder):
    path = DOCS / "PAUSES.html"
    assert path.resolve(strict=True) == path and path.read_bytes() == guide().encode("utf8")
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
    view.resize(1320, 1100)
    view.show()

    def run(script):
        values = []
        page.runJavaScript(script, 1, values.append)
        wait_for(lambda: values, "No reply from scroll guide.")
        return values[0]

    def paint(width):
        run("scrollTo(0,0)")
        # QtWebEngine can expose the right DOM sizes while the last frame
        # still shows the preceding width or a partly painted table.
        samples = run(r"""(() => {
            const rows = [], article = document.getElementById('plot-windows-swapped-way0');
            function add(el,x,y) {
              const r=el.getBoundingClientRect();
              rows.push([r.left+x,r.top+y,
                 getComputedStyle(el).backgroundColor.match(/\d+/g).slice(0,3).map(Number)]);
            }
            add(document.querySelector('header'),22,11);
            add(document.querySelector('#swapped+span'),8,7);
            const rect=article.getBoundingClientRect();
            const y=Math.min(rect.height-35,innerHeight-48-rect.top);
            add(article,rect.width-7,y);
            const bars=[...article.querySelectorAll('.fraction .track')]
                .filter(el=>el.getBoundingClientRect().bottom<innerHeight-8);
            for (const el of [bars[0],bars.at(-1)]) {
              const r=el.getBoundingClientRect();
              add(el,r.width-6,r.height/2);
            }
            return rows;
        })()""")
        assert len(samples) == 5

        def painted():
            frame = view.grab()
            image = frame.toImage()
            scale = image.width() / view.width()
            for x, y, color in samples:
                if list(image.pixelColor(round(x * scale), round(y * scale)).getRgb())[:3] != color:
                    return False
            if folder:
                assert frame.save(str(folder / f"scroll-{width}.png"))
            return True

        wait_for(painted, f"Missing guide plot at {width}px.")

    try:
        rows = expected()
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Load the local scroll guide.")
        forbidden = "script,img,a,form,link,iframe,object,[onclick]"
        assert loaded == [True] and not run(f"!!document.querySelector('{forbidden}')")
        offset = run("innerWidth") - view.width()
        assert abs(offset) <= 3
        for width in WIDTHS:
            view.resize(width - offset, 1100)
            wait_for(lambda w=width: run("innerWidth") == w, f"Viewport {width}.")
            values = run(READ)
            if values != rows:
                raise ValueError((width, str(values)[:400]))
            if width in (1320, 768, 390):
                paint(width)
        for start, end in (("equal", "intro"), ("windows", "offscreen"), ("way0", "way1")):
            run(f"document.getElementById('{start}').focus()")
            QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
            wait_for(lambda e=end: run(f"document.getElementById('{e}').checked"), "Arrow keys")
        for index in range(2):
            run(f"document.querySelectorAll('summary')[{index}].focus()")
            QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Return)
            wait_for(lambda n=index: run(f"document.querySelectorAll('details')[{n}].open"), "Show explanation")
        pdf = []
        page.printToPdf(pdf.append)
        wait_for(lambda: pdf, "Print the selected view.")
        blob = bytes(pdf[0])
        assert blob.startswith(b"%PDF-") and blob.rstrip().endswith(b"%%EOF") and len(blob) > 5_000
        if folder:
            with (folder / "scroll.pdf").open("xb") as file:
                file.write(blob)
        assert policy.requests == 1 and policy.blocked == 0
        return dict(widths=WIDTHS, views=len(rows), plotted_values=sum(3 * len(r) for _, r in rows),
                    arrow_groups=3, explanations=2, pdf=True, local_requests=1, other_requests=0)
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python with assertions.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--screenshots", type=Path, help="Save three sizes and one printout in a new folder.")
    arguments = cli.parse_args()
    if arguments.screenshots:
        arguments.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    print(json.dumps(inspect(QApplication([sys.argv[0]]), arguments.screenshots)))
