"""Keep the published 4.1 input audit reproducible from the additive 4.2 source tree.

The sidecar holds LF-normalized digests for additions and line reversals for changed
application inputs. The historical auditor still checks the original bytes against
the original build. Nothing from the sidecar is executed or used as a file path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from difflib import SequenceMatcher
from pathlib import Path

from .regression import ROOT, tests

BASE = "99f891294b1cf374139e90ce1c193bd3cb85b0db"
DELTA = ROOT / "docs/trails/source-4.2.json"
PROOF = ROOT / "docs/cortex/validation"
MAX_BYTES = 1024 * 1024


def digest(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def read() -> dict:
    if DELTA.resolve(strict=True) != DELTA or DELTA.stat().st_size > MAX_BYTES:
        raise ValueError("Invalid 4.2 input inventory.")
    info = json.loads(DELTA.read_bytes())
    if (not isinstance(info, dict) or info.get("base") != BASE or info.get("version") != "4.2"
            or info.get("prior_tests") != 706 or type(info.get("added_tests")) is not int
            or not 0 < info["added_tests"] <= 10000):
        raise ValueError("Different 4.2 reference.")
    return info


def files(root: Path, directory: str) -> dict[str, Path]:
    names = {}
    for path in (root / directory).rglob("*.py"):
        if "__pycache__" not in path.parts:
            if path.resolve(strict=True) != path or not path.is_file():
                raise ValueError("Unexpected source path.")
            names[path.relative_to(root).as_posix()] = path
    return names


def python_inputs(root: Path) -> dict[str, Path]:
    return {"main.py": root / "main.py"} | files(root, "octobrowse") | files(root, "octobrowse_ui")


def changes(now: bytes, earlier: bytes) -> dict:
    a = now.replace(b"\r\n", b"\n").decode("utf-8").splitlines(keepends=True)
    b = earlier.replace(b"\r\n", b"\n").decode("utf-8").splitlines(keepends=True)
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    edits = [[i, j, "".join(b[k:m])] for op, i, j, k, m in matcher.get_opcodes() if op != "equal"]
    return {"current_lf": digest(now), "previous_lf": digest(earlier), "reverse": edits}


def original(data: bytes, record: dict) -> bytes:
    """Reconstruct only in memory. Check both digests and monotone edit bounds."""
    if digest(data) != record["current_lf"]:
        raise ValueError("Different 4.2 application input.")
    lines = data.replace(b"\r\n", b"\n").decode("utf-8").splitlines(keepends=True)
    output, position = [], 0
    for begin, end, earlier in record["reverse"]:
        if (type(begin) is not int or type(end) is not int or not isinstance(earlier, str)
                or not position <= begin <= end <= len(lines)):
            raise ValueError("Invalid input comparison.")
        output.extend(lines[position:begin])
        output.append(earlier)
        position = end
    output.extend(lines[position:])
    result = "".join(output).encode("utf-8")
    if digest(result) != record["previous_lf"]:
        raise ValueError("Reconstructed 4.1 input differs.")
    return result


def inventory(reference: Path) -> dict:
    """Generate from a separate, trusted 4.1 checkout. Rewriting 4.1 receipts is never necessary."""
    reference = reference.resolve(strict=True)
    if reference == ROOT:
        raise ValueError("Use a separate 4.1 reference tree.")
    old, now = python_inputs(reference), python_inputs(ROOT)
    windows = json.loads((PROOF / "windows.json").read_bytes())["application_inputs"]["application_input_sha256"]
    if set(old) - set(now) or set(old) != {n for n in windows if n.endswith(".py") and not n.startswith("examples/")}:
        raise ValueError("The reference application does not match the 4.1 inventory.")
    updates = {}
    for name, path in old.items():
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if windows[name].lower() not in {hashlib.sha256(b).hexdigest() for b in (data, data.replace(b"\n", b"\r\n"))}:
            raise ValueError(f"Unexpected reference input {name}.")
        if digest(data) != digest(current := now[name].read_bytes()):
            updates[name] = changes(current, data)
            if original(current, updates[name]) != data:
                raise ValueError(f"Non-reversible comparison for {name}.")
    frozen = json.loads((PROOF / "tests.json").read_bytes())["files_lf"]
    test_files = {n: digest(p.read_bytes()) for n, p in files(ROOT, "tests").items()}
    old_tests, new_tests = tests(reference), tests(ROOT)
    if (len(old_tests) != 706 or not old_tests.items() <= new_tests.items()
            or not frozen.items() <= test_files.items()):
        raise ValueError("The published test suite is required intact.")
    return {
        "base": BASE, "version": "4.2", "prior_tests": len(old_tests), "added_tests": len(new_tests) - len(old_tests),
        "updated": updates, "new_inputs": {n: digest(now[n].read_bytes()) for n in now.keys() - old.keys()},
        "new_test_files": {n: h for n, h in test_files.items() if n not in frozen},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v41", type=Path)
    parser.add_argument("--record", action="store_true", help="Write the 4.2 sidecar after checking the reference.")
    args = parser.parse_args()
    data = inventory(args.v41)
    if args.record:
        output = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False).encode() + b"\n"
        if DELTA.resolve() != DELTA or len(output) > MAX_BYTES:
            raise ValueError("Unsafe 4.2 output.")
        DELTA.write_bytes(output)
    if data != read():
        raise ValueError("Refresh the 4.2 source inventory after reviewing the changes.")
    print("4.1 evidence preserved.", data["added_tests"], "new tests.", len(data["updated"]), "updated inputs.")
