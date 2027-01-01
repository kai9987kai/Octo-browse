"""Verify all answer combinations, layout, local links and keyboard controls on original workshop pages."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

from PyQt6.QtCore import QEvent, QStandardPaths, Qt, QUrl
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples import table_workshop as desk  # noqa: E402
from examples.check_history_page import WIDTHS  # noqa: E402
from examples.check_trail_guide import LocalOnly, wait_for  # noqa: E402

COMBINATIONS = """
(() => {
  const all = s => [...document.querySelectorAll(s)], errors = [];
  const seen = e => !!e.offsetWidth;
  const rows = all('fieldset'), list = all('.progress li span');
  const correct = [1,0,2,1,0];
  for(let n=0;n<243;n++) {
    const digits = rows.map((_,i)=> Math.floor(n / Math.pow(3,i))%3);
    rows.forEach((row,i)=> row.querySelectorAll('input')[digits[i]].checked=true);
    let total=0;
    rows.forEach((row,i)=>{
        const right = digits[i]===correct[i];
        const visible = name => seen(row.querySelector('.'+name));
        if (visible('ready') || visible('answer')!==right || visible('hint')===right || seen(list[i])===right)
            errors.push([n,i]);
        if (right) total++;
    });
    if (seen(document.querySelector('.finish')) !== (total===5)) errors.push([n,-1]);
  }
  all('input').forEach(e=>e.checked=false);
  return [rows.length,list.length,errors.slice(0,2)];
})()
"""
REFLOW = """
(() => {
  const all = s => [...document.querySelectorAll(s)], errors = [];
  for (const mode of ['.right','.wrong',null]) {
    all('input').forEach(e=>e.checked=false);
    if(mode)all('fieldset').forEach(e=>e.querySelector(mode).click());
    for(const el of all('html,header,h1,h2,h3,section,nav,fieldset,.card,label,.progress,.options,.feedback')) {
      if(el.clientWidth && el.scrollWidth>el.clientWidth+1)errors.push([mode,el.tagName,el.className]);
    }
    const visible = all(mode === null ? '.ready' : mode==='.right' ? '.answer' : '.hint').filter(el=>el.offsetWidth);
    if(visible.length!==5)errors.push([mode,'feedback']);
  }
  return errors.slice(0,2);
})()
"""


class Links(HTMLParser):
    def __init__(self, source: Path):
        super().__init__()
        self.links = []
        self.source = source

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs)["href"]
            if not href.startswith("#"):
                assert ":" not in href and not href.startswith(("/", "\\")) and ".." not in href
                target = self.source.parent / href.split("#")[0]
                assert target.resolve(strict=True) == target and target.suffix == ".html" and target.is_file()
                self.links.append(target)


def folder_checks(root: Path) -> dict:
    info = desk.prepare(root, create=True)
    assert info["files"] == 31 and desk.prepare(root, create=False) == info
    assert set(desk.material()) == {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    todo, visited, links = [root / "OPEN.html"], set(), 0
    while todo:
        path = todo.pop()
        if path in visited:
            continue
        visited.add(path)
        parser = Links(path)
        parser.feed(path.read_text("utf8"))
        parser.close()
        todo.extend(parser.links)
        links += len(parser.links)
    assert visited == set(root.rglob("*.html"))
    try:
        desk.prepare(root, create=True)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Accepted an existing workshop")
    return dict(info, pages=len(visited), links=links)


def check(app: QApplication, folder: Path, output: Path | None) -> dict:
    info = folder_checks(folder)
    url = QUrl.fromLocalFile(str(folder / "OPEN.html"))
    guard = LocalOnly(url)
    profile = QWebEngineProfile(app)
    assert profile.isOffTheRecord()
    profile.setUrlRequestInterceptor(guard)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4100, -4100)
    view.resize(1320, 1060)
    view.show()

    def js(expression: str):
        replies = []
        page.runJavaScript(expression, 1, replies.append)
        wait_for(lambda: replies, "Workshop answer")
        return replies[0]

    def capture(width: int):
        points = js(r"""(() => {
           scrollTo(0,0);
           const seen = [];
           for(const a of document.querySelectorAll('nav a:first-child,fieldset')){
             const r = a.getBoundingClientRect();
             const rgb = getComputedStyle(a).backgroundColor.match(/[0-9]+/g).slice(0,3).map(Number);
             for (const x of [r.left+13,r.right-13]) {
                for (const y of [r.top+8,r.bottom-8]) {
                    if (y<innerHeight-2) seen.push([x,y,rgb]);
                }
             }
           }
           return seen;
        })()""")
        assert len(points) >= 6

        def painted():
            frame = view.grab()
            img = frame.toImage()
            scale = img.width() / view.width()
            if any(list(img.pixelColor(round(x * scale), round(y * scale)).getRgb())[:3] != rgb
                   for x, y, rgb in points):
                return False
            if output:
                assert frame.save(str(output / f"desk-{width}.png"))
            return True
        wait_for(painted, "Workshop did not paint")

    try:
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.load(url)
        wait_for(lambda: loaded, "Open the workshop")
        assert loaded == [True]
        assert not js("!!document.querySelector('script,iframe,form,img,object,[onclick]')")
        combinations = js(COMBINATIONS)
        assert combinations == [5, 5, []], combinations
        offset = js("innerWidth") - view.width()
        for width in WIDTHS:
            view.resize(width - offset, 1060)
            wait_for(lambda w=width: js("innerWidth") == w, "Resize workshop")
            errors = js(REFLOW)
            assert errors == [], (width, errors)
            if width in (1320, 768, 390):
                capture(width)
        for i, answer in enumerate((1, 0, 2, 1, 0), 1):
            js(f"document.querySelector('#q{i} input').focus()")
            key = [Qt.Key.Key_Space, Qt.Key.Key_Right, Qt.Key.Key_Left][answer]
            QTest.keyClick(view.focusProxy() or view, key)
            wait_for(lambda n=i: js(f"!!document.querySelector('#q{n} .answer').offsetWidth"), "Answer by keyboard")
        assert js("!!document.querySelector('.finish').offsetWidth")
        pdf = []
        page.printToPdf(pdf.append)
        wait_for(lambda: pdf, "Print the worksheet")
        raw = bytes(pdf[0])
        assert raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF") and len(raw) >= 5000
        if output:
            with (output / "worksheet.pdf").open("xb") as stream:
                stream.write(raw)
        assert guard.requests == 1 and not guard.blocked
        return dict(info, choices=243, widths=WIDTHS, keyboard=5, pdf=True, painted=[1320, 768, 390],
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
    cli.add_argument("--screenshots", type=Path, help="Capture the fictional worksheet in a new folder.")
    args = cli.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    qt = QApplication(["OctoBrowseTableWorkshop"])
    qt.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-workshop-") as directory:
        print(json.dumps(check(qt, Path(directory).resolve() / "Five · 港", args.screenshots)))
