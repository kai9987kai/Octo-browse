"""Recompute the recorded decision without executing either Qt implementation."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .arrival import LAB, LEARNING, PROTOCOL, ROOT, file_digest, summarize

DATA = ROOT / "docs/cortex/validation"
DIGESTS = {
    "plan": "123046c4b5ccd480edeb8d13460a8cb8e893d3b2b85e30ef65ddb97f98168513",
    "measure": "01a505e7c62491808ad41fbb7b3b65f3836539cd21239755bbcd6497b502b505",
    "changes": "43a4937a63ceb6781e021a0398fe56f54475c68a55e92f9ddc56a53708beb7d3",
}


def load(name: str) -> dict:
    path = DATA / f"arrival-{name}.json"
    if file_digest(path) != DIGESTS[name]:
        raise ValueError(f"Unexpected {name} record.")
    return json.loads(path.read_bytes())


def check() -> tuple[dict, bytes]:
    plan, run, changes = (load(name) for name in ("plan", "measure", "changes"))
    if not (file_digest(ROOT / LAB) == plan["earlier"]
            and file_digest(ROOT / LEARNING) == plan["learning"][0]
            and file_digest(ROOT / PROTOCOL) == plan["protocol"] == run["protocol_sha256"]
            and file_digest(Path(__file__).with_name("arrival.py")) == plan["probe"] == run["probe_sha256"]):
        raise ValueError("Source or measurement plan changed.")
    for pair in run["pairs"]:
        for index, label in enumerate(("earlier", "deferred")):
            if (pair[label]["lab_lf_sha256"] != plan[label]
                    or pair[label]["learning_lf_sha256"] != plan["learning"][index]):
                raise ValueError("Mismatched implementation.")
    results = summarize(run["pairs"])
    failed = {key for key, ok in results["gates"].items() if not ok}
    if results != run["summary"] or failed != {"activation"} or results["passed"]:
        raise ValueError("Decision mismatch.")
    patch = "".join(changes["patch"]).encode("utf-8")
    if hashlib.sha256(patch).hexdigest() != changes["patch_lf_sha256"]:
        raise ValueError("Prototype diff changed.")
    return results, patch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diff", action="store_true", help="Print the reviewed prototype diff. Applies no edits.")
    opts = parser.parse_args()
    summary, diff = check()
    if opts.diff:
        sys.stdout.buffer.write(diff)
    else:
        print(json.dumps(summary, indent=2))
