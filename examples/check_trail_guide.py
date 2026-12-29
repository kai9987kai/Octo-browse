"""Exercise the local tram guide at desktop and phone widths in a disposable QtWebEngine profile."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, QStandardPaths, Qt, QUrl
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

GUIDE = Path(__file__).resolve().parents[1] / "docs/trails/TRAM.html"
WIDTHS = (1160, 921, 901, 900, 815, 750, 741, 740, 720, 570, 412, 410, 390, 360, 320)
# Independent expectations for the fictional lesson. The third value counts
# transitions where both adjacent versions are included.
CHOICES = {"match": [2, 5, 0], "changes": [6, 5, 6], "latest": [2, 2, 0], "all": [6, 5, 6]}
INSPECT = """
(() => {
    const visible = [...document.querySelectorAll('.panel')].filter(e => e.offsetWidth);
    const p = visible[0];
    const root = document.documentElement;
    const nodes = 'section,li,.panel,.files,.cards,.panels,.marks,.metrics,fieldset,label,.ticket,.hero,details';
    const overflow = [...document.querySelectorAll(nodes)].filter(
        e => e.offsetWidth && e.scrollWidth > e.clientWidth + 1
    ).map(e => e.className || e.tagName);
    return {
        id: p.id, panels: visible.length, cards: p.querySelectorAll('.cards li').length,
        copies: p.querySelectorAll('li.in').length,
        metrics: [...p.querySelectorAll('b')].map(e => parseInt(e.innerText)),
        extra: root.scrollWidth - root.clientWidth, overflow
    };
})()
"""


class LocalOnly(QWebEngineUrlRequestInterceptor):
    def __init__(self, source: QUrl) -> None:
        super().__init__()
        self.source = source
        self.requests = self.blocked = 0

    def interceptRequest(self, info) -> None:
        self.requests += 1
        if info.requestUrl() != self.source:
            self.blocked += 1
            info.block(True)


def wait_for(condition, message: str) -> None:
    deadline = time.monotonic() + 12
    while not condition():
        if time.monotonic() > deadline:
            raise TimeoutError(message)
        QTest.qWait(30)


def check(view: QWebEngineView, source: QUrl, output: Path | None) -> list[int]:
    def run(script: str):
        answer = []
        view.page().runJavaScript(script, answer.append)
        wait_for(lambda: answer, "No response from the guide.")
        return answer[0]

    def capture(label: str) -> None:
        # loadFinished can precede the first compositor frame by hundreds of ms.
        def painted() -> bool:
            frame = view.grab()
            raster = frame.toImage()
            colors = (raster.pixelColor(raster.width() * x // 20, raster.height() * y // 20)
                      for x in range(3, 16) for y in range(3, 7))
            if sum(color.name() == "#142442" for color in colors) < 10:
                return False
            if output and not frame.save(str(output / f"{label}.png")):
                raise OSError("Could not save the requested screenshot.")
            return True
        wait_for(painted, "Waiting for the dark timetable banner to paint.")

    loaded = []
    view.loadFinished.connect(loaded.append)
    view.load(source)
    wait_for(lambda: loaded, "The local guide failed to load.")
    if loaded != [True] or run("document.scripts.length") != 0:
        raise ValueError("Expected the script-free guide.")
    # Qt and WebEngine can round a fractional display scale differently.
    # Calibrate once, then wait for each actual CSS width at the breakpoint.
    offset = run("innerWidth") - view.width()
    if abs(offset) > 3:
        raise ValueError(f"Unexpected browser viewport offset {offset}.")
    observed = []
    for width in WIDTHS:
        view.resize(width - offset, 920)
        wait_for(lambda w=width: run("innerWidth") == w, f"Expected a {width}px viewport, offset {offset}.")
        actual = run("innerWidth")
        observed.append(actual)
        for key, numbers in CHOICES.items():
            run(f"document.querySelector('label[for={key}]').click()")
            state = run(INSPECT)
            if state != {"id": f"result-{key}", "panels": 1, "cards": 6, "copies": numbers[0],
                         "metrics": numbers, "extra": 0, "overflow": []}:
                raise ValueError((actual, key, state))
            if width in (1160, 750, 390, 320) and key == "match":
                QTest.qWait(120)
                capture(f"tram-{width}")

    run("document.querySelectorAll('summary').forEach(s => s.click())")
    if (run("document.querySelectorAll('details[open]').length") != 6
            or not run("document.querySelectorAll('details blockquote')[1].innerText.includes('23:15')")
            or run(INSPECT)["extra"] or run(INSPECT)["overflow"]):
        raise ValueError("Could not inspect the six reports.")
    run("document.getElementById('match').focus()")
    QTest.keyClick(view.focusProxy() or view, Qt.Key.Key_Right)
    wait_for(lambda: run("document.getElementById('changes').checked"), "Radio keyboard navigation failed.")
    return observed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="Create a new directory of local screenshots.")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=False)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["OctoBrowseGuideCheck"])
    target = QUrl.fromLocalFile(str(GUIDE))
    guard = LocalOnly(target)
    profile = QWebEngineProfile(app)
    if not profile.isOffTheRecord():
        raise ValueError("The guide check requires a temporary profile.")
    profile.setUrlRequestInterceptor(guard)
    page = QWebEnginePage(profile, app)
    view = QWebEngineView()
    view.setPage(page)
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.move(-4000, -4000)
    view.resize(WIDTHS[0] + 40, 920)
    view.show()
    try:
        widths = check(view, target, args.screenshots)
        if guard.requests != 1 or guard.blocked:
            raise ValueError("Expected a single local HTML request.")
        print(json.dumps({"widths": widths, "selections": CHOICES, "checks": len(widths) * len(CHOICES),
                          "local_requests": guard.requests, "other_requests": guard.blocked, "keyboard": True,
                          "expanded_reports": 6, "paints_checked": 4}))
    finally:
        view.close()
        for obj in (page, profile):
            obj.deleteLater()
            app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    main()
