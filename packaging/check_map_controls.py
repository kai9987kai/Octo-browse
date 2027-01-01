"""Challenge the 4.5 checks using in-memory copies only. Never modify a recorded result."""

from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import verify_maps as verify  # noqa: E402
from examples import pause_report  # noqa: E402
from examples.check_landings import compute  # noqa: E402

WINDOWS = verify.timeline.WINDOWS


def validate(key: str, data: dict) -> None:
    if key == "validation":
        verify.matrix(data[key])
    elif key == "offline":
        verify.offline(data[key])
    elif key == "field-guide":
        verify.field_guide(data[key])
    elif key == "stops":
        verify.exercise(data[key])
    elif key == "handoffs":
        verify.handoffs(data[key])
    elif key == "iterations":
        verify.development(data[key])
    elif key in ("renderer-312-windows", "renderer-final-312-windows"):
        compute(data[key])
    elif key == "pauses-windows":
        pause_report.check(data[key])
    elif key in WINDOWS:
        verify.windows(data)
    else:
        verify.studies(data)


def challenge(data: dict, key: str, route: tuple, value: object) -> None:
    trial = data | {key: deepcopy(data[key])}
    item = trial[key]
    for field in route[:-1]:
        item = item[field]
    if item[route[-1]] == value:
        raise ValueError(f"Ineffective control for {key} {route}.")
    item[route[-1]] = value
    try:
        validate(key, trial)
    except (ValueError, AssertionError):
        return
    raise ValueError(f"Accepted a changed {key} {route}.")


def checks(data: dict) -> list:
    env = ("environments", 0)
    zero = "0" * 64
    return [
        ("validation", ("route_edits", "inputs"), zero),
        ("validation", ("route_edits", "after_adjustment"), 0),
        ("validation", ("settings_writes", 0, "focused_settings", "exit"), 1),
        ("validation", ("settings_writes", 1, "4.4", "brief", "saved"), True),
        ("validation", ("settings_writes", 2, "checkpoint", "lasting", "staged"), False),
        ("validation", ("settings_writes", 3, "4.5", "brief", "codes"), [0]),
        ("validation", ("settings_writes", 0, "4.5", "lasting", "sha256"), zero),
        ("validation", ("settings_writes", 1, "4.5", "lasting", "staged"), True),
        ("validation", ("settings_writes", 2, "4.5", "collision", "unrelated_preserved"), False),
        ("validation", ("settings_writes", 3, "4.5", "open", "ms"), float("nan")),
        ("validation", ("tree",), "1" * 40),
        ("validation", ("source_sha256",), zero),
        ("validation", ("commands", "queue45.offscreen"), []),
        ("validation", ("reference", "changed_test_files"), ["edited"]),
        ("validation", ("reference", "changed_signatures"), ["edited"]),
        ("validation", ("reference", "inventory", "shortcuts", "missing"), ["Ctrl+F"]),
        ("validation", ("baseline", "cases", "units.offscreen", "tests"), 1014),
        ("validation", ("baseline", "legacy_profiles", "3.7", "unchanged_legacy_settings_fields"), 27),
        ("validation", env + ("legacy_profiles", "3.9", "preserved_saved_versions"), 2),
        ("validation", env + ("profile_40", "roundtrip", 3, "restore_undo"), False),
        ("validation", env + ("profile_40", "to_40", "identity_after_export_import_and_reopen", "notes"), 2),
        ("validation", ("earlier_runs", 0, "failures"), {}),
        ("validation", ("qt_scale", "failed_geometry"), []),
        ("validation", ("qt_scale", "probes", "rounded", "exit"), 0),
        ("validation", ("qt_scale", "probes", "physical", "samples", 0, 1, "map_h"), 685),
        ("validation", ("qt_scale", "probes", "desktop", "samples"), []),
        ("validation", ("qt_scale", "exact"), "0.666667"),
        ("validation", ("qt_scale", "probes", "exact_zoom", "samples", 1, 0, "zoom"), 1),
        ("validation", ("earlier_runs", 4, "cases", "lesson45.windows", "exit"), 0),
        ("validation", env + ("cases", "units.offscreen", "verdict"), "OK (skipped=1)"),
        ("validation", env + ("cases", "units.offscreen", "tests"), 1015),
        ("validation", env + ("cases", "plan45.windows", "exit"), 1),
        ("validation", env + ("cases", "landings45.offscreen", "seconds"), 601),
        ("validation", env + ("cases", "coverage-octobrowse.console", "total"), "TOTAL 1 1 0%"),
        ("validation", env + ("upgrade", "4.1", 2, "settings_sha256"), zero),
        ("validation", env + ("upgrade", "4.2", 5, "saved_order"), [1, 2, 4]),
        ("validation", env + ("upgrade", "4.3", 3, "round_trip", "trip.octopagesx"), zero),
        ("validation", env + ("upgrade", "4.4", 1, "maps", "guide.octopages"), zero),
        ("validation", env + ("upgrade", "4.4", 5, "maps", "order.html"), zero),
        ("validation", env + ("plot", "windows", "plotted_values"), 431),
        ("validation", env + ("guide", "windows", 0, "keyboard_groups"), 0),
        ("validation", env + ("guide", "offscreen", 1, "other_requests"), 1),
        ("validation", env + ("ridge", "offscreen", "draft_preserved"), False),
        ("validation", env + ("ridge", "windows", "undone"), 0),
        ("validation", env + ("workshop", "windows", "other_requests"), 1),
        ("validation", env + ("queue", "offscreen", "moves", 0, "arrived"), False),
        ("validation", env + ("limits", "windows", "revisions", "rows"), 19999),
        ("validation", env + ("limits", "offscreen", "revisions", "ticks"), 0),
        ("validation", env + ("limits", "offscreen", "filter_ms", -1), float("nan")),
        ("validation", env + ("renderers", "windows", "external_requests"), 1),
        ("iterations", ("failed",), 0),
        ("iterations", ("series", "queuebefore4", "windows", "exit"), 0),
        ("handoffs", ("late_signal", "signal_ms"), 0),
        ("handoffs", ("windows", "before", "handoff", "after_switch"), 0),
        ("handoffs", ("offscreen", "after", "handoff", "after_switch"), 0),
        ("handoffs", ("windows", "repeats", 0, "handoff", "after_scroll"), 0),
        ("handoffs", ("windows", "repeats", 1, "moves", -1, "arrived"), False),
        ("offline", ("sessions", "runs", -1, "delayed", "scratch_files"), 1),
        ("offline", ("sessions", "runs", 0, "immediate", "preferences"), 1),
        ("offline", ("locks", -1, "clean_after_release"), False),
        ("offline", ("launchers", "try_trails.cmd", "recorded", 2), []),
        ("offline", ("launchers", "try_map.cmd", "recorded", 0, 1), "--temporary"),
        ("offline", ("launchers", "try_map.cmd", "sha256_lf"), zero),
        ("offline", ("replay", "audit_controls", "negative_controls"), 39),
        ("offline", ("legacy_comparison", "groups", "versioned_wrapper"), []),
        ("offline", ("ci_exit_controls", "simulated", 4, "visited"), [1]),
        ("offline", ("ci_exit_controls", "simulated", 15, "exit"), 0),
        ("offline", ("ci_exit_controls", "workflow_lf_sha256"), zero),
        ("offline", ("documentation", "python_example", "exit"), 1),
        ("offline", ("documentation", "python_example", "program_sha256"), zero),
        ("field-guide", ("pages_lf_sha256", "TRAM"), zero),
        ("field-guide", ("pages_lf_sha256", "portable"), zero),
        ("field-guide", ("runs", -1, "results", "other_requests"), 1),
        ("field-guide", ("runs", 0, "results", "returns"), 12),
        ("field-guide", ("runs", 1, "results", "prints"), 3),
        ("field-guide", ("runs", 2, "results", "groups"), [13, 6, 5, 2]),
        ("stops", ("inputs_lf_sha256", "docs/maps/STOPS.html"), zero),
        ("stops", ("runs",), data["stops"]["runs"][:-1]),
        ("stops", ("runs", 0, "results", "keyboard"), 0),
        ("stops", ("runs", 1, "results", "shortest"), 8),
        ("stops", ("runs", -1, "results", "toggles"), 18),
        ("stops", ("runs", -1, "results", "other_requests"), 1),
        ("offline", ("delayed_scroll", "windows", "before", "moves", 1, "arrived"), True),
        ("offline", ("delayed_scroll", "offscreen", "after", "moves", 3, "row"), 4),
        ("alignment", ("targets", "unrelated_declined"), False),
        ("alignment", ("changed_unseen", "two_points", "n"), 2489),
        ("alignment", ("families", "reordered", "counts", "mispaired"), 1),
        ("alignment", ("families", "reordered", "unseen", "matched", "css_pixels", "p95"), -1),
        ("reflow", ("families", "homonym", "counts", "wrong_anchor"), 0),
        ("reflow", ("families", "swapped", "counts", "paused"), 0),
        ("reflow", ("automatic", "allowed", "matched", "n"), 13762),
        ("reflow", ("paired", "proportional", "negative"), 0),
        ("reflow", ("paired", "two_points", "ci95"), [4, 1]),
        ("revisions", ("all_checks_matched",), False),
        ("revisions", ("cases",), {}),
        ("context", ("observations", "exact_locations"), 20459),
        ("choices", ("swaps",), 2**31),
        ("choices", ("mismatches",), 1),
        ("choices", ("lengths", -1, "other_ties"), -1),
        ("validation", ("checkpoint", 0, "cases", "units.offscreen", "tests"), 1136),
        ("validation", ("checkpoint", 0, "cases", "landings45.windows", "exit"), 1),
        ("validation", ("commands", "repeat-reading_routes.console"), []),
        ("validation", ("commands", "routes45.offscreen"), []),
        ("validation", ("environments", 1, "cases", "routes45.windows", "exit"), 1),
        ("routes", ("plan_lf_sha256",), zero),
        ("routes", ("total", "minimum_visits"), 851112),
        ("routes", ("total", "no_single_swap"), 1),
        ("routes", ("panels", 0, "requests"), 92),
        ("routes", ("panels", 3, "extra"), 0),
        ("routes", ("large", "plans"), 2 ** 64),
        ("routes", ("coordinated", "examples", "v2+v5", "stops"), [1, 2, 5, 6]),
        ("routes", ("coordinated", "examples", "v2", "through", 3), 0),
        ("routes", ("coordinated", "totals", "no_single_swap"), 0),
        ("routes", ("mismatches",), 1),
        ("route-costs", ("inputs_lf_sha256", "reading_plan.py"), zero),
        ("route-costs", ("cases", "requested", "solutions"), 0),
        ("route-costs", ("cases", "multiple", "samples_ns", 7), -1),
        ("route-costs", ("cases", "all_dates", "median_ms"), 0),
        ("route-costs", ("cases", "endpoints", "p95_ms"), 0),
        ("route-costs", ("cases", "alternating", "peak_python_bytes"), 0),
        ("reading", ("panels", -1, "reads"), 0),
        ("reading", ("panels", 0, "full"), 187),
        ("reading", ("total", "solutions"), 1),
        ("resources", ("saved", "repeated", "occurrences"), 79999),
        ("resources", ("saved", "distinct", "scan", "median_ms"), 0),
        ("resources-repeat", ("saved", "repeated", "context", "wall_ms", 0), float("inf")),
        ("resources-repeat", ("maps", 0, "project_1000", "peak_python_bytes"), -1),
        ("drawing", ("cached", "windows", "warm_median_ms"), -1),
        ("compatibility", ("pairs", "library", 0, "4.5", "result_sha256"), zero),
        ("compatibility", ("pairs", "dashboard", 0, "4.5", "had_bytecode"), True),
        ("repeat", ("pairs", "backup", 0, "4.5", "capacity", "remaining_after_undo"), 1),
        ("repeat", ("pairs", "backup", 0, "4.4", "capacity", "protected_equals_plain"), False),
        ("timing", ("inputs", "C"), data["timing"]["inputs"]["B"]),
        ("timing", ("rounds", "dashboard", 1, "order"), "AAA"),
        ("timing", ("medians",), {}),
        ("windows", ("validation", "isolated_map_both_formats"), "skipped"),
        ("windows", ("application_inputs", "application_input_sha256", "octobrowse/landmarks.py"), zero),
        ("windows", ("signed",), True),
        ("installer", ("matching_names_and_sha256",), 2659),
        ("installer", ("checks", -1, "exit_code"), 1),
        ("paths", ("checks", -1, "profile_or_preferences_left"), True),
        ("distribution", ("diagnostics", "passed_launches", "--map-smoke"), 1),
        ("distribution", ("removed",), ["module"]),
        ("fallback", ("checks", -1, "require_native"), False),
    ]


def movement_checks(data: dict) -> list:
    controls = []
    for name in ("renderer-312-windows", "renderer-final-312-windows", "pauses-windows"):
        rows = data[name]["readings"]
        controls.extend([
            (name, ("unrelated_declined",), False),
            (name, ("external_requests",), 1),
            (name, ("readings",), rows[:-1]),
            (name, ("readings", -1), rows[0]),
            (name, ("readings", 1, "target", "h"), rows[1]["target"]["h"] + 1),
            (name, ("readings", 2, "source", "element"), float("nan")),
        ])
    name = "pauses-windows"
    rows = data[name]["readings"]
    held = next(i for i, r in enumerate(rows) if r["paused"])
    controls.extend([
        (name, ("readings", 0, "before"), rows[0]["target"]["y"]),
        (name, ("readings", 0, "observed_ms"), 192),
        (name, ("readings", 1, "paused"), True),
        (name, ("readings", held, "paused"), False),
        (name, ("readings", held, "before"), rows[held]["target"]["y"] + 2),
    ])
    return controls


def main() -> None:
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    groups = ("validation", "offline", "iterations", "handoffs", "stops", "field-guide",
              "renderer-312-windows", "renderer-final-312-windows", "pauses-windows")
    reports = {n: verify.read(n) for n in (*groups, *WINDOWS, *verify.STUDIES)}
    for group in (*groups, "windows", "studies"):
        validate(group, reports)
    controls = checks(reports) + movement_checks(reports)
    for check in controls:
        challenge(reports, *check)
    print(f"Accepted {len(groups) + 2} original groups. Rejected all {len(controls)} altered copies.")


if __name__ == "__main__":
    main()
