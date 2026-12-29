"""Verify the 16 transfer comparisons in a disposable local QtWebEngine window."""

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
sys.path[:0] = [str(ROOT), str(ROOT / "examples")]

from check_trail_guide import LocalOnly, wait_for  # noqa: E402
from tests.benchmark_changes import cases  # noqa: E402

GUIDE = ROOT / "docs/trails/TRANSFERS.html"
WIDTHS = (1160, 1024, 955, 954, 920, 768, 741, 740, 530, 529, 528, 412, 390, 360, 320)
OPTIONS = ("changes", "compact", "current", "all")
FIELDS = ("versions", "strongest", "paired", "equal_histories")
CHECK = """
(() => {
  let answers = [];
  const val = node => Number(node.innerText.replaceAll(',', ''));
  const visible = sel => [...document.querySelectorAll(sel)].filter(e => e.offsetWidth > 0);
  const root = document.documentElement;
  for (const rate of [5,20,50,90]) {
    document.querySelector('#rate'+rate).click();
    for (const mode of ['changes','compact','current','all']) {
      document.getElementById(mode).click();
      const routes = visible('.route');
      const cards = visible('.choice');
      const dates = cards[0].querySelector('details');
      dates.open = true;
      const days = dates.querySelector('p').innerText.split(', ').map(Number);
      const symbols = visible('td span');
      const colored = symbols.filter(s => getComputedStyle(s).borderTopStyle === 'solid');
      const rows = visible('table tr').filter(tr => tr.querySelector('td'));
      const grid = rows.map(r => [r.querySelector('th').getAttribute('aria-label'),
                                    ...[...r.querySelectorAll('td span')].map(s => s.className)]);
      const retained = rows.flatMap((r,index) => [...r.querySelectorAll('td span')].map((s,i) =>
          colored.includes(s) === days.includes((index >= 4 ? 16 : 1) + i)));
      const cells = visible('table th[scope=col]').filter(e => e.classList.contains(mode)).map(val);
      const nodes = 'label span, section, .calendar, table, td, th, .choice, aside, details, .method, .value, .score';
      const overflow = visible(nodes).filter(e=>e.scrollWidth > e.clientWidth+1);
      const selected = visible('.method').filter(e=>getComputedStyle(e).boxShadow !== 'none');
      if (routes.length!==1 || !routes[0].classList.contains('r'+rate) || cards.length!==1 ||
          !cards[0].classList.contains('for-'+mode) || selected.length!==1 ||
          !selected[0].classList.contains('for-'+mode) || symbols.length!==120 ||
          JSON.stringify(days)!==JSON.stringify(cells) || colored.length!==days.length*4 || !retained.every(Boolean) ||
          overflow.length || root.scrollWidth>root.clientWidth) {
        return {rate,mode,days,cells,symbols:symbols.length,selected:selected.length,color:colored.length,
                overflow:overflow.slice(0,3).map(e=>e.outerHTML.slice(0,90)), extra:root.scrollWidth-root.clientWidth};
      }
      dates.open = false;
      answers.push([grid, days.length, ...visible('.choice strong').map(val),
                   ...[...selected[0].querySelectorAll('.value b')].map(val)]);
    }
  }
  document.getElementById('rate5').click();
  document.getElementById('changes').click();
  return answers;
})()
"""


def expected():
    data = json.loads(GUIDE.with_name("changes.json").read_bytes())
    results = []
    for rate, repeat, quotes, _, statuses in cases():
        if repeat:
            continue
        grid = [[quote, *(s[i] for s in statuses[start:start + 15])]
                for start in (0, 15) for i, quote in enumerate(quotes)]
        sample, = [s for s in data["samples"] if s["rate"] == rate and s["repeat"] == 0]
        for mode in OPTIONS:
            row = sample["methods"][mode]
            results.append([grid, row["versions"], row["versions"], row["paired"],
                            *(data["totals"][str(rate)][mode][f] for f in FIELDS)])
    return results


def inspect(view, source, captures):
    def evaluate(code):
        result = []
        view.page().runJavaScript(code, 1, result.append)
        wait_for(lambda: result, "No local page response.")
        return result[0]

    loaded, widths = [], []
    view.loadFinished.connect(loaded.append)
    view.load(source)
    wait_for(lambda: loaded, "Local file did not finish loading.")
    if loaded != [True] or evaluate("document.scripts.length") != 0:
        raise ValueError("The comparison must be script-free.")
    rows = expected()
    # Qt and WebEngine round fractional display scales independently. Measure
    # their offset once, then test the exact CSS breakpoints on both sides.
    offset = evaluate("innerWidth") - view.width()
    if abs(offset) > 3:
        raise ValueError(f"Unexpected browser viewport offset {offset}.")
    for width in WIDTHS:
        view.resize(width - offset, 980)
        wait_for(lambda w=width: evaluate("innerWidth") == w, f"Expected a {width}px viewport, offset {offset}.")
        widths.append(width)
        result = evaluate(CHECK)
        if not isinstance(result, list) or len(result) != len(rows):
            raise ValueError((width, result))
        for index, (measured, target) in enumerate(zip(result, rows, strict=True)):
            if measured != target:
                raise ValueError(f"Grid or score mismatch at width {width}, combination {index + 1}.")
        if captures and width in (1160, 768, 390, 320):
            QTest.qWait(160)
            if not view.grab().save(str(captures / f"transfer-{width}.png")):
                raise OSError("Could not save the requested screenshot.")
    for prev, after in (("rate5", "rate20"), ("changes", "compact")):
        evaluate(f"document.getElementById('{prev}').focus()")
        QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
        wait_for(lambda key=after: evaluate(f"document.getElementById('{key}').checked"), "Arrow key did not select.")
    return widths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="Save four examples to a new directory.")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    if GUIDE.resolve(strict=True) != GUIDE:
        raise ValueError("Expected the original local guide.")
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["OctoBrowseTransferCheck"])
    source = QUrl.fromLocalFile(str(GUIDE))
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
    view.resize(WIDTHS[0] + 40, 980)
    view.show()
    try:
        widths = inspect(view, source, args.screenshots)
        if guard.requests != 1 or guard.blocked:
            raise ValueError("Expected a single local document request.")
        print(json.dumps(dict(widths=widths, checks=16 * len(widths), keyboard_groups=2,
                              local_requests=guard.requests, other_requests=guard.blocked)))
    finally:
        view.close()
        page.deleteLater()
        profile.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    main()
