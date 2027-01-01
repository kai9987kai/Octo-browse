"""Compare a release with two independent copies of its predecessor. Only run trusted code."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.check_timeline_compatibility import CAPACITY, DASH, sample, valid_measurements  # noqa: E402
from research.cortex import audit, evolution  # noqa: E402
from research.cortex.audit import require  # noqa: E402

VERSIONS = {"A": "4.3", "B": "4.4", "C": "4.3"}
MAPS = {"A": "4.4", "B": "4.5", "C": "4.4"}
TABLES = {"A": "4.5", "B": "4.6", "C": "4.5"}
ORDERS = ["ABC", "CBA", "BCA", "ACB", "CAB", "BAC"]
SCHEDULE = {"dashboard": ["ABC"] + ORDERS * 2, "backup": ORDERS}
ARCHIVE = "7ae5282e18d97771948cff6f9acced562175ec96b68db1adefb5ba1d81fb7b46"


def stage(source: Path, target: Path, version: str) -> str:
    """Copy only verified package inputs and the two existing benchmark programs."""
    folder = "timeline" if version == "4.3" else "numbers"
    manifest = json.loads((ROOT / "docs" / folder / "windows.json").read_bytes())
    files = dict(manifest["application_inputs"]["application_input_sha256"])
    prior = "4.4" if version in ("4.5", "4.6") else version
    require(manifest["version"] == prior and len(files) == (150 if prior == "4.3" else 169),
            "Unexpected application inventory.")
    steps = {"4.3": (), "4.4": (), "4.5": (evolution.maps_release(),),
             "4.6": (evolution.maps_release(), evolution.tables())}
    for step in steps[version]:
        files.update(step["new_inputs"])
        files.update((name, entry["current_lf"]) for name, entry in step["updated"].items())
    for name in ("tests/benchmark_startup.py", "tests/benchmark_saved_pages.py"):
        files[name] = evolution.digest((ROOT / name).read_bytes())
    changes = {}
    if source == ROOT and version in ("4.4", "4.5"):
        changes = (evolution.maps() if version == "4.4" else evolution.tables())["updated"]
    staged = {}
    for name, expected in files.items():
        src, dst = source / name, target / name
        require(src.resolve(strict=True) == src and src.is_relative_to(source) and src.is_file()
                and dst.resolve() == dst and dst.is_relative_to(target), "Unexpected input path.")
        data = src.read_bytes()
        if name in changes:
            data = evolution.original(data, changes[name])
        candidates = {audit.digest(data)}
        if src.suffix.lower() in {".py", ".html", ".json", ".svg"}:
            lf = data.replace(b"\r\n", b"\n")
            candidates.update((audit.digest(lf), audit.digest(lf.replace(b"\n", b"\r\n"))))
        require(expected.lower() in candidates, f"Different input {name}.")
        dst.parent.mkdir(exist_ok=True, parents=True)
        with dst.open("xb") as stream:
            stream.write(data)
        require(dst.read_bytes() == data, "Staged copy differs.")
        staged[name] = audit.digest(data)
    return audit.digest(json.dumps(staged, sort_keys=True).encode())


def measurements(group: str, record: dict, tag: str, warm: bool, system: set, *,
                 maps: bool = False, tables: bool = False) -> dict:
    if group == "dashboard":
        versions = TABLES if tables else MAPS if maps else VERSIONS
        require(record["version"] == versions[tag] and record["had_bytecode"] is warm,
                "Wrong dashboard version or cache state.")
        system.add((record["platform"], record["qt"]))
        values = {k: record[k] for k in DASH}
        require(valid_measurements(values, DASH) and abs(sum(values.values()) - 2 * values["total_ms"]) < .05,
                "Invalid dashboard times.")
        return values
    cap = record["capacity"]
    system.add((record["python"], record["sqlite"], cap["archive_bytes"], cap["protected_bytes"]))
    require((cap["characters"], cap["copies"], cap["sources"]) == (12_000_000, 250, 50)
            and cap["fts5"] and cap["sha256"] == ARCHIVE and cap["exact_roundtrip_after_reopen"]
            and cap["protected_equals_plain"] and cap["repeat_additions"] == cap["remaining_after_undo"] == 0
            and valid_measurements(cap["seconds"], CAPACITY), "Unexpected backup results.")
    return cap["seconds"]


def summarize(report: dict, *, maps: bool = False, tables: bool = False) -> dict:
    versions = TABLES if tables else MAPS if maps else VERSIONS
    hashes = report["inputs"]
    require(report["versions"] == versions and hashes.keys() == versions.keys()
            and hashes["A"] == hashes["C"] != hashes["B"], "Mismatched controls.")
    summary = {}
    for group, orders in SCHEDULE.items():
        rounds = report["rounds"][group]
        require([r["order"] for r in rounds] == orders, "Missing or reordered timing control.")
        system: set = set()
        samples = []
        for i, row in enumerate(rounds):
            values = {k: measurements(group, row[k], k, i > 0, system, maps=maps, tables=tables) for k in versions}
            if group == "dashboard" and i == 0:
                continue  # Each fresh cache has a separate first launch. Retain it outside the warm estimates.
            samples.append(values)
        require(len(system) == 1, "Runtime or archive size changed.")
        for key in sorted(samples[0]["A"]):
            columns = {k: round(statistics.median(row[k][key] for row in samples), 6) for k in versions}
            changes, spread = [], []
            for row in samples:
                a, b, c = (row[k][key] for k in "ABC")
                center = (a + c) / 2
                changes.append(100 * (b - center) / center)
                spread.append(100 * abs(a - c) / center)
            columns["change_percent"] = round(statistics.median(changes), 3)
            columns["control_gap_percent"] = round(statistics.median(spread), 3)
            summary[key] = columns
    return summary


def run(previous: Path, *, maps: bool = False, tables: bool = False) -> dict:
    inventory = evolution.inventory(previous)
    base = evolution.MAPS_RELEASE if tables else evolution.NUMBERS_RELEASE if maps else evolution.TIMELINE_RELEASE
    versions = TABLES if tables else MAPS if maps else VERSIONS
    require(inventory["base"] == base, f"Use the verified {versions['A']} source tree.")
    evolution.verify(inventory)
    report = {"versions": versions, "python": platform.python_version(), "inputs": {}, "rounds": {}}
    # The cache prefix includes the complete absolute path of each source
    # file a second time. Leave room for Python's temporary write suffix.
    with tempfile.TemporaryDirectory(prefix="oc") as folder:
        root = Path(folder).resolve()
        for tag, version in versions.items():
            source = previous if tag != "B" else ROOT
            report["inputs"][tag] = stage(source, root / tag, version)
        require(report["inputs"]["A"] == report["inputs"]["C"], "The two reference copies differ.")
        for group, orders in SCHEDULE.items():
            results = report["rounds"][group] = []
            for i, order in enumerate(orders, 1):
                print(group, i, "of", len(orders), order, file=sys.stderr, flush=True)
                row = {"order": order}
                for tag in order:
                    row[tag] = sample(group, versions[tag], root / tag, root / ("r" + tag))
                results.append(row)
        report["medians"] = summarize(report, maps=maps, tables=tables)
    return report


def verify(report: dict, *, maps: bool = False, tables: bool = False) -> None:
    require(report["medians"] == summarize(report, maps=maps, tables=tables), "Timing control statistics changed.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reference", nargs="?", type=Path, help="Trusted prior tree to execute in subprocesses.")
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--maps", action="store_true", help="Compare 4.4 with 4.5 instead of 4.3 with 4.4.")
    choice.add_argument("--tables", action="store_true", help="Compare 4.5 with 4.6.")
    cli.add_argument("--output", type=Path, help="Create a new results file.")
    cli.add_argument("--verify", action="store_true", help="Verify the saved control timings without launching Qt.")
    args = cli.parse_args()
    if args.verify and not args.reference and not args.output:
        if args.tables:
            data = json.loads((ROOT / "docs/tables/timing.json").read_bytes())
        elif args.maps:
            data = json.loads((ROOT / "docs/maps/timing.json").read_bytes())
        else:
            data = json.loads((ROOT / "docs/numbers/offline.json").read_bytes())["timing_controls"]
        verify(data, maps=args.maps, tables=args.tables)
    elif args.reference and args.output and not args.verify and not args.output.exists() and __debug__:
        if args.output.suffix.lower() != ".json" or args.output.absolute() != args.output.resolve():
            cli.error("Choose a new local .json file.")
        data = run(args.reference.resolve(strict=True), maps=args.maps, tables=args.tables)
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
            stream.write("\n")
    else:
        cli.error("Use --verify, or supply a trusted reference and a fresh --output file with assertions enabled.")
    print(json.dumps(data["medians"], indent=2))
