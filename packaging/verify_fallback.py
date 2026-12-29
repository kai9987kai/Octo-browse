"""Exercise the Windows folder build with optional components omitted from a disposable copy.

Run after verify_installer.py in a trusted build. Copy the application once,
then add the real model and the real DLL in stages. Never modify staging or
installed files. These checks use OctoBrowse's temporary profile switches.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from verify_installer import FOLDER, MODES, ROOT, files, manifest, sha  # noqa: E402

MODEL = "_internal/octobrowse/cortex/data/browser.pico"
DLL = "_internal/cortex_native/octo_pico.dll"


def check(installation: Path, work: Path) -> None:
    if sys.platform != "win32" or sys.flags.optimize:
        raise ValueError("Use Windows with assertions enabled.")
    if work.resolve() != work or not work.is_relative_to(ROOT / "build"):
        raise ValueError("Choose a fresh output directory inside build/.")
    before = files(FOLDER)
    build = manifest()
    installer = json.loads(installation.read_bytes())
    h = hashlib.sha256()
    for key in sorted(before):
        h.update(key.encode("utf-8") + b"\0" + bytes.fromhex(before[key][1]))
    payload = h.hexdigest()
    assert payload == installer["sorted_utf8_path_nul_binary_sha256_digest"]
    assert installer["payload_file_count"] == len(before) == installer["matching_names_and_sha256"]
    assert installer["app_executable_sha256"] == before["OctoBrowse.exe"][1]
    pins = build["application_inputs"]["cortex"]
    assert before[DLL][1] == pins["adapter_sha256"] == installer["adapter_sha256"]
    assert before[MODEL][1] == pins["model_sha256"]
    if shutil.disk_usage(ROOT).free < installer["payload_bytes"] + 512 * 1024 * 1024:
        raise OSError("Insufficient space for the disposable folder copy and profiles.")
    work.mkdir(parents=True, exist_ok=False)
    report = {"version": build["version"], "staged_payload_sha256": payload, "checks": []}
    with tempfile.TemporaryDirectory(prefix="isolated-", dir=work) as scratch:
        directory = Path(scratch)
        assert directory.resolve() == directory and directory.parent == work
        app = directory / "program"
        app.mkdir()
        for path in sorted(set(before) - {MODEL, DLL}):
            target = app / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FOLDER / path, target)
        assert files(app) == {k: v for k, v in before.items() if k not in (MODEL, DLL)}
        assert not any((app / name).samefile(FOLDER / name) for name in before if name not in (MODEL, DLL))

        def restore(path: str) -> None:
            target = app / path
            assert not target.exists()
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FOLDER / path, target)
            assert sha(target) == before[path][1] and not target.samefile(FOLDER / path)

        def probe(mode: str, *, native_required: bool = False, expected: int = 0) -> None:
            have_model = (app / MODEL).is_file()
            have_dll = (app / DLL).is_file()
            label = f"{len(report['checks']) + 1:02d}-{mode[2:]}"
            env = dict(os.environ, TEMP=scratch, TMP=scratch, TMPDIR=scratch)
            env.pop("OCTO_REQUIRE_PICO", None)
            if native_required:
                env["OCTO_REQUIRE_PICO"] = "1"
            started = time.perf_counter()
            with (work / (label + ".log")).open("xb") as log:
                code = subprocess.run([str(app / "OctoBrowse.exe"), mode], cwd=app, env=env, stdout=log,
                                      stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW,
                                      timeout=180).returncode
            row = {"mode": mode, "model_present": have_model, "dll_present": have_dll,
                   "require_native": native_required, "expected": expected, "exit_code": code,
                   "seconds": round(time.perf_counter() - started, 3)}
            report["checks"].append(row)
            print(label, row, flush=True)
            if code != expected:
                raise ValueError(f"Unexpected return code for {label}.")

        for mode in MODES:
            if mode != "--cortex-smoke":
                probe(mode)
        # The Lab self-test requires a verified model even in fallback mode.
        # A nonzero result here is a negative control, not a passing Lab test.
        probe("--cortex-smoke", expected=1)
        restore(MODEL)
        probe("--cortex-smoke")
        probe("--cortex-smoke", native_required=True, expected=1)
        restore(DLL)
        probe("--cortex-smoke", native_required=True)
        assert files(app) == before
    assert files(FOLDER) == before and manifest() == build
    with (work / "fallback.json").open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    opts = parser.parse_args()
    check(opts.installer_report.resolve(strict=True), opts.output.absolute())
