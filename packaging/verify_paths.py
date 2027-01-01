"""Run the trusted portable build in disposable Windows profiles below a Unicode path.

Use --reference for the exact 4.0 preview, or omit it to check the portable
from a verified local build. This probe never invokes Setup. It creates
one short-lived executable copy. Keep the report and inspect the local logs.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from verify_installer import PORTABLE, ROOT, manifest, sha  # noqa: E402

REFERENCE = "253c3a0754f08441ec557039bf72eefcf9c4af2d09e57375080aa3a1fed0e9a8"
FOLDER = "Portable (Été 42) • 港 Δ"
ROUTES = {
    "USERPROFILE": "HOME", "HOME": "HOME", "TEMP": "临时 (Temp)", "TMP": "临时 (Temp)",
    "LOCALAPPDATA": "HOME/AppData/Local", "APPDATA": "HOME/AppData/Roaming",
}
INHERIT = {
    "SYSTEMDRIVE", "SYSTEMROOT", "WINDIR", "HOMEDRIVE", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
    "PATH", "COMSPEC", "PATHEXT", "PROGRAMFILES", "PROGRAMFILES(X86)", "COMMONPROGRAMFILES", "PROGRAMDATA",
    "ALLUSERSPROFILE",
}
MODES = (("--smoke-test",), ("--workflow-smoke",), ("--research-demo", "--demo-smoke"))
CORTEX = ("--cortex-demo", "--cortex-smoke")
TRAILS = ("--trails-demo", "--trails-smoke")
TEMPORARY = ("--temporary", "--temporary-smoke")
TIMELINE = ("--timeline-demo", "--timeline-smoke")
NUMBERS = ("--numbers-demo", "--numbers-smoke")
MAP = ("--map-demo", "--map-smoke")
TABLE = ("--table-demo", "--table-smoke")


def probe(copy: Path, index: int, args: tuple[str, ...], native: bool) -> dict:
    session = copy.parent / f"Essai {index}"
    session.mkdir()
    for name in set(ROUTES.values()):
        (session / name).mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k.upper() in INHERIT}
    env.update({k: str(session / v) for k, v in ROUTES.items()})
    env.update(QT_QPA_PLATFORM="windows", QT_SCALE_FACTOR=os.environ.get("QT_SCALE_FACTOR", "1"))
    if native:
        env["OCTO_REQUIRE_PICO"] = "1"
    log = copy.parent.parent / f"{index}.log"
    start = time.monotonic()
    with log.open("xb") as f:
        p = subprocess.run([copy, *args], cwd=session, env=env, timeout=240, creationflags=subprocess.CREATE_NO_WINDOW,
                           stdout=f, stderr=subprocess.STDOUT)
    elapsed = round(time.monotonic() - start, 3)
    retained = dict(temp=0, graphics=0, other=0)
    profile = False
    for item in session.rglob("*"):
        if item.resolve() != item:
            raise ValueError("Unexpected redirected test path.")
        if item.name.startswith(("octobrowse-smoke-", "octobrowse-temporary-", "cortex-preferences-")):
            profile = True
        if item.is_file():
            group = "other"
            if item.is_relative_to(session / ROUTES["TEMP"]):
                group = "temp"
            elif item.is_relative_to(session / ROUTES["LOCALAPPDATA"] / "D3DSCache"):
                group = "graphics"
            retained[group] += 1
    print(args[-1], p.returncode, elapsed, retained, flush=True)
    return {"arguments": list(args), "exit_code": p.returncode, "log_sha256": sha(log),
            "seconds": elapsed, "files_after_exit": retained, "profile_or_preferences_left": profile}


def check(work: Path, reference: Path | None = None) -> None:
    if sys.platform != "win32" or sys.flags.optimize:
        raise OSError("Use Windows with Python assertions enabled.")
    if work.resolve() != work or not work.is_relative_to(ROOT / "build") or work == ROOT / "build":
        raise ValueError("Use a new direct path below build/.")
    if reference is None:
        info = manifest()
        source = PORTABLE
        native = bool(info["application_inputs"]["cortex"]["adapter_sha256"])
        version = info["version"]
        expected, = (a["sha256"].lower() for a in info["artifacts"] if a["file"] == PORTABLE.name)
    else:
        source, expected, native, version = reference.absolute(), REFERENCE, False, "4.0"
    if sha(source) != expected:
        raise ValueError("Unexpected executable.")
    if shutil.disk_usage(ROOT).free < 1_600_000_000:
        raise OSError("Insufficient temporary space.")
    work.mkdir(parents=True)
    folder = work / FOLDER
    folder.mkdir()
    copy = folder / f"OctoBrowse-{version}.exe"
    with source.open("rb") as src, copy.open("xb") as dest:
        shutil.copyfileobj(src, dest, 1024 * 1024)
    if copy.samefile(source) or sha(copy) != expected:
        raise ValueError("Invalid executable copy.")
    modes = MODES if reference is not None else (*MODES, CORTEX, TRAILS, TEMPORARY, TIMELINE, NUMBERS, MAP, TABLE)
    rows = [probe(copy, i, args, native) for i, args in enumerate(modes)]
    if sha(copy) != expected or sha(source) != expected:
        raise ValueError("An executable changed during verification.")
    copy.unlink()
    report = {"version": version, "portable_sha256": expected, "folder": FOLDER, "required_native": native,
              "scale": os.environ.get("QT_SCALE_FACTOR", "1"), "checks": rows}
    with (work / "paths.json").open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    if any(r["exit_code"] or r["profile_or_preferences_left"] or r["files_after_exit"]["temp"] for r in rows):
        raise ValueError("A launch failed or left temporary files. Inspect the report.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="Check this trusted 4.0 preview instead of the local build.")
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    check(options.output.absolute(), options.reference)
