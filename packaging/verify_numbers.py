"""Validate the 4.4 measurements and optional release files offline without executing a package."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "packaging"), str(ROOT)]

import verify_preview as trails  # noqa: E402
import verify_sessions  # noqa: E402
import verify_timeline as timeline  # noqa: E402
from table_checks import previous_launcher  # noqa: E402
from examples.check_field_reference import check as check_fields  # noqa: E402
from examples.check_timeline_compatibility import verify_runs  # noqa: E402
from examples.check_timing_controls import verify as verify_timings  # noqa: E402
from research.cortex import audit, evolution  # noqa: E402
from research.cortex.audit import require  # noqa: E402

PROOF = ROOT / "docs/numbers"
VERSION = "4.4"
WINDOWS = timeline.WINDOWS
STUDIES = ("comparisons", "links", "between", "scope", "scope-repeat", "compatibility", "repeat")
WIDTHS = [1320, 1080, 901, 900, 899, 768, 741, 740, 739, 541, 471, 470, 469, 390, 360, 320]
PLANS = {
    "PROTOCOL.md": "8ddae3570dfb5e9dab114b6dda510b68ea9db5cb3ac83e2e0091092964107180",
    "REVIEW_PLAN.md": "0ef7a0327d27f42bef88dc9de30d6dc18c587d1a4e5d2373a27eb14f8a6e4981",
    "CHANGE_PLAN.md": "2885546277172e8e55a7a647bf9abdc6882b70393826312faf292788fdddcd05",
}
FIXTURES = {
    "comparisons": "03e5ebe3a29c5070884d9a36b7c1df80d080e799381196efeb4f5431af5d762f",
    "links": "93585dd9ed53c39991ac181edf3abfbb9880817184d339d8ae8b5c3c961098b3",
    "between": "4767ab73d2d08dcf203309e02fc8c580927c099b5e02444ca697aa367800a946",
}
WORKSHOP = "9421b9e80e4cad0c71f60e3f18ab21ea082aec24f192d8d6c2d28118add124e1"
RECHECKS = {"ui.offscreen", "ui.windows", "boards.offscreen", "demo.offscreen", "demo-probe.offscreen",
            "workflow.offscreen", "lifecycle.offscreen"}


def read(name: str) -> dict:
    path = PROOF / f"{name}.json"
    require(path.parent == PROOF and path.resolve(strict=True) == path and path.is_file()
            and path.stat().st_size < 1 << 20, "Missing, redirected or oversized result.")
    return json.loads(path.read_bytes())


def prior_commands() -> dict:
    return timeline.commands() | {
        "previous43.console": ["-I", "-S", "packaging/verify_timeline.py"],
        "guards43.console": ["-I", "-S", "packaging/check_timeline_controls.py"],
        "retention43.console": ["-I", "-S", "examples/check_timeline_compatibility.py", "--verify"],
        "compare-backups.console": ["-I", "-S", "examples/check_backup_review.py"],
        "protected-backups.console": ["-I", "examples/check_backup_review.py", "--protected"],
        "large-history.console": ["-I", "-S", "examples/check_full_timeline.py"],
        "guide-report.offscreen": ["-I", "examples/check_timeline_guide.py", "--report"],
        "guide-backups.offscreen": ["-I", "examples/check_timeline_guide.py", "--backups"],
    }


def initial_commands() -> dict:
    current = prior_commands() | {
        "inputs43.console": ["-S", "-m", "research.cortex.evolution", "<v4.3>"],
        "public43.console": ["-m", "research.cortex.regression", "<v4.3>"],
        "scope.console": ["-I", "-S", "tests/benchmark_number_scope.py", "--verify"],
        "amounts.console": ["-I", "-S", "examples/check_number_trails.py", "--verify"],
        "addresses.console": ["-I", "examples/check_link_basket.py", "--verify"],
        "number-report.console": ["-I", "-S", "examples/number_trails.py", "--example", "--check",
                                  "docs/numbers/CROSSING.html"],
        "ferry-files.console": ["-I", "-S", "examples/number_guide.py", "--check"],
    }
    for minor in ("1", "2", "3"):
        extra = [] if minor == "3" else ["--version", "4." + minor]
        current[f"transfer4{minor}.console"] = ["tests/upgrade_numbers_smoke.py", f"<v4.{minor}>", *extra]
    for mode in ("offscreen", "windows"):
        current.update({
            "numbers." + mode: ["main.py", "--numbers-smoke"],
            "crossing." + mode: ["tests/live_numbers_smoke.py"],
            "basket." + mode: ["tests/live_basket_smoke.py"],
            "island." + mode: ["-I", "examples/check_number_guide.py"],
        })
    return current


def commands() -> dict:
    return initial_commands() | {
        "compare-numbers.console": ["-I", "-S", "examples/check_number_review.py", "--verify"],
        "encrypted-numbers.console": ["-I", "examples/check_number_review.py", "--protected"],
        "between.windows": ["-I", "examples/check_number_guide.py", "--between"],
        "between.offscreen": ["-I", "examples/check_number_guide.py", "--between"],
    }


def upgrade(items: list, previous: str) -> None:
    timeline.upgrade(items, previous, current=VERSION)
    expected = items[1]["round_trip"]
    require(expected.keys() == {"settings.json", "trip.octopagesx", "time.html"}
            and all(re.fullmatch("[a-f0-9]{64}", value) for value in expected.values())
            and all(row["round_trip"] == expected for row in items[1:]),
            "Changed workspace, encrypted archive or report on return.")


def profile_history(run: dict, reference: list, current: str) -> None:
    expected = {}
    for version in ("3.7", "3.8", "3.9"):
        expected[version] = dict(unchanged_legacy_settings_fields=28 if version == "3.7" else 29,
                                 preserved_saved_versions=0 if version == "3.7" else 3,
                                 session_tabs=3, active_index=2, workspaces=1, anchored_notes=1, history_visits=2,
                                 unchanged_index_refresh_writes=0, separate_saved_pages=True)
    require(run["legacy_profiles"] == expected, "Unexpected 3.7 to 3.9 profile after upgrade.")
    transfer = run["profile_40"]
    phases = ["seed", "disabled", "enabled", "rollback", "return", "clean"]
    versions = ["4.0", current, current, "4.0", current, "4.0"]
    require([r["phase"] for r in reference] == phases and all(
        r["settings_fields"] == 33 and r["saved"] == r["notes"] == 3 and r["index_writes"] == 0
        and r["restore_undo"] is True for r in reference), "Incomplete 4.0 reference.")
    require(transfer["roundtrip"] == [dict(r, version=v) for r, v in zip(reference, versions, strict=True)],
            "4.0 rollback differs from the 4.3 reference.")
    for direction in ("from_40", "to_40"):
        row = transfer[direction]
        identity = row["identity_after_export_import_and_reopen"]
        digest = identity["content_sha256"]
        require(row["pages_first"] is (direction == "from_40") and re.fullmatch("[0-9a-f]{64}", digest)
                and identity == dict(boards=2, card_links=5, notes=4, versions=4, present=3, lost=1,
                                     content_sha256=digest),
                "4.0 transfer identity changed.")
    graphics = run["graphics_context_diagnostics"]
    require(len(graphics) == len(set(graphics)) == (28 if current == "4.3" else 33)
            and all(k in run["cases"] and k.endswith(".offscreen") for k in graphics),
            "Unexpected graphics diagnostic record.")


def matrix(data: dict) -> None:
    source = evolution.numbers_release()
    require(data["version"] == source["version"] == VERSION and data["base"] == evolution.TIMELINE_RELEASE
            and data["tree"] == "001425feec1661de29a50bc58aee11396353c99b" and data["files"] == 635
            and (source["prior_tests"], source["added_tests"]) == (925, 90), "Different 4.3 baseline or tests.")
    ref = data["reference"]
    require((ref["reference"], ref["current"], ref["legacy_tests"], ref["current_tests"], ref["modules"],
             ref["signatures"], ref["public_declarations"], ref["test_files_checked"])
            == ("4.3", "4.4", 925, 1015, 105, 1176, 1353, 122)
            and not any(ref[k] for k in ("lost_or_changed_tests", "changed_test_files",
                                         "changed_signatures", "changed_declarations")), "Changed legacy inputs.")
    for group, n, m in (("features", 100, 102), ("menus", 98, 100), ("commands", 89, 91), ("shortcuts", 39, 39)):
        row = ref["inventory"][group]
        require((row["before"], row["after"]) == (n, m) and len(row["added"]) == m - n
                and not row["missing"], f"Changed {group}.")
    timeline.check_run(data["baseline"], prior_commands(), 925)
    reference = data["baseline"]["profile_40"]["roundtrip"]
    profile_history(data["baseline"], reference, "4.3")
    require(data["earlier_runs"] == [
        {"tests": 987, "commands": 11, "failed_commands": []},
        {"tests": 1009, "commands": 107, "failed_commands": ["transfer43.console"], "winerror": 5,
         "unchanged_repeats_passed": 3},
    ], "Missing earlier trial or transfer failure.")
    early = data["development_runs"]
    require(len(early) >= 2 and {r["qt"] for r in early[:2]} == {"6.8.2", "6.12.1"},
            "Missing first full runs.")
    for i, attempt in enumerate(early):
        cases = attempt["cases"]
        expected = initial_commands() if i < 2 else commands()
        failed = [key for key, result in cases.items() if result["exit"]]
        require(cases.keys() == expected.keys() and failed == attempt["failed_commands"]
                and all(0 < r["seconds"] < 600 for r in cases.values()), "Incomplete earlier run.")
    require(set(early[0]["failed_commands"]) == RECHECKS
            and {"island.windows", "island.offscreen"} <= set(early[1]["failed_commands"]),
            "Missing earlier browser failures or SVG inspection failures.")
    require(data["commands"] == commands() and len(data["commands"]) == 114, "Changed check list.")
    runs = data["environments"]
    require(len(runs) == 4 and {(run["python"], run["qt"]) for run in runs} == timeline.PLATFORMS,
            "Incomplete Python and Qt matrix.")
    for run in runs:
        timeline.check_run(run, data["commands"], 1015)
        profile_history(run, reference, VERSION)
        require(run["backup_pairs"] == {
            "pairs": 4, "preserved": 4, "wrong_password_rejected": True,
            "report_sha256": read("between")["archives"]["report_sha256"],
        }, "Missing protected archive comparison.")
        for previous in ("4.1", "4.2", "4.3"):
            upgrade(run["upgrade"][previous], previous)
        for mode in ("windows", "offscreen"):
            guide = run["guide"][mode]
            require(len(guide) == 3, "Incomplete guide and report check.")
            names = ("ISLAND.html", "CROSSING.html", "BETWEEN.html")
            for row, name, count, keys in zip(guide, names, (208, 112, 80), (3, 0, 2), strict=True):
                require(row == dict(file=name, widths=WIDTHS, checks=count, keyboard_groups=keys, local_requests=1,
                                    other_requests=0, pdf=True, painted=[1320, 768, 390]), "Guide check failed.")


def scope(data: dict) -> None:
    require(data["copies"] == 250 and data["characters"] == 12_000_000 and data["met_allocation_target"] is True
            and data["dense"] == {"matches": 24000, "retained": 12, "cancelled_at_check": 11},
            "Incomplete bounds check.")
    for name, count, digest in (
        ("sparse", 20, "15f6b702c78d48fdf1da4f56a781df6b33721e576c67f37086b6bdd1d66dd636"),
        ("whole", 250, "c343748b1a5950ff3a3fee1aebba9befa5f919bdcfa221d9e93dff4612b7e080"),
    ):
        item = data[name]
        require(item["bodies_unpacked"] == {"snapshot": 250, "stream": count}
                and (item["selected_copies"], item["selected_characters"]) == (count, count * 48000)
                and item["output_sha256"] == digest, "Different scope or results.")
        rows = item["pairs"]
        require([r["first"] for r in rows] == ["snapshot", "stream"] * 2, "Missing reverse-order pair.")
        for field, key in (("peak_python_bytes", "peak"), ("ns", "time")):
            values = [(row["snapshot"][field], row["stream"][field]) for row in rows]
            require(all(type(x) is int and 0 < x < 10**12 for pair in values for x in pair), "Bad sample.")
            median = statistics.median(1 - b / a for a, b in values)
            require(round(median, 6) == item["median_relative_" + key + "_saved"], "Incorrect paired median.")
    require(data["sparse"]["median_relative_peak_saved"] >= .50, "Allocation target missed.")


def studies(reports: dict) -> None:
    for name, expected in PLANS.items():
        path = PROOF / name
        require(path.resolve(strict=True) == path and evolution.digest(path.read_bytes()) == expected,
                "The original protocol changed.")
    for name, expected in FIXTURES.items():
        content = json.dumps(reports[name], sort_keys=True).encode()
        require(hashlib.sha256(content).hexdigest() == expected, "Changed deterministic fixture results.")
    sheet = PROOF / "BETWEEN.html"
    require(sheet.resolve(strict=True) == sheet and sheet.stat().st_size <= 8 * 1024 * 1024 and
            evolution.digest(sheet.read_bytes()) == reports["between"]["archives"]["report_sha256"],
            "Different two-backup report.")
    for name in ("scope", "scope-repeat"):
        scope(reports[name])
    require(reports["scope"] != reports["scope-repeat"], "The allocation repeat was copied.")
    verify_runs(reports["compatibility"], reports["repeat"], before="4.3", after="4.4")


def planner_repeat(report: dict) -> None:
    """Compare identical planner inputs and reconstruct every statistic in the follow-up."""
    inputs = report["matched_inputs"]
    require(set(inputs) == {"examples/check_workspace_plan.py", "docs/timeline/planner.json",
                            "octobrowse/workspace_plan.py", "octobrowse/workspaces.py", "octobrowse/urls.py",
                            "octobrowse/evidence.py"}, "Wrong planner inputs.")
    for name, sha in inputs.items():
        path = ROOT / name
        require(path.resolve(strict=True) == path and path.is_file(), "Redirected planner input.")
        lf = path.read_bytes().replace(b"\r\n", b"\n")
        require(sha in {audit.digest(lf), audit.digest(lf.replace(b"\n", b"\r\n"))}, "Changed planner input.")
    pairs = report["pairs"]
    require(report["decisions"] == timeline.read("planner")["results"]
            and report["command"] == prior_commands()["planning.console"]
            and [row["first"] for row in pairs] == ["4.3", "4.4"] * 4, "Different planner trial.")
    for row in (report["original_unpaired"], *pairs):
        for version in ("4.3", "4.4"):
            times = row[version]
            require(0 < times["median_ms"] <= times["p95_ms"] <= times["max_ms"] < 300_000,
                    "Invalid planner sample.")
    for metric in ("median_ms", "p95_ms", "max_ms"):
        changes = [100 * (p["4.4"][metric] / p["4.3"][metric] - 1) for p in pairs]
        expected = {v: round(statistics.median(p[v][metric] for p in pairs), 6) for v in ("4.3", "4.4")}
        expected.update(paired_change_percent=round(statistics.median(changes), 3),
                        min_change_percent=round(min(changes), 3), max_change_percent=round(max(changes), 3),
                        lower_44=sum(x < 0 for x in changes))
        require(report["medians"][metric] == expected, "Incorrect planner timings.")


def followups(data: dict) -> None:
    """Check the original log classification, reversed-order rechecks and independent field examples."""
    legacy = data["legacy_comparison"]
    groups = legacy["groups"]
    original, current = prior_commands(), commands()
    same = {k for k, args in original.items() if args == current[k]}
    names = [k for group in groups.values() for k in group]
    require(len(names) == len(original) == 94 and set(names) == original.keys()
            and legacy["unchanged_commands"] == len(same) == 92
            and set(groups["versioned_wrapper"]) == original.keys() - same
            and {k: len(v) for k, v in groups.items()} == {
                "additional_tests": 1, "coverage_totals": 2, "only_process_thread_time": 21,
                "only_gpu_diagnostics": 7, "byte_identical": 49, "versioned_wrapper": 2,
                "version_inventory": 10, "planning_durations": 1, "migration_version_and_per_transfer_hashes": 1,
            }, "Incomplete comparison with 4.3.")
    pairs = data["paired_rechecks"]
    expected = {(i, k, v) for i, v in enumerate(("4.3", "4.4"), 1) for k in RECHECKS}
    require(len(pairs) == len(expected) and {(p["round"], p["command"], p["first"]) for p in pairs} == expected
            and all(p[v]["exit"] == 0 and 0 < p[v]["seconds"] < 300 for p in pairs for v in ("4.3", "4.4")),
            "Incomplete or failed browser recheck.")
    planner_repeat(data["workspace_plan_repeat"])
    field = data["field_reference"]
    require(field["report"] == json.loads(json.dumps(check_fields())) and field["results"] == {
        "py310": ["valid"], "py313": ["valid"], "py68": ["valid"],
        "py312": ["valid", "rejected_bad_factor", "rejected_bad_clock", "rejected_allowed_cross_kind",
                  "rejected_bad_reference", "rejected_disabled_assertions"],
    }, "Field reference or negative controls disagree.")


def ci_controls(record: dict) -> None:
    """Check the six PowerShell stop conditions. The simulations are separate from the program launches."""
    workflow = ROOT / ".github/workflows/quality.yml"
    require(workflow.resolve(strict=True) == workflow and workflow.is_file(), "Missing workflow.")
    windows = workflow.read_text("utf-8").split("  windows:\n", 1)[-1]
    lines = [line.strip() for line in windows.splitlines()]
    require(re.fullmatch("[0-9a-f]{64}", record["windows_block_sha256"])
            and len(set(record["commands"])) == len(record["commands"]) == 6
            and all((cmd, "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }") in pairwise(lines)
                    for cmd in record["commands"]), "Changed Windows step or exit check.")
    rows = record["simulated"]
    require(len(rows) == 14 and {(r["version"].split(".")[0], r["fail_at"]) for r in rows}
            == {(major, i) for major in ("5", "7") for i in range(7)}, "Incomplete Windows simulations.")
    for row in rows:
        stop = row["fail_at"]
        require(row["visited"] == list(range(1, (stop or 6) + 1)) and row["exit"] == (80 + stop if stop else 0),
                "A failed command was hidden.")


def offline(data: dict) -> None:
    """Check independent generation, actual GUI replay and fresh-profile shutdown."""
    timeline.disposable(data, numbers=True)
    followups(data)
    ci_controls(data["ci_exit_controls"])
    verify_timings(data["timing_controls"])
    initial = data["earlier_sessions"]["first"]
    observed = data["earlier_sessions"]["rechecked"]
    require(initial["delay_ms"] == verify_sessions.DELAY_MS == 350 and initial["rounds"] == 3
            and len(initial["runs"]) == 48 and all(map(verify_sessions.passed, initial["runs"]))
            and [(r["mode"], r["round"], r["qt"]) for r in initial["runs"]]
            == [(r["mode"], r["round"], r["qt"]) for r in data["sessions"]["runs"]]
            and sum(r["immediate"]["scratch_files"] for r in initial["runs"]) == 3
            and sum(r["delayed"]["scratch_files"] for r in initial["runs"]) == 1
            and observed["checked"] == 48 and observed["seconds_after_all_finished"] > 0
            and observed["remaining"] == dict(profiles=0, preferences=0, scratch_files=0),
            "Missing first-run scratch file or its follow-up.")
    try:
        verify_sessions.verify_exit(initial["runs"], strict_scratch=True)
    except SystemExit as error:
        require("scratch file" in str(error), "Wrong reason for refusing the first shutdown run.")
    else:
        raise ValueError("Strict mode accepted a leftover file.")
    diagnostic = data["timing_diagnostic"]
    require(diagnostic["measurements"] == 0 and diagnostic["isolated_cache_write"]
            == [dict(path_chars=251, exit=1), dict(path_chars=214, exit=0)], "Missing timing harness diagnosis.")
    lessons = {"boards": ("research-demo", 0), "cortex": ("cortex-demo", 1), "temporary": ("temporary", 2),
               "trails": ("trails-demo", 2), "timeline": ("timeline-demo", 3), "numbers": ("numbers-demo", 4)}
    require(len(data["launchers"]) == len(lessons), "Wrong number of launchers.")
    for name, (mode, first) in lessons.items():
        file = ROOT / "packaging" / f"try_{name}.cmd"
        record = data["launchers"][file.name]
        choices = [[f"OctoBrowse-4.{minor}.exe", "--" + mode] for minor in range(first, 5)]
        choices.append(["python.exe", "main.py|--" + mode])
        # Verify all original bytes after removing exactly the new choice at its prescribed position.
        head = b"@echo off\nsetlocal\n"
        addition = (f'if exist "%~dp0OctoBrowse-4.5.exe" (\n'
                    f'    start "" "%~dp0OctoBrowse-4.5.exe" --{mode}\n    exit /b\n)\n').encode("ascii")
        require(file.resolve(strict=True) == file, "Redirected launcher.")
        raw = previous_launcher(file, mode)
        require(raw.startswith(head + addition)
                and record["sha256_lf"] == evolution.digest(head + raw[len(head + addition):])
                and record["recorded"] == choices, "Changed Windows launcher or lost an older target.")
    workshop = data["workshop"]
    require(len(workshop) == 4 and {(r["python"], r["qt"]) for r in workshop} == timeline.PLATFORMS,
            "Incomplete workshop environments.")
    for run in workshop:
        records = run["cases"]
        require(set(records) == {"generate", "windows", "offscreen"}
                and all(r["exit"] == 0 and 0 < r["s"] < 190 for r in records.values()),
                "Missing or failed workshop command.")
        content = json.dumps(records["generate"]["files"], sort_keys=True).encode()
        require(hashlib.sha256(content).hexdigest() == WORKSHOP, "Changed workshop files.")
        for mode in ("windows", "offscreen"):
            require(records[mode]["checks"] == [
                "Restored 4, added 5, undid 5, restored 9 total. Reviewed 4 links, grouped 1 and traced 2 sources.",
                "Exact report match, one crossing, two gaps, draft retained and zero external requests.",
            ], "Unexpected workshop results.")


def windows(reports: dict, folder: Path | None = None) -> None:
    info = reports["windows"]["application_inputs"]
    trails.application(info, numbers=True)
    trails.packages(reports, folder, numbers=True)
    prior = timeline.read("windows")["application_inputs"]
    require(info["python_sources"] == prior["python_sources"] + 19 and info["assets"] == prior["assets"]
            and info["deferred_imports"] == prior["deferred_imports"], "Incorrect package inventory.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--artifacts", type=Path, help="Also validate the Windows files and byte-check the source ZIP.")
    args = cli.parse_args()
    audit.audit()
    matrix(read("validation"))
    offline(read("offline"))
    studies({name: read(name) for name in STUDIES})
    packages = {name: read(name) for name in WINDOWS}
    windows(packages, args.artifacts)
    print("Verified 4.3 compatibility, four environments, profile returns, studies and 4.4 Windows checks.")
    if args.artifacts:
        timeline.source(args.artifacts.resolve(strict=True), bundle="OctoBrowse-4.4",
                        windows_report=packages["windows"])
        print("Portable, installer, source, manifest and SHA256SUMS.txt agree.")
