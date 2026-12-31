"""Exercise all disposable source launches on Windows and check for profiles after exit.

Run from a trusted source tree with its normal dependencies. Each process
gets a new home and scratch folder. Only counts are recorded in the report.
Test logs and synthetic working directories remain under the new output path.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from verify_installer import MODES, ROOT  # noqa: E402
from verify_paths import INHERIT  # noqa: E402

ROUTES = {"USERPROFILE": "home", "HOME": "home", "APPDATA": "roaming", "LOCALAPPDATA": "local",
          "TEMP": "scratch", "TMP": "scratch", "TMPDIR": "scratch"}
SURFACES = {"offscreen": {"QT_QUICK_BACKEND": "software", "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu"},
            "windows": {"QT_SCALE_FACTOR": "0.666667"}}
DELAY_MS = 350


def inspect(session: Path) -> dict:
    """Check for a profile or preference file anywhere below this test, including late writers."""
    todo = [session]
    profiles = preferences = temp_files = 0
    while todo:
        current = todo.pop()
        if current.resolve(strict=True) != current:
            raise ValueError("Redirected session path.")
        for item in current.iterdir():
            try:
                info = item.lstat()
            except FileNotFoundError:
                # Windows graphics caches can disappear mid-scan.
                continue
            if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Redirected test entry.")
            name = item.name.lower()
            profiles += name.startswith(("octobrowse-smoke-", "octobrowse-temporary-"))
            preferences += name.startswith("cortex-preferences-")
            if stat.S_ISDIR(info.st_mode):
                todo.append(item)
            elif item.is_relative_to(session / "scratch"):
                temp_files += 1
    return {"profiles": profiles, "preferences": preferences, "scratch_files": temp_files}


def run(work: Path, mode: str, surface: str, repeat: int) -> dict:
    session = work / f"{repeat}-{surface}-{mode[2:]}"
    session.mkdir()
    for path in set(ROUTES.values()):
        (session / path).mkdir()
    env = {k: v for k, v in os.environ.items() if k.upper() in INHERIT}
    env.update({k: str(session / v) for k, v in ROUTES.items()})
    env.update(SURFACES[surface], QT_QPA_PLATFORM=surface, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    started = time.perf_counter()
    command = [sys.executable, "-B", "-X", "faulthandler", str(ROOT / "main.py"), mode]
    with session.with_suffix(".log").open("xb") as log:
        status = subprocess.run(command, cwd=session, env=env, stdout=log, stderr=subprocess.STDOUT,
                                timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
    elapsed = round(time.perf_counter() - started, 3)
    immediate = inspect(session)
    time.sleep(DELAY_MS / 1000)
    delayed = inspect(session)
    print(mode, surface, repeat, status.returncode, immediate, delayed, flush=True)
    return {"mode": mode, "qt": surface, "round": repeat, "exit": status.returncode, "seconds": elapsed,
            "immediate": immediate, "delayed": delayed}


def passed(row: dict) -> bool:
    return row["exit"] == 0 and all(row[when][what] == 0 for when in ("immediate", "delayed")
                                    for what in ("profiles", "preferences"))


def verify_exit(rows: list[dict], *, strict_scratch: bool) -> None:
    """Match the release check on request. Keep the original profile-only check available."""
    if not all(map(passed, rows)):
        raise SystemExit("A launch failed or left a temporary profile or preference file.")
    delayed = sum(r["delayed"]["scratch_files"] for r in rows)
    if delayed:
        message = f"{delayed} scratch file(s) remained after {DELAY_MS} ms. Inspect the saved report."
        if strict_scratch:
            raise SystemExit(message)
        print(message, file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New directory under build/")
    parser.add_argument("--rounds", type=int, choices=range(1, 11), default=3)
    parser.add_argument("--strict-scratch", action="store_true",
                        help=f"Also require zero temporary files at the existing {DELAY_MS} ms check.")
    args = parser.parse_args()
    if sys.platform != "win32" or sys.flags.optimize:
        raise OSError("Use Windows with Python assertions enabled.")
    work = args.output.absolute()
    if work.resolve() != work or work == ROOT / "build" or not work.is_relative_to(ROOT / "build"):
        raise ValueError("Use a new directory below build/.")
    work.mkdir(parents=True)
    rows = [run(work, mode, surface, i) for i in range(1, args.rounds + 1)
            for mode in (MODES if i % 2 else MODES[::-1]) for surface in SURFACES]
    report = {"python": sys.version.split()[0], "delay_ms": DELAY_MS, "rounds": args.rounds, "runs": rows}
    with (work / "sessions.json").open("x", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, indent=2, allow_nan=False)
        output.write("\n")
    verify_exit(rows, strict_scratch=args.strict_scratch)
    print(f"All {len(rows)} launches passed both checks.")


if __name__ == "__main__":
    main()
