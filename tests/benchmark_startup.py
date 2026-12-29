"""Time fresh temporary dashboards in this checkout and a trusted 3.9 source tree."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def dashboard(root: Path) -> dict:
    """Start from the selected source tree in a new, isolated interpreter."""
    sys.path.insert(0, str(root))
    main_cache = Path(importlib.util.cache_from_source(str(root / "main.py")))
    cached = main_cache.is_file()
    started = time.perf_counter()
    from main import OCTO_BROWSER_VERSION, IsolatedSettingsStore, OctoBrowse
    from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt, qVersion
    from PyQt6.QtWidgets import QApplication

    imported = time.perf_counter()
    if Path(sys.modules["main"].__file__).resolve() != root / "main.py" or not main_cache.is_file():
        raise RuntimeError("Loaded an unexpected source tree.")
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["octobrowse-dashboard-timing"])
    with tempfile.TemporaryDirectory(prefix="octobrowse-timing-", ignore_cleanup_errors=True) as folder:
        state = Path(folder).resolve()
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(state))
        try:
            if not all(Path(p).resolve().is_relative_to(state) for p in (
                browser.profile.persistentStoragePath(), browser.profile.cachePath(),
            )):
                raise RuntimeError("Expected temporary WebEngine storage.")
            browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            browser.move(-4000, -4000)
            browser.resize(1200, 780)
            browser.show()
            shown = time.perf_counter()
            view = browser.current_browser()
            while time.perf_counter() - shown < 30:
                app.processEvents()
                if (
                    view.property("generated_page") and view.property("load_ok")
                    and not view.property("loading") and not view.property("generated_navigation_pending")
                    and view.url().host() == "octobrowse.local" and browser.security_badge.text() == "Octo"
                ):
                    ready = time.perf_counter()
                    return {
                        "version": OCTO_BROWSER_VERSION, "qt": qVersion(), "platform": app.platformName(),
                        "had_bytecode": cached,
                        "import_ms": round((imported - started) * 1000, 2),
                        "construct_and_show_ms": round((shown - imported) * 1000, 2),
                        "dashboard_after_show_ms": round((ready - shown) * 1000, 2),
                        "total_ms": round((ready - started) * 1000, 2),
                    }
                time.sleep(0.01)
            raise TimeoutError("The generated dashboard did not finish loading with its expected identity.")
        finally:
            browser.close()
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def compare(baseline: Path, rounds: int, cache: Path) -> dict:
    if not 1 <= rounds <= 50:
        raise ValueError("Choose between 1 and 50 paired rounds.")
    script = Path(__file__).resolve()
    order = [("3.9", baseline.resolve()), ("4.0", script.parents[1])]
    for _, root in order:
        if not (root / "main.py").is_file():
            raise ValueError(f"Missing main.py in {root}.")
    samples: dict[str, list[dict]] = {key: [] for key, _ in order}
    runtime = None
    for index in range(rounds + 1):
        for version, root in order:
            # Give each tree an empty private bytecode cache for its warm-up.
            # Otherwise -B can still read old .pyc files in just one checkout.
            run = subprocess.run(
                [sys.executable, "-I", "-X", f"pycache_prefix={cache / version}", str(script), "--sample", str(root)],
                cwd=root, capture_output=True, timeout=90,
            )
            if run.returncode:
                raise RuntimeError(run.stderr.decode("utf-8", "replace")[-1500:] or str(run.returncode))
            sample = json.loads(run.stdout.splitlines()[-1])
            if sample.pop("version") != version:
                raise ValueError(f"Expected OctoBrowse {version} in {root}.")
            if sample.pop("had_bytecode") != bool(index):
                raise RuntimeError("Unexpected bytecode cache state for this round.")
            info = {key: sample.pop(key) for key in ("qt", "platform")}
            if runtime is not None and runtime != info:
                raise RuntimeError("The paired runs used different Qt runtimes.")
            runtime = info
            if index:
                samples[version].append(sample)
        order.reverse()
    return {
        "python": platform.python_version(), "runtime": runtime, "paired_rounds": rounds,
        "order_first_measured": ["4.0", "3.9"], "scale_override": os.environ.get("QT_SCALE_FACTOR"),
        "bytecode": "Each checkout populated a new private cache during one unmeasured warm-up.",
        "median": {version: {key: round(statistics.median(row[key] for row in rows), 2)
                             for key in rows[0]} for version, rows in samples.items()},
        "samples": samples,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_39_source", type=Path, help="Earlier code will execute in a separate process.")
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--sample", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.sample:
        print(json.dumps(dashboard(args.trusted_39_source.resolve())))
    else:
        with tempfile.TemporaryDirectory(prefix="octo-cache-") as temp:
            print(json.dumps(compare(args.trusted_39_source, args.rounds, Path(temp).resolve()), indent=2))
