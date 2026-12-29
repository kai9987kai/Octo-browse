"""Estimate incremental Windows host working set for a full Qt research session.

Four alternating pairs of fresh processes, eight timed periods each. The
idle control leaves the same synthetic dashboard open for the same schedule.
The working set includes interpreter, UI, allocator and runtime caches. It
does not include WebEngine child processes or measure private heap bytes.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUNDS = 8
PERIOD = 1.8
ORDERS = (("session", "idle"), ("idle", "session")) * 2


def sample(mode: str) -> dict:
    sys.path.insert(0, str(ROOT))
    from PyQt6.QtCore import PYQT_VERSION_STR, QCoreApplication, QEvent, QStandardPaths, Qt, qVersion
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    from main import IsolatedSettingsStore, OctoBrowse
    from research.cortex.compatibility import memory
    from tests.live_cortex_smoke import Offline, wait_result
    from tests.live_workflow_smoke import wait_until

    def count() -> int:
        return sum(k.startswith(("octobrowse.cortex", "octobrowse_ui.cortex")) for k in sys.modules)

    def snapshot() -> int:
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gc.collect()
        return memory()["after_close_bytes"]

    def lesson() -> dict:
        browser.open_cortex()
        lab = browser._cortex_dock
        assert not lab.enabled and not lab.selection.documents and not lab.learning.remember.isChecked()
        panel = snapshot()
        lab.lesson()
        wait_result(lab)
        lab.explore.order.setCurrentIndex(2)
        result = wait_result(lab)
        assert result.scores and len(result.ranked) == 9
        assert all(lab.selection.resolves(row.part) for row in result.ranked)
        ready = snapshot()
        lab.tabs.setCurrentWidget(lab.compare)
        lab.compare.words.click()
        lab.tabs.setCurrentWidget(lab.forge)
        lab.forge.create()
        lab.forge.contrast.setCurrentIndex(2)
        QTest.qWait(80)
        assert lab.forge.preview and lab.forge.before.toPlainText() == lab.forge.after.toPlainText()
        preview = snapshot()
        lab.close()
        assert not lab.enabled and not lab.result and not lab.forge.preview and not lab.selection.documents
        return {"dock": panel, "native_rank": ready, "preview": preview}

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["Research memory check"])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-dock-") as tmp:
        folder = Path(tmp)
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(folder))
        browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        browser.move(-4000, -4000)
        browser.resize(1320, 875)
        interceptor = Offline(browser)
        browser.profile.setUrlRequestInterceptor(interceptor)
        browser.show()
        try:
            wait_until(lambda: browser.security_badge.text() == "Octo", "isolated dashboard", seconds=30)
            QTest.qWait(800)
            assert count() == 0 and not browser.openai_api_key and "_cortex_dock" not in vars(browser)
            entry = {"mode": mode, "python": platform.python_version(), "qt": qVersion(), "pyqt": PYQT_VERSION_STR,
                     "platform": app.platformName(), "dashboard": snapshot(), "modules_at_start": count(), "rounds": []}
            for _ in range(ROUNDS):
                start = time.perf_counter()
                current = lesson() if mode == "session" else {}
                left = PERIOD - (time.perf_counter() - start)
                QTest.qWait(max(1, round(left * 1000)))
                current["after_period"] = snapshot()
                current["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 2)
                entry["rounds"].append(current)
                assert not interceptor.external and not list(folder.glob("cortex-preferences-*"))
            entry["modules_at_end"] = count()
            assert (count() == 0) == (mode == "idle")
            return entry
        finally:
            browser.close()
            wait_until(lambda: not browser.isVisible(), "close")
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def summarize(pairs: list[dict]) -> dict:
    if len(pairs) != len(ORDERS):
        raise ValueError("Incomplete paired runs.")
    rows = {}
    for order, trial in zip(ORDERS, pairs, strict=True):
        if tuple(trial["order"]) != order:
            raise ValueError("Unexpected memory probe order.")
        for mode in order:
            run = trial[mode]
            if (run["mode"] != mode or len(run["rounds"]) != ROUNDS or run["modules_at_start"]
                    or (run["modules_at_end"] == 0) != (mode == "idle") or run["platform"] != "windows"):
                raise ValueError("Unexpected session.")
    for label, step, key in (
        ("opened", 0, "dock"), ("ranked", 0, "native_rank"), ("preview", 0, "preview"),
        ("first_close", 0, "after_period"), ("last_close", -1, "after_period"),
    ):
        samples = []
        for pair in pairs:
            active = pair["session"]
            net = active["rounds"][step][key] - active["dashboard"]
            if key == "after_period":
                idle = pair["idle"]
                net -= idle["rounds"][step][key] - idle["dashboard"]
            samples.append(net)
        rows[label] = {"deltas": samples, "median_bytes": statistics.median(samples)}
    return rows


def measure() -> dict:
    pairs = []
    for index, order in enumerate(ORDERS, 1):
        pair = {"order": list(order)}
        for mode in order:
            child = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--child", mode],
                                   timeout=120, capture_output=True)
            if child.returncode:
                raise RuntimeError(child.stderr[-1200:].decode("utf-8", "replace"))
            pair[mode] = json.loads(child.stdout.splitlines()[-1])
            print(index, mode, "completed", flush=True)
        pairs.append(pair)
    return {"period_seconds": PERIOD, "rounds": ROUNDS, "scale_override": os.environ.get("QT_SCALE_FACTOR"),
            "units": "Host working set bytes. Only post-close deltas subtract the paired idle change.",
            "pairs": pairs, "summary": summarize(pairs)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child", choices=ORDERS[0], help=argparse.SUPPRESS)
    opts = parser.parse_args()
    if sys.platform != "win32" or sys.flags.optimize:
        parser.error("Run with assertions enabled and the verified x64 adapter on Windows.")
    if opts.child:
        print(json.dumps(sample(opts.child)))
    elif opts.output and not opts.output.exists():
        receipt = measure()
        with opts.output.open("x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(receipt, indent=2) + "\n")
    else:
        parser.error("Choose a fresh output path.")
