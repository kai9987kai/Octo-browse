"""Isolate indexing and backup operations from the different amounts of search work.

Use a trusted 4.1 checkout. This diagnostic is a follow-up to the full workflows.
It runs 20 alternating process pairs on the same synthetic storage fixtures.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import platform
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[1]
PAIRS = 20
OPERATIONS = ("fts5_index_5000", "fts5_refresh_5000", "like_index_5000", "like_refresh_5000",
              "backup_write_verify_250", "backup_read_250", "restore_250", "undo_250")


def sample(target: Path, folder: Path):
    sys.path.insert(0, str(target))
    from octobrowse.library_index import LibraryIndex
    from octobrowse.page_archive import plan_restore, read_backup, write_backup
    from octobrowse.readability import ReadablePage
    from octobrowse.saved_pages import SavedPages
    from octobrowse.version import __version__
    from research.cortex.compatibility import digest

    for name in ("library_index", "page_archive", "saved_pages"):
        if Path(sys.modules[f"octobrowse.{name}"].__file__).resolve() != target / f"octobrowse/{name}.py":
            raise ValueError("Loaded a different checkout.")
    elapsed, traces = {}, {}

    def measure(label, action):
        start = time.perf_counter_ns()
        result = action()
        elapsed[label] = (time.perf_counter_ns() - start) / 1_000_000
        traces[label] = digest(result)
        return result

    # Same inputs as research.cortex.compatibility.flows. Deliberately omit
    # searches, page comparisons and prompts between the storage operations.
    records = []
    for i in range(5000):
        topic = ("café", "Málaga", "東京", "Straße", "岩")[i % 5]
        text = "Rare field record" if i % 503 == 0 else "A visit to the harbor"
        records.append({
            "kind": ("Note", "Page", "History")[i % 3], "source_id": f"T{i}", "title": f"{topic} field station {i}",
            "url": f"https://survey.example.test/coast/{i}",
            "snippet": f"{text}. The {topic} coast survey counted {i % 197} shorebirds near the jetty, May 2026.",
        })
    for fts in (True, False):
        mode = "fts5" if fts else "like"
        with LibraryIndex(folder / (mode + ".sqlite"), enable_fts=fts) as index:
            assert index.fts_enabled == fts
            assert measure(mode + "_index_5000", lambda: index.rebuild(records)) == 5000
            changed = index._connection.total_changes
            measure(mode + "_refresh_5000", lambda: index.rebuild(records))
            assert changed == index._connection.total_changes
    lines = [f"Log {i} · 岩. The coast survey counted {i % 79} shorebirds at sunrise. Café on the Straße."
             for i in range(120)]
    base = ReadablePage("\n\n".join(lines), "Harbor", "https://survey.example.test/coast")
    with SavedPages(folder / "saved.sqlite") as pages:
        for i in range(250):
            item = dataclasses.replace(base, url=base.url + f"/{i % 50}", text=f"Version {i}\n\n" + base.text)
            pages.save(item, private=False, now=500 + i)
        assert pages.usage().copies == 250
        path = folder / "sample.octopages"
        assert measure("backup_write_verify_250", lambda: write_backup(pages, path)) == 250
        traces["backup_bytes"] = hashlib.sha256(path.read_bytes()).hexdigest()
        incoming = measure("backup_read_250", lambda: read_backup(path))
        plan = plan_restore((), incoming)
        with SavedPages(enable_fts=False) as other:
            receipt = measure("restore_250", lambda: other.restore((), plan.order({s.key for s in plan.sources})))
            assert pages.snapshot() == other.snapshot()
            assert measure("undo_250", lambda: other.undo_restore(receipt)) == 250
            assert not other.snapshot()
    return dict(version=__version__, elapsed=elapsed, traces=traces)


def compare(reference: Path):
    sys.path.insert(0, str(ROOT))
    from tests.benchmark_library_window import HISTORICAL, paired, sha

    if reference == ROOT or sha(reference / "octobrowse/library_index.py") != HISTORICAL:
        raise ValueError("Expected a separate, trusted OctoBrowse 4.1 checkout.")
    baseline = json.loads((ROOT / "docs/trails/before-search.json").read_bytes())["unchanged_sha256"]
    expected = {k: baseline[k] for k in (*OPERATIONS, "backup_bytes")}
    rows = {"4.1": [], "4.2": []}
    order = [("4.1", reference), ("4.2", ROOT)]
    for i in range(PAIRS):
        for version, target in order:
            command = [sys.executable, "-I", "-B", "-S", str(SCRIPT), str(target), "--single"]
            row = json.loads(subprocess.check_output(command, cwd=target, timeout=180))
            if row["version"] != version or row["traces"] != expected or row["elapsed"].keys() != set(OPERATIONS):
                raise ValueError(f"Different output for {version}, pair {i + 1}.")
            rows[version].append(row["elapsed"])
        print(f"Storage pair {i + 1}/{PAIRS} verified.", file=sys.stderr, flush=True)
        order.reverse()
    results = {k: paired(*[[r[k] for r in group] for group in rows.values()]) for k in OPERATIONS}
    return dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version, pairs=PAIRS,
                first="4.1 on odd pairs, 4.2 on even pairs", units="milliseconds", seed=42022,
                verified_sha256=expected, samples=rows, comparisons=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--single", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--output", type=Path, help="Write a new JSON report to this location.")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O. This check needs assertions.")
    tree = args.checkout.resolve(strict=True)
    if args.single:
        with tempfile.TemporaryDirectory(prefix="octo-storage-") as scratch:
            print(json.dumps(sample(tree, Path(scratch))))
    else:
        text = json.dumps(compare(tree), indent=2, allow_nan=False)
        if args.output:
            with args.output.open("x", encoding="ascii", newline="\n") as output:
                output.write(text + "\n")
        else:
            print(text)
