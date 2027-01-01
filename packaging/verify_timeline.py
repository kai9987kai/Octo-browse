"""Verify the local 4.3 receipts without running any application, binary or previous checkout."""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "packaging"), str(ROOT)]

import build_source  # noqa: E402
import verify_preview as trails  # noqa: E402
from examples.check_timeline_compatibility import verify_runs  # noqa: E402
from research.cortex import audit, evolution  # noqa: E402
from research.cortex.audit import require  # noqa: E402

PROOF = ROOT / "docs/timeline"
WINDOWS = ("windows", "installer", "distribution", "paths", "fallback")
LABS = ("budget", "stream", "planner", "compatibility", "repeat", "offline")
BUNDLE = "OctoBrowse-4.3"
PLATFORMS = {
    ("3.10.22", "6.12.1"), ("3.12.10", "6.12.1"), ("3.13.14", "6.8.2"), ("3.13.14", "6.12.1"),
}
WIDTHS = [1320, 1080, 976, 975, 974, 836, 835, 834, 768, 541, 540, 539, 420, 390, 360, 320]


def read(name: str) -> dict:
    path = PROOF / f"{name}.json"
    require(path.is_file() and path.resolve(strict=True) == path and path.stat().st_size < 1 << 20,
            f"Missing, redirected or oversized report {name}.")
    return json.loads(path.read_bytes())


def commands() -> dict:
    old = trails.read("validation")["commands"]
    extra = {
        "transfer41.console": ["tests/upgrade_timeline_smoke.py", "<v4.1>", "--version", "4.1"],
        "transfer42.console": ["tests/upgrade_timeline_smoke.py", "<v4.2>"],
        "inputs42.console": ["-S", "-m", "research.cortex.evolution", "<v4.2>"],
        "public42.console": ["-m", "research.cortex.regression", "<v4.2>"],
        "budget.console": ["-I", "-S", "examples/check_transfer_budget.py", "--verify"],
        "planning.console": ["-I", "-S", "examples/check_workspace_plan.py", "--verify"],
        "streaming.console": ["-I", "-S", "tests/benchmark_timeline.py", "--verify"],
        "previous.console": ["-I", "-S", "packaging/verify_preview.py"],
        "guards.console": ["-I", "-S", "packaging/check_preview_controls.py"],
        "guide-old.offscreen": ["-I", "examples/check_trail_guide.py"],
        "guide-choices.offscreen": ["-I", "examples/check_transfer_guide.py"],
    }
    for name in ("timeline", "trail", "transfer"):
        key = "trails" if name == "trail" else name
        extra[f"guide-{key}.console"] = ["-I", "-S", f"examples/{name}_guide.py", "--check"]
    for mode in ("offscreen", "windows"):
        extra.update({
            "timeline." + mode: ["main.py", "--timeline-smoke"],
            "phrases." + mode: ["tests/live_timeline_smoke.py"],
            "gaps." + mode: ["tests/live_transfer_review.py"],
            "missing." + mode: ["tests/live_workspace_plan.py"],
            "guide-new." + mode: ["-I", "examples/check_timeline_guide.py"],
        })
    return old | extra


def check_run(run: dict, expected: dict, tests: int) -> None:
    cases = run["cases"]
    unit = cases["units.offscreen"]
    require(unit["tests"] == tests and unit["verdict"] == "OK", "Missing tests, failures or skips.")
    require(cases.keys() == expected.keys() and all(
        r["exit"] == 0 and 0 < r["seconds"] < 600 and math.isfinite(r["seconds"]) for r in cases.values()
    ), "Missing, invalid or failed command.")
    for area, floor in (("octobrowse", 90), ("octobrowse_ui", 80)):
        total = cases["coverage-" + area + ".console"]["total"].split()
        require(total[0] == "TOTAL" and floor <= int(total[-1].rstrip("%")) <= 100, "Coverage below the floor.")


def upgrade(items: list, previous: str, *, current: str = "4.3") -> None:
    require([r["phase"] for r in items] == ["seed", "send", "legacy-edit", "merge", "rollback", "return"]
            and [r["version"] for r in items] == [previous, current] * 3, "Incomplete upgrade sequence.")
    fields = ("preferences_sha256", "settings_sha256")
    require(len({r["preferences_sha256"] for r in items}) == 1
            and all(re.fullmatch("[0-9a-f]{64}", r[k]) for r in items for k in fields)
            and all(len({r["settings_sha256"] for r in chunk}) == 1 for chunk in (items[:3], items[3:])),
            "Profile data changed during a read-only step.")
    for index, row in enumerate(items):
        counts = (2, 1, 1) if index < 3 else (3, 2, 2)
        require((row["copies"], row["notes"], row["boards"]) == counts and row["current_version"] == 2,
                "Unexpected data after transfer.")
        if index % 2:
            require(row["changes"] == row["missing_tabs"] == 1
                    and row["saved_order"] == ([1, 2] if index == 1 else [1, 4, 2]), "Lost version order.")


def matrix(data: dict) -> None:
    inputs = evolution.timeline()
    require(data["version"] == inputs["version"] == "4.3" and data["base"] == evolution.RELEASE
            and inputs["prior_tests"] == 839 and inputs["added_tests"] == 86, "Wrong source lineage.")
    reference = data["reference"]
    require((reference["reference"], reference["current"], reference["legacy_tests"], reference["current_tests"],
             reference["modules"], reference["signatures"], reference["public_declarations"],
             reference["test_files_checked"]) == ("4.2", "4.3", 839, 925, 89, 1040, 1233, 106)
            and not any(reference[k] for k in ("lost_or_changed_tests", "changed_test_files",
                                               "changed_signatures", "changed_declarations")), "Regression recorded.")
    sizes = {"features": (97, 100), "menus": (96, 98), "commands": (87, 89), "shortcuts": (39, 39)}
    for key, expected in sizes.items():
        values = reference["inventory"][key]
        require((values["before"], values["after"]) == expected and not values["missing"]
                and len(values["added"]) == expected[1] - expected[0], f"Unexpected {key}.")
    check_run(data["baseline"], trails.read("validation")["commands"], 839)
    require(data["commands"] == commands() and len(data["commands"]) == 86, "Different checks.")
    attempts = data["earlier_runs"]
    require([(r["tests"], len(r["failures"])) for r in attempts] == [(921, 2), (923, 1)]
            and all(r["failed_commands"] == ["units.offscreen"] for r in attempts), "Missing earlier failures.")
    envs = data["environments"]
    require(len(envs) == 4 and {(r["python"], r["qt"]) for r in envs} == PLATFORMS, "Incomplete matrix.")
    for env in envs:
        check_run(env, data["commands"], 925)
        for version in ("4.1", "4.2"):
            upgrade(env["upgrade"][version], version)
        for mode in ("offscreen", "windows"):
            g = env["guide"][mode]
            require(g["widths"] == WIDTHS
                    and (g["checks"], g["keyboard_groups"], g["local_requests"], g["other_requests"])
                    == (208, 3, 1, 0), "Incomplete guide check or unexpected request.")


def offline(data: dict) -> None:
    """Cross-check the browser cleanup probes and source-only exercises."""
    scroll = data["workspace_retest"]
    require(scroll["first_zip"] == {
        "commands": 26, "passed": 25, "tests": 925, "failure": "missing.offscreen",
        "phase": "first scroll", "diagnostic_runs": 8, "diagnostic_failures": 1,
    } and scroll["previous_probe"] == "6aa99461181d85dacf6d63e622390bcbb13c5e6d616d4601cf2359bf1b6c7ba7"
            and scroll["current_probe"] == evolution.timeline()["new_test_files"]["tests/live_workspace_plan.py"],
            "Missing original workspace setup failure or incorrect test revision.")
    expected = {(py, qt, mode, i) for py, qt in PLATFORMS for mode in ("offscreen", "windows") for i in range(1, 4)}
    require(len(scroll["checks"]) == 24 and expected == {
        (r["python"], r["qt"], r["platform"], r["round"]) for r in scroll["checks"]
        if r["exit"] == 0 and r["chosen_loads"] == 2
    }, "Incomplete repeated workspace diagnostics.")
    disposable(data)
    previous_exercises(data)


def disposable(data: dict, *, numbers: bool = False, maps: bool = False) -> None:
    """Share the same shutdown, lock and replay requirements with the next preview."""
    modes = ("--smoke-test", "--workflow-smoke", "--demo-smoke", "--cortex-smoke", "--trails-smoke",
             "--temporary-smoke", "--timeline-smoke")
    if numbers or maps:
        modes += ("--numbers-smoke",)
    if maps:
        modes += ("--map-smoke",)
    sessions = data["sessions"]
    expected = {(mode, qt, i) for mode in modes for qt in ("offscreen", "windows") for i in range(1, 4)}
    runs = sessions["runs"]
    require(sessions["rounds"] == 3 and sessions["delay_ms"] == 350
            and len(runs) == len(expected) == (54 if maps else 48 if numbers else 42)
            and {(r["mode"], r["qt"], r["round"]) for r in runs} == expected, "Missing shutdown probe.")
    for row in runs:
        now = row["immediate"]
        require(row["exit"] == now["profiles"] == now["preferences"] == 0
                and 0 < row["seconds"] < 600 and now["scratch_files"] >= 0
                and row["delayed"] == {"profiles": 0, "preferences": 0, "scratch_files": 0},
                "Unexpected file or failed shutdown.")
    locks = data["locks"]
    require([r["hold_seconds"] for r in locks] == [.45, 2.1, None] and all(
        r["removed"] == (i < 2) and r["held_file_left"] == (i == 2) and r["unrelated_left"] == 0
        and r["clean_after_release"] and 0 < r["cleanup_seconds"] < 60 for i, r in enumerate(locks)
    ), "Incomplete lock cleanup.")
    replay = data["replay"]
    required = {"reproduce", "payload", "serving", "serving_checks", "check_reprints", "reprints", "check_two",
                "two_questions", "review_checks", "report", "lesson", "trails", "changes", "histories",
                "transfer_plans", "transfer_files", "audit_controls"}
    require(replay.keys() == required and all(r["exit"] == 0 and 0 < r["seconds"] <= 960 for r in replay.values())
            and replay["review_checks"]["matched_reference"] and replay["audit_controls"]["negative_controls"] == 40
            and replay["audit_controls"]["unchanged"] == 2, "Incomplete research replay.")


def previous_exercises(data: dict) -> None:
    reports = data["backups"]
    require(len(reports) == 4 and {(r["python"], r["qt"]) for r in reports} == PLATFORMS, "Missing comparison.")
    for run in reports:
        require(run["ordered"] == {
            "cases": 14641, "order_matters": 3834,
            "answers_sha256": "c03e9980087287158f8c5895e85736fa6c2522897ddd03224c1f0e8637f562b2",
        } and run["archives"] == {
            "combinations": 4, "protected": True, "preserved_inputs": 4, "missing": 2, "shared": 4,
        }, "Different backup results.")
    capacity = data["capacity"]
    require(len(capacity) == 4 and {(r["python"], r["qt"]) for r in capacity} == PLATFORMS
            and all(r["result"] == {
                "characters": 12000000, "citations": 250, "transitions": 249, "status_changes": 498,
                "limits": 251, "selected": 125, "selected_changes": 248, "matching_in_order": 125, "undos": 2,
            } for r in capacity), "Incomplete full-library exercise.")
    documents = data["documents"]
    require(len(documents) == 4 and {(r["python"], r["qt"]) for r in documents} == PLATFORMS,
            "Missing document verification.")
    for report in documents:
        for surface in ("windows", "offscreen"):
            for name, checks, groups in (("lesson", 208, 3), ("report", 64, 0), ("backups", 96, 1)):
                require(report[surface][name] == {
                    "widths": WIDTHS, "checks": checks, "keyboard_groups": groups,
                    "local_requests": 1, "other_requests": 0,
                }, "Incomplete local document check or unexpected request.")


def studies(data: dict) -> None:
    offline(data["offline"])
    budget = data["budget"]
    totals = budget["totals"]
    require((budget["seed"], budget["panels"], budget["initial_selections"], totals["decisions"])
            == (4307, 33, 8256, 41216)
            and budget["decisions_sha256"] == "af596aa53c9234ba1ed70742ff88182af9fc6f03dbd428ed20044dc6aba2c817"
            and [v[0] for v in budget["tram"]["match_quotes"]["curve"]] == [0, 2, 4, 5, 6],
            "Different transfer study.")
    for control, wins, gain in (("greedy", 3037, 4148), ("latest", 15966, 39490)):
        require(totals[control + "_win"] == wins and totals[control + "_loss"] == 0
                and totals[control + "_tie"] == 41216 - wins and totals[control + "_net_changes"] == gain,
                "Incorrect transfer comparison.")
    plan = data["planner"]["results"]
    counts, timing = plan["oracle"], data["planner"]["plan_and_choose"]
    require(plan["seed"] == 4319 and plan["full_size_cases"] == 506
            and plan["decisions_sha256"] == "1c60207bf18d6163302b834df00cefc94d86c4db728cc12cc2c01beb84178805"
            and counts["cases"] == 14580 and counts["alongside"] == 87480
            and counts["alongside"] - counts["missing"] == counts["avoided"] == 18798
            and 0 < timing["median_ms"] <= timing["p95_ms"] <= timing["max_ms"] and timing["p95_ms"] < 100,
            "Incorrect workspace comparison.")
    for control, wins in (("singles", 948), ("first", 3438)):
        require(counts[control + "_win"] == wins and counts[control + "_loss"] == 0
                and counts[control + "_tie"] == 14580 - wins, "Workspace control changed.")
    panels = data["stream"]["sizes"]
    require([(p["copies"], p["characters"]) for p in panels] == [(12, 24000), (100, 12000000)]
            and panels[1]["median_relative_peak_saved"] >= .50, "Missing size or allocation target.")
    for panel in panels:
        rows = panel["pairs"]
        require([r["first"] for r in rows] == ["snapshot", "stream"] * 2, "Timing order changed.")
        for field, key in (("peak_python_bytes", "peak"), ("ns", "time")):
            require(all(0 < r[m][field] < 10**12 for r in rows for m in ("stream", "snapshot")), "Invalid reading.")
            value = statistics.median(1 - r["stream"][field] / r["snapshot"][field] for r in rows)
            require(round(value, 6) == panel[f"median_relative_{key}_saved"], "Wrong paired median.")
    verify_runs(data["compatibility"], data["repeat"])


def source(folder: Path, *, bundle: str = BUNDLE, windows_report: dict | None = None) -> None:
    """Compare a trusted checkout or clean extracted source with all three local artifacts."""
    if (ROOT / ".git").exists():
        files = build_source.collect(ROOT, preview=True)
    else:
        names = {p.name for p in ROOT.glob("*.md")} | build_source.ROOT_FILES
        for section in (*build_source.EXTENSIONS, "research", "native"):
            names.update(p.relative_to(ROOT).as_posix() for p in (ROOT / section).rglob("*")
                         if p.is_file() and "__pycache__" not in p.parts)
        files = {name: build_source.validate_path(ROOT, name) for name in names}
    if windows_report is None:
        windows_report = read("windows")
    archive = folder / (bundle + "-source.zip")
    require(archive.resolve(strict=True) == archive and archive.stat().st_size <= 32 << 20, "Unexpected ZIP.")
    manifest = folder / (bundle + "-build-manifest.json")
    require(manifest.resolve(strict=True) == manifest and manifest.stat().st_size < 1 << 20
            and json.loads(manifest.read_text("utf-8-sig")) == windows_report, "Wrong build manifest.")
    digest = build_source.verify(files, archive, manifest)
    lines = (folder / "SHA256SUMS.txt").read_text("ascii").splitlines()
    expected = {f"{digest}  {archive.name}"}
    for entry in windows_report["artifacts"]:
        expected.add(f"{entry['sha256'].upper()}  {entry['file']}")
    require(len(lines) == 3 and set(lines) == expected, "Unexpected checksum file.")


def windows(reports: dict, folder: Path | None = None) -> None:
    info = reports["windows"]["application_inputs"]
    trails.application(info, timeline=True)
    trails.packages(reports, folder, timeline=True)
    prior = trails.read("windows")["application_inputs"]
    require(info["python_sources"] == prior["python_sources"] + 16 and info["assets"] == prior["assets"]
            and info["deferred_imports"] == prior["deferred_imports"], "Incorrect package inventory.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, help="Also hash the EXEs and verify the source ZIP and checksums.")
    args = parser.parse_args()
    audit.audit()
    matrix(read("validation"))
    studies({key: read(key) for key in LABS})
    windows({key: read(key) for key in WINDOWS}, args.artifacts)
    print("Checked 4.3 source history, four environments, paired measurements and Windows reports.")
    if args.artifacts:
        source(args.artifacts.resolve(strict=True))
        print("The portable, installer, source ZIP, manifest and checksums agree.")
