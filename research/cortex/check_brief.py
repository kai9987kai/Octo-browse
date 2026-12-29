"""Render the generated brief without page scripting, using a disposable off-the-record Qt profile."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt, qVersion
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

from tests.live_cortex_smoke import Offline
from tests.live_workflow_smoke import js, wait_until

from .brief import OUTPUT, PAIRS, PANELS, render
from .inspection_brief import CONDITIONS, PANELS as INSPECTION, POLICIES, read
from .reproduce import ARCHIVED, check

SIZES = ((1360, 950), (775, 920), (360, 780))
STATE = """
(() => {
    const shown = selector => Array.from(document.querySelectorAll(selector)).filter(el => el.offsetWidth > 0);
    const sheet = shown('.sheet'), effects = shown('.effect');
    const page = document.documentElement;
    const overflow = shown('.card,.scoregrid,.study,.effect,.sheet,.toolbar,.controls,header,footer')
        .filter(el => el.scrollWidth > el.clientWidth + 2);
    return {
        width: page.clientWidth, overflow: page.scrollWidth - page.clientWidth,
        clipped: overflow.map(el => el.className), panels: sheet.length, effects: effects.length,
        label: sheet[0]?.querySelector('h3').textContent,
        delta: effects[0]?.querySelector('.value').textContent.trim().split(' ')[0],
        bars: effects[0]?.querySelectorAll('svg rect').length,
        scores: effects[0]?.querySelectorAll('tbody tr').length,
        active: document.querySelectorAll('#retrieve input:checked').length,
        forbidden: document.querySelectorAll(
            'script,img,link,iframe,form,video,audio,object,[src],[href],[onclick]').length
    };
})()
"""

INSPECTION_STATE = """
(() => {
    const visible = Array.from(document.querySelectorAll('.chase')).filter(el => el.offsetWidth > 0);
    const chart = visible[0];
    const region = document.querySelector('#inspect');
    return {
        count: visible.length, key: chart?.className,
        active: region.querySelectorAll('input:checked').length,
        overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        clipped: [region, chart, chart?.querySelector('table'), chart?.querySelector('.summary')]
          .some(el => !el || el.scrollWidth > el.clientWidth + 1),
        rows: Array.from(chart.querySelectorAll('tbody tr')).map(row => [
          Number(row.cells[2].textContent), row.cells[3].textContent,
          parseFloat(row.querySelector('.track b').style.width)
        ])
    };
})()
"""


def check_inspections(frame, width, folder, desktop, study):
    rows = []
    js(frame, "document.getElementById('inspect').scrollIntoView()")
    for name in INSPECTION:
        js(frame, f"document.querySelector('label[for=i-{name}]').click()")
        for key in CONDITIONS:
            js(frame, f"document.querySelector('label[for=i-{key}]').click()")
            state = js(frame, INSPECTION_STATE)
            expected = study["panels"][name]
            total = expected["cases"]
            assert state["count"] == 1 and state["key"] == f"chase {name} {key}", state
            assert state["active"] == 2 and state["overflow"] <= 1 and not state["clipped"], state
            for method, (count, steps, bar) in zip(POLICIES, state["rows"], strict=True):
                item = expected[key]["policies"][method]
                assert count == item["a_hits" if key == "without_b" else "both"], state
                assert steps == f"{item['steps']/total:.2f}" and abs(bar - 100*count/total) <= 0.00051, state
            if desktop and name == "confirmation":
                QTest.qWait(120)
                assert frame.grab().save(str(folder / f"inspection-{width}-{key}.png"))
            rows.append({"width": width, "panel": name, "scenario": key, "methods": len(state["rows"])})
    js(frame, "document.querySelector('#inspect summary').click()")
    assert js(frame, "document.querySelector('#inspect details').open")
    assert js(frame, "document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
    js(frame, "document.querySelector('#inspect summary').click()")
    js(frame, "window.scrollTo(0, 0)")
    return rows


def exercise(folder: Path) -> dict:
    if sys.flags.optimize:
        raise ValueError("Keep assertions enabled.")
    expected, _ = check(ARCHIVED)
    page = render()
    if page != OUTPUT.read_text(encoding="utf-8"):
        raise ValueError("Rebuild the brief before checking the page.")
    folder.mkdir(exist_ok=False, parents=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["octo-study-brief"])
    profile = QWebEngineProfile(app)
    assert profile.isOffTheRecord()
    guard = Offline(profile)
    profile.setUrlRequestInterceptor(guard)
    frame = QWebEngineView()
    frame.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    frame.move(-4000, -4000)
    frame.resize(*SIZES[0])
    web = QWebEnginePage(profile, frame)
    web.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, False)
    web.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
    frame.setPage(web)
    ready = []
    frame.loadFinished.connect(ready.append)
    frame.show()
    rows = []
    views = []
    study = read("two-results")
    try:
        frame.setHtml(page)
        wait_until(lambda: ready, "loading the offline brief")
        assert ready == [True]
        for width, height in SIZES:
            frame.resize(width, height)
            QTest.qWait(150)
            print("Qt and CSS viewport widths", frame.width(), js(frame, "innerWidth"))
            wait_until(lambda size=width: js(frame, "window.innerWidth") == size, "responsive layout")
            for n, (name, title) in enumerate(PANELS.items()):
                js(frame, f"document.querySelector('label[for=s{n}]').click()")
                ranking = expected[name]["ranking"]
                for i, (left, right) in enumerate(PAIRS):
                    js(frame, f"document.querySelector('label[for=p{i}]').click()")
                    state = js(frame, STATE)
                    assert state["label"] == title and state["panels"] == state["effects"] == 1, state
                    assert state["active"] == 2 and not state["forbidden"], state
                    assert state["overflow"] <= 1 and not state["clipped"], state
                    assert state["bars"] == state["scores"] == ranking["families"], state
                    delta = ranking["comparisons"][f"{left} minus {right}"]["ndcg10"]["mean_delta"]
                    assert float(state["delta"].replace("−", "-")) == round(delta, 4), state
                    if app.platformName() == "windows" and (n == 0 or n == 2 and width == SIZES[0][0]):
                        QTest.qWait(100)
                        assert frame.grab().save(str(folder / f"brief-{width}-{n}-{i}.png"))
                    view = f".effect.s{n}.p{i}"
                    js(frame, f"document.querySelector('{view} summary').click()")
                    assert js(frame, f"document.querySelector('{view} details').open")
                    assert js(frame, "document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
                    js(frame, f"document.querySelector('{view} summary').click()")
                    rows.append({"width": width, "panel": name, "contrast": i, "families": state["bars"]})
            views.extend(check_inspections(frame, width, folder, app.platformName() == "windows", study))
        assert not guard.external
        return {"html_lf_sha256": hashlib.sha256(page.encode()).hexdigest(), "qt": qVersion(),
                "platform": app.platformName(), "external_requests": guard.external, "page_scripts": False,
                "checked": rows, "inspection": views}
    finally:
        frame.close()
        frame.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        profile.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True, help="Fresh folder for screenshots and a receipt.")
    target = cli.parse_args().output
    results = exercise(target)
    with (target / "results.json").open("x", encoding="ascii", newline="\n") as stream:
        stream.write(json.dumps(results, indent=2) + "\n")
    print(len(results["checked"]), "original and", len(results["inspection"]),
          "additional comparisons passed without page scripts or external requests.")
