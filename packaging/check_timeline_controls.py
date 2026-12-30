"""Corrupt in-memory copies of the 4.3 evidence and require rejection. No files are written."""

from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import verify_timeline as verify  # noqa: E402


def validate(group: str, reports: dict) -> None:
    if group == "validation":
        verify.matrix(reports[group])
    elif group in verify.WINDOWS:
        verify.windows(reports)
    else:
        verify.studies(reports)


def main() -> None:
    reports = {key: verify.read(key) for key in ("validation", *verify.WINDOWS, *verify.LABS)}
    for key in ("validation", "windows", "planner"):
        validate(key, reports)
    changes = [
        ("validation", ("reference", "changed_declarations"), ["missing"]),
        ("validation", ("reference", "inventory", "shortcuts", "missing"), ["Ctrl+K"]),
        ("validation", ("commands", "missing.windows"), []),
        ("validation", ("baseline", "cases", "units.offscreen", "tests"), 838),
        ("validation", ("earlier_runs", 0, "failures"), []),
        ("validation", ("environments", 0, "cases", "units.offscreen", "tests"), 839),
        ("validation", ("environments", 1, "cases", "gaps.windows", "exit"), 1),
        ("validation", ("environments", 2, "guide", "offscreen", "other_requests"), 1),
        ("validation", ("environments", 3, "upgrade", "4.2", -1, "saved_order"), [1, 2, 4]),
        ("validation", ("environments", 0, "upgrade", "4.1", 2, "preferences_sha256"), "0" * 64),
        ("validation", ("environments", 1, "upgrade", "4.2", 4, "notes"), 1),
        ("budget", ("totals", "decisions"), 41215),
        ("budget", ("totals", "greedy_loss"), 1),
        ("budget", ("tram", "match_quotes", "curve", 2, 0), 6),
        ("planner", ("results", "oracle", "avoided"), 0),
        ("planner", ("plan_and_choose", "p95_ms"), 100),
        ("stream", ("sizes", 0, "median_relative_time_saved"), 1),
        ("stream", ("sizes", 1, "pairs", 0, "stream", "peak_python_bytes"), 0),
        ("compatibility", ("pairs", "dashboard", 2, "4.2", "had_bytecode"), False),
        ("compatibility", ("pairs", "library", 0, "4.3", "result_sha256"), "0" * 64),
        ("compatibility", ("pairs", "backup", -1, "4.3", "capacity", "remaining_after_undo"), 1),
        ("repeat", ("sqlite",), "changed"),
        ("repeat", ("pairs", "library", 1, "4.3", "counts", "like/unicode/common"), [50]),
        ("repeat", ("pairs", "backup", -1, "4.2", "capacity", "sha256"), "0" * 64),
        ("offline", ("sessions", "runs", 0, "round"), 2),
        ("offline", ("sessions", "runs", 1, "immediate", "preferences"), 1),
        ("offline", ("sessions", "runs", -1, "delayed", "scratch_files"), 1),
        ("offline", ("locks", -1, "unrelated_left"), 1),
        ("offline", ("replay", "review_checks", "matched_reference"), False),
        ("offline", ("replay", "audit_controls", "negative_controls"), 39),
        ("offline", ("backups", 0, "ordered", "cases"), 14640),
        ("offline", ("backups", -1, "archives", "preserved_inputs"), 3),
        ("offline", ("capacity", 1, "result", "matching_in_order"), 124),
        ("offline", ("capacity", 3, "result", "citations"), 249),
        ("offline", ("workspace_retest", "first_zip", "passed"), 26),
        ("offline", ("workspace_retest", "checks", -1, "chosen_loads"), 3),
        ("offline", ("documents", 0, "windows", "backups", "other_requests"), 1),
        ("offline", ("documents", -1, "offscreen", "report", "widths", -1), 321),
        ("windows", ("validation", "isolated_timeline_both_formats"), "skipped"),
        ("windows", ("artifacts", 1, "sha256"), "0" * 64),
        ("windows", ("application_inputs", "application_input_sha256", "octobrowse/phrase_match.py"), "0" * 64),
        ("windows", ("application_inputs", "deferred_imports"), []),
        ("installer", ("matching_names_and_sha256",), 2659),
        ("installer", ("checks", -1, "exit_code"), 1),
        ("distribution", ("diagnostics", "passed_launches", "--timeline-smoke"), 1),
        ("distribution", ("before", "tree_sha256"), "0" * 64),
        ("paths", ("checks", -1, "profile_or_preferences_left"), True),
        ("fallback", ("checks", -1, "require_native"), False),
    ]
    for key, route, value in changes:
        altered = reports | {key: deepcopy(reports[key])}
        target = altered[key]
        for part in route[:-1]:
            target = target[part]
        if target[route[-1]] == value:
            raise ValueError(f"Control would leave {key} {route} unchanged.")
        target[route[-1]] = value
        try:
            validate(key, altered)
        except ValueError:
            continue
        raise ValueError(f"Accepted damaged data in {key} {route}.")
    print(f"Accepted all three original groups. Rejected all {len(changes)} damaged copies.")


if __name__ == "__main__":
    main()
