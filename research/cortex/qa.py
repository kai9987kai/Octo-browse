"""Run real offline desktop checks with disposable profiles, per-case logs and a portable summary.

Only pass known, trusted unpacked source trees. Migration checks execute their Python code.
Run once per Python and Qt environment. Use a fresh output directory for every attempt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import sysconfig
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUI = (
    ("probe", "main.py", "--cortex-smoke"),
    ("sources", "tests/live_cortex_smoke.py"),
    ("lesson", "tests/live_cortex_lesson.py"),
    ("boards-bridge", "tests/live_cortex_bridge.py"),
    ("lifecycle", "tests/live_cortex_lifecycle.py"),
    ("privacy", "tests/cortex_privacy_smoke.py"),
)
PRIOR = (
    ("ui", "tests/live_ui_smoke.py"),
    ("workflows", "tests/live_workflow_smoke.py"),
    ("split", "tests/live_39_smoke.py"),
    ("tour", "examples/compare_tabs.py", "--check"),
    ("boards", "tests/live_40_smoke.py"),
    ("reader", "tests/live_reader_smoke.py"),
    ("demo", "examples/research_boards.py", "--check"),
    ("board-probe", "main.py", "--demo-smoke"),
    ("flow-probe", "main.py", "--workflow-smoke"),
)
REDIRECT = {"live_workflow_smoke", "live_39_smoke", "live_40_smoke", "live_reader_smoke"}


def redirected() -> None:
    """Keep generated files for each run separate. Never replace the original QA outputs."""
    from importlib import import_module

    name = Path(sys.argv[2]).stem
    if name not in REDIRECT:
        raise ValueError("Unknown desktop test.")
    sys.argv = sys.argv[2:]
    target = import_module("tests." + name)
    for module in ("tests.live_workflow_smoke", "tests.live_40_smoke"):
        if module in sys.modules:
            sys.modules[module].QA = Path(os.environ["OCTO_CORTEX_SHOTS"])
    raise SystemExit(target.main())


def suite(options: argparse.Namespace) -> int:
    from PyQt6.QtCore import PYQT_VERSION_STR, qVersion
    from PyQt6.QtWebEngineCore import qWebEngineChromiumVersion, qWebEngineVersion

    if sys.flags.optimize:
        raise ValueError("Checks require assertions. Start Python without -O.")
    env = os.environ.copy()
    for key in ("PYTHONOPTIMIZE", "PYTHONPATH", "QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "QTWEBENGINE_CHROMIUM_FLAGS",
                "QT_SCALE_FACTOR", "OCTO_REQUIRE_PICO", "QTWEBENGINE_DISABLE_SANDBOX"):
        env.pop(key, None)
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    modes = {"offscreen": {"QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
                           "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu"}}
    if sys.platform == "win32":
        modes["windows"] = {"QT_QPA_PLATFORM": "windows"}
        if options.scale:
            modes["windows"]["QT_SCALE_FACTOR"] = str(options.scale)
    elif options.legacy_matrix or options.native:
        raise ValueError("The reference workflow matrix and pinned adapter require Windows.")
    if options.native:
        env["OCTO_REQUIRE_PICO"] = "1"
    root = options.output.absolute()
    root.mkdir(parents=True, exist_ok=False)
    results: list[dict] = []
    summary = {
        "python": platform.python_version(), "platform": sysconfig.get_platform(), "qt": qVersion(),
        "pyqt": PYQT_VERSION_STR, "webengine": qWebEngineVersion(), "chromium": qWebEngineChromiumVersion(),
        "native_adapter_required": options.native, "platform_settings": modes, "cases": results,
    }

    def run(name: str, *args: str, mode: str = "console", scope: str = "cortex") -> None:
        case = f"{mode}-{name}"
        case_env = env | modes.get(mode, {}) | {"OCTO_CORTEX_SHOTS": str(root / case)}
        log = root / f"{case}.log"
        if args[0].startswith("tests/") and Path(args[0]).stem in REDIRECT:
            args = ("-m", "research.cortex.qa", "--redirect", *args)
        start = time.perf_counter()
        with log.open("xb") as f:
            try:
                proc = subprocess.run([sys.executable, "-u", "-B", "-X", "faulthandler", *args],
                                      env=case_env, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, timeout=300)
                code = proc.returncode
            except subprocess.TimeoutExpired:
                code = 124
        elapsed = round(time.perf_counter() - start, 3)
        digest = hashlib.sha256(log.read_bytes()).hexdigest()
        results.append({"name": name, "suite": scope, "mode": mode, "exit_code": code,
                        "seconds": elapsed, "log_sha256": digest})
        (root / "results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="ascii", newline="\n")
        print(case, code, f"{elapsed:.2f}s", flush=True)

    run("stdlib", "-I", "-S", "examples/cortex_lab.py", "--check")
    run("receipts", "-m", "research.cortex.reproduce")
    run("tables", "-m", "research.cortex.report", "--check")
    run("assets", "-I", "packaging/verify_frozen.py", "--cortex-inputs")
    if options.legacy40:
        previous = str(options.legacy40.resolve(strict=True))
        run("signatures", "-m", "research.cortex.regression", previous)
        run("migration", "-I", "tests/upgrade_cortex_smoke.py", previous, "--ui",
            mode="windows" if "windows" in modes else "offscreen")
    for mode in modes:
        for name, program, *flags in GUI:
            run(name, program, *flags, mode=mode)
    if options.legacy_matrix:
        run("dependencies", "-m", "pip", "check", scope="legacy")
        for version, previous in zip(("37", "38", "39"), options.legacy_matrix, strict=True):
            run("upgrade-" + version, "tests/upgrade_smoke.py", str(previous.resolve(strict=True)),
                mode="offscreen", scope="legacy")
        for mode in modes:
            for name, program, *flags in PRIOR:
                run(name, program, *flags, mode=mode, scope="legacy")
        for script in ("alpha", "main"):
            run(script, script + ".py", "--smoke-test", mode="windows", scope="legacy")
        run("recovery", "tests/live_workflow_smoke.py", "--damaged-cache", mode="windows", scope="legacy")
    failures = [r["mode"] + "-" + r["name"] for r in results if r["exit_code"]]
    print(len(results), "cases.", "Failed: " + ", ".join(failures) if failures else "All passed.")
    return int(bool(failures))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--redirect"]:
        redirected()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="Fresh folder for logs, screenshots and JSON.")
    parser.add_argument("--legacy40", type=Path, help="Trusted 4.0 tree for signature comparison and round trip.")
    parser.add_argument("--legacy-matrix", nargs=3, metavar=("V37", "V38", "V39"), type=Path,
                        help="Also run the 25 original Windows workflows with these trusted legacy source trees.")
    parser.add_argument("--native", action="store_true", help="Require the pinned x64 PICO backend.")
    parser.add_argument("--scale", type=float, help="Optional Qt scale multiplier for the Windows desktop cases.")
    sys.exit(suite(parser.parse_args()))
