"""Compare the Windows dashboard parent process on trusted 4.5 and 4.6 source trees."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "docs/tables/idle.json"
ORDER = tuple(itertools.permutations("ABH"))
NOTE = ("A and B are 4.5. H is 4.6. Each order once, separate process and profile. "
        "Windows parent at dashboard ready + 500 ms. Byte units.")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def modules() -> list[str]:
    delta = json.loads((ROOT / "docs/tables/source-4.6.json").read_bytes())
    return sorted(name[:-3].replace("/", ".") for name in delta["new_inputs"] if name.endswith(".py"))


def measurements(rows: list) -> dict:
    results = {}
    for metric in ("working", "private", "peak"):
        medians = {k: statistics.median(row[k][metric] for row in rows) for k in "ABH"}
        changes = [row["H"][metric] - (row["A"][metric] + row["B"][metric]) / 2 for row in rows]
        spread = [abs(row["A"][metric] - row["B"][metric]) for row in rows]
        results[metric] = dict(medians=medians, median_paired_delta=statistics.median(changes),
                               range_paired_delta=[min(changes), max(changes)],
                               median_control_difference=statistics.median(spread))
    return results


def verify(data: dict) -> None:
    rows = data["attempts"]
    require(data["comparison"] == NOTE and data["added_modules"] == modules()
            and [tuple(r) for r in rows] == list(ORDER), "Missing or reordered launches.")
    imports, qt = set(), set()
    for row in rows:
        for label, item in row.items():
            count, digest = item["imported"], item["imported_sha256"]
            imports.add((count, digest))
            qt.add(item["qt"])
            require(type(count) is int and count > 0 and len(digest) == 64
                    and set(digest) <= set("0123456789abcdef") and item["added_imports"] == [],
                    "Unexpected dashboard modules.")
            duration = item["seconds"]
            require(type(item["exit"]) is int and item["exit"] == 0 and item["visible"] is True
                    and item["platform"] == "windows" and item["version"] == ("4.6" if label == "H" else "4.5")
                    and type(duration) in (int, float) and math.isfinite(duration) and 0 < duration < 155,
                    "Unexpected dashboard run.")
            require(all(type(item[k]) is int and item[k] > 12_000_000 for k in ("private", "working", "peak"))
                    and item["peak"] >= item["working"], "Invalid process measurements.")
    require(len(qt) == len(imports) == 1 and data["import_change"] == {"added": [], "absent": []},
            "Inconsistent Qt or application imports.")
    require(data["bytes"] == measurements(rows), "Unexpected memory summary.")


def memory() -> dict:
    from ctypes import POINTER, Structure, WinDLL, byref, c_int, c_size_t, c_uint32, c_void_p, sizeof

    class Metrics(Structure):
        _fields_ = [("cb", c_uint32), ("PageFaultCount", c_uint32)] + [(k, c_size_t) for k in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
            "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
            "PrivateUsage",
        )]

    get_process = WinDLL("kernel32", use_last_error=True).GetCurrentProcess
    get_process.argtypes, get_process.restype = [], c_void_p
    info = WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    info.argtypes, info.restype = [c_void_p, POINTER(Metrics), c_uint32], c_int
    out = Metrics()
    out.cb = sizeof(out)
    require(bool(info(get_process(), byref(out), out.cb)), "Could not inspect this process.")
    return dict(working=out.WorkingSetSize, peak=out.PeakWorkingSetSize, private=out.PrivateUsage)


def worker(root: Path) -> None:
    require(root == Path.cwd() and sys.flags.isolated and not any(n.startswith("octobrowse") for n in sys.modules),
            "Expected an isolated process.")
    sys.path.insert(0, str(root))
    from main import OCTO_BROWSER_VERSION, IsolatedSettingsStore, OctoBrowse
    from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt, qVersion
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    require(Path(sys.modules["main"].__file__).resolve() == root / "main.py", "Different source tree.")
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(["octobrowse-idle-check"])
    with tempfile.TemporaryDirectory(prefix="octobrowse-idle-", ignore_cleanup_errors=True) as folder:
        state = Path(folder).resolve()
        browser = OctoBrowse(settings_store=IsolatedSettingsStore(state))
        try:
            paths = (browser.profile.persistentStoragePath(), browser.profile.cachePath())
            require(all(Path(p).resolve().is_relative_to(state) for p in paths), "Expected temporary storage.")
            browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            browser.move(-4000, -4000)
            browser.resize(1200, 780)
            browser.show()
            view = browser.current_browser()

            def ready() -> bool:
                return bool(view.property("generated_page") and view.property("load_ok")
                            and not view.property("loading")
                            and not view.property("generated_navigation_pending")
                            and view.url().host() == "octobrowse.local" and browser.security_badge.text() == "Octo")

            start = time.perf_counter()
            while not ready() and time.perf_counter() - start < 30:
                app.processEvents()
                time.sleep(.01)
            require(ready(), "Dashboard did not load.")
            QTest.qWait(500)
            require(ready() and browser.current_browser() is view, "Dashboard changed.")
            metrics = memory()
            names = sorted(k for k in sys.modules if k in ("octobrowse", "octobrowse_ui")
                           or k.startswith(("octobrowse.", "octobrowse_ui.")))
            require(all(Path(sys.modules[k].__file__).resolve().is_relative_to(root) for k in names),
                    "Module from another source tree.")
            result = dict(version=OCTO_BROWSER_VERSION, qt=qVersion(), platform=app.platformName(),
                          visible=browser.isVisible(), imports=names, **metrics)
            print("IDLE", json.dumps(result), flush=True)
        finally:
            browser.close()
            browser.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def sample(root: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in (
        "PYTHONPATH", "PYTHONHOME", "PYTHONPYCACHEPREFIX", "QT_QUICK_BACKEND", "QTWEBENGINE_CHROMIUM_FLAGS",
        "OCTO_REQUIRE_PICO", "QT_PLUGIN_PATH", "PYTHONFAULTHANDLER", "QT_WEBENGINE_DISABLE_SANDBOX",
    )}
    env.update(QT_QPA_PLATFORM="windows", QT_SCALE_FACTOR="0.666667", PYTHONUTF8="1")
    with tempfile.TemporaryDirectory(prefix="octo-parent-") as home:
        for name, part in (("HOME", "home"), ("USERPROFILE", "home"), ("LOCALAPPDATA", "local"),
                           ("APPDATA", "roaming"), ("TEMP", "temp"), ("TMP", "temp"), ("TMPDIR", "temp")):
            folder = Path(home) / part
            folder.mkdir(exist_ok=True)
            env[name] = str(folder)
        t = time.perf_counter()
        out = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", Path(__file__), "--worker", root],
                             env=env, cwd=root, stdout=subprocess.PIPE, check=True, timeout=155)
        elapsed = round(time.perf_counter() - t, 3)
    item, = [json.loads(line[5:]) for line in out.stdout.splitlines() if line.startswith(b"IDLE ")]
    return item | dict(exit=out.returncode, seconds=elapsed)


def run(previous: Path) -> dict:
    sys.path.insert(0, str(ROOT))
    from research.cortex import evolution

    inventory = evolution.inventory(previous)
    require(inventory["base"] == evolution.MAPS_RELEASE, "Use a trusted 4.5 tree.")
    evolution.verify(inventory)
    rows = []
    for order in ORDER:
        print("".join(order), file=sys.stderr, flush=True)
        rows.append({k: sample(ROOT if k == "H" else previous) for k in order})
    before, after = set(rows[0]["A"]["imports"]), set(rows[0]["H"]["imports"])
    for row in rows:
        for item in row.values():
            names = item.pop("imports")
            item.update(imported=len(names), imported_sha256=hashlib.sha256(json.dumps(names).encode()).hexdigest(),
                        added_imports=sorted(set(modules()).intersection(names)))
    return dict(comparison=NOTE, added_modules=modules(), attempts=rows, bytes=measurements(rows),
                import_change=dict(added=sorted(after - before), absent=sorted(before - after)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reference", type=Path, nargs="?", help="Trusted 4.5 tree to execute in separate processes.")
    cli.add_argument("--output", type=Path, help="Create a JSON file on Windows.")
    cli.add_argument("--verify", action="store_true", help="Check recorded results on any platform.")
    cli.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.verify and not (args.reference or args.worker or args.output):
        data = json.loads(PROOF.read_bytes())
    elif (os.name == "nt" and args.reference and args.output and not (args.worker or args.verify)
          and args.output.suffix == ".json" and args.output.absolute() == args.output.resolve()
          and not args.output.exists()):
        data = run(args.reference.resolve(strict=True))
        verify(data)
        with args.output.open("x", encoding="utf8", newline="\n") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    elif os.name == "nt" and args.worker and not (args.output or args.verify or args.reference):
        worker(args.worker.resolve(strict=True))
        sys.exit(0)
    else:
        cli.error("Use --verify or supply a trusted 4.5 source tree and a new JSON output path on Windows.")
    verify(data)
    print(json.dumps(data["bytes"]))
