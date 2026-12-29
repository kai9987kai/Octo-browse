"""Immutable input digest for the first OCTO-CORTEX evaluation. No outcomes are read here."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .panels import FILES

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = Path(__file__).parent
MANIFEST = DIRECTORY / "lock.json"
PROTOCOL = "c988ef8ac64dc920e97f5ddf81fa3cd2a8300853a6ccfa12f51db3448230bb7b"
SOURCES = (
    "research/cortex/adaptation.py", "research/cortex/fixtures.py", "research/cortex/fixtures.json",
    "research/cortex/lock.py", "research/cortex/metrics.py", "research/cortex/pairs.py", "research/cortex/panels.py",
    "research/cortex/resources.py", "research/cortex/schedules.py", "research/cortex/scoring.py",
    "research/cortex/selector.py", "research/cortex/study.py", "research/cortex/train.py",
    "research/cortex/requirements.txt", "research/cortex/weights/*.json",
    "octobrowse/cortex/*.py", "octobrowse/cortex/data/*", "octobrowse/ai_context.py",
    "native/cortex/adapter.c", "native/cortex/upstream/*", "native/cortex/build.py",
    "docs/cortex/PROTOCOL.md", "docs/cortex/MEASURES.md",
)


def manifest() -> dict:
    files = {}
    for pattern in SOURCES:
        paths = sorted(ROOT.glob(pattern))
        if not paths:
            raise FileNotFoundError(pattern)
        for path in paths:
            key = path.relative_to(ROOT).as_posix()
            if path.resolve() != path or not path.is_file():
                raise ValueError(f"Unexpected path for {key}")
            data = path.read_bytes()
            if path.suffix in (".py", ".md", ".json", ".txt"):
                data = data.replace(b"\r\n", b"\n")
            files[key] = hashlib.sha256(data).hexdigest()
    if files["docs/cortex/PROTOCOL.md"] != PROTOCOL:
        raise ValueError("Protocol lock changed.")
    payload = {"files": files, "external": FILES}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"version": 1, "sha256": digest, **payload}


def verify() -> str:
    current = manifest()
    locked = json.loads(MANIFEST.read_bytes())
    if current != locked:
        changes = [k for k in set(current["files"]) | set(locked["files"])
                   if current["files"].get(k) != locked["files"].get(k)]
        raise ValueError(f"Reproduction inputs changed: {sorted(changes)}")
    return current["sha256"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seal", action="store_true", help="Initial lock only. Refuses to overwrite.")
    if parser.parse_args().seal:
        with MANIFEST.open("x", encoding="ascii", newline="\n") as f:
            f.write(json.dumps(manifest(), indent=2) + "\n")
    print(verify())
