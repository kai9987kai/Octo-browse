"""Replay unmodified dashboard, library and protected backup checks on two trusted source trees."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from research.cortex import evolution  # noqa: E402
from research.cortex.audit import require  # noqa: E402

BEFORE, AFTER = "4.2", "4.3"
GROUPS = {"dashboard": 7, "library": 6, "backup": 2}
PROGRAMS = {"dashboard": "startup", "library": "library_window", "backup": "saved_pages"}
CORPORA = ("fts5/ascii", "fts5/unicode", "like/ascii", "like/unicode")
QUERIES = {"common": 4, "selective": 6, "absent": 3, "topic": 4}
DASH = {"import_ms", "construct_and_show_ms", "dashboard_after_show_ms", "total_ms"}
CAPACITY = {"seed", "write_and_verify", "read", "protected_write_and_verify", "protected_read", "restore", "undo"}


def sample(name: str, version: str, tree: Path, temp: Path) -> dict:
    program = tree / "tests" / f"benchmark_{PROGRAMS[name]}.py"
    args = [sys.executable, "-I"]
    if name == "dashboard":
        args += ["-X", f"pycache_prefix={temp / version / 'cache'}", str(program), "--sample", str(tree)]
    elif name == "library":
        args += ["-B", "-S", str(program), str(tree), "--sample"]
    else:
        args += ["-B", str(program), "--protected"]

    env = os.environ.copy()
    for key, sub in (("TEMP", "temp"), ("TMP", "temp"), ("TMPDIR", "temp"), ("HOME", "home"),
                     ("USERPROFILE", "home"), ("LOCALAPPDATA", "local"), ("APPDATA", "roaming")):
        directory = temp / version / sub
        directory.mkdir(parents=True, exist_ok=True)
        env[key] = str(directory)
    # Run from a normal source interpreter. Keep all test storage and bytecode out of the checkouts.
    result = subprocess.run(args, env=env, cwd=tree, timeout=360, stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout.splitlines()[-1] if name == "dashboard" else result.stdout)


def compare(previous: Path) -> dict:
    inventory = evolution.inventory(previous)
    require(inventory["base"] == evolution.RELEASE, "Supply a trusted, unpacked OctoBrowse 4.2 tree.")
    evolution.verify(inventory)
    report = {"python": platform.python_version(), "host": platform.platform(), "sqlite": sqlite3.sqlite_version,
              "base": evolution.RELEASE, "scale": os.environ.get("QT_SCALE_FACTOR"), "pairs": {}}
    with tempfile.TemporaryDirectory(prefix="octobrowse-comparison-") as folder:
        for group, rounds in GROUPS.items():
            rows = report["pairs"][group] = []
            order = [(BEFORE, previous), (AFTER, ROOT)]
            for i in range(rounds):
                print(f"{group} pair {i + 1}/{rounds}", file=sys.stderr, flush=True)
                pair = {"first": order[0][0]}
                for version, tree in order:
                    pair[version] = sample(group, version, tree, Path(folder))
                rows.append(pair)
                order.reverse()
    report["medians"] = summarize(report)
    return report


def valid_measurements(values: dict, keys: set[str]) -> bool:
    return bool(values) and values.keys() == keys and all(
        type(value) in (float, int) and math.isfinite(value) and value > 0 for value in values.values()
    )


def summarize(data: dict) -> dict:
    """Validate every result in a saved run before computing descriptive medians."""
    groups = data["pairs"]
    require(data["base"] == evolution.RELEASE and groups.keys() == GROUPS.keys(), "Different reference or groups.")
    runtime = set()
    archives = set()
    library = groups["library"][0][BEFORE]
    require(re.fullmatch("[a-f0-9]{64}", library["result_sha256"]), "Missing search proof.")
    counts = library["counts"]
    require(counts.keys() == {f"{source}/{kind}" for source in CORPORA for kind in QUERIES}
            and all(isinstance(row, list) and len(row) == QUERIES[k.split("/")[-1]]
                    and all(type(n) is int and 0 <= n <= 50 for n in row) for k, row in counts.items()),
            "Missing search control.")
    keys = set(counts) | {"fts5/long/peak_bytes", "like/long/peak_bytes"}
    samples = {v: {"dashboard": [], "library": [], "backup": []} for v in (BEFORE, AFTER)}
    for group, size in GROUPS.items():
        rows = groups[group]
        require(len(rows) == size, f"Different number of {group} pairs.")
        for i, pair in enumerate(rows):
            require(pair["first"] == (AFTER if i % 2 else BEFORE), "Missing reverse-order pair.")
            for version, values in samples.items():
                record = pair[version]
                if group == "dashboard":
                    require(record["version"] == version and record["had_bytecode"] is bool(i), "Wrong cache state.")
                    runtime.add((record["qt"], record["platform"]))
                    times = {k: record[k] for k in DASH}
                    require(valid_measurements(times, DASH) and abs(sum(times.values()) - 2 * times["total_ms"]) < .05,
                            "Dashboard measurements disagree.")
                    if not i:
                        continue  # Only the six warm pairs go into the warm medians.
                elif group == "library":
                    times = record["samples"]
                    require(record["version"] == version and record["counts"] == counts
                            and record["result_sha256"] == library["result_sha256"]
                            and valid_measurements(times, keys), "Library result changed.")
                else:
                    capacity = record["capacity"]
                    times = capacity["seconds"]
                    require((record["python"], record["sqlite"]) == (data["python"], data["sqlite"])
                            and (capacity["copies"], capacity["sources"], capacity["characters"]) == (250, 50, 12000000)
                            and capacity["exact_roundtrip_after_reopen"] and capacity["protected_equals_plain"]
                            and capacity["repeat_additions"] == capacity["remaining_after_undo"] == 0
                            and capacity["fts5"] and valid_measurements(times, CAPACITY), "Backup check incomplete.")
                    require(re.fullmatch("[a-f0-9]{64}", capacity["sha256"]), "Plain backup hash missing.")
                    archives.add((capacity["sha256"], capacity["archive_bytes"], capacity["protected_bytes"]))
                values[group].append(times)
    require(len(runtime) == len(archives) == 1, "Different runtime, plain backup or protected size.")
    return {v: {name: {k: round(statistics.median(row[k] for row in rows), 6) for k in sorted(rows[0])}
                for name, rows in groups.items()} for v, groups in samples.items()}


def search_times(data: dict) -> dict:
    """Sum all 17 queries per sample before computing independent and paired medians."""
    rows = data["pairs"]["library"]
    results = {}
    for source in CORPORA:
        times = {v: [sum(pair[v]["samples"][f"{source}/{kind}"] for kind in QUERIES) for pair in rows]
                 for v in (BEFORE, AFTER)}
        result = {v: round(statistics.median(values), 3) for v, values in times.items()}
        changes = [100 * (b / a - 1) for a, b in zip(times[BEFORE], times[AFTER], strict=True)]
        result["paired_change_percent"] = round(statistics.median(changes), 2)
        results[source] = result
    return results


def verify_runs(first: dict, repeat: dict) -> None:
    require(all(first[k] == repeat[k] for k in ("host", "python", "sqlite", "base", "scale")),
            "The repeat used different conditions.")
    for run in (first, repeat):
        require(summarize(run) == run["medians"], "A recorded median differs.")
        require(run["pairs"]["library"][0][BEFORE]["result_sha256"]
                == "2e381ff5f4aa30519ea217e590f539e8c4dc2fa2166d08c13c96bc5a2eed8efd"
                and run["pairs"]["backup"][0][BEFORE]["capacity"]["sha256"]
                == "7ae5282e18d97771948cff6f9acced562175ec96b68db1adefb5ba1d81fb7b46",
                "Different library results or plain archive.")
    require(first["pairs"] != repeat["pairs"], "Duplicate results.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_42_source", type=Path, nargs="?", help="This checkout will execute in subprocesses.")
    parser.add_argument("--output", type=Path, help="New JSON file, created only after successful validation.")
    parser.add_argument("--verify", action="store_true", help="Check the saved results without executing other trees.")
    args = parser.parse_args()
    if args.verify:
        if args.trusted_42_source or args.output:
            parser.error("Use --verify alone.")
        results = {name: json.loads((ROOT / "docs/timeline" / f"{name}.json").read_bytes())
                   for name in ("compatibility", "repeat")}
        verify_runs(*results.values())
        print("Both runs agree on the search results and backup contents.")
        print(json.dumps({k: search_times(r) for k, r in results.items()}, indent=2))
    elif args.trusted_42_source and not sys.flags.optimize:
        result = compare(args.trusted_42_source.resolve(strict=True))
        text = json.dumps(result, indent=2) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
        else:
            print(text, end="")
    else:
        parser.error("Use --verify or provide a trusted 4.2 source tree with assertions enabled.")
