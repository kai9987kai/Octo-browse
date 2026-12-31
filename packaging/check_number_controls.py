"""Reject missing evidence or changed results. Corrupt in-memory copies only."""

from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import verify_numbers as verify  # noqa: E402


def validate(name: str, data: dict) -> None:
    if name == "validation":
        verify.matrix(data[name])
    elif name == "offline":
        verify.offline(data[name])
    elif name in verify.WINDOWS:
        verify.windows(data)
    else:
        verify.studies(data)


def main() -> None:
    reports = {name: verify.read(name) for name in ("validation", "offline", *verify.WINDOWS, *verify.STUDIES)}
    verify.offline(reports["offline"])
    for key in ("validation", "windows", "comparisons"):
        validate(key, reports)
    env = ("environments", 0)
    checks = [
        ("validation", ("tree",), "0" * 40),
        ("validation", ("reference", "test_files_checked"), 121),
        ("validation", ("reference", "changed_signatures"), ["changed"]),
        ("validation", ("reference", "inventory", "shortcuts", "missing"), ["Ctrl+F"]),
        ("validation", ("commands", "numbers.windows"), []),
        ("validation", ("baseline", "cases", "units.offscreen", "tests"), 924),
        ("validation", ("baseline", "legacy_profiles", "3.7", "history_visits"), 1),
        ("validation", env + ("legacy_profiles", "3.9", "preserved_saved_versions"), 2),
        ("validation", env + ("profile_40", "roundtrip", 2, "sidecar"), False),
        ("validation", env + ("profile_40", "roundtrip", 4, "workspace_split", "share"), 500),
        ("validation", env + ("profile_40", "to_40", "identity_after_export_import_and_reopen", "notes"), 3),
        ("validation", env + ("graphics_context_diagnostics", 0), "ui.windows"),
        ("validation", ("earlier_runs", 1, "failed_commands"), []),
        ("validation", ("development_runs", 0, "cases", "ui.windows", "exit"), 0),
        ("validation", ("development_runs", 1, "failed_commands"), []),
        ("validation", env + ("backup_pairs", "preserved"), 3),
        ("validation", env + ("guide", "windows", 2, "keyboard_groups"), 0),
        ("validation", env + ("cases", "units.offscreen", "verdict"), "OK (skipped=1)"),
        ("validation", env + ("cases", "basket.offscreen", "exit"), 1),
        ("validation", env + ("cases", "crossing.windows", "seconds"), -1),
        ("validation", env + ("upgrade", "4.3", 1, "round_trip", "trip.octopagesx"), "0" * 64),
        ("validation", env + ("upgrade", "4.1", 4, "settings_sha256"), "0" * 64),
        ("validation", env + ("upgrade", "4.2", 5, "saved_order"), [1, 2, 4]),
        ("validation", env + ("guide", "windows", 0, "other_requests"), 1),
        ("validation", env + ("guide", "offscreen", 1, "painted"), []),
        ("validation", ("environments", 2, "guide", "windows", 1, "pdf"), False),
        ("offline", ("sessions", "runs", -1, "delayed", "profiles"), 1),
        ("offline", ("sessions", "runs", 0, "immediate", "preferences"), 1),
        ("offline", ("earlier_sessions", "first", "runs", 0, "delayed", "scratch_files"), 1),
        ("offline", ("earlier_sessions", "rechecked", "remaining", "scratch_files"), 1),
        ("offline", ("timing_diagnostic", "measurements"), 1),
        ("offline", ("locks", 2, "clean_after_release"), False),
        ("offline", ("launchers", "try_boards.cmd", "recorded", 3), []),
        ("offline", ("launchers", "try_numbers.cmd", "sha256_lf"), "0" * 64),
        ("offline", ("replay", "audit_controls", "negative_controls"), 39),
        ("offline", ("legacy_comparison", "groups", "byte_identical"), []),
        ("offline", ("paired_rechecks", -1, "first"), "4.3"),
        ("offline", ("paired_rechecks", 0, "4.4", "exit"), 1),
        ("offline", ("workspace_plan_repeat", "pairs", 0, "4.3", "median_ms"), -1),
        ("offline", ("workspace_plan_repeat", "medians", "p95_ms", "paired_change_percent"), 0),
        ("offline", ("workspace_plan_repeat", "decisions", "full_size_cases"), 505),
        ("offline", ("workspace_plan_repeat", "matched_inputs", "octobrowse/workspace_plan.py"), "0" * 64),
        ("offline", ("field_reference", "report", "times_declined"), 8559),
        ("offline", ("field_reference", "results", "py310"), []),
        ("offline", ("ci_exit_controls", "simulated", 1, "exit"), 0),
        ("offline", ("ci_exit_controls", "simulated", 2, "visited"), [1, 2, 3]),
        ("offline", ("ci_exit_controls", "commands", 0), "echo placeholder"),
        ("offline", ("timing_controls", "inputs", "C"), "0" * 64),
        ("offline", ("timing_controls", "rounds", "dashboard", 1, "A", "had_bytecode"), False),
        ("offline", ("timing_controls", "rounds", "dashboard", 3, "order"), "CBA"),
        ("offline", ("timing_controls", "rounds", "backup", 0, "C", "capacity", "copies"), 249),
        ("offline", ("timing_controls", "medians", "total_ms", "control_gap_percent"), -1),
        ("offline", ("workshop", 1, "cases", "offscreen", "checks"), []),
        ("offline", ("workshop", 2, "cases", "windows", "exit"), 1),
        ("offline", ("workshop", 3, "cases", "generate", "files", "05-Crossing-time.html"), "0" * 64),
        ("comparisons", ("checks", "exact_citations"), 23399),
        ("between", ("histories", "Reordered copies"), 0),
        ("between", ("decisions", "counts", "returns"), 0),
        ("between", ("decisions", "complete_chains", "steps", "false_positive"), 1),
        ("comparisons", ("safety", "unsafe"), [1]),
        ("comparisons", ("decisions", "mixed_units", "number_trails", "withheld"), 1),
        ("comparisons", ("index", "mixed", "bodies", "index"), 181),
        ("links", ("navigation", "stale_rejected"), 380),
        ("links", ("tags", "arms", "reviewed", "ineligible_rewritten"), 1),
        ("links", ("tags", "arms", "reviewed", "retained_lost"), 1),
        ("scope", ("dense", "retained"), 13),
        ("scope", ("sparse", "bodies_unpacked", "stream"), 250),
        ("scope", ("whole", "pairs", 2, "snapshot", "ns"), 0),
        ("scope-repeat", ("whole", "median_relative_time_saved"), 1),
        ("scope-repeat", ("sparse", "pairs", 0, "first"), "stream"),
        ("compatibility", ("pairs", "library", 0, "4.4", "result_sha256"), "0" * 64),
        ("compatibility", ("pairs", "dashboard", 0, "4.4", "had_bytecode"), True),
        ("repeat", ("pairs", "backup", 0, "4.4", "capacity", "remaining_after_undo"), 1),
        ("repeat", ("pairs", "backup", 0, "4.3", "capacity", "protected_equals_plain"), False),
        ("windows", ("validation", "isolated_numbers_both_formats"), "skipped"),
        ("windows", ("application_inputs", "application_input_sha256", "octobrowse/measurements.py"), "0" * 64),
        ("windows", ("signed",), True),
        ("installer", ("matching_names_and_sha256",), 2659),
        ("installer", ("checks", -1, "exit_code"), 1),
        ("paths", ("checks", -1, "profile_or_preferences_left"), True),
        ("distribution", ("diagnostics", "passed_launches", "--numbers-smoke"), 1),
        ("distribution", ("removed",), ["module"]),
        ("fallback", ("checks", -1, "require_native"), False),
    ]
    for name, route, changed in checks:
        test = reports | {name: deepcopy(reports[name])}
        item = test[name]
        for step in route[:-1]:
            item = item[step]
        if item[route[-1]] == changed:
            raise ValueError(f"Ineffective control for {name} {route}.")
        item[route[-1]] = changed
        try:
            validate(name, test)
        except ValueError:
            continue
        raise ValueError(f"Accepted damaged data in {name} {route}.")
    print(f"Accepted four original groups. Rejected all {len(checks)} altered copies.")


if __name__ == "__main__":
    main()
