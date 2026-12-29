"""Compare a trusted, unpacked v4.0 tree with this checkout without editing either.

Use only trusted source trees. Signature comparison runs their Python modules
in separate processes. No installed browser profile is used.
"""

from __future__ import annotations

import argparse
import ast
import functools
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def tests(tree: Path) -> dict[str, str]:
    result = {}
    for path in sorted((tree / "tests").glob("test*.py")):
        module = ast.parse(path.read_text(encoding="utf-8-sig"))
        for cls in module.body:
            if isinstance(cls, ast.ClassDef):
                for func in cls.body:
                    if isinstance(func, ast.FunctionDef) and func.name.startswith("test_"):
                        key = f"{path.name}:{cls.name}.{func.name}"
                        if key in result:
                            raise ValueError(f"Repeated test {key}")
                        if any("skip" in ast.unparse(d).lower() for d in func.decorator_list):
                            raise ValueError(f"Disabled test {key}")
                        result[key] = hashlib.sha256(ast.dump(func).encode()).hexdigest()
    return result


def compare(old: Path) -> dict[str, object]:
    from tests.upgrade_smoke import inventory

    def signatures(tree: Path) -> dict:
        return json.loads(subprocess.check_output([
            sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(old), "--inspect", str(tree),
        ], cwd=tree, timeout=120))

    before, after = signatures(old), signatures(ROOT)
    if old == ROOT or before["version"] != "4.0":
        raise ValueError("Choose a separate, trusted 4.0 reference tree.")
    old_tests, new_tests = tests(old), tests(ROOT)
    if len(old_tests) != 519:
        raise ValueError("The reference tree must contain all 519 tests.")
    failed = [n for n, h in old_tests.items() if h != new_tests.get(n)]
    broken = [n for n, value in before["signatures"].items() if after["signatures"].get(n) != value]
    previous, current = inventory(old), inventory(ROOT)
    counts = {}
    for name, contents in previous.items():
        counts[name] = {"before": len(contents), "after": len(current[name]), "added": sorted(current[name] - contents),
                        "missing": sorted(contents - current[name])}
    files = [p for p in (old / "tests").rglob("*.py") if "__pycache__" not in p.parts]
    changed = [p.relative_to(old).as_posix() for p in files if digest(p) != digest(ROOT / p.relative_to(old))]
    result = {"reference": before["version"], "current": after["version"], "modules": before["modules"],
              "legacy_tests": len(old_tests), "current_tests": len(new_tests), "lost_or_changed_tests": failed,
              "test_files_checked": len(files), "changed_test_files": sorted(changed),
              "signatures": len(before["signatures"]), "changed_signatures": broken, "inventory": counts}
    if failed or broken or changed or any(v["missing"] for v in counts.values()):
        raise ValueError(json.dumps(result, indent=2))
    return result


def inspect_reference(old: Path, tree: Path) -> dict:
    """4.0 introduced cached properties. Include their getter signatures in the original inspector."""
    sys.path.insert(0, str(ROOT / "tests"))
    import compare_signatures

    ordinary = compare_signatures.parameters

    def parameters(obj: object) -> list:
        return ordinary(obj.func if isinstance(obj, functools.cached_property) else obj)

    compare_signatures.parameters = parameters
    return compare_signatures.inspect_tree(old, tree)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v40", type=Path)
    parser.add_argument("--inspect", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    old = args.v40.resolve(strict=True)
    if args.inspect:
        print(json.dumps(inspect_reference(old, args.inspect.resolve(strict=True))))
    else:
        print(json.dumps(compare(old), indent=2))
