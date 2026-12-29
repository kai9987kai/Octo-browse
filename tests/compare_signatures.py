"""Check 3.9 call signatures against the current tree. Only use a trusted baseline.

Imports both trees in separate interpreters. Inspect the old public declarations
at their original import paths, including methods now supplied by a base class.
The check covers parameter names, kinds, order and default representations.
Use the workflow tests for behavior and tests/upgrade_smoke.py for saved data.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import inspect
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def parameters(obj: object) -> list:
    if isinstance(obj, property):
        obj = obj.fget
    if not callable(obj):
        raise TypeError(f"Expected a callable, got {type(obj).__name__}.")
    return [
        (p.name, p.kind.name, None if p.default is inspect.Parameter.empty else repr(p.default))
        for p in inspect.signature(obj).parameters.values()
    ]


def inspect_tree(baseline: Path, target: Path) -> dict:
    sys.path.insert(0, str(target))
    paths = [baseline / "main.py", baseline / "alpha.py"]
    for directory in ("octobrowse", "octobrowse_ui"):
        paths.extend(sorted((baseline / directory).glob("*.py")))
    signatures = {}
    for path in paths:
        relative = path.relative_to(baseline)
        name = ".".join(relative.with_suffix("").parts).removesuffix(".__init__")
        module = importlib.import_module(name)
        if not module.__file__ or Path(module.__file__).resolve() != target / relative:
            raise ImportError(f"Unexpected source for {name}.")
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in tree.body:
            if not isinstance(node, (ast.ClassDef, *FUNCTIONS)) or node.name.startswith("_"):
                continue
            key = f"{name}.{node.name}"
            item = getattr(module, node.name)
            if isinstance(node, ast.ClassDef):
                if not inspect.isclass(item):
                    raise TypeError(f"Expected a class at {key}.")
                signatures[f"{key}.__init__"] = parameters(item.__init__)
                for method in node.body:
                    if isinstance(method, FUNCTIONS) and not method.name.startswith("_"):
                        signatures[f"{key}.{method.name}"] = parameters(getattr(item, method.name))
            else:
                signatures[key] = parameters(item)
        if name == "alpha":
            signatures["alpha.main"] = parameters(module.main)
    from octobrowse.version import __version__

    return {"version": __version__, "modules": len(paths), "signatures": signatures}


def compare(baseline: Path) -> dict:
    def inventory(tree: Path) -> dict:
        return json.loads(subprocess.check_output([
            sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(baseline), "--inspect", str(tree),
        ], cwd=tree, timeout=60))

    before, after = inventory(baseline), inventory(ROOT)
    if before["version"] != "3.9" or after["version"] == before["version"]:
        raise ValueError("Supply a separate OctoBrowse 3.9 source tree as the reference.")
    additions = {}
    issues = {}
    for name, original in before["signatures"].items():
        current = after["signatures"][name]
        if current == original:
            continue
        extra = current[len(original):]
        if current[:len(original)] != original or any(p[2] is None for p in extra):
            issues[name] = {"before": original, "after": current}
        else:
            additions[name] = [p[0] for p in extra]
    total = len(before["signatures"])
    return {
        "baseline": before["version"], "version": after["version"], "modules": before["modules"],
        "signatures_checked": total, "unchanged": total - len(additions) - len(issues),
        "appended_optional_parameters": additions, "incompatible": issues,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_39_source", type=Path)
    parser.add_argument("--inspect", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    source = args.trusted_39_source.resolve(strict=True)
    if args.inspect:
        print(json.dumps(inspect_tree(source, args.inspect.resolve(strict=True))))
    else:
        report = compare(source)
        print(json.dumps(report, indent=2))
        if report["incompatible"]:
            raise SystemExit(1)
