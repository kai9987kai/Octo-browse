"""Match v4.1 with a local source directory. Only pass a trusted, unpacked checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import random
import sqlite3
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[1]
HISTORICAL = "bcdc7daceec258e25a3674bc3f70449617c5cc3e1c2859cf26df23e31d8578ab"
PROTOCOL = "dfb2a4e45091f3c71ce6a2b6919e5e5d6a59fc606b1b69dd45516e7346cb6f35"
SEED = 42021


def sha(file: Path) -> str:
    return hashlib.sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def sample(root: Path):
    sys.path.insert(0, str(root))
    from octobrowse.library_index import LibraryIndex, LibraryRecord
    from octobrowse.version import __version__

    times, counts = {}, {}
    trace = hashlib.sha256()
    for enabled in (True, False):
        backend = "fts5" if enabled else "like"
        for language, words in (
            ("ascii", ("bank", "valley", "path", "valencia")),
            ("unicode", ("Straße", "東京", "e\u0301té", "Café")),
        ):
            rng = random.Random(SEED)
            with LibraryIndex(":memory:", enable_fts=enabled) as store:
                if store.fts_enabled != enabled:
                    raise RuntimeError("Use SQLite with FTS5 for paired measurement.")
                records = [
                    LibraryRecord(("Tab", "Note", "Bookmark")[i % 3], f"{rng.choice(words)} map {i}",
                                  f"https://survey.test/field/{i}",
                                  f"{rng.choice(words)} • meadow at dawn. " if language == "unicode"
                                  else f"{rng.choice(words)} meadow at dawn. ", f"T{i}")
                    for i in range(5000)
                ]
                records[-1] = LibraryRecord("Note", "Map", "field", "late winner meadow.", "last")
                store.rebuild(records)
                cases = {
                    "common": ("map", "mead", "field", "survey map"),
                    "selective": ("T477", "T1834", "last", "meado T533", "map 1001", "late winner"),
                    "absent": ("nonexistent", "nonexistent unseen", "quokkax"),
                    "topic": ("strass", "東京", "ete", "CAFE") if language == "unicode"
                    else ("ba", "valley", "pat", "valencia"),
                }
                for query in (None, "", "  ", ".%*", 3, "©", "💡", "_", '"-:()', "m" * 10000):
                    trace.update(repr(store.search(query)).encode())
                for group, queries in cases.items():
                    name = f"{backend}/{language}/{group}"
                    for query in queries:
                        store.search(query)
                    start = time.perf_counter_ns()
                    items = [store.search(query) for query in queries]
                    times[name] = round((time.perf_counter_ns() - start) / 1e6, 5)
                    counts[name] = [len(result) for result in items]
                    trace.update(repr(items).encode())
        with LibraryIndex(":memory:", enable_fts=enabled) as store:
            store.rebuild(LibraryRecord("Note", f"Line {i}", "", "meadow " * 1400, f"S{i}") for i in range(500))
            store.search("meadow")
            tracemalloc.start()
            items = store.search("meadow")
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            times[backend + "/long/peak_bytes"] = peak
            trace.update(repr(items).encode())
    return dict(version=__version__, samples=times, result_sha256=trace.hexdigest(), counts=counts)


def paired(before, after, seed=42022):
    """Median paired percentage saving. A positive number means a decrease."""
    rng = random.Random(seed)
    delta = [(a - b) * 100 / a for a, b in zip(before, after, strict=True)]
    bootstrap = sorted(statistics.median(rng.choices(delta, k=len(delta))) for _ in range(10000))

    def p95(values):
        return sorted(values)[math.ceil(len(values) * .95) - 1]

    return {
        "median": [round(statistics.median(values), 4) for values in (before, after)],
        "sample_p95": [p95(values) for values in (before, after)],
        "paired_reduction_percent": round(statistics.median(delta), 2),
        "paired_percentile_95": [round(bootstrap[k], 2) for k in (249, 9749)],
    }


def benchmark(legacy: Path, pairs: int):
    if sha(ROOT / "docs/trails/SEARCH.md") != PROTOCOL or sha(legacy / "octobrowse/library_index.py") != HISTORICAL:
        raise ValueError("Verify the comparison protocol and supply a trusted copy of v4.1.")
    trees = [("4.1", legacy), ("4.2", ROOT)]
    samples = {version: [] for version, _ in trees}
    report = dict(python=platform.python_version(), platform=platform.platform(), sqlite=sqlite3.sqlite_version,
                  seed=SEED, plan_lf_sha256=PROTOCOL, pairs=pairs,
                  library_lf_sha256={k: sha(path / "octobrowse/library_index.py") for k, path in trees},
                  units="milliseconds per group, except traced Python peak in bytes", samples=samples)
    for pair in range(pairs):
        for version, root in trees:
            row = json.loads(subprocess.check_output(
                [sys.executable, "-I", "-B", "-S", str(SCRIPT), str(root), "--sample"], cwd=root, timeout=180
            ))
            if row["version"] != version or any(
                report.setdefault(key, row[key]) != row[key] for key in ("counts", "result_sha256")
            ):
                raise ValueError("Library output or comparison version changed.")
            samples[version].append(row["samples"])
        trees.reverse()
        print(f"Completed pair {pair + 1}/{pairs}", file=sys.stderr, flush=True)
    report["comparisons"] = {
        name: paired(*[[row[name] for row in samples[version]] for version in ("4.1", "4.2")])
        for name in samples["4.1"][0]
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_checkout", type=Path)
    parser.add_argument("--pairs", type=int, choices=range(6, 31), default=8)
    parser.add_argument("--sample", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    tree = args.trusted_checkout.resolve(strict=True)
    print(json.dumps(sample(tree) if args.sample else benchmark(tree, args.pairs), indent=2))
