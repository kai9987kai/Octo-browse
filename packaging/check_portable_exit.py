"""Compare post-exit files from two pinned Windows portable builds.

With no arguments, verify the included report offline. To collect new observations, supply
the two trusted portable files and an unused local output folder. Never run Setup. Each
launch uses a new test home and the same Unicode path, scale and temporary storage rules.
Keep every result, including a timeout or files left after a successful process exit.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_paths import ROOT, ROUTES, probe, sha  # noqa: E402

PINS = {
    "4.5": "e4a0e41671a7ed92014c97ddcef124558a7ab5d43a2102101d29ca203e7e2aae",
    "4.6": "1d83d0882a1abba5fd57010386e1e924b5bb8c71c3284d859007117ab5ae5e4d",
}
# For temporary sessions each version runs first twice, in mirrored order.
# Reverse that order for maps. Also balance the mode tried first in each block.
ORDER = (
    ("temporary", "56"), ("map", "65"), ("map", "56"), ("temporary", "65"),
    ("temporary", "65"), ("map", "56"), ("map", "65"), ("temporary", "56"),
)
PLAN = tuple((f"4.{digit}", f"--{mode}-smoke") for mode, pair in ORDER for digit in pair)
REPORT = ROOT / "docs/tables/exit.json"


def inventory(home: Path) -> dict:
    """Identify browser state separately from unpacked binaries and Windows graphics cache files."""
    if home.resolve(strict=True) != home or not home.is_dir():
        raise ValueError("Redirected test directory.")
    temporary = home / ROUTES["TEMP"]
    graphics = home / ROUTES["LOCALAPPDATA"] / "D3DSCache"
    files = dict(temp=0, graphics=0, other=0)
    profiles = False
    folders = 0
    for item in home.rglob("*"):
        if item.resolve() != item:
            raise ValueError("Redirected test file.")
        if item.name.startswith(("octobrowse-smoke-", "octobrowse-temporary-", "cortex-preferences-")):
            profiles = True
        if item.is_dir() and item.parent == temporary and item.name.startswith("_MEI"):
            folders += 1
        if item.is_file():
            group = "other"
            if item.is_relative_to(temporary):
                group = "temp"
            elif item.is_relative_to(graphics):
                group = "graphics"
            files[group] += 1
    return dict(files_after_exit=files, profile_or_preferences_left=profiles, unpack_folders=folders)


def verify(report: dict) -> int:
    if report["binaries"] != PINS or len(report["attempts"]) != len(PLAN):
        raise ValueError("Different portable builds or incomplete comparison.")
    failures = 0
    for (version, mode), row in zip(PLAN, report["attempts"], strict=True):
        if (row["version"] != version or row["arguments"] != [mode] or type(row["exit_code"]) is not int
                or type(row["seconds"]) not in (float, int) or not 0 < row["seconds"] < 600
                or type(row["profile_or_preferences_left"]) is not bool or type(row["timed_out"]) is not bool
                or not re.fullmatch("[0-9a-f]{64}", row["log_sha256"])):
            raise ValueError("Invalid launch or order.")
        files = row["files_after_exit"]
        if (files.keys() != {"graphics", "temp", "other"} or type(row["unpack_folders"]) is not int
                or row["unpack_folders"] < 0
                or any(type(n) is not int or n < 0 for n in files.values())):
            raise ValueError("Invalid remaining file counts.")
        if row["timed_out"] != (row["exit_code"] == 124):
            raise ValueError("Timeout and exit disagree.")
        if (row["exit_code"] or files["temp"] or files["other"]
                or row["profile_or_preferences_left"] or row["unpack_folders"]):
            failures += 1
    return failures


def collect(paths: dict[str, Path], output: Path) -> dict:
    if sys.platform != "win32":
        raise ValueError("Launch comparisons require Windows.")
    if output.resolve() != output or output.exists() or not output.parent.is_dir():
        raise ValueError("Choose a new folder under an existing local directory.")
    if any(sha(path) != PINS[key] for key, path in paths.items()):
        raise ValueError("Expected the published 4.5 and recorded 4.6 preview executables.")
    output.mkdir()
    stage = output / "Octo (Été) 港"
    stage.mkdir()
    report = {"binaries": PINS, "attempts": []}
    for index, (version, mode) in enumerate(PLAN):
        if shutil.disk_usage(output).free < 1_200_000_000:
            raise OSError("Insufficient space for a test copy, extraction and temporary profile.")
        app = stage / f"OctoBrowse-{version}.exe"
        with paths[version].open("rb") as source, app.open("xb") as dest:
            shutil.copyfileobj(source, dest, 1024 * 1024)
        if sha(app) != PINS[version] or app.samefile(paths[version]):
            raise ValueError("Unverified temporary copy.")
        print(index + 1, version, mode, flush=True)
        started = time.monotonic()
        home = stage / f"Essai {index}"
        try:
            row = probe(app, index, (mode,), native=True) | {"timed_out": False}
            state = inventory(home)
            if any(row[key] != state[key] for key in ("files_after_exit", "profile_or_preferences_left")):
                raise ValueError("The post-exit inventory changed during inspection.")
            row.update(state)
        except subprocess.TimeoutExpired:
            # Only the status and counts go in the report. Keep the local files for investigation.
            row = {"arguments": [mode], "exit_code": 124, "seconds": round(time.monotonic() - started, 3),
                   "log_sha256": sha(output / f"{index}.log"), "timed_out": True, **inventory(home)}
        attempt = {"version": version, **row}
        with (output / f"{index}.json").open("x", encoding="utf-8") as file:
            json.dump(attempt, file, indent=2)
        report["attempts"].append(attempt)
        if sha(app) != PINS[version] or sha(paths[version]) != PINS[version]:
            raise ValueError("The executable changed while testing.")
        app.unlink()
    with (output / "exit.json").open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(report, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, help="Published portable EXE from 4.5.")
    parser.add_argument("--preview", type=Path, help="Local portable EXE from 4.6.")
    parser.add_argument("--output", type=Path, help="Unused output directory. Keep the logs private.")
    args = parser.parse_args()
    if args.previous and args.preview and args.output:
        paths = {"4.5": args.previous.absolute(), "4.6": args.preview.absolute()}
        report = collect(paths, args.output.absolute())
    elif any(vars(args).values()):
        parser.error("Supply all three paths for a new comparison, or none to verify the included results.")
    else:
        report = json.loads(REPORT.read_bytes())
    failed = verify(report)
    print(f"{len(PLAN)} portable launches checked. {failed} failures or unexpected files after exit.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
