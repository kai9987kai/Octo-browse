"""Check fresh, independent fit directories against all four frozen outputs byte for byte."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .lock import ROOT, verify

TARGETS = {
    "browser.pico": "octobrowse/cortex/data/browser.pico",
    "golden.json": "octobrowse/cortex/data/golden.json",
    "float.json": "research/cortex/weights/float.json",
    "fit.json": "research/cortex/weights/fit.json",
}


def check(folders: list[Path]) -> dict:
    lock = verify()
    hashes = {}
    directories = [d.resolve(strict=True) for d in folders]
    if not directories or len(set(directories)) != len(directories):
        raise ValueError("Each fit must have its own output directory.")
    for name, relative in TARGETS.items():
        original = ROOT / relative
        expected = original.read_bytes()
        paths = [folder / name for folder in directories]
        if any(not p.is_file() or p.resolve(strict=True) != p or p.stat().st_size != len(expected)
               or p.samefile(original) or p.read_bytes() != expected for p in paths):
            raise ValueError(f"Fit output mismatch for {name}.")
        if any(p.samefile(q) for i, p in enumerate(paths) for q in paths[:i]):
            raise ValueError("Linked outputs cannot establish repeatability.")
        hashes[name] = hashlib.sha256(expected).hexdigest()
    return {"lock": lock, "fits": len(directories), "identical_sha256": hashes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--output", type=Path)
    options = parser.parse_args()
    report = check(options.folders)
    if options.output:
        with options.output.open("x", encoding="ascii", newline="\n") as stream:
            stream.write(json.dumps(report, indent=2) + "\n")
    print(report["fits"], "fits match the packed policy, reference vectors, float weights and fit report.")
