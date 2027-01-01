"""Account for every file in two local Windows app folders without launching either build."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_installer import ROOT, files  # noqa: E402

REFERENCE = ROOT / "docs/cortex/validation"
BASE = "_internal/base_library.zip"
EXE = "OctoBrowse.exe"
LESSON = "_internal/examples/harbor.html"


def inventory(entries: dict[str, tuple[int, str]]) -> dict:
    h = hashlib.sha256()
    for name in sorted(entries):
        h.update(name.encode("utf-8") + b"\0" + bytes.fromhex(entries[name][1]))
    return {"files": len(entries), "bytes": sum(v[0] for v in entries.values()), "tree_sha256": h.hexdigest()}


def members(path: Path) -> dict[str, str]:
    # Compare actual bytecode, ignoring ZIP metadata and ordering.
    if path.stat().st_size > 8_000_000:
        raise ValueError("Unexpected runtime library size.")
    with ZipFile(path) as archive:
        items = archive.infolist()
        if len(items) > 2000 or sum(r.file_size for r in items) > 16_000_000:
            raise ValueError("Runtime library exceeds the comparison budget.")
        if len({r.filename for r in items}) != len(items):
            raise ValueError("Duplicate runtime member.")
        return {r.filename: hashlib.sha256(archive.read(r)).hexdigest() for r in items}


def compare(old: Path, new: Path, *, reference: str = "4.1") -> dict:
    targets = {
        "4.1": (REFERENCE, "4.2"),
        "4.2": (ROOT / "docs/trails", "4.3"),
        "4.3": (ROOT / "docs/timeline", "4.4"),
        "4.4": (ROOT / "docs/numbers", "4.5"),
        "4.5": (ROOT / "docs/maps", "4.6"),
    }
    if reference not in targets:
        raise ValueError("Expected a verified 4.1 through 4.5 reference.")
    directory, candidate = targets[reference]
    if old.samefile(new):
        raise ValueError("Choose separate application folders.")
    before, after = files(old), files(new)
    prior = json.loads((directory / "installer.json").read_bytes())
    if inventory(before)["tree_sha256"] != prior["sorted_utf8_path_nul_binary_sha256_digest"]:
        raise ValueError(f"The reference folder differs from the verified {reference} payload.")
    if before.keys() != after.keys():
        raise ValueError(f"The runtime file set changed. Review {sorted(before.keys() ^ after.keys())}.")
    changed = {k: [before[k], after[k]] for k in sorted(before) if before[k] != after[k]}
    if EXE not in changed or changed.keys() - {EXE, BASE, LESSON}:
        raise ValueError(f"Unexpected runtime changes in {sorted(changed)}.")
    # The original 4.1 build used LF in this file. Some Windows checkouts use
    # CRLF. Account for the actual byte difference and require exact LF parity
    # with both the old package and the copy in this source tree.
    text_files = {}
    if LESSON in changed:
        previous = (old / LESSON).read_bytes().replace(b"\r\n", b"\n")
        for path in (new / LESSON, ROOT / "examples/harbor.html"):
            if path.stat().st_size > 2 * len(previous) or path.read_bytes().replace(b"\r\n", b"\n") != previous:
                raise ValueError("Different harbor lesson content.")
        text_files[LESSON] = hashlib.sha256(previous).hexdigest()
    source = members(old / BASE)
    if source != members(new / BASE):
        raise ValueError("The Python runtime has different members.")
    return {"reference": reference, "candidate": candidate, "before": inventory(before), "after": inventory(after),
            "unchanged_files": len(before) - len(changed), "changed": changed, "added": [], "removed": [],
            "same_after_lf_sha256": text_files, "base_library_identical_entries": len(source)}


def diagnostics(path: Path) -> dict:
    """Compare full warning counts, retaining no local paths in the result."""
    if path.stat().st_size > 10_000_000:
        raise ValueError("Unexpected build log size.")
    log = path.read_text(encoding="utf-8-sig")
    prior = json.loads((REFERENCE / "build-warnings.json").read_bytes())["candidate_41"]["diagnostics"]
    parts = re.split(r"(?m)^\d+ INFO: PyInstaller:", log)
    if len(parts) != 3:
        raise ValueError("Expected a single build with folder and portable phases.")
    pattern = re.compile(r"Library not found: could not resolve '([^']+)', dependency of '([^']+)'[.]")
    counts = []
    for text, baseline in zip(parts[1:], prior, strict=True):
        rows: Counter[str] = Counter()
        for line in re.findall(r"(?m)^\d+ WARNING: (.+)$", text):
            if match := pattern.fullmatch(line):
                file = match[2].replace("\\", "/").split("/")[-1]
                line = f"Library {match[1].lower()} requested by {file.lower()}"
            rows[line] += 1
        if rows != Counter(baseline):
            raise ValueError("PyInstaller warnings changed. Inspect the local build log.")
        counts.append(sum(rows.values()))
    return {"same_as_41": True, "warnings_per_build": counts,
            "passed_launches": dict(Counter(re.findall(r"(?m)^(--[\w-]+) attempt \d+/\d+ passed:", log)))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Trusted older dist/OctoBrowse directory")
    parser.add_argument("candidate", type=Path, help="Next version's dist/OctoBrowse directory")
    parser.add_argument("--against", choices=("4.1", "4.2", "4.3", "4.4", "4.5"), default="4.1")
    parser.add_argument("--build-log", type=Path, help="Optional complete PowerShell build log in UTF-8")
    args = parser.parse_args()
    report = compare(args.reference.absolute(), args.candidate.absolute(), reference=args.against)
    if args.build_log:
        report["diagnostics"] = diagnostics(args.build_log)
    print(json.dumps(report, indent=2))
