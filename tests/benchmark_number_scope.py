"""Paired, offline scope experiment at both the Saved Pages copy and character caps."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import platform
import sqlite3
import statistics
import sys
import tempfile
import time
import tracemalloc
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.number_trails import MAX_SAMPLES, scan  # noqa: E402
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, SavedPage, SavedPages, source_key  # noqa: E402

ORDERS = (("snapshot", "stream"), ("stream", "snapshot")) * 2
TOTAL = 12_000_000
COUNT = 250
NAME = "Crossing time"
FILE = ROOT / "docs/numbers/scope.json"


def url(group):
    return f"https://scope.example.test/routes/{group}"


def fixture():
    length = TOTAL // COUNT
    padding = ("Service remains open during work on the pier. Check harbour announcements before departure. "
               "This offline article is a fictional passenger bulletin for a reading exercise. ") * 5 + "\n\n"
    copies = []
    for i in range(COUNT):
        title = f"Island route {i % 25} edition {i // 25 + 1}"
        head = title + "\n\n"
        middle = ("1.5 h", "90 min", "60 min", "60–75 min", "75 min", "80 min",
                  "60 min\n\nCrossing time: 75 min", "1 h", "45 min", "40 min")[i // 25]
        text = f"\n\n{NAME}: {middle}\n\n"
        room = length - len(head) - len(text) - 1
        start = (i * 5101) % room
        plain = (padding * (room // len(padding) + 1))[:room]
        page = ReadablePage(head + plain[:start] + text + plain[start:] + ".", title, url(i % 25))
        copies.append(SavedPage(0, 1_800_000_000 - i // 2, page))
    return tuple(copies)


def inspect_calls(call):
    """Count actual decodes in a separate run to keep instrumentation out of measurements."""
    unpack = SavedPages._unpack
    decoded = []

    def counted(row):
        item = unpack(row)
        decoded.append(item.id)
        return item

    with patch.object(SavedPages, "_unpack", staticmethod(counted)):
        data = call()
    if len(set(decoded)) != len(decoded):
        raise ValueError("A body was decoded more than once.")
    return data, len(decoded)


def measure(call, expected, metric):
    gc.collect()
    allocation = metric == "peak_python_bytes"
    if allocation:
        tracemalloc.start()
    try:
        start = time.perf_counter_ns()
        result = call()
        elapsed = time.perf_counter_ns() - start
        value = tracemalloc.get_traced_memory()[1] if allocation else elapsed
    finally:
        if allocation:
            tracemalloc.stop()
    if result != expected:
        raise ValueError("Different field records.")
    return value


def compare(store, urls, saved=None):
    def snapshot():
        copies = store.snapshot()
        wanted = {source_key(address) for address in urls} if urls is not None else None
        return scan((p for p in copies if wanted is None or source_key(p.page.url) in wanted), NAME)

    def stream():
        with closing(SavedPages.read_sources(store.path, urls)) as pages:
            return scan(pages, NAME)

    calls = {"snapshot": snapshot, "stream": stream}
    reference, all_copies = inspect_calls(snapshot)
    result, read = inspect_calls(stream)
    if (reference != result or all_copies != COUNT or read != result.copies
            or read != (20 if urls else COUNT) or result.characters != TOTAL * read // COUNT):
        raise ValueError("Different editions, output, or scope.")
    fingerprint = hashlib.sha256(json.dumps(asdict(result), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    rows = []
    for i, order in enumerate(ORDERS):
        row = {"first": order[0], "snapshot": {}, "stream": {}}
        for metric in ("ns", "peak_python_bytes"):
            for method in order:
                value = (measure(calls[method], reference, metric) if saved is None else
                         saved["pairs"][i][method][metric])
                if type(value) is not int or not 0 < value < 10**12:
                    raise ValueError("Invalid measurement.")
                row[method][metric] = value
        rows.append(row)

    def saved_fraction(metric):
        return round(statistics.median(1 - r["stream"][metric] / r["snapshot"][metric] for r in rows), 6)

    return {"selected_copies": read, "selected_characters": result.characters, "output_sha256": fingerprint,
            "bodies_unpacked": {"snapshot": all_copies, "stream": read}, "pairs": rows,
            "median_relative_time_saved": saved_fraction("ns"),
            "median_relative_peak_saved": saved_fraction("peak_python_bytes")}


def dense():
    copy = SavedPage(1, 0, ReadablePage("D: 7\n" * 24_000, "Dense", url(0)))
    reading = scan([copy], "D").sources[0].readings[0]
    calls = 0

    def stop():
        nonlocal calls
        calls += 1
        if calls >= 11:
            raise InterruptedError

    try:
        scan([copy], "D", check=stop)
    except InterruptedError:
        if reading.count == 24_000 and len(reading.samples) == MAX_SAMPLES and reading.value is None:
            return {"matches": reading.count, "retained": len(reading.samples), "cancelled_at_check": calls}
    raise ValueError("Unbounded or uncancellable scan.")


def run(record=None):
    if (COUNT, TOTAL) != (MAX_COPIES, MAX_TOTAL_CHARS):
        raise ValueError("Review the collection limits before running the protocol.")
    env = {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "system": platform.system()}
    with tempfile.TemporaryDirectory(prefix="octo-fields-") as folder:
        with SavedPages(Path(folder) / "copies.sqlite", enable_fts=False) as store:
            store.restore((), fixture())
            if store.usage().characters != TOTAL or store.usage().copies != COUNT:
                raise ValueError("Incomplete fixture.")
            cases = {name: compare(store, urls, record[name] if record is not None else None)
                     for name, urls in (("sparse", (url(3), url(16))), ("whole", None))}
    return {"environment": record["environment"] if record is not None else env, "copies": COUNT,
            "characters": TOTAL, **cases, "dense": dense(),
            "met_allocation_target": cases["sparse"]["median_relative_peak_saved"] >= .5}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true")
    group.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.verify:
        stored = json.loads(FILE.read_bytes())
        if stored != run(stored):
            raise ValueError("Different outputs, counts or aggregates.")
        print("Reproduced scopes, output digests, cancellation and recorded statistics. Timings were not rerun.")
    else:
        result = run()
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                print(json.dumps(result, indent=2), file=stream)
        for key in ("sparse", "whole"):
            sample = result[key]
            print(key, sample["bodies_unpacked"], "fraction of peak saved", sample["median_relative_peak_saved"],
                  "fraction of time saved", sample["median_relative_time_saved"])
