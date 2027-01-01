"""Replay the published 4.1 through 4.5 input inventories from the 4.6 source tree.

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
RELEASE = "e613b7e69ada838a673bcc2e53610017af14bef3"
TIMELINE_RELEASE = "30fb06c5616f21e774218cd444bdce6aa32583f7"
NUMBERS_RELEASE = "a1e8366e4abc8c21ad9f997d15996b29b6a00011"
MAPS_RELEASE = "4c20eb2a3cd824f62c331165476f3602b427f661"
TRAILS = ROOT / "docs/trails"
PREVIOUS = TRAILS / "source-4.2.json"
DELTA = ROOT / "docs/timeline/source-4.3.json"
CURRENT = ROOT / "docs/numbers/source-4.4.json"
MAPS = ROOT / "docs/maps/source-4.5.json"
TABLES = ROOT / "docs/tables/source-4.6.json"
PROOF = ROOT / "docs/cortex/validation"
MAX_BYTES = 1024 * 1024
PUBLISHED = "d78d28c8f8eeac6333475f16516c156519cb94adc94589282b345faffeb83cf2"
TIMELINE_PUBLISHED = "f7521ea3f492a45bd5590efc09c775ed984ccc8358328abc12e924c2969f8a95"
NUMBERS_PUBLISHED = "b0a9ccfb88e1c83172d77c040e13d0effe823944cda0b58e2fa9b09f70064b9d"
NUMBERS_BUILD = "533ee3a4fb25cfbe358b7fd83ec36dabb798300008ffc0b2d46d612e7e7802c5"
MAPS_PUBLISHED = "4b2a345bdf073460d5319fbb5bf4ed9713ea4afa8ea94b1c397d77eec6901501"
MAPS_BUILD = "2bf462b13adc3fc792a9e953702353173ea4ad7466319f2b8f3ae5011c7d8181"


def digest(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _load(path: Path, *, expected: str = "") -> dict:
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("Invalid input inventory.")
    data = path.read_bytes()
    if expected and digest(data) != expected:
        raise ValueError("The published inventory changed.")
    info = json.loads(data)
    if not isinstance(info, dict):
        raise ValueError("Invalid input inventory.")
    return info


def _validate(info: dict, version: str, base: str, tests: int) -> dict:
    if (info.get("base") != base or info.get("version") != version or type(info.get("prior_tests")) is not int
            or info["prior_tests"] != tests or type(info.get("added_tests")) is not int
            or not 0 < info["added_tests"] <= 10000):
        raise ValueError(f"Different {version} reference.")
    return info


def historical() -> dict:
    return _validate(_load(PREVIOUS, expected=PUBLISHED), "4.2", BASE, 706)


def timeline() -> dict:
    return _validate(_load(DELTA, expected=TIMELINE_PUBLISHED), "4.3", RELEASE, 839)


def numbers_release() -> dict:
    """The pinned, unchanged 4.4 record used to verify the published release."""
    return _validate(_load(CURRENT, expected=NUMBERS_PUBLISHED), "4.4", TIMELINE_RELEASE, 925)


def maps_release() -> dict:
    """The pinned 4.5 delta, independently of subsequent changes."""
    return _validate(_load(MAPS, expected=MAPS_PUBLISHED), "4.5", NUMBERS_RELEASE, 1015)


def tables() -> dict:
    return _validate(_load(TABLES), "4.6", MAPS_RELEASE, 1164)


def maps() -> dict:
    """Compatibility view with the published 4.5 schema and one slot relative to 4.4.

    Keep both verified leaf transitions in that slot. New tools use tables()
    for the direct delta, or checkout() for a versioned, cumulative record.
    """
    current = compose(maps_release(), tables())
    for record in current["updated"].values():
        if "steps" in record:
            record["editions"] = record.pop("steps")
    return current | {"version": "4.5"}


def since_timeline() -> dict:
    return compose(numbers_release(), maps())


def numbers() -> dict:
    """4.4 reader interface for the full checkout relative to 4.3.

    Existing consumers expect the 4.4 schema tag and count every file on
    disk. 'through' retains the old 4.5 schema identifier. Release verification
    uses pinned records or checkout() with the actual application version.
    """
    current = since_timeline()
    return current | {"version": "4.4", "through": current["version"]}


def step() -> dict:
    """The public 4.2-relative view includes subsequent releases."""
    return compose(timeline(), since_timeline())


def compose(first: dict, second: dict) -> dict:
    """Keep each reverse edit and both end digests, including four-release chains."""
    updated = dict(first["updated"])
    added = dict(first["new_inputs"])
    if ((second["new_inputs"].keys() & (updated.keys() | added.keys() | second["updated"].keys()))
            or first["new_test_files"].keys() & second["new_test_files"].keys()
            or first["prior_tests"] + first["added_tests"] != second["prior_tests"]):
        raise ValueError("Overlapping additions or broken test lineage.")
    for name, record in second["updated"].items():
        if name in added:
            if added[name] != record["previous_lf"]:
                raise ValueError("Different 4.2 added input.")
            added[name] = record["current_lf"]
        elif name in updated:
            if updated[name]["current_lf"] != record["previous_lf"]:
                raise ValueError("Different intermediate application input.")
            earlier = updated[name]
            steps = (*record.get("steps", (record,)), *earlier.get("steps", (earlier,)))
            if len(steps) == 4:
                # Preserve the published three-slot interface by bundling the
                # newest two transitions. Both still require individual proofs.
                segment = {"current_lf": steps[0]["current_lf"], "previous_lf": steps[1]["previous_lf"],
                           "steps": steps[:2]}
                steps = (segment, *steps[2:])
            updated[name] = {
                "current_lf": record["current_lf"], "previous_lf": earlier["previous_lf"],
                "steps": steps,
            }
        else:
            updated[name] = record
    return {
        "base": first["base"], "version": second.get("through", second["version"]), "prior_tests": first["prior_tests"],
        "added_tests": first["added_tests"] + second["added_tests"], "updated": updated,
        "new_inputs": added | second["new_inputs"],
        "new_test_files": first["new_test_files"] | second["new_test_files"],
    }


def read() -> dict:
    """Read a standalone 4.2 record or replay the current source all the way back to 4.1."""
    info = _load(DELTA)
    if info.get("version") == "4.2":
        return _validate(info, "4.2", BASE, 706)
    return compose(historical(), step())


def checkout(base: str = BASE) -> dict:
    """Versioned cumulative view against one of the published release commits."""
    choices = {BASE: read, RELEASE: step, TIMELINE_RELEASE: since_timeline,
               NUMBERS_RELEASE: maps, MAPS_RELEASE: tables}
    if base not in choices:
        raise ValueError("Unknown release.")
    return choices[base]() | {"version": "4.6"}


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
    """Apply only the supported, bounded chain of individually verified reversals in memory."""
    if not isinstance(record, dict):
        raise ValueError("Invalid application input.")
    if "steps" in record:
        chain = record["steps"]
        if (record.keys() != {"steps", "current_lf", "previous_lf"}
                or not isinstance(chain, (list, tuple)) or not 2 <= len(chain) <= 3
                or digest(data) != record["current_lf"]):
            raise ValueError("Invalid application input chain.")
        for i, item in enumerate(chain):
            if not isinstance(item, dict):
                raise ValueError("Invalid application input step.")
            if "steps" in item:
                segment = item["steps"]
                if (i or len(chain) != 3 or not isinstance(segment, (list, tuple)) or len(segment) != 2
                        or any(not isinstance(s, dict) or "steps" in s for s in segment)):
                    raise ValueError("Invalid application input segment.")
                data = original(data, item)
            else:
                data = _restore(data, item)
        if digest(data) != record["previous_lf"]:
            raise ValueError("Reconstructed chain differs from the reference.")
        return data
    return _restore(data, record)


def _restore(data: bytes, record: dict) -> bytes:
    if "editions" in record:
        pair = record["editions"]
        if (record.keys() != {"editions", "current_lf", "previous_lf"}
                or not isinstance(pair, (tuple, list)) or len(pair) != 2
                or any(not isinstance(s, dict) or "editions" in s or "steps" in s for s in pair)
                or digest(data) != record["current_lf"]):
            raise ValueError("Invalid 4.5 and 4.6 input comparison.")
        for leaf in pair:
            data = _restore(data, leaf)
        if digest(data) != record["previous_lf"]:
            raise ValueError("Different 4.4 application input.")
        return data
    if record.keys() != {"current_lf", "previous_lf", "reverse"} or not isinstance(record["reverse"], list):
        raise ValueError("Invalid input comparison.")
    if digest(data) != record["current_lf"]:
        raise ValueError("Different 4.2 through 4.6 application input.")
    lines = data.replace(b"\r\n", b"\n").decode("utf-8").splitlines(keepends=True)
    output, position = [], 0
    for edit in record["reverse"]:
        if not isinstance(edit, list) or len(edit) != 3:
            raise ValueError("Invalid input comparison.")
        begin, end, earlier = edit
        if (type(begin) is not int or type(end) is not int or not isinstance(earlier, str)
                or not position <= begin <= end <= len(lines)):
            raise ValueError("Invalid input comparison.")
        output.extend(lines[position:begin])
        output.append(earlier)
        position = end
    output.extend(lines[position:])
    result = "".join(output).encode("utf-8")
    if digest(result) != record["previous_lf"]:
        raise ValueError("Reconstructed 4.1 through 4.5 input differs.")
    return result


def inventory(reference: Path) -> dict:
    """Generate from a separate, trusted release. Never write into the reference tree."""
    reference = reference.resolve(strict=True)
    if reference == ROOT:
        raise ValueError("Use a separate 4.1 through 4.5 reference tree.")
    old_tests, new_tests = tests(reference), tests(ROOT)
    frozen = json.loads((PROOF / "tests.json").read_bytes())["files_lf"]
    if len(old_tests) == 1164:
        proof, base = MAPS.parent, MAPS_RELEASE
        for release in (historical(), timeline(), numbers_release(), maps_release()):
            frozen.update(release["new_test_files"])
    elif len(old_tests) == 1015:
        proof, base = CURRENT.parent, NUMBERS_RELEASE
        for release in (historical(), timeline(), numbers_release()):
            frozen.update(release["new_test_files"])
    elif len(old_tests) == 925:
        proof, base = DELTA.parent, TIMELINE_RELEASE
        frozen.update(historical()["new_test_files"])
        frozen.update(timeline()["new_test_files"])
    elif len(old_tests) == 839:
        proof, base = TRAILS, RELEASE
        frozen.update(historical()["new_test_files"])
    elif len(old_tests) == 706:
        proof, base = PROOF, BASE
    else:
        raise ValueError("Use a complete 4.1 through 4.5 reference tree.")
    old, now = python_inputs(reference), python_inputs(ROOT)
    pinned = {NUMBERS_RELEASE: NUMBERS_BUILD, MAPS_RELEASE: MAPS_BUILD}
    build = _load(proof / "windows.json", expected=pinned.get(base, ""))
    windows = build["application_inputs"]["application_input_sha256"]
    if set(old) - set(now) or set(old) != {n for n in windows if n.endswith(".py") and not n.startswith("examples/")}:
        raise ValueError("The reference application does not match its published inventory.")
    updates = {}
    for name, path in old.items():
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if windows[name].lower() not in {hashlib.sha256(b).hexdigest() for b in (data, data.replace(b"\n", b"\r\n"))}:
            raise ValueError(f"Unexpected reference input {name}.")
        if digest(data) != digest(current := now[name].read_bytes()):
            updates[name] = changes(current, data)
            if original(current, updates[name]) != data:
                raise ValueError(f"Non-reversible comparison for {name}.")
    test_files = {n: digest(p.read_bytes()) for n, p in files(ROOT, "tests").items()}
    originals = {n: digest(p.read_bytes()) for n, p in files(reference, "tests").items()}
    if originals != frozen or not old_tests.items() <= new_tests.items() or not frozen.items() <= test_files.items():
        raise ValueError("The published test suite is required intact.")
    return {
        "base": base, "version": "4.6", "prior_tests": len(old_tests), "added_tests": len(new_tests) - len(old_tests),
        "updated": updates, "new_inputs": {n: digest(now[n].read_bytes()) for n in now.keys() - old.keys()},
        "new_test_files": {n: h for n, h in test_files.items() if n not in frozen},
    }


def verify(data: dict) -> None:
    """Check direct comparisons and the composed view against the same trusted input."""
    current = checkout(data["base"])
    updates = current["updated"]
    if current | {"updated": data["updated"]} != data or updates.keys() != data["updated"].keys():
        raise ValueError("Different source inventory.")
    paths = python_inputs(ROOT)
    for name, change in data["updated"].items():
        source = paths[name].read_bytes()
        if original(source, change) != original(source, updates[name]):
            raise ValueError("A historical input differs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Separate 4.1 through 4.5 release tree")
    parser.add_argument("--record", action="store_true", help="Write the 4.6 record from a trusted 4.5 tree.")
    args = parser.parse_args()
    data = inventory(args.reference)
    if args.record:
        if data["base"] != MAPS_RELEASE:
            parser.error("Generate the 4.6 inventory from 4.5. Earlier trees can verify the full chain.")
        output = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False).encode() + b"\n"
        if TABLES.resolve() != TABLES or len(output) > MAX_BYTES:
            raise ValueError("Unsafe 4.6 output.")
        TABLES.parent.mkdir(exist_ok=True)
        TABLES.write_bytes(output)
    verify(data)
    print(data["prior_tests"], "preserved tests.", data["added_tests"], "new.", len(data["updated"]), "updated inputs.")
