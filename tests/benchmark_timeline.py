"""Paired, offline comparison of two ways to read the same saved versions."""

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
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.phrase_match import Phrases  # noqa: E402
from octobrowse.phrase_timeline import Timeline, scan, scan_file  # noqa: E402
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.saved_pages import SavedPage, SavedPages  # noqa: E402

SIZES = ((12, 2000), (100, 120_000))
ORDERS = (("snapshot", "stream"), ("stream", "snapshot")) * 2
QUERY = Phrases("Gate 12", "Gate 19")


def fixture(count: int, length: int) -> tuple[SavedPage, ...]:
    copies = []
    for i in range(count):
        gate = ("Gate 12", "gate 12", "Gate 19", "Gate 12 and Gate 19", "Pending")[i % 5]
        title = f"Harbor notices {i + 1}"
        line = f"{title}    {gate}\n\nArrivals at the outer basin. "
        body = (line * (length // len(line) + 1))[:length - 1] + "."
        page = ReadablePage(body, title, f"https://bay.example.test/landing/{i % 4}")
        copies.append(SavedPage(0, 1_800_000_000 + i, page))
    return tuple(copies)


def fingerprint(result: Timeline) -> str:
    payload = json.dumps(asdict(result), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(payload).hexdigest()


def measure(call, expected: Timeline, *, allocation: bool) -> int:
    gc.collect()
    if allocation:
        tracemalloc.start()
    try:
        start = time.perf_counter_ns()
        output = call()
        duration = time.perf_counter_ns() - start
        value = tracemalloc.get_traced_memory()[1] if allocation else duration
    finally:
        if allocation:
            tracemalloc.stop()
    if output != expected:
        raise ValueError("Different observations.")
    return value


def summarize(rows: list[dict], metric: str) -> float:
    return round(statistics.median(1 - row["stream"][metric] / row["snapshot"][metric] for row in rows), 6)


def paired(path: Path, count: int, length: int, *, verify: dict | None = None) -> dict:
    with SavedPages(path, enable_fts=False) as store:
        store.restore((), fixture(count, length))
        calls = {"snapshot": lambda: scan(store.snapshot(), QUERY), "stream": lambda: scan_file(path, QUERY)}
        expected = calls["snapshot"]()
        if expected != calls["stream"]() or expected.characters != count * length:
            raise ValueError("Warm-up mismatch.")
        rows = []
        for n, order in enumerate(ORDERS):
            row = {"first": order[0], "snapshot": {}, "stream": {}}
            for metric in ("ns", "peak_python_bytes"):
                for method in order:
                    value = (verify["pairs"][n][method][metric] if verify else
                             measure(calls[method], expected, allocation=metric != "ns"))
                    if type(value) is not int or not 0 < value < 10**12:
                        raise ValueError("Invalid observation.")
                    row[method][metric] = value
            rows.append(row)
        return {
            "copies": count, "characters": expected.characters, "output_sha256": fingerprint(expected),
            "pairs": rows, "median_relative_time_saved": summarize(rows, "ns"),
            "median_relative_peak_saved": summarize(rows, "peak_python_bytes"),
        }


def run(record: dict | None = None) -> dict:
    environment = {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "system": platform.system()}
    with tempfile.TemporaryDirectory(prefix="octo-timeline-") as work:
        sizes = [
            paired(Path(work) / f"{count}.db", count, size, verify=record["sizes"][i] if record else None)
            for i, (count, size) in enumerate(SIZES)
        ]
    return {"schema": 1, "query": asdict(QUERY),
            "environment": environment if record is None else record["environment"],
            "sizes": sizes, "allocation_goal_met": sizes[-1]["median_relative_peak_saved"] >= 0.5}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--output", type=Path)
    flags.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        data = json.loads((ROOT / "docs/timeline/stream.json").read_bytes())
        if not data or run(data) != data:
            raise ValueError("Recorded study does not replay.")
        print("Both fixture outputs and recorded statistics agree. Timing was not rerun.")
    else:
        data = run()
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as output:
                print(json.dumps(data, indent=2), file=output)
        for sample in data["sizes"]:
            print(sample["characters"], "time saved", sample["median_relative_time_saved"],
                  "peak saved", sample["median_relative_peak_saved"])
