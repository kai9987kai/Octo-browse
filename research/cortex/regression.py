"""Compare a trusted, unpacked v4.0 through v4.5 tree with this checkout without editing either.

Use only trusted source trees. Signature comparison runs their Python modules
in separate processes. No installed browser profile is used.
"""

from __future__ import annotations

import argparse
import ast
import functools
import hashlib
import inspect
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


def declarations(tree: Path) -> dict[str, str]:
    """Also cover nested packages such as Cortex, including annotations and decorators."""
    result = {}
    paths = [tree / "main.py", tree / "alpha.py"]
    for package in ("octobrowse", "octobrowse_ui"):
        paths.extend(sorted((tree / package).rglob("*.py")))
    for path in paths:
        if "__pycache__" in path.parts:
            continue
        module = ast.parse(path.read_text(encoding="utf-8-sig"))
        groups = [("", module.body)]
        groups.extend((c.name + ".", c.body) for c in module.body
                      if isinstance(c, ast.ClassDef) and not c.name.startswith("_"))
        for owner, body in groups:
            for node in body:
                if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and (not node.name.startswith("_") or node.name == "__init__")):
                    key = f"{path.relative_to(tree).as_posix()}:{owner}{node.name}"
                    node.body = []
                    result[key] = result.get(key, "") + ast.dump(node)
    return result


def compare(old: Path) -> dict[str, object]:
    from tests.upgrade_smoke import inventory

    def signatures(tree: Path) -> dict:
        return json.loads(subprocess.check_output([
            sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(old), "--inspect", str(tree),
        ], cwd=tree, timeout=120))

    before, after = signatures(old), signatures(ROOT)
    counts = {"4.0": 519, "4.1": 706, "4.2": 839, "4.3": 925, "4.4": 1015, "4.5": 1164}
    if old == ROOT or before["version"] not in counts:
        raise ValueError("Choose a separate, trusted 4.0 through 4.5 reference tree.")
    old_tests, new_tests = tests(old), tests(ROOT)
    expected = counts[before["version"]]
    if len(old_tests) != expected:
        raise ValueError(f"The reference tree must contain all {expected} tests.")
    failed = [n for n, h in old_tests.items() if h != new_tests.get(n)]
    broken = [n for n, value in before["signatures"].items() if after["signatures"].get(n) != value]
    definitions, current_defs = declarations(old), declarations(ROOT)
    modified = [n for n, value in definitions.items() if current_defs.get(n) != value]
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
              "signatures": len(before["signatures"]), "changed_signatures": broken, "inventory": counts,
              "public_declarations": len(definitions), "changed_declarations": modified}
    if failed or broken or modified or changed or any(v["missing"] for v in counts.values()):
        raise ValueError(json.dumps(result, indent=2))
    return result


def inspect_reference(old: Path, tree: Path) -> dict:
    """4.0 introduced cached properties. Include their getter signatures in the original inspector."""
    sys.path.insert(0, str(ROOT / "tests"))
    import compare_signatures

    ordinary = compare_signatures.parameters

    def parameters(obj: object) -> list:
        if isinstance(obj, functools.cached_property):
            obj = obj.func
        if isinstance(obj, property):
            obj = obj.fget
        records = ordinary(obj)
        # Function repr includes an address which is different in every
        # subprocess. Keep the fully qualified callback identity instead.
        for i, param in enumerate(inspect.signature(obj).parameters.values()):
            if inspect.isfunction(fn := param.default):
                records[i] = (param.name, param.kind.name, f"function {fn.__module__}.{fn.__qualname__}")
        return records

    compare_signatures.parameters = parameters
    return compare_signatures.inspect_tree(old, tree)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--inspect", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    old = args.reference.resolve(strict=True)
    if args.inspect:
        print(json.dumps(inspect_reference(old, args.inspect.resolve(strict=True))))
    else:
        print(json.dumps(compare(old), indent=2))
