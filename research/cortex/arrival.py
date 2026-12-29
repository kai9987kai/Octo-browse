"""Compare two trusted Qt source trees from the dashboard to first use, with disposable profiles."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAB = Path("octobrowse_ui/cortex/lab.py")
LEARNING = LAB.with_name("learning.py")
PROTOCOL = Path("docs/cortex/ARRIVAL_PROTOCOL.md")
ORDER = (("earlier", "deferred"), ("deferred", "earlier")) * 4
SEQUENCE = ("enable", "lesson", "enable")
TABS = ("Explore", "Compare", "Next evidence", "Learning", "Visual preview", "Model lab")
MIB = 1 << 20


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def child() -> dict:
    root = Path.cwd().resolve()
    sys.path.insert(0, str(root))
    from PyQt6.QtCore import QCoreApplication, QEvent, QObject, QStandardPaths, Qt, qVersion
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    import main
    from research.cortex.compatibility import memory
    from tests.live_cortex_smoke import Offline, wait_result
    from tests.live_workflow_smoke import wait_until

    assert Path(main.__file__).resolve() == root / "main.py"
    assert not (root / "build/cortex_native/octo_pico.dll").exists()
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["opt-in-measurement"])
    app.setQuitOnLastWindowClosed(False)
    assert app.platformName() == "windows"

    def drain() -> int:
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gc.collect()
        return memory()["after_close_bytes"]

    def elapsed(start: float, lab) -> float:
        QCoreApplication.processEvents()
        lab.repaint()
        QCoreApplication.processEvents()
        return round((time.perf_counter() - start) * 1000, 4)

    with tempfile.TemporaryDirectory(prefix="octo-first-use-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        window = main.OctoBrowse(settings_store=main.IsolatedSettingsStore(folder))
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        window.move(-4000, -4000)
        window.resize(1320, 875)
        guard = Offline(window)
        window.profile.setUrlRequestInterceptor(guard)
        window.show()
        try:
            wait_until(lambda: window.security_badge.text() == "Octo", "local dashboard", seconds=30)
            QTest.qWait(800)
            assert not any(name.startswith(("octobrowse.cortex", "octobrowse_ui.cortex")) for name in sys.modules)
            assert "_cortex_dock" not in vars(window)
            record = {"python": platform.python_version(), "qt": qVersion(), "dashboard": drain(),
                      "rounds": [], "lab_lf_sha256": file_digest(root / LAB),
                      "learning_lf_sha256": file_digest(root / LEARNING)}
            for method in SEQUENCE:
                start = time.perf_counter()
                window.open_cortex()
                lab = window._cortex_dock
                welcome = elapsed(start, lab)
                opened = memory()["after_close_bytes"]
                assert lab.isVisible() and lab.enable_button.isVisible() and not lab.enabled
                assert not lab.result and not lab.selection.documents
                descendants = len(lab.findChildren(QObject))
                start = time.perf_counter()
                activation = 0.0
                if method == "enable":
                    lab.enable_button.click()
                    activation = elapsed(start, lab)
                    assert lab.enabled and lab.tabs.isVisible() and not lab.selection.documents
                    start = time.perf_counter()
                    lab.lesson()
                else:
                    lab.demo_button.click()
                result = wait_result(lab)
                use = elapsed(start, lab)
                assert result.ranked == result.original and len(result.ranked) == 9
                assert not lab.learning.remember.isChecked() and not lab.learning.opt_in.isChecked()
                assert tuple(lab.tabs.tabText(i) for i in range(lab.tabs.count())) == TABS
                assert all(lab.selection.resolves(row.part) for row in result.ranked)
                positions = [(r.part.source.key, r.part.start, r.part.end, r.part.quote) for r in result.ranked]
                key = hashlib.sha256(json.dumps(positions).encode()).hexdigest()
                del positions, result
                lab.close()
                QTest.qWait(160)
                assert not lab.enabled and not lab.selection.documents and not lab.result
                assert not lab.explore.query.text() and not lab.explore.query.isUndoAvailable()
                assert not guard.external and not list(folder.glob("cortex-preferences-*"))
                record["rounds"].append({"action": method, "welcome_ms": welcome, "activation_ms": activation,
                                         "lesson_ms": use, "total_ms": round(welcome + activation + use, 4),
                                         "welcome_bytes": opened - record["dashboard"], "descendants": descendants,
                                         "closed_bytes": drain() - record["dashboard"], "citations": key})
            return record
        finally:
            window.close()
            wait_until(lambda: not window.isVisible(), "closed dashboard")
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def summarize(pairs: list[dict]) -> dict:
    if len(pairs) != len(ORDER):
        raise ValueError("Expected eight pairs.")
    hashes = set()
    environments = set()
    for pair, order in zip(pairs, ORDER, strict=True):
        if list(pair["order"]) != list(order):
            raise ValueError("Unexpected measurement order.")
        for key in order:
            record = pair[key]
            environments.add((record["python"], record["qt"]))
            if tuple(r["action"] for r in record["rounds"]) != SEQUENCE:
                raise ValueError("Incomplete opening sequence.")
            for row in record["rounds"]:
                hashes.add(row["citations"])
                total = round(sum(row[k + "_ms"] for k in ("welcome", "activation", "lesson")), 4)
                if (not 0 < total == row["total_ms"] < math.inf or row["welcome_ms"] <= 0 or row["lesson_ms"] <= 0
                        or row["descendants"] <= 0 or (row["activation_ms"] > 0) != (row["action"] == "enable")):
                    raise ValueError("Inconsistent desktop observations.")
    if len(hashes) != 1 or len(environments) != 1:
        raise ValueError("Different quotations or runtime.")

    def row_stats(index: int, name: str) -> dict:
        a = [p["earlier"]["rounds"][index][name] for p in pairs]
        b = [p["deferred"]["rounds"][index][name] for p in pairs]
        differences = [y - x for x, y in zip(a, b, strict=True)]
        return {"earlier": statistics.median(a), "deferred": statistics.median(b),
                "paired_median": round(statistics.median(differences), 5),
                "lower": sum(d < 0 for d in differences), "max_deferred": max(b)}

    stats = [{k: row_stats(i, k) for k in ("welcome_ms", "activation_ms", "lesson_ms", "total_ms", "welcome_bytes",
                                          "closed_bytes", "descendants")} for i in range(len(SEQUENCE))]
    first = stats[0]
    opening, memory = first["welcome_ms"], first["welcome_bytes"]
    gates = {
        "memory": memory["paired_median"] <= -max(4 * MIB, memory["earlier"] / 4) and memory["lower"] >= 6,
        "widgets": first["descendants"]["deferred"] * 2 < first["descendants"]["earlier"],
        "welcome": opening["paired_median"] <= -0.20 * opening["earlier"],
        "activation": first["activation_ms"]["deferred"] < 150,
        "through_result": all(s["total_ms"]["paired_median"] <= max(25, .15 * s["total_ms"]["earlier"])
                              for s in stats),
        "last_close": stats[-1]["closed_bytes"]["paired_median"] <= 2 * MIB,
    }
    return {"statistics": stats, "gates": gates, "passed": all(gates.values()), "citation_sha256": hashes.pop()}


def measure(earlier: Path) -> dict:
    if earlier == ROOT or not (earlier / LAB).is_file():
        raise ValueError("Choose a separate trusted reference tree.")
    pairs = []
    for index, order in enumerate(ORDER, 1):
        pair = {"order": list(order)}
        for method in order:
            base = ROOT if method == "deferred" else earlier
            p = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--child"],
                               cwd=base, timeout=120, capture_output=True)
            if p.returncode:
                raise RuntimeError(p.stderr[-1500:].decode("utf-8", "replace"))
            pair[method] = json.loads(p.stdout.splitlines()[-1])
            print(index, method, "completed", flush=True)
        pairs.append(pair)
    return {"protocol_sha256": file_digest(ROOT / PROTOCOL), "probe_sha256": file_digest(Path(__file__)),
            "scale": os.environ.get("QT_SCALE_FACTOR"), "pairs": pairs, "summary": summarize(pairs)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--earlier", type=Path, help="A second trusted OctoBrowse checkout. Executes its code.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    opts = parser.parse_args()
    if sys.platform != "win32" or sys.flags.optimize:
        parser.error("Run under Windows, with assertions enabled.")
    if opts.child:
        print(json.dumps(child()))
    elif opts.earlier and opts.output and not opts.output.exists() and opts.output.parent.is_dir():
        data = measure(opts.earlier.resolve(strict=True))
        with opts.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(data, indent=2) + "\n")
        print(data["summary"]["gates"])
    else:
        parser.error("Use --earlier and a fresh --output in an existing folder.")
