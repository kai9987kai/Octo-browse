"""Check all 13 panels, keyboard groups and network isolation in the local, script-free guide."""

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

GUIDE = ROOT / "docs/timeline/TIMELINE.html"
WIDTHS = (1320, 1080, 976, 975, 974, 836, 835, 834, 768, 541, 540, 539, 420, 390, 360, 320)
EXPECTED = {
    "edition": [["23:40", 1, 0, 1], ["23:15", 0, 1, 0], ["23:15", 0, 1, 0], ["23:15", 0, 1, 1]],
    "budget": [[0, 0, [1, 3]], [2, 1, [1, 3, 5]], [4, 1, [1, 2, 3, 5]],
               [5, 1, [1, 2, 3, 4, 5]], [6, 2, [1, 2, 3, 4, 5, 6]]],
    "window": [[2, 1, 2, 0], [3, 1, 1, 0], [4, 2, 0, 1], [0, 0, 4, 0]],
}

CHECK = """
(() => {
  const root = document.documentElement;
  const answers = {};
  for (const section of document.querySelectorAll('main section')) {
    const group = section.className;
    const tests = answers[group] = [];
    for (const [i, control] of [...section.querySelectorAll('input')].entries()) {
      control.click();
      const active = [...section.querySelectorAll('.page')].filter(n => n.offsetWidth);
      if (active.length !== 1 || +active[0].dataset.index !== i) return {error: group+i};
      const page = active[0];
      const value = selector => parseInt(page.querySelector(selector).innerText);
      if (group === 'edition') {
        const details = page.querySelector('details');
        details.open = true;
        const primary = page.querySelector('.departure strong').innerText;
        if (page.querySelector('mark').innerText !== primary ||
            page.querySelector('code').innerText.length !== 64) return {error: 'citation'};
        tests.push([primary, ...[...page.querySelectorAll('.counts span')].map(s => +s.innerText)]);
      } else if (group === 'budget') {
        const choice = [...page.querySelectorAll('li:not(.out)')].map(el => +el.dataset.copy);
        if (+page.querySelector('progress').value !== value('.score strong')) return {error: 'progress'};
        tests.push([value('.score strong'), value('.latest'), choice]);
      } else {
        const cells = [...page.querySelectorAll('.split span')];
        if (page.querySelectorAll('.fresh').length !== value('.adds strong')) return {error: 'mismatch'};
        tests.push([value('.adds strong'), value('.adds b'), page.querySelectorAll('.stay').length,
          cells.filter(c => c.innerText === 'Extra copy').length]);
      }
      const nodes = 'section,nav,fieldset,.options,label,.page,li,details,.ticket,.cap,.manifest,.split,.pairlist';
      const spill = [...document.querySelectorAll(nodes)].filter(n => n.offsetWidth && n.scrollWidth > n.clientWidth+1);
      if (root.scrollWidth > root.clientWidth || spill.length)
        return {error: 'overflow', elements:spill.map(el => el.className || el.tagName)};
    }
  }
  for (const detail of document.querySelectorAll('details')) detail.open = false;
  for (const id of ['edition1','budget2','window0']) document.getElementById(id).click();
  return answers;
})()
"""


REPORT_CHECK = """
(() => {
  const root = document.documentElement;
  if (document.querySelector('a,form,input,img,script,iframe,object,link') ||
      root.scrollWidth > root.clientWidth + 1 || document.body.innerText.includes('https://')) return [];
  const table = document.querySelector('table');
  if (table.querySelectorAll('thead th[scope=col]').length !== 5 ||
      table.querySelectorAll('tbody th[scope=row]').length !== 4) return [];
  return Array.from(table.tBodies[0].rows, r =>
    [r.cells[0].innerText, r.cells[1].innerText, +r.cells[2].innerText, +r.cells[3].innerText]);
})()
"""
REPORT_ROWS = [[f"v{i}", f"2027-01-{day} 08:00:00 UTC", int(i == 1), int(i > 1)]
               for i, day in enumerate((15, 16, 18, 20), 1)]


BACKUP_CHECK = """
(() => {
  const root = document.documentElement;
  if (document.querySelector('a,form,img,script,iframe,object,link') ||
      document.querySelectorAll('input').length !== 1) return {error:'unexpected content'};
  const filter = document.querySelector('input#changes[type=checkbox]');
  const label = document.querySelector('label[for=changes]');
  if (!filter || filter.checked || !label || !label.innerText.includes('1 of 2')) return {error:'filter'};
  const visible = () => [...document.querySelectorAll('details')].filter(s => s.offsetWidth);
  label.click();
  if (!filter.checked || visible().length !== 1 || !visible()[0].classList.contains('changed') ||
      !visible()[0].innerText.includes('2 only in first')) return {error:'changed copies'};
  filter.click();
  if (filter.checked || visible().length !== 2) return {error:'show all'};
  const spill = [root,...document.querySelectorAll('main,details,li,section')].filter(
      n => n.scrollWidth > n.clientWidth + 1);
  if (spill.length) return {error:'overflow', nodes:spill.map(n => n.tagName)};
  const groups = [...document.querySelectorAll('details')];
  for (const d of groups) {
    const control = d.querySelector('summary');
    const height = d.offsetHeight;
    control.click();
    if (d.open || d.offsetHeight >= height) return {error:'collapse'};
    control.click();
    if (!d.open || d.offsetHeight !== height) return {error:'expand'};
  }
  return [
    [...document.querySelectorAll('dd')].map(n => +n.innerText),
    ...groups.map(d => [...d.querySelectorAll('ol')].map(n => n.children.length)),
    document.querySelectorAll('.missing').length,document.querySelectorAll('.hit').length
  ];
})()
"""


def inspect(view, source, output, *, report=False, backups=False):
    def evaluate(code):
        result = []
        view.page().runJavaScript(code, 1, result.append)
        wait_for(lambda: result, "No local guide response.")
        return result[0]

    def capture(name):
        # Document layout may update a frame before Qt's compositor does.
        # Require a painted banner and both edges of the active control.
        left, right, top = evaluate("""(() => {
          const rect = document.querySelector('.edition input:checked+span').getBoundingClientRect();
          return [rect.left,rect.right,rect.top];
        })()""")

        def painted():
            frame = view.grab()
            raster = frame.toImage()
            scale = raster.width() / view.width()

            def color(x, y):
                return raster.pixelColor(round(x * scale), round(y * scale)).name()

            if color(6, 6) != "#162f32":
                return False
            if not all(color(x, top + 10) == "#086555" for x in (left + 8, right - 8)):
                return False
            if any(color(x, top + 10) == "#086555" for x in (left - 6, right + 6)):
                return False
            if not frame.save(str(output / name)):
                raise OSError("Could not capture the guide.")
            return True

        wait_for(painted, "Waiting for the banner and selected edition at the requested viewport.")

    loaded = []
    view.loadFinished.connect(loaded.append)
    view.load(source)
    wait_for(lambda: loaded, "Guide failed to load")
    if loaded != [True] or evaluate("document.scripts.length") != 0:
        raise ValueError("Expected the original guide with no scripts.")
    offset = evaluate("innerWidth") - view.width()
    if abs(offset) > 3:
        raise ValueError(f"Unexpected viewport offset {offset}.")
    for width in WIDTHS:
        view.resize(width - offset, 1120)
        wait_for(lambda w=width: evaluate("innerWidth") == w, f"Expected width {width}")
        if backups:
            result = evaluate(BACKUP_CHECK)
            if result != [[4, 2, 0, 4], [4, 2], [2, 2], 2, 20]:
                raise ValueError((width, result))
            if output and width in (1320, 390):
                QTest.qWait(200)
                if not view.grab().save(str(output / f"backups-{width}.png")):
                    raise OSError("Could not capture the backup comparison.")
            continue
        if report:
            result = evaluate(REPORT_CHECK)
            if result != REPORT_ROWS:
                raise ValueError((width, result))
            continue
        result = evaluate(CHECK)
        if result != EXPECTED:
            raise ValueError((width, result))
        if output and width in (1320, 836, 768, 390, 320):
            evaluate("scrollTo(0,0)")
            capture(f"guide-{width}.png")
    if backups:
        evaluate("document.getElementById('changes').focus()")
        for expected in (1, 2):
            QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Space)
            wait_for(lambda n=expected: evaluate(
                "[...document.querySelectorAll('details')].filter(d=>d.offsetWidth).length"
            ) == n, "Only changed sources keyboard filter")
        return
    if report:
        return
    for group in EXPECTED:
        evaluate(f"document.getElementById('{group}0').click();document.getElementById('{group}0').focus()")
        QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
        wait_for(lambda name=group: evaluate(f"document.getElementById('{name}1').checked"), "Arrow key navigation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="Save guide or backup examples in a new directory.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--report", action="store_true", help="Inspect the default HTML report instead of the guide.")
    mode.add_argument("--backups", action="store_true", help="Exercise the read-only comparison of two backups.")
    args = parser.parse_args()
    if args.report and args.screenshots:
        parser.error("Screenshots are available for the guide and backup comparison.")
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    input_file = GUIDE.with_name("REPORT.html") if args.report else GUIDE
    if args.backups:
        input_file = GUIDE.with_name("BACKUPS.html")
    if input_file.resolve(strict=True) != input_file:
        raise ValueError("Expected an original local file.")
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["OctoBrowseTimelineCheck"])
    source = QUrl.fromLocalFile(str(input_file))
    guard = LocalOnly(source)
    profile = QWebEngineProfile(app)
    if not profile.isOffTheRecord():
        raise ValueError("Expected a disposable profile.")
    profile.setUrlRequestInterceptor(guard)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4000, -4000)
    view.resize(1320, 1120)
    view.show()
    try:
        inspect(view, source, args.screenshots, report=args.report, backups=args.backups)
        if guard.requests != 1 or guard.blocked:
            raise ValueError("Expected exactly one request, for the local file.")
        checks = 6 if args.backups else 4 if args.report else 13
        print(json.dumps(dict(widths=WIDTHS, checks=len(WIDTHS) * checks,
                              keyboard_groups=1 if args.backups else 0 if args.report else 3,
                              local_requests=guard.requests, other_requests=guard.blocked)))
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    main()
