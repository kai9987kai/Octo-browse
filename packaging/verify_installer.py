"""Verify a trusted local Windows candidate, without running Setup or changing installed profiles.

First run build_release.ps1 -VersionedReports. Supply the pinned Inno Unpacker
archive used for the 4.0 check. The checks exercise offline modes and omit installation and uninstall.
The output directory must be new. It retains a second copy of the program and logs.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.version import __version__  # noqa: E402

RELEASE = ROOT / "release"
FOLDER = ROOT / "dist/OctoBrowse"
NAME = f"OctoBrowse-{__version__}"
PACKAGE = RELEASE / f"{NAME}-Setup.exe"
PORTABLE = RELEASE / f"{NAME}.exe"
PIN = "851772538a041229102ad9964542d49dc00c74002e3091a70469c079ae368f52"
MODES = ("--smoke-test", "--workflow-smoke", "--demo-smoke", "--cortex-smoke", "--trails-smoke", "--temporary-smoke",
         "--timeline-smoke", "--numbers-smoke", "--map-smoke", "--table-smoke")


def sha(file: Path) -> str:
    if not file.is_file() or file.resolve(strict=True) != file:
        raise ValueError("Missing or redirected build input.")
    h = hashlib.sha256()
    with file.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def files(folder: Path) -> dict[str, tuple[int, str]]:
    if folder.resolve(strict=True) != folder or not folder.is_dir():
        raise ValueError("Unexpected payload directory.")
    data = {}
    for path in folder.rglob("*"):
        if path.resolve(strict=True) != path:
            raise ValueError("Redirected payload path.")
        if path.is_file():
            data[path.relative_to(folder).as_posix()] = path.stat().st_size, sha(path)
    return data


def launcher(archive: Path, work: Path) -> Path:
    with archive.open("rb") as source:
        data = source.read(1_000_001)
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("Expected the reviewed Inno Unpacker 2.67.11 archive.")
    with ZipFile(io.BytesIO(data)) as zipped:
        exe = work / "innounp.exe"
        with exe.open("xb") as dest:
            dest.write(zipped.read("innounp.exe"))
    return exe


def manifest() -> dict:
    path = RELEASE / f"{NAME}-build-manifest.json"
    info = json.loads(path.read_text(encoding="utf-8-sig"))
    if (info["version"] != __version__ or not info["validation"]
            or any(v != "passed" for v in info["validation"].values())):
        raise ValueError("Require a matching build with all smoke checks passed.")
    records = {a["file"]: a for a in info["artifacts"]}
    for file in (PORTABLE, PACKAGE):
        entry = records[file.name]
        if sha(file) != entry["sha256"].lower() or file.stat().st_size != entry["bytes"]:
            raise ValueError("Candidate artifact differs from the manifest.")
    return info


def check(archive: Path, work: Path) -> None:
    if sys.platform != "win32" or sys.flags.optimize:
        raise ValueError("Use Windows and keep Python assertions enabled.")
    info = manifest()
    if work.resolve() != work or not work.is_relative_to(ROOT / "build"):
        raise ValueError("Choose a fresh, non-redirected output folder inside build/.")
    work.mkdir(parents=True, exist_ok=False)
    staged = files(FOLDER)
    total = sum(v[0] for v in staged.values())
    expected = info["onedir"]
    if (total != expected["bytes"] or len(staged) != expected["files"]
            or staged["OctoBrowse.exe"][1] != expected["executable_sha256"].lower()):
        raise ValueError("Candidate application differs from the verified folder.")
    if shutil.disk_usage(work).free < 2 * total + 200_000_000:
        raise OSError("Insufficient space for extraction and a portable smoke run.")
    unpacker = launcher(archive, work)
    env = dict(os.environ, TEMP=str(work), TMP=str(work))
    adapter = info["application_inputs"]["cortex"]["adapter_sha256"]
    if adapter:
        env["OCTO_REQUIRE_PICO"] = "1"
    else:
        env.pop("OCTO_REQUIRE_PICO", None)

    def run(program: Path, name: str, *args: str) -> dict:
        started = time.perf_counter()
        with (work / (name + ".log")).open("xb") as log:
            process = subprocess.run([str(program), *args], cwd=work, env=env, timeout=240, stdout=log,
                                     stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        result = {"exit_code": process.returncode, "seconds": round(time.perf_counter() - started, 3)}
        print(name, result, flush=True)
        process.check_returncode()
        return result

    integrity = run(unpacker, "integrity", "-t", "-q", "-b", str(PACKAGE))
    target = work / "unpacked"
    target.mkdir()
    extraction = run(unpacker, "extraction", "-x", "-q", "-b", "-d" + str(target), str(PACKAGE), r"{app}\*")
    app = target / "{app}"
    if files(app) != staged or any((app / p).samefile(FOLDER / p) for p in staged):
        raise ValueError("Setup files are missing, linked, changed or unexpected.")
    h = hashlib.sha256()
    for key in sorted(staged):
        h.update(key.encode("utf-8") + b"\0" + bytes.fromhex(staged[key][1]))
    receipt = {
        "version": __version__, "installer_sha256": sha(PACKAGE), "installer_bytes": PACKAGE.stat().st_size,
        "archive_integrity": integrity, "extraction": extraction, "payload_file_count": len(staged),
        "payload_bytes": total, "matching_names_and_sha256": len(staged), "hardlinks_to_staging": 0,
        "sorted_utf8_path_nul_binary_sha256_digest": h.hexdigest(),
        "app_executable_sha256": staged["OctoBrowse.exe"][1],
        "unpacker": "Inno Unpacker 2.67.11", "unpacker_archive_sha256": PIN, "adapter_sha256": adapter,
        "windows_installation": "Payload extracted into a new directory. Windows installer actions were not executed.",
        "qt_platform": env.get("QT_QPA_PLATFORM", "system"), "checks": [],
    }
    for kind, program in (("extracted", app / "OctoBrowse.exe"), ("folder", FOLDER / "OctoBrowse.exe"),
                          ("portable", PORTABLE)):
        for mode in MODES:
            status = run(program, kind + mode, mode)
            receipt["checks"].append({"app": kind, "mode": mode, **status})
            (work / "probes.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="ascii", newline="\n")
    if info != manifest() or files(app) != staged or files(FOLDER) != staged:
        raise ValueError("The test run changed an artifact.")
    with (work / "installer.json").open("x", encoding="ascii", newline="\n") as f:
        f.write(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unpacker", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    check(options.unpacker.resolve(strict=True), options.output.absolute())
