"""Time deterministic local search workloads and verify the returned records.

Run with python tests/benchmark_search.py. No browser profile is used.
For comparisons, copy this file into the tests folder of an older checkout
and use --metadata-only with the same Python and SQLite on both checkouts.
"""

from __future__ import annotations

import argparse
import json
import platform
import sqlite3
import statistics
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.library_index import LibraryIndex, LibraryRecord  # noqa: E402


def measure(action: Callable, repeats: int) -> dict:
    samples = []
    for _ in range(repeats):
        start = perf_counter()
        action()
        samples.append(round((perf_counter() - start) * 1000, 3))
    return {"median_ms": statistics.median(samples), "samples_ms": samples}


def metadata(folder: Path, repeats: int) -> dict:
    notes = [
        LibraryRecord(
            "Note", f"Field report {i}", url=f"https://example.test/{i}",
            snippet="Nest count. Bird studies include river habitats. " * 235 + f"canary{i}",
            source_id=f"route:{i}",
        )
        for i in range(500)
    ]
    with LibraryIndex(folder / "library.sqlite") as index:
        results = {
            "notes": len(notes), "characters": sum(len(n.snippet) for n in notes), "fts5": index.fts_enabled,
            "initial_rebuild": measure(lambda: index.rebuild(notes), 1),
        }
        changes = index._connection.total_changes
        results["unchanged_rebuild"] = measure(lambda: index.rebuild(notes), repeats)
        results["unchanged_sqlite_changes"] = index._connection.total_changes - changes
        for query in ("river", "field re", "canary399", "absent"):
            expected = [] if query == "absent" else [399] if query == "canary399" else list(range(50))
            hits = index.search(query)
            if [hit.source_id for hit in hits] != [f"route:{i}" for i in expected]:
                raise AssertionError(f"Unexpected results for {query!r}")
            results[query] = measure(lambda q=query: index.search(q), repeats)
        return results


def saved(folder: Path, repeats: int, *, multilingual: bool = False) -> dict:
    from octobrowse.readability import ReadablePage
    from octobrowse.saved_pages import SavedPages

    database = folder / ("multilingual.sqlite" if multilingual else "copies.sqlite")
    if multilingual:
        # Expanding, combining and non-BMP characters before the final match.
        sentence = "Café Straße · 東京 🌊 Cafe\u0301. Many shorebirds travel long distances to reach the waters edge. "
        text = sentence * 1200 + "sandpiper"
        queries = ("strasse cafe", "sand", "absent")
        count = 20
    else:
        sentence = (
            "Habitat and seasonal migration at the waters edge. "
            "Many shorebirds travel long distances each year. "
        )
        text = sentence * 1160 + "sandpiper"
        queries = ("shorebirds water", "sand", "absent")
        count = 100
    with SavedPages(database) as store:
        for i in range(count):
            page = ReadablePage(text, f"Report {i}", f"https://example.test/{i}")
            store.save(page, private=False, now=i)
        usage = store.usage()
        results = {"copies": usage.copies, "characters": usage.characters}
    for mode in (True, False):
        with SavedPages(database, enable_fts=mode) as store:
            store.usage()
            backend = "fts5" if store.fts_enabled else "fallback"
            timings = {}
            for query in queries:
                hits = store.search(query)
                expected = [] if query == "absent" else list(range(count, 0, -1))
                if [hit.id for hit in hits] != expected:
                    raise AssertionError(f"Unexpected {backend} results for {query!r}")
                if query == "sand" and not all("sandpiper" in hit.snippet for hit in hits):
                    raise AssertionError("End of page match missing from excerpt")
                timings[query] = measure(lambda q=query: store.search(q), repeats)
            results[backend] = timings
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata-only", action="store_true")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100:
        parser.error("Choose a repeat count from 1 to 100.")
    with tempfile.TemporaryDirectory(prefix="octobrowse-search-") as scratch:
        folder = Path(scratch)
        report = {
            "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
            "platform": platform.platform(), "repeats": args.repeats, "metadata": metadata(folder, args.repeats),
        }
        if not args.metadata_only:
            report["saved"] = saved(folder, args.repeats)
            report["multilingual"] = saved(folder, args.repeats, multilingual=True)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
