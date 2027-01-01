"""Prove the 4.6 evidence checks reject individually corrupted copies without touching the records."""

from __future__ import annotations

import sys
from copy import deepcopy
from itertools import permutations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_tables as v  # noqa: E402
from examples import report_forms, report_pairs  # noqa: E402
from octobrowse.tables import Table  # noqa: E402


def field_orders() -> int:
    """Exercise all 720 layouts, using the known physical order to check every source cell."""
    titles = ["Pier", "Shift", "Bag", "Mass", "Journey", "Remark"]
    april = ["North", "Dusk", "Blue", "800 g", "30 min", "Sealed"]
    may = ["North", "Dusk", "Blue", "0.95 kg", "35 min", "Sealed"]
    other = ["North", "Dawn", "Blue", "1 kg", "30 min", "Sealed"]
    third = ["South", "Dusk", "Blue", "750 g", "30 min", "Sealed"]
    left = report_forms.Source("1", Table.flat([titles, april, other, third]), (0, 1, 2, 3))
    renamed = [*titles[:3], "Weight", *titles[4:]]
    positions = tuple(permutations(range(3)))
    count = 0
    for i, cols in enumerate(permutations(range(6))):
        rows = positions[i % len(positions)]
        body = (may, other, third)
        original = [renamed, *(body[index] for index in rows)]
        table = Table.flat([[row[j] for j in cols] for row in original])
        right = report_forms.Source("2", table, tuple(cols.index(j) for j in range(4)))
        pair = ((0, 0), (1, rows.index(0)))
        fields = report_pairs.compare((left, right), pair, rates=False)
        assert len(fields) == 6 and [r.delta for r in fields if r.attention] == ["+150 g", "+5 min"]
        for j, item in enumerate(fields):
            assert (item.a, item.b) == (april[j], may[j])
            assert item.address_a == f"row 2, cell {j + 1}"
            assert item.address_b == f"row {rows.index(0) + 2}, cell {cols.index(j) + 1}"
        count += 1
    return count


def challenge(check, original: dict, changes: list[tuple]) -> int:
    """A valid control must pass. Only an intentional rejection counts as a negative result."""
    check(original)
    for *path, value in changes:
        candidate = deepcopy(original)
        node = candidate
        for key in path[:-1]:
            node = node[key]
        key = path[-1]
        if node[key] == value:
            raise ValueError(f"The control would be unchanged at {path}.")
        node[key] = value
        try:
            check(candidate)
        except ValueError:
            continue
        raise AssertionError(f"Accepted a changed result at {path}.")
    return len(changes)


def controls() -> int:
    n = challenge(v.launchers, v.read("launchers"), [
        ("try_tables.cmd", "recorded", 1, 1, "main.py|--temporary"),
        ("try_tables.cmd", "sha256_lf", "0" * 64),
        ("try_map.cmd", "recorded", 0, 1, "--table-demo"),
        ("try_trails.cmd", "recorded", 0, 0, "OctoBrowse-4.6.exe"),
    ])
    n += challenge(v.ci, v.read("ci"), [
        ("workflow_lf_sha256", "1" * 64), ("commands", 0, "python main.py"),
        ("simulated", 0, "visited", [1]), ("simulated", 1, "visited", [1, 2]),
        ("simulated", 2, "exit", 0), ("simulated", 6, "version", "5.1"),
    ])
    n += challenge(v.check_table_idle.verify, v.read("idle"), [
        ("added_modules", []), ("attempts", 1, "H", "added_imports", ["octobrowse.tables"]),
        ("attempts", 0, "B", "imported", 0), ("attempts", 4, "H", "visible", False),
        ("attempts", 2, "A", "version", "4.6"), ("attempts", 5, "B", "exit", 1),
        ("attempts", 2, "B", "seconds", float("nan")), ("attempts", 3, "A", "working", 0),
        ("bytes", "private", "median_control_difference", -1), ("bytes", "working", "medians", "H", 50),
    ])
    n += challenge(lambda control: v.idle(v.read("idle"), control), v.read("idle-repeat"), [
        ("attempts", v.read("idle")["attempts"]),
        ("attempts", 0, "H", "added_imports", ["octobrowse.table_match"]),
        ("bytes", "working", "medians", "H", 1),
    ])
    for mode in v.DISPLAYS:
        n += challenge(lambda record, label=mode: v.check_table_returns.verify(record, label),
                       v.read("returns-" + mode), [
                           ("display", "unknown"), ("external", 1), ("plan", "stale"),
                           ("trials", 0, "paired", 23), ("trials", 1, "changed", 0),
                           ("trials", 2, "refused_clone", False), ("trials", 1, "navigated", True),
                           ("trials", 1, "sha256", 1, "0" * 64), ("trials", 2, "returns", 0, 3, "mark-2-0"),
                           ("trials", 0, "returns", 2, 4, 3), ("trials", 0, "returns", 2, 5, False),
                           ("trials", 2, "returns", 0, 6, False), ("trials", 0, "returns", 1, 7, 1),
                           ("trials", 0, "returns", 0, 8, -1), ("trials", 0, "returns", []),
                       ])
    n += challenge(lambda data: v.verify_timings(data, tables=True), v.read("timing"), [
        ("versions", "A", "4.6"), ("inputs", "A", "unmatched"),
        ("rounds", "dashboard", 0, "A", "had_bytecode", True),
        ("rounds", "dashboard", 1, "order", "BCA"), ("rounds", "dashboard", 2, "B", "total_ms", -1),
        ("rounds", "backup", 0, "C", "capacity", "sha256", "0" * 64),
        ("medians", "total_ms", "control_gap_percent", -10),
    ])
    repeat = v.read("repeat")
    n += challenge(lambda data: v.verify_runs(data, repeat, before="4.5", after="4.6"), v.read("compatibility"), [
        ("base", "unknown"), ("pairs", repeat["pairs"]), ("host", "unmatched"),
        ("pairs", "backup", 0, "4.6", "capacity", "exact_roundtrip_after_reopen", False),
        ("pairs", "backup", 1, "4.6", "capacity", "remaining_after_undo", 1),
        ("pairs", "library", 1, "4.6", "result_sha256", "0" * 64),
        ("medians", "4.6", "dashboard", "total_ms", 1),
    ])
    n += challenge(v.check_table_keys.verify, v.read("keys"), [
        ("cases", "unique", "proof", "sha256", "0" * 64),
        ("cases", "duplicates", "rounds", 0, "first", "picker"),
        ("cases", "sparse", "stats", "reference", "p95_ms", -1),
    ])
    n += challenge(v.practice, v.read("practice"), [
        ("programs_lf", "examples/check_table_idle.py", "0" * 64),
        ("environments", 0, "windows", "other_requests", 1),
        ("environments", 1, "offscreen", "previews", 7),
        ("environments", 2, "windows", "dashboard_unchanged", False),
        ("environments", 3, "puzzle", "grams", ["5500 g"]),
    ])
    study = v.check_table_history.check()
    n += challenge(lambda proof: v.histories(proof, study), v.read("histories"), [
        ("programs_lf", "examples/table_history.py", "0" * 64),
        ("environments", 0, "study", "panel", "Returned", 35),
        ("environments", 1, "study", "panel", "false_returns", 1),
        ("environments", 1, "study", "oversize_detail_blocked", False),
        ("environments", 2, "study", "cli", "exits", 0, 1),
        ("environments", 2, "report", "Review", 0),
        ("environments", 3, "windows", "painted", []),
        ("environments", 3, "offscreen", "external", 1),
        ("environments", 0, "cases", "render.windows", "exit", 1),
    ])
    n += challenge(v.shifts, v.read("shifts"), [
        ("programs_lf", "examples/share_shifts.py", "1" * 64),
        ("environments", 0, "study", "panel", "classes", "Reachable tie, no switch", 1595),
        ("environments", 0, "windows", "states", 2, 1, "+1 pp"),
        ("environments", 1, "offscreen", "print", "fingerprints", 1),
        ("environments", 1, "study", "exits", 5, 0),
        ("environments", 2, "sample", "minimum_input", "5.99%"),
        ("environments", 2, "windows", "print", "addresses", 17),
        ("environments", 3, "offscreen", "external", 1),
        ("environments", 3, "cases", "reference.console", "exit", 1),
    ])
    n += challenge(v.workshop, v.read("workshop"), [
        ("programs_lf", "examples/table_workshop.py", "0" * 64),
        ("environments", 0, "windows", "choices", 242),
        ("environments", 1, "offscreen", "external", 1),
        ("environments", 2, "verify", "files", 30),
        ("environments", 3, "windows", "links", 25),
    ])
    n += challenge(lambda data: v.reports(data, earlier=True), v.read("reports"), [
        ("programs_lf", "examples/table_reports.py", "0" * 64),
        ("environments", 0, "windows", "history", "keys", 3),
    ])
    n += challenge(v.reports, v.read("fields"), [
        ("programs_lf", "examples/report_pairs.py", "0" * 64),
        ("environments", 1, "offscreen", "history", "field_pairs", 2),
        ("environments", 0, "windows", "rates", "field_pairs", 0),
        ("programs_lf", "examples/check_table_reports.py", "0" * 64),
        ("launchers", 1, "arguments", 1, "examples\\other.py"),
        ("environments", 0, "windows", "history", "cancelled", False),
        ("environments", 1, "windows", "rates", "source_dialog", False),
        ("environments", 1, "offscreen", "history", "overview_sha256", "0" * 64),
        ("environments", 2, "offscreen", "close_during_work", False),
        ("environments", 3, "windows", "rates", "modified_refused", False),
        ("environments", 3, "offscreen", "no_web_engine", False),
    ])
    n += challenge(lambda data: v.printing(data, v.read("histories-first"), v.read("histories")),
                   v.read("printing"), [
                       ("environments", 0, "windows", "final", "values_and_cells", 26),
                       ("environments", 1, "offscreen", "first", "fingerprints", 3),
                       ("environments", 1, "offscreen", "first", "nulls", 0),
                       ("environments", 2, "offscreen", "final", "keys", 9),
                       ("environments", 3, "windows", "worksheet", "feedback", True),
                   ])
    return n


def matrix() -> int:
    data = v.read("validation")
    n = challenge(v.reference, data["reference"], [
        ("changed_declarations", ["unknown"]), ("lost_or_changed_tests", ["missing"]),
        ("inventory", "shortcuts", "missing", ["Ctrl+K"]), ("inventory", "features", "after", 106),
        ("test_files_checked", 165), ("signatures", 1),
    ])
    n += challenge(lambda record: v.geometry(record, data), v.read("landings"), [
        ("matrix", "310-offscreen", "positions", "0" * 64),
        ("matrix", "313-windows", "external", 1),
        ("serial", 0, "version", "4.6"),
        ("serial", 3, "exit", 1),
        ("serial", 7, "geometry", "observations", 143),
    ])
    n += challenge(v.matrix, data, [
        ("base", "different"), ("tree", "unmatched"), ("source_sha256", "unmatched"),
        ("commands", "safety46.windows", ["main.py"]), ("environments", []),
        ("baseline", "retried", {}), ("baseline", "retried", "landings45.windows", "original", "exit", 0),
        ("environments", 0, "retried", {}), ("environments", 1, "retried", {}),
        ("environments", 0, "cases", "units.offscreen", "tests", 1164),
        ("environments", 1, "cases", "units.offscreen", "verdict", "OK (skipped=1)"),
        ("environments", 2, "cases", "tables46.offscreen", "exit", 1),
        ("environments", 3, "cases", "coverage-octobrowse.console", "total", "TOTAL 1 1 10%"),
        ("environments", 0, "guide", "windows", "states_per_width", 41),
        ("environments", 3, "guide", "offscreen", "other_requests", 1),
        ("environments", 1, "live", "windows", "safety", False),
        ("environments", 1, "landings", "offscreen", "readings", 143),
        ("environments", 2, "cli", "commands", 14),
        ("environments", 2, "upgrade", "4.1", 1, "tables", "spring.octotable", "f" * 64),
        ("environments", 3, "upgrade", "4.4", 4, "maps", "guide.octopages", "different"),
        ("environments", 1, "upgrade", "4.5", 5, "round_trip", "trip.octopagesx", "unknown"),
        ("environments", 0, "upgrade", "4.5", 5, "saved_order", [1, 2, 4]),
        ("environments", 0, "profile_40", "roundtrip", 1, "restore_undo", False),
        ("environments", 1, "legacy_profiles", "3.7", "session_tabs", 1),
    ])
    n += challenge(lambda checks: v.rechecks(checks, data), v.read("rechecks"), [
        ("incomplete_45", "memory_error", []), ("pauses", []), ("pauses", 1, "count", 174),
        ("pauses", 0, "original_sha256", "0" * 64), ("pauses", 2, "qt", "6.8.2"),
        ("routes", "initial", "exit", 0), ("routes", "retry", "cmd", ["other.py"]),
        ("routes", "results", 0, "record", "filter_pending", False),
        ("routes", "results", 1, "record", "visible_rows", 0),
        ("routes", "equal_lf", "tests/live_reading_routes.py", "0" * 64),
        ("basket", "equal_lf", "add_tab", "0" * 64), ("basket", "initial", "exit", 0),
        ("basket", "runs", 1, "version", "4.5"), ("basket", "runs", 7, "confirmed_only", False),
        ("reader", "rounds", 0, "cases", "ui.windows", "exit", 1),
        ("reader", "rounds", 1, "cases", "split.windows", "confirmed", False),
        ("reader", "rounds", 3, "cases", "workflow.offscreen", "repeated_error", True),
        ("reader", "equal_lf", "octobrowse_ui/tab_search.py", "0" * 64),
    ])
    n += challenge(lambda checks: v.comparison(checks, data), v.read("comparison"), [
        ("runs", 0, "cases", "units.offscreen", 0, "identical"),
        ("runs", 1, "cases", "coverage-octobrowse.console", 0, "inventory"),
        ("runs", 2, "cases", "split.windows", 0, "process_ids_and_time"),
        ("runs", 2, "cases", "boards.windows", 1, "invalid"),
        ("runs", 3, "previous", "another run"), ("runs", 4, "cases", {}),
    ])
    comparisons = v.read("comparison")
    n += challenge(lambda report: v.diagnostics(report, comparisons), v.read("diagnostics"), [
        ("attempts", 0, "command", "unknown"), ("attempts", 1, "version", "4.5"),
        ("attempts", 4, "raw", "invalid"), ("attempts", 9, "blocks", -1),
        ("attempts", 11, "codes", ["0x0"]), ("attempts", 30, "exit", "unknown"),
        ("attempts", 24, "matched", "yes"), ("attempts", 26, "exit", 1), ("plan", "a" * 64), ("attempts", []),
    ])
    return n + challenge(lambda checks: v.callbacks(checks, data), v.read("callbacks"), [
        ("first_failure", "passed"), ("probe_sha256_lf", "0" * 64),
        ("common_sha256_lf", "octobrowse_ui/cortex/live.py", "1" * 64),
        ("attempts", 1, "sequences", 0, "shown_after", 1, True),
        ("attempts", 2, "sequences", 1, "timer", True),
        ("attempts", 5, "sequences", 2, "order", [0, 1, 2]),
        ("attempts", 7, "sequences", []),
    ])


def portable() -> int:
    first, follow, setup, current = (v.read(n) for n in ("cleanup", "exit", "installer", "windows"))
    n = challenge(lambda data: v.exits(data, follow, setup, current), first, [
        ("observations", 0, "files", []), ("observations", 1, "total_bytes", 0),
        ("inventory", "Qt6WebEngineCore.dll", "bytes", 1), ("plan_lf", "x"), ("probe_lf", "y"),
    ])
    return n + challenge(lambda data: v.exits(first, data, setup, current), follow, [
        ("binaries", "4.5", "unchanged"), ("attempts", []), ("attempts", 1, "version", "4.5"),
        ("attempts", 0, "arguments", ["--map-smoke"]), ("attempts", 0, "seconds", -1),
        ("attempts", 1, "exit_code", 1), ("attempts", 2, "unpack_folders", 1),
        ("attempts", 3, "files_after_exit", "temp", 1), ("attempts", 4, "files_after_exit", "graphics", -1),
        ("attempts", 5, "timed_out", True), ("attempts", 15, "profile_or_preferences_left", True),
    ])


def binaries() -> int:
    app = v.read("companion")
    extra = challenge(v.companion, app, [
        ("file", "different.exe"), ("web_engine", True), ("architecture", "other"),
        ("code_lf", "examples/report_pairs.py", "0" * 64), ("code_lf", {}),
        ("resources", "docs/tables/BETWEEN.html", "0" * 64), ("checks", 0, "temporary_files", 1),
        ("checks", 1, "exit", 1), ("checks", 2, "exit", 0),
    ])
    extra += challenge(lambda record: v.standalone(record, app), v.read("standalone"), [
        ("attempts", 0, "exit", 2), ("attempts", 2, "exit", 0), ("attempts", 3, "arguments", []),
        ("warnings", {}), ("signature", "Signed"), ("python_on_path", True),
        ("recipe_lf", "1" * 64), ("build_record", "0" * 64),
    ])
    reports = {key: v.read(key) for key in v.timeline.WINDOWS}
    n = extra + challenge(lambda data: v.trails.packages(data, None, tables=True), reports, [
        ("windows", "version", "4.5"), ("windows", "validation", "isolated_table_both_formats", "unverified"),
        ("windows", "artifacts", 0, "sha256", "0" * 64), ("installer", "archive_integrity", "exit_code", 1),
        ("installer", "checks", 0, "exit_code", 1), ("installer", "hardlinks_to_staging", 1),
        ("installer", "unpacker_archive_sha256", "0" * 64),
        ("distribution", "diagnostics", "passed_launches", "--table-smoke", 0),
        ("distribution", "removed", ["data"]), ("distribution", "before", "tree_sha256", "unknown"),
        ("distribution", "after", "files", 1), ("paths", "checks", 0, "profile_or_preferences_left", True),
        ("paths", "checks", 0, "files_after_exit", "temp", ["left-over"]),
        ("fallback", "checks", 0, "exit_code", -1), ("fallback", "checks", []),
    ])
    return n + challenge(v.windows, reports, [
        ("distribution", "initial_validation", "exit", 0),
        ("distribution", "initial_validation", "second_run_same_binaries", False),
        ("windows", "application_inputs", "application_input_sha256", "octobrowse/tables.py", "0" * 64),
        ("windows", "application_inputs", "application_input_sha256", "octobrowse_ui/table_lens.py", "1" * 64),
        ("windows", "application_inputs", "assets", 0),
    ])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python without optimization.")
    print(f"Compared all fields and physical positions in {field_orders()} column orders.")
    print(f"Rejected {controls() + matrix() + binaries() + portable()} altered 4.6 evidence records.")
