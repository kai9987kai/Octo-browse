"""Check recorded Table Lens outcomes, baseline compatibility and the tested Windows preview."""

from __future__ import annotations

import argparse
import ast
import hashlib
import itertools
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "packaging"), str(ROOT)]
import check_portable_exit as portable  # noqa: E402
import table_checks  # noqa: E402
import verify_maps as maps  # noqa: E402
import verify_preview as trails  # noqa: E402
import verify_timeline as timeline  # noqa: E402
from examples import (  # noqa: E402
    check_reversals, check_share_shifts, check_table_history, check_table_idle, check_table_keys, check_table_lens,
    check_table_returns, harbor_workspace, report_forms, share_shifts, shift_page, table_guide, table_workshop,
)
from examples.check_timeline_compatibility import verify_runs  # noqa: E402
from examples.check_timing_controls import verify as verify_timings  # noqa: E402
from octobrowse.post_lesson import rates  # noqa: E402
from octobrowse.table_files import pack  # noqa: E402
from research.cortex import evolution  # noqa: E402
from research.cortex.audit import require  # noqa: E402

PROOF = ROOT / "docs/tables"
VERSION = "4.6"
TREE = "6ed0b0578026ba425818b6c92dfa27ec09b17a2e"
ZIP = "4d71f457e15b2fe52d40468e7f42b6c6c25255fb2c91a60d0b3d556b06dc7e72"
DISPLAYS = ("windows", "offscreen")
WIDTHS = [1320, 1080, 900, 821, 820, 819, 768, 541, 540, 539, 412, 390, 360, 320]
STUDIES = ("quality", "reversals", "keys", "compatibility", "repeat", "timing", "idle", "idle-repeat",
           "returns-windows", "returns-offscreen")
LESSONS = {"boards": ("research-demo", 0), "cortex": ("cortex-demo", 1), "temporary": ("temporary", 2),
           "trails": ("trails-demo", 2), "timeline": ("timeline-demo", 3), "numbers": ("numbers-demo", 4),
           "map": ("map-demo", 5), "tables": ("table-demo", 6)}
RETRIED = {
    ("3.12.10", "6.12.1"): {"basket.windows"},
    ("3.13.14", "6.8.2"): {"routes45.offscreen", "workflow.offscreen", "ui.windows", "split.windows"},
    ("3.10.22", "6.12.1"): {"units.offscreen"},
    ("3.13.14", "6.12.1"): {"landings45.windows"},
}
PAIRED = ["4.5", "4.6", "4.6", "4.5", "4.6", "4.5", "4.5", "4.6"]
WIN68 = [name + ".windows" for name in (
    "workflows", "split", "tour", "boards", "reading", "demo", "demo-probe", "workflow", "alpha", "main",
    "recovery", "cortex", "lab", "lesson", "bridge", "lifecycle",
)]


def local(name: str) -> Path:
    path = PROOF / name
    require(path.resolve(strict=True) == path and path.parent == PROOF and path.is_file()
            and 0 < path.stat().st_size <= 2_000_000, "Invalid evidence path or size.")
    return path


def read(name: str) -> dict:
    return json.loads(local(name + ".json").read_bytes())


def commands() -> dict[str, list[str]]:
    return table_checks.commands(maps.commands())


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_inventory(delta: dict) -> None:
    require(evolution.digest(evolution.MAPS.read_bytes()) == evolution.MAPS_PUBLISHED
            and evolution.digest((maps.PROOF / "windows.json").read_bytes()) == evolution.MAPS_BUILD,
            "Different published input record.")
    require(delta["prior_tests"] == 1164 and delta["added_tests"] == 91 and len(delta["new_inputs"]) == 22
            and set(delta["updated"]) == {"main.py", "octobrowse/version.py"}, "Unexpected application change.")
    old = dict(json.loads((evolution.PROOF / "tests.json").read_bytes())["files_lf"])
    for prior in (evolution.historical(), evolution.timeline(), evolution.numbers_release(), evolution.maps_release()):
        require(not old.keys() & prior["new_test_files"].keys(), "Changed historical test.")
        old.update(prior["new_test_files"])
    current = {name: evolution.digest(p.read_bytes()) for name, p in evolution.files(ROOT, "tests").items()}
    require(len(old) == 166 and not old.keys() & delta["new_test_files"].keys()
            and current == old | delta["new_test_files"] and len(evolution.tests(ROOT)) == 1255,
            "Prior or additional tests differ.")
    inventory = maps.read("windows")["application_inputs"]["application_input_sha256"]
    previous = {n: h.lower() for n, h in inventory.items() if n.endswith(".py") and not n.startswith("examples/")}
    files = evolution.python_inputs(ROOT)
    require(len(previous) == 181 and not previous.keys() & delta["new_inputs"].keys()
            and files.keys() == previous.keys() | delta["new_inputs"].keys(), "Application inventory changed.")
    for name, file in files.items():
        raw = file.read_bytes()
        if name in delta["new_inputs"]:
            require(evolution.digest(raw) == delta["new_inputs"][name], "New application file differs.")
            continue
        if name in delta["updated"]:
            raw = evolution.original(raw, delta["updated"][name])
        lf = raw.replace(b"\r\n", b"\n")
        require(previous[name] in (digest(lf), digest(lf.replace(b"\n", b"\r\n"))), "Lost historical input.")


def upgrade(items: list, previous: str) -> None:
    timeline.upgrade(items, previous, current=VERSION)
    for key, names in (("round_trip", {"settings.json", "trip.octopagesx", "time.html"}),
                       ("maps", {"guide.octopages", "guide.octopagesx", "counts.html", "order.html"})):
        expected = items[1][key]
        require(expected.keys() == names and all(re.fullmatch("[0-9a-f]{64}", v) for v in expected.values())
                and all(row[key] == expected for row in items[1:]), f"Changed {key} files across a rollback.")
    require(items[1]["maps"]["guide.octopages"] == "bdbbbd40900fb004f8ae8cfd23a553388770615e51af82891663baea6eecef8e",
            "Different plain archive.")
    snapshots = {f"{season}.octotable": digest(pack(t).encode())
                 for season, t in zip(("spring", "summer"), rates(), strict=True)}
    require(all(row["tables"] == snapshots for row in items[1:]), "Changed table snapshot during transfer.")


def reference(info: dict) -> None:
    require((info["reference"], info["current"], info["legacy_tests"], info["current_tests"],
             info["modules"], info["signatures"], info["public_declarations"], info["test_files_checked"])
            == ("4.5", VERSION, 1164, 1255, 150, 1706, 1836, 166)
            and all(info[k] == [] for k in ("lost_or_changed_tests", "changed_test_files",
                                            "changed_signatures", "changed_declarations")),
            "Compatibility change.")
    for key, totals in {"features": (106, 107), "menus": (104, 106), "commands": (95, 97),
                        "shortcuts": (39, 39)}.items():
        group = info["inventory"][key]
        require((group["before"], group["after"]) == totals and group["missing"] == []
                and len(group["added"]) == totals[1] - totals[0], f"Unexpected {key}.")


def check_run(row: dict, expected: dict, tests: int) -> None:
    timeline.check_run(row, expected, tests)
    require(all(type(case["exit"]) is int and type(case["seconds"]) in (int, float)
                for case in row["cases"].values()), "Invalid execution status.")
    for name, retry in row.get("retried", {}).items():
        original = retry["original"]
        require(name in expected and type(original["exit"]) is int and original["exit"] != 0
                and 0 < original["seconds"] < 600 and retry["retry"] > row["started"],
                "Missing original failure or retry.")
    # These 16 jobs had one additional traceback apiece. The output comparisons below
    # check each against its 4.5 counterpart. Keep the original diagnostic names.
    expected_codes = {"0x8001010d": WIN68} if (row["python"], row["qt"]) == ("3.13.14", "6.8.2") else {}
    require(row["windows_diagnostics"] == expected_codes, "Inspect unreviewed Windows diagnostics.")


def environment(run: dict, baseline: dict) -> None:
    check_run(run, commands(), 1255)
    maps.profiles(run, baseline, VERSION)
    require(set(run["upgrade"]) == {f"4.{i}" for i in range(1, 6)}, "Missing profile.")
    for version, values in run["upgrade"].items():
        upgrade(values, version)
    require(run["cli"] == {"commands": 15, "passed": True}, "Missing CLI comparisons.")
    for mode in DISPLAYS:
        require(run["guide"][mode] == dict(file="START.html", widths=WIDTHS, states_per_width=42, keyboard_actions=6,
                                           local_requests=1, other_requests=0, pdf=True, painted=[1320, 768, 390]),
                "Incomplete or connected offline exercise.")
        require(run["live"][mode] == {"safety": True, "panes": True, "lesson": True, "external": 0},
                "Incomplete browser checks.")
        require(run["landings"][mode] == {"readings": 144, "external": 0, "unrelated_declined": True},
                "Page Map checks differ.")


def matrix(data: dict) -> None:
    require(data["base"] == evolution.MAPS_RELEASE and data["tree"] == TREE and data["version"] == VERSION
            and data["source_sha256"] == ZIP and data["files"] == 869, "Incorrect 4.5 source.")
    reference(data["reference"])
    baseline = data["baseline"]
    check_run(baseline, maps.commands(), 1164)
    maps.profiles(baseline, maps.read("validation")["environments"][0], "4.5")
    require(set(baseline["retried"]) == {"landings45.windows"}, "Missing initial 4.5 landing failure.")
    require(data["commands"] == commands() and len(data["commands"]) == 200, "Unexpected commands.")
    envs = data["environments"]
    require(len(envs) == 4 and {(r["python"], r["qt"]) for r in envs} == timeline.PLATFORMS,
            "Incomplete Python or Qt matrix.")
    for run in envs:
        require(set(run.get("retried", {})) == RETRIED.get((run["python"], run["qt"]), set()),
                "Initial failures differ from the recorded test series.")
        environment(run, baseline)


def rechecks(data: dict, validation: dict) -> None:
    """Keep failures visible and distinguish targeted diagnostics from unmodified runs."""
    abandoned = data["incomplete_45"]
    require(len(abandoned["exits"]) == 10 and sum(bool(rc) for rc in abandoned["exits"].values()) == 8
            and set(abandoned["memory_error"]) == {"upgrade38.offscreen", "ui.offscreen", "workflows.offscreen"}
            and all(abandoned["exits"][k] for k in abandoned["memory_error"]), "Lost incomplete baseline.")
    runs = {(r["python"], r["qt"]): r for r in validation["environments"]}
    qt68 = runs["3.13.14", "6.8.2"]
    qt612 = runs["3.13.14", "6.12.1"]
    # Recreate the original prefix, including the failed case, from the finished matrix.
    stops = ((qt68, 116, "gaps.windows"), (qt68, 175, "reading.windows"), (qt612, 117, "missing.windows"))
    require(len(data["pauses"]) == len(stops), "Missing test continuation.")
    for pause, (env, count, name) in zip(data["pauses"], stops, strict=True):
        keys = list(env["cases"])
        original = [[k, env["retried"][k]["original"] if k in env["retried"] else env["cases"][k]]
                    for k in keys[:count]]
        encoded = json.dumps(original, separators=(",", ":"), sort_keys=True).encode()
        require(pause == {"qt": env["qt"], "threshold_bytes": 490_000_000, "count": count, "next": name,
                          "original_sha256": digest(encoded)} and keys[count] == name,
                "Interrupted checks differ from the completed series.")
    routes, basket = data["routes"], data["basket"]
    for row, name, run in ((routes, "routes45.offscreen", qt68), (basket, "basket.windows", runs["3.12.10", "6.12.1"])):
        cmd = {"cmd": validation["commands"][name]}
        require(row["initial"] == run["retried"][name]["original"] | cmd and row["retry"] == run["cases"][name] | cmd,
                "An exact replay differs from the recorded command.")
    require([r["version"] for r in routes["results"]] == ["45", "46"] and all(
        0 < r["seconds"] < 600 and r["record"] == dict(saves=250, clock_reads=2, worker_pending=False, data=True,
            filter_pending=True, timer=True, page=False, completed=True, visible_rows=83, final_page=True)
        for r in routes["results"]), "Incomplete delayed publication control.")
    require((basket["python"], basket["qt"], basket["display"]) == ("3.12.10", "6.12.1", "windows")
            and [r["version"] for r in basket["runs"]] == PAIRED
            and all(r["exit"] == 0 and 0 < r["seconds"] < 600 and r["same_timeout"] is False
                    and r["confirmed_only"] is True and r["no_visits_before_confirmation"] is True
                    for r in basket["runs"]), "Incomplete navigation comparison.")
    reader = data["reader"]
    require((reader["python"], reader["qt"]) == ("3.13.14", "6.8.2")
            and [r["version"] for r in reader["rounds"]] == PAIRED, "Reader comparison order changed.")
    for row in reader["rounds"]:
        require(set(row["cases"]) == {"workflow.offscreen", "ui.windows", "split.windows"}
                and all(c["exit"] == 0 and 0 < c["seconds"] < 600 and c["confirmed"] is True
                        and c["repeated_error"] is False for c in row["cases"].values()),
                "Missing or failed Reader or tab search exercise.")

    # Paths come from the verifier, never the JSON record.
    def fingerprints(paths):
        return {p: digest((ROOT / p).read_bytes().replace(b"\r\n", b"\n")) for p in paths}

    expected = fingerprints((
        "tests/live_basket_smoke.py", "tests/live_workflow_smoke.py", "tests/live_workspace_plan.py",
        "octobrowse/link_basket.py", "octobrowse_ui/link_basket.py",
    ))
    methods = {"_wire_browser", "add_tab", "on_load_started", "on_load_finished", "save_settings"}
    source = (ROOT / "main.py").read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name in methods:
            expected[node.name] = digest(ast.get_source_segment(source, node).encode())
    require(methods <= expected.keys() and basket["equal_lf"] == expected and routes["equal_lf"] == fingerprints((
        "tests/live_reading_routes.py", "tests/live_revision_smoke.py", "tests/live_workflow_smoke.py",
        "octobrowse_ui/revision_map.py", "octobrowse_ui/revision_index.py", "octobrowse_ui/revision_detail.py",
        "octobrowse_ui/trail_tools.py")), "The diagnostic paths have changed.")
    require(reader["equal_lf"] == fingerprints((
        "tests/live_ui_smoke.py", "tests/live_39_smoke.py", "tests/live_workflow_smoke.py",
        "octobrowse_ui/tab_search.py", "octobrowse_ui/verification.py", "octobrowse/readability.py",
        "octobrowse/passages.py")), "Reader or tab search inputs changed.")


def comparison(data: dict, validation: dict) -> None:
    """Match each output pair to its original command, release, platform and allowed difference."""
    runs = data["runs"]
    previous = [validation["baseline"], *maps.read("validation")["environments"]]
    require(len(runs) == len(previous) == 5, "Missing 4.5 output comparison.")
    candidate = {(row["python"], row["qt"]): row for row in validation["environments"]}
    fixed = {
        "units.offscreen": "added_tests", "coverage-octobrowse.console": "additional_coverage",
        "coverage-octobrowse_ui.console": "additional_coverage", "migration.windows": "transfer_labels_and_hashes",
        "planning.console": "planning_times", "limits45.offscreen": "map_timings", "limits45.windows": "map_timings",
        "receipts.console": "inventory", "signatures.console": "inventory", "public40.console": "inventory",
        **{f"transfer4{i}.console": "extended_transfer" for i in range(1, 5)},
        **{f"{name}4{i}.console": "inventory" for name in ("public", "inputs") for i in range(1, 5)},
        **{f"upgrade3{i}.offscreen": "inventory" for i in range(7, 10)},
    }
    for i, (row, prior) in enumerate(zip(runs, previous, strict=True)):
        version = prior["python"], prior["qt"]
        new = candidate[version]
        require((row["python"], row["qt"]) == version and row["previous"] == prior["started"]
                and row["source"] == ("4.5 archived" if i else "4.5 rerun") and row["candidate"] == new["started"]
                and row["cases"].keys() == prior["cases"].keys() and len(row["cases"]) == 176,
                "Different logs or missing checks.")
        diagnostic = new["windows_diagnostics"].get("0x8001010d", [])
        for name, (category, left, right) in row["cases"].items():
            allowed = {"identical"}
            if name in fixed:
                allowed = {fixed[name]}
            elif name in diagnostic:
                allowed = {"windows_diagnostic"}
            elif name.endswith(".offscreen"):
                allowed.update(("process_ids_and_time", "graphics_diagnostics"))
            require(category in allowed and all(re.fullmatch("[0-9a-f]{64}", h) for h in (left, right))
                    and (left == right) == (category == "identical"), "Unexpected command output difference.")


def diagnostics(data: dict, comparison_log: dict) -> None:
    """Check the sequence and the output left after counting complete fault blocks."""
    plan = "fe717fbdf85f9ed70e961dc7b0cfe96353bd2466e5743a33858811a743a951c1"
    require(data["plan"] == plan == evolution.digest(local("DIAGNOSTICS.md").read_bytes())
            and (data["python"], data["qt"]) == ("3.13.14", "6.8.2"), "Different Windows comparison.")
    controls = [r for r in comparison_log["runs"] if r["qt"] == data["qt"]]
    require(len(controls) == 1, "Missing archived Windows control.")
    steps = [(name, version) for i, name in enumerate(WIN68)
             for version in (("4.6", "4.5") if i % 2 else ("4.5", "4.6"))]
    require([(r["command"], r["version"]) for r in data["attempts"]] == steps,
            "Incomplete or reordered Windows comparison.")
    for row in data["attempts"]:
        category, previous, _ = controls[0]["cases"][row["command"]]
        require(category == "windows_diagnostic" and type(row["exit"]) is int
                and 0 < row["seconds"] < 320 and type(row["blocks"]) is int
                and 0 <= row["blocks"] <= 1 and row["codes"] == ["0x8001010d"] * row["blocks"]
                and all(re.fullmatch("[0-9a-f]{64}", row[k]) for k in ("raw", "remaining"))
                and (row["raw"] != row["remaining"]) == bool(row["blocks"])
                and row["matched"] is (row["remaining"] == previous), "Invalid Windows diagnostic counts.")
        require(row["exit"] == 0 and row["matched"] and not row["codes"],
                "The additional launches differed from the recorded 32 clean results.")


def geometry(data: dict, validation: dict) -> None:
    """Compare the positions, including the direction and viewport, with the prior raw readings."""
    plan = "95e58738da8b74dafd0facdbbff9e322c6ff4e8c1d8cc41e9393964f7380721e"
    require(data["plan"] == plan == evolution.digest(local("LANDINGS.md").read_bytes()),
            "Changed Page Map comparison plan.")
    originals = [validation["baseline"], next(e for e in validation["environments"]
                                              if e["python"] == "3.13.14" and e["qt"] == "6.12.1")]
    require(all(d["retried"]["landings45.windows"]["original"]["exit"] == 1
                and d["cases"]["landings45.windows"]["exit"] == 0 for d in originals),
            "Missing initial Page Map observations.")
    expected = {}
    for env, mode in itertools.product(("312", "313", "68", "310"), DISPLAYS):
        name = env + "-" + mode
        raw = maps.read("renderer-final-" + name)
        for row in raw["readings"]:
            del row["observed_ms"]
        code = digest(json.dumps(raw, sort_keys=True, separators=(",", ":")).encode())
        expected[name] = dict(observations=144, positions=code, external=0, unrelated=True, equal=True)
    require(data["matrix"] == expected, "Different scroll measurements.")
    serial = data["serial"]
    order = [("3.12.10", v) for v in PAIRED[:4]] + [("3.13.14", v) for v in PAIRED[4:]]
    require([(s["python"], s["version"]) for s in serial] == order, "Different landing order.")
    for s in serial:
        env = "312" if s["python"] == "3.12.10" else "313"
        require(s["exit"] == 0 and 0 < s["seconds"] < 300 and s["geometry"] == expected[env + "-windows"]
                and s["families"] == ["equal", "intro", "heights", "gap", "swapped", "manual"],
                "A paired landing run failed or diverged.")


def callbacks(data: dict, validation: dict) -> None:
    """Check the observed ordering, including the audit that can precede the new dialog's reply."""
    failed = next(row for row in validation["environments"] if row["python"] == "3.10.22")
    replay = failed["retried"]["units.offscreen"]
    require(replay["original"]["tests"] == 1255 and replay["original"]["verdict"] == "FAILED (failures=1)"
            and data["first_failure"] == ("FAIL: test_previous_window_callback_cannot_replace_new_dialog "
                                          "(test_cortex_positions.CompareRankingTests)"),
            "Missing original failing test.")
    coverage = replay["coverage_before"]
    require(set(coverage) == {"coverage-octobrowse.console", "coverage-octobrowse_ui.console"} and all(
        cell["exit"] == 0 and 0 < cell["seconds"] < 600
        and cell["total"].split()[-1] == failed["cases"][key]["total"].split()[-1]
        for key, cell in coverage.items()), "Missing first coverage reports.")
    files = ("tests/test_cortex_ui.py", "tests/test_cortex_positions.py", "octobrowse_ui/cortex/rankings.py",
             "octobrowse_ui/cortex/live.py", "octobrowse_ui/cortex/tasks.py", "octobrowse_ui/cortex/lab.py",
             "octobrowse/cortex_positions.py")
    require(data["probe_sha256_lf"] == evolution.digest((ROOT / "examples/check_ranking_callbacks.py").read_bytes())
            and data["common_sha256_lf"] == {name: evolution.digest((ROOT / name).read_bytes()) for name in files},
            "Ranking inputs changed.")
    expected = {(py, qt, tag) for py, qt in timeline.PLATFORMS for tag in ("4.5", "4.6")}
    rows = data["attempts"]
    require(len(rows) == 8 and {(row["python"], row["qt"], row["version"]) for row in rows} == expected,
            "Incomplete callback comparison.")
    sequences = [{"order": [0, 1, 2], "timer": True, "shown_after": [False, False, True]}]
    for order in itertools.permutations(range(3)):
        sequences.append(dict(order=list(order), timer=False, shown_after=[i >= order.index(2) for i in range(3)]))
    require(all(r["exit"] == 0 and 0 < r["seconds"] < 120 and r["sequences"] == sequences for r in rows),
            "A callback was missed, accepted early or replaced a newer dialog.")


def launchers(records: dict) -> None:
    require(set(records) == {f"try_{key}.cmd" for key in LESSONS}, "Unexpected launcher set.")
    for key, (mode, first) in LESSONS.items():
        filename = f"try_{key}.cmd"
        path = ROOT / "packaging" / filename
        old = table_checks.previous_launcher(path, mode)
        if first == 6:
            require(old == b'@echo off\nsetlocal\npushd "%~dp0.." || exit /b 1\nset "OCTO_PYTHON=python"\n'
                    b'if exist ".venv\\Scripts\\python.exe" set "OCTO_PYTHON=.venv\\Scripts\\python.exe"\n'
                    b'"%OCTO_PYTHON%" main.py --table-demo\nset "OCTO_STATUS=%ERRORLEVEL%"\n'
                    b'popd\nexit /b %OCTO_STATUS%\n', "Unrecognized fallback launcher.")
        choices = [[f"OctoBrowse-4.{minor}.exe", "--" + mode] for minor in range(first, 7)]
        choices.append(["python.exe", "main.py|--" + mode])
        require(records[filename] == dict(sha256_lf=evolution.digest(path.read_bytes()), recorded=choices),
                "Unexpected executable or launch argument.")
    maps.launchers(maps.read("offline")["launchers"])


def ci(record: dict) -> None:
    workflow = ROOT / ".github/workflows/quality.yml"
    require(workflow.resolve(strict=True) == workflow and workflow.is_file(), "Missing workflow.")
    text = workflow.read_text("utf-8")
    old = table_checks.previous_workflow(text)
    require(digest(text.encode()) == record["workflow_lf_sha256"]
            and digest(old.encode()) == maps.read("offline")["ci_exit_controls"]["workflow_lf_sha256"]
            and record["commands"] == list(table_checks.WINDOWS), "Changed workflow.")
    trials = record["simulated"]
    require(len(trials) == 12 and {(r["version"].split(".")[0], r["fail_at"]) for r in trials}
            == {(major, i) for major in ("5", "7") for i in range(6)}, "Incomplete exit-code controls.")
    for result in trials:
        fail = result["fail_at"]
        require(type(fail) is int and result["exit"] == (80 + fail if fail else 0)
                and result["visited"] == list(range(1, (fail or 5) + 1)), "Unexpected command after failure.")


def idle(first: dict, repeat: dict) -> None:
    """Recompute all six permutations in both idle trials and compare imports across them."""
    for run in first, repeat:
        check_table_idle.verify(run)
    fields = ("qt", "imported", "imported_sha256")
    a, b = (run["attempts"][0]["H"] for run in (first, repeat))
    require(a["imported"] == 47 and all(a[k] == b[k] for k in fields) and first["attempts"] != repeat["attempts"],
            "Different dashboard imports or duplicate idle observation.")


def studies(data: dict) -> None:
    require(set(data) == set(STUDIES), "Unexpected study set.")
    # Compare serialized values so tuple witnesses and JSON arrays share a representation.
    for name, expected in (("quality", check_table_lens.run()), ("reversals", check_reversals.run(full=False))):
        require(json.dumps(data[name], sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True),
                f"Different {name} results.")
    check_table_keys.verify(data["keys"])
    verify_runs(data["compatibility"], data["repeat"], before="4.5", after="4.6")
    verify_timings(data["timing"], tables=True)
    idle(data["idle"], data["idle-repeat"])
    for mode in DISPLAYS:
        check_table_returns.verify(data["returns-" + mode], mode)
    require(local("START.html").read_bytes().replace(b"\r\n", b"\n") == table_guide.build(),
            "The interactive guide differs from Harbor Post.")


def practice(data: dict) -> None:
    """Extra checks after the main command list was frozen. Keep them separate from the 200 checks."""
    files = ("check_harbor_workspace", "check_table_idle", "check_table_returns", "harbor_workspace")
    names = [f"examples/{program}.py" for program in files]
    require(data["programs_lf"] == {name: evolution.digest((ROOT / name).read_bytes()) for name in names},
            "The follow-up programs have changed.")
    expected = harbor_workspace.check()
    require(expected["files"] == 12 and expected["grams"] == ["5400 g", "5500 g", "5600 g"]
            and expected["counts"]["Paired"] == 8 and expected["counts"]["Changed"] == 4,
            "Different practice files.")
    envs = data["environments"]
    require(len(envs) == 4 and {(r["python"], r["qt"]) for r in envs} == timeline.PLATFORMS,
            "Missing practice environment.")
    tasks = {"puzzle.console", "checks.console", "returns.console", "practice.windows", "practice.offscreen"}
    for env in envs:
        require(env["cases"].keys() == tasks and all(t["exit"] == 0 and 0 < t["seconds"] < 300
                                                    for t in env["cases"].values()), "Missing practice test.")
        require(env["puzzle"] == expected, "Different practice folder.")
        for mode in DISPLAYS:
            require(env[mode] == dict(expected, widths=[1200, 821, 820, 660, 540, 390, 320], html_pages=2,
                                      previews=8, dashboard_unchanged=True, other_requests=0),
                    "Missing practice check or unexpected request.")


def histories(data: dict, expected: dict) -> None:
    files = ("check_history_page", "check_table_history", "history_page", "table_history")
    names = [f"examples/{program}.py" for program in files]
    require(data["programs_lf"] == {name: evolution.digest((ROOT / name).read_bytes()) for name in names},
            "The history programs have changed.")
    panel = expected["panel"]
    require((panel["cases"], panel["steps"], panel["Returned"], panel["endpoint_only_misses"],
             panel["equal_but_unresolved"], panel["false_returns"]) == (4608, 13307, 34, 34, 440, 0)
            and expected["cli"]["commands"] == 23 and expected["oversize_detail_blocked"]
            and digest(local("BETWEEN.html").read_bytes().replace(b"\r\n", b"\n")) == expected["sha256"],
            "Different history outcomes.")
    envs = data["environments"]
    require(len(envs) == 4 and {(r["python"], r["qt"]) for r in envs} == timeline.PLATFORMS,
            "Missing history environment.")
    tasks = {"histories.console", "history-report.console", "render.windows", "render.offscreen"}
    for env in envs:
        require(env["cases"].keys() == tasks and all(type(t["exit"]) is int and t["exit"] == 0
                                                    and 0 < t["seconds"] < 300 for t in env["cases"].values()),
                "Incomplete history test.")
        require(env["study"] == expected and env["report"] == expected["case"], "Different history panel.")
        for mode in DISPLAYS:
            require(env[mode] == dict(widths=[1320, 1040, 821, 820, 768, 621, 540, 501, 500, 499, 412, 390, 360, 320],
                                      filters=dict(all=10, returned=1, different=1, steady=5, review=3),
                                      keyboard=6, printed_while_filtered=True, painted=[1320, 768, 390],
                                      local=1, external=0), "Incomplete history display check.")


def shifts(data: dict, *, replay: bool = False) -> None:
    """Keep the finite reference separate from the calculator and the rendered examples."""
    names = ("examples/check_share_shifts.py", "examples/check_shift_page.py",
             "examples/share_shifts.py", "examples/shift_page.py")
    require(data["programs_lf"] == {name: evolution.digest((ROOT / name).read_bytes()) for name in names}
            and data["pdf_parser"] == "pypdf 6.9.2", "Different Share shifts programs or print observer.")
    study = share_shifts.example()
    page = shift_page.render(study, True)
    require(local("SHIFTS.html").read_bytes() == page, "The three-route exercise has changed.")
    classes = {"A stays higher": 1646, "B stays higher": 1646, "Reachable tie, no switch": 1596,
               "Starts tied": 658, "The lead can switch": 3204}
    panel = dict(budgets=8750, orderings=2, distances=1250, classes=classes, extreme_grid=28, tie_grid=2701,
                 sha256="e693b7bfa5bde14084d3c4595436766435f7b5b9ad748b4b741aa7ac6a2ffff5")
    sample = dict(start="+3 pp", low="−0.5 pp", high="+6.5 pp", groups=3, nearest_tie="6%", minimum_input="6%",
                  blend="50%", limit="7%", tie_within_limit=True, verdict="The lead can switch")
    expected = dict(panel=panel, example_sha256=digest(page),
                    edges=dict(blends=101, boundary=511, summary=sample, private_keys_omitted=True),
                    exits=[0, 2, 0, 2, 0, 3, 3, 1, 0, 2, 2, 2, 2, 2, 2, 3, 2, 2, 2, 2, 2, 2, 0, 0, 0])
    require(sample == study.result.summary(), "Different three-route calculation.")
    if replay:
        require(check_share_shifts.panel() == panel and check_share_shifts.edges() == expected["edges"]
                and check_share_shifts.commands() == expected["exits"], "Share shifts did not replay.")
    widths = [1320, 1040, 821, 801, 800, 799, 768, 621, 541, 540, 539, 412, 390, 360, 320]
    states = [
        ["p0", "+3 pp", "50% → 50%", "10% → 10%"], ["p1", "−0.5 pp", "50% → 43%", "10% → 17%"],
        ["p2", "0 pp", "50% → 44%", "10% → 16%"], ["p3", "+6.5 pp", "50% → 57%", "10% → 3%"],
    ]
    tasks = {"reference.console", "exercise.console", "shift.windows", "shift.offscreen"}
    envs = data["environments"]
    require(len(envs) == 4 and {(r["python"], r["qt"]) for r in envs} == timeline.PLATFORMS,
            "Missing Share shifts environment.")
    for env in envs:
        require(env["cases"].keys() == tasks and all(type(t["exit"]) is int and t["exit"] == 0
                                                    and 0 < t["seconds"] < 300 for t in env["cases"].values()),
                "Incomplete Share shifts test.")
        require(env["study"] == expected and env["sample"] == sample, "Different Share shifts findings.")
        for mode in DISPLAYS:
            sha = env[mode]["print"]["sha256"]
            printed = dict(sha256=sha, pages=2, addresses=18, fingerprints=2, scenarios=4, nulls=0)
            require(re.fullmatch("[0-9a-f]{64}", sha)
                    and env[mode] == dict(widths=widths, states=states, keyboard=6, painted=[1320, 768, 390],
                                          local=1, external=0, pdf=True, print=printed),
                    "Incomplete Share shifts display or print check.")


def reports(data: dict, *, earlier: bool = False) -> None:
    """Check the visual selection, the two launch paths and the actual output of both engines."""
    files = ("examples/table_reports.py", "examples/report_forms.py", "examples/check_table_reports.py",
             "packaging/table_reports.cmd")
    launcher = (ROOT / files[-1]).read_text(encoding="ascii")
    require(launcher == (
        '@echo off\nsetlocal DisableDelayedExpansion\npushd "%~dp0.." || exit /b 1\nset "OCTO_PYTHON=python"\n'
        'if exist ".venv\\Scripts\\python.exe" set "OCTO_PYTHON=.venv\\Scripts\\python.exe"\n'
        '"%OCTO_PYTHON%" -I -B examples\\table_reports.py\nset "OCTO_STATUS=%ERRORLEVEL%"\npopd\n'
        'exit /b %OCTO_STATUS%\n'
    ), "Unexpected Table Reports launcher.")
    expected = {name: evolution.digest((ROOT / name).read_bytes()) for name in files}
    if earlier:
        expected["examples/table_reports.py"] = "af6da17ce456767b106f6ab78079ba3de381cc9de5ddc85e8628e855ae801c63"
        expected["examples/check_table_reports.py"] = "97a5acbc37bb932c767c92d5192183629b6d6775b366ef83f238948bb4d1029a"
    else:
        fields = "examples/report_pairs.py"
        expected[fields] = evolution.digest((ROOT / fields).read_bytes())
    require(data["programs_lf"] == expected and data["launchers"] == [
        dict(selected=which, arguments=["python.exe", r"-I|-B|examples\table_reports.py"])
        for which in ("source", "virtual")
    ], "Different visual report programs or command paths.")
    proof = dict(no_web_engine=True, themes=2, close_during_work=True)
    for is_rate, name, html in ((False, "history", "BETWEEN.html"), (True, "rates", "SHIFTS.html")):
        sample = report_forms.practice(is_rate)
        result = report_forms.prepare(sample, rates=is_rate, details=True)
        small = report_forms.prepare(sample, rates=is_rate, details=False).html
        require(result.html == local(html).read_bytes() and small != result.html
                and all(s.table.fingerprint.encode() not in small and s.name.encode() not in result.html
                        for s in sample), "The form and the example output differ or reveal extra metadata.")
        proof[name] = dict(overview_sha256=digest(small), detail_sha256=digest(result.html),
                           widths=[1040, 800, 680, 540, 1040], selected=3,
                           cancelled=True, modified_refused=True, source_dialog=True, keys=5)
        if not earlier:
            proof[name]["field_pairs"] = 1 if is_rate else 3
    envs = data["environments"]
    require(len(envs) == 4 and {(r["python"], r["qt"]) for r in envs} == timeline.PLATFORMS,
            "Missing visual report environment.")
    for env in envs:
        require(set(env["cases"]) == {"report.windows", "report.offscreen"}
                and all(type(t["exit"]) is int and t["exit"] == 0 and 0 < t["seconds"] < 300
                        for t in env["cases"].values()) and all(env[mode] == proof for mode in DISPLAYS),
                "Incomplete visual report checks.")


def workshop(data: dict) -> None:
    names = ("examples/check_table_workshop.py", "examples/table_workshop.py")
    require(data["programs_lf"] == {name: evolution.digest((ROOT / name).read_bytes()) for name in names},
            "The workshop has changed.")
    with tempfile.TemporaryDirectory(prefix="octo-desk-") as directory:
        folder = Path(directory).resolve() / "Workshop"
        generated = table_workshop.prepare(folder, create=True)
        require(generated == table_workshop.prepare(folder, create=False) and generated["files"] == 31,
                "Invalid workshop.")
    envs = data["environments"]
    require(len(envs) == 4 and {(r["python"], r["qt"]) for r in envs} == timeline.PLATFORMS,
            "Missing workshop environment.")
    tasks = {"create.console", "verify.console", "quiz.windows", "quiz.offscreen"}
    for env in envs:
        require(env["cases"].keys() == tasks and all(t["exit"] == 0 and 0 < t["seconds"] < 300
                                                    for t in env["cases"].values()), "Incomplete workshop test.")
        require(env["create"] == env["verify"] == generated, "Wrong practice kit.")
        for mode in DISPLAYS:
            require(env[mode] == dict(generated, pages=19, links=26, choices=243, keyboard=5, pdf=True,
                                      widths=[1320, 1040, 821, 820, 768, 621, 540, 501, 500, 499, 412, 390, 360, 320],
                                      painted=[1320, 768, 390], local=1, external=0), "Incomplete workshop display.")


def printing(data: dict, before: dict, after: dict) -> None:
    """Preserve both rounds, including the Qt 6.8 offscreen text extraction failure."""
    require(data["parser"] == "pypdf" and data["parser_version"] == "6.9.2", "Unexpected PDF observer.")
    previous = after["programs_lf"] | {
        "examples/history_page.py": "69c4476063fa62081accf50b4e5f5c17237f65c7e12ca9930ea7542e657da2f5",
    }
    require(before["programs_lf"] == previous, "Unexpected change outside report styling.")
    initial = {"sha256": "150c1be7ffe36c5ef810c773a5c4ed0cc749261f71a53c909ec1a995d30b9b93"}
    for item in (data, before, after):
        rows = item["environments"]
        require(len(rows) == 4 and {(r["python"], r["qt"]) for r in rows} == timeline.PLATFORMS,
                "Incomplete print trial.")
    for run, first, last in zip(*(record["environments"] for record in (data, before, after)), strict=True):
        require(all(first[k] == last[k] == run[k] for k in ("qt", "python"))
                and first["study"] == last["study"] | initial and first["report"] == last["report"]
                and first["cases"].keys() == last["cases"].keys() and first["started"] < last["started"]
                and all(r["exit"] == 0 for r in first["cases"].values()), "Different initial print trial.")
        for mode in DISPLAYS:
            require(first[mode] == last[mode], "Different controls between print trials.")
            omitted = mode == "offscreen" and run["qt"] == "6.8.2"
            expected = dict(pages=4, keys=10, values_and_cells=27, fingerprints=3, nulls=0)
            for name, want in (
                ("first", dict(expected, fingerprints=0, nulls=10) if omitted else expected),
                ("final", expected),
                ("worksheet", dict(pages=1, questions=5, options=15, feedback=False, nulls=0)),
            ):
                result = run[mode][name]
                require(re.fullmatch("[0-9a-f]{64}", result["sha256"])
                        and result == dict(want, sha256=result["sha256"]), "Missing or changed PDF result.")


def exits(first: dict, follow: dict, setup: dict, current: dict) -> None:
    """A zero exit from an EXE does not demonstrate that all unpacked libraries disappeared."""
    require(first["probe_lf"] == evolution.digest((ROOT / "packaging/check_portable_exit.py").read_bytes())
            and first["plan_lf"] == evolution.digest(local("PORTABLE.md").read_bytes()),
            "The portable test method has changed.")
    library = first["inventory"]
    require(len(library) == 13 and all(re.fullmatch(r"Qt\w+\.(?:dll|exe)", name)
            and re.fullmatch("[0-9a-f]{64}", item["sha256"]) and 0 < item["bytes"] < 250_000_000
            for name, item in library.items()), "Unexpected temporary package file.")
    warnings = [probe for probe in setup["checks"] if probe["app"] == "portable"
                and probe["mode"] in ("--temporary-smoke", "--map-smoke")]
    require(len(warnings) == 2 and warnings[0]["mode"] == "--temporary-smoke", "Incomplete portable observations.")
    expected = [warnings[0] | dict(files=["Qt6WebEngineCore.dll"], total_bytes=204372792),
                warnings[1] | dict(files=sorted(library), total_bytes=243319768)]
    require(first["observations"] == expected and all(
        sum(library[f]["bytes"] for f in row["files"]) == row["total_bytes"] for row in expected),
        "Initial cleanup warnings missing or changed.")
    for version, build in (("4.5", maps.read("windows")), ("4.6", current)):
        require(any(row["file"] == f"OctoBrowse-{version}.exe" and row["sha256"].lower() == portable.PINS[version]
                    for row in build["artifacts"]), "The portable comparison used another build.")
    require(portable.verify(follow) == 0, "Inspect files or unexpected exits in the separate portable series.")


def companion(data: dict, folder: Path | None = None) -> None:
    """Check the separate portable tool without loading Python code from the EXE."""
    name = "OctoBrowse-4.6-Table-Reports.exe"
    require(data["file"] == name and data["version"] == VERSION and data["architecture"] == "win-amd64"
            and data["web_engine"] is False and type(data["size"]) is int and 0 < data["size"] < 160_000_000
            and re.fullmatch("[0-9a-f]{64}", data["sha256"]), "Invalid Table Reports artifact record.")
    require(data["checks"] == [
        dict(platform="windows", argument="--reports-smoke", exit=0, temporary_files=0),
        dict(platform="offscreen", argument="--reports-smoke", exit=0, temporary_files=0),
        dict(platform="windows", argument="unsupported.csv", exit=2, temporary_files=0),
    ], "Incomplete Table Reports launch checks.")
    resources = ("assets/octobrowse.ico", "assets/tab-close.svg", "docs/tables/SHIFTS.html", "docs/tables/BETWEEN.html")
    require(data["resources"] == {p: digest((ROOT / p).read_bytes()) for p in resources},
            "Altered Table Reports resource.")
    sources = {key: path for sub in ("octobrowse", "octobrowse_ui", "examples")
               for key, path in evolution.files(ROOT, sub).items()}
    launcher = "packaging/reports_app.py"
    sources[launcher] = ROOT / launcher
    code = data["code_lf"]
    required = {launcher, "examples/table_reports.py", "examples/check_table_reports.py", "examples/report_forms.py",
                "examples/report_pairs.py", "examples/table_history.py", "examples/share_shifts.py",
                "octobrowse/table_match.py", "octobrowse_ui/table_widgets.py"}
    require(required <= code.keys() <= sources.keys()
            and all(evolution.digest(sources[key].read_bytes()) == value for key, value in code.items()),
            "Unexpected or different frozen report code.")
    if folder is not None:
        root = folder.resolve(strict=True)
        exe, checksum = root / name, root / (name + ".sha256")
        require(exe.resolve(strict=True) == exe and exe.is_file() and exe.stat().st_size == data["size"]
                and checksum.resolve(strict=True) == checksum and checksum.is_file() and checksum.stat().st_size < 256,
                "Check the Table Reports directory.")
        require(portable.sha(exe) == data["sha256"]
                and checksum.read_bytes() == f"{data['sha256'].upper()}  {name}\n".encode("ascii"),
                "Table Reports or its checksum differs from the recorded build.")


def standalone(data: dict, report: dict) -> None:
    """Match the local companion build to its second launch series and Windows warnings."""
    original = "27667a9e2a3536e4481ec4cf35102f3f0bb6fbb2f2b23da8834f7c683e95e96f"
    encoded = (json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    require(data["build_record"] == digest(encoded) == original and data["artifact_sha256"] == report["sha256"]
            and data["recipe_lf"] == evolution.digest((ROOT / "packaging/build_reports.py").read_bytes())
            and data["version"] == VERSION and data["architecture"] == "win-amd64" and data["pe_subsystem"] == "GUI"
            and data["signature"] == "NotSigned" and data["resource_version"] == "4.6.0.0",
            "Unexpected standalone program, recipe or Windows metadata.")
    warnings = data["warnings"]
    require(len(warnings) == 28 and all(re.fullmatch(r"[A-Za-z0-9_-]+\.dll", k, re.I)
                                       and type(n) is int and n > 0 for k, n in warnings.items())
            and sum(warnings.values()) == 36 and data["found_in_system32"] is True,
            "Missing Table Reports packaging warnings.")
    smoke = ["--reports-smoke"]
    probes = [smoke, ["notes.csv"], ["https://example.invalid/"], [*smoke, "ignored"]]
    require(data["unicode_path"] is True and data["python_on_path"] is False
            and [r["arguments"] for r in data["attempts"]] == probes
            and all(type(r["exit"]) is int and r["exit"] == (2 if i else 0)
                    and 0 < r["seconds"] < 150 and r["log_sha256"] == digest(b"")
                    for i, r in enumerate(data["attempts"])), "Different Table Reports launch results.")


def windows(reports: dict, folder: Path | None = None) -> None:
    info = reports["windows"]["application_inputs"]
    trails.application(info, tables=True)
    trails.packages(reports, folder, tables=True)
    require(reports["distribution"].get("initial_validation") == {
        "passed": {"--smoke-test": 4, "--workflow-smoke": 1}, "mode": "--workflow-smoke",
        "format": "portable", "exit": 1, "second_run_same_binaries": True,
    }, "Missing initial portable workflow outcome.")
    prior = maps.read("windows")["application_inputs"]
    require(info["python_sources"] == prior["python_sources"] + len(evolution.tables()["new_inputs"])
            and info["assets"] == prior["assets"] and info["deferred_imports"] == prior["deferred_imports"],
            "Incorrect package input inventory.")


def main() -> None:
    if not __debug__:
        raise SystemExit("Use Python without optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, help="Also check the actual local packages against this source.")
    parser.add_argument("--reports", type=Path, help="Also check the standalone Table Reports EXE and checksum.")
    args = parser.parse_args()
    source_inventory(evolution.tables())
    validation = read("validation")
    matrix(validation)
    rechecks(read("rechecks"), validation)
    paired = read("comparison")
    comparison(paired, validation)
    diagnostics(read("diagnostics"), paired)
    geometry(read("landings"), validation)
    callbacks(read("callbacks"), validation)
    launchers(read("launchers"))
    ci(read("ci"))
    studies({key: read(key) for key in STUDIES})
    practice(read("practice"))
    histories(read("histories"), check_table_history.check())
    shifts(read("shifts"), replay=True)
    reports(read("reports"), earlier=True)
    reports(read("fields"))
    desktop = read("companion")
    companion(desktop, args.reports)
    standalone(read("standalone"), desktop)
    if args.reports:
        print("The separate Table Reports executable and checksum match.")
    workshop(read("workshop"))
    printing(read("printing"), read("histories-first"), read("histories"))
    packages = {name: read(name) for name in timeline.WINDOWS}
    windows(packages, args.artifacts)
    exits(read("cleanup"), read("exit"), packages["installer"], packages["windows"])
    print("Checked the 4.6 source, matrix, upgrades, studies, launches and Windows package records.")
    if args.artifacts:
        folder = args.artifacts.resolve(strict=True)
        timeline.source(folder, bundle="OctoBrowse-4.6", windows_report=packages["windows"])
        print("The local portable EXE, installer, source ZIP and checksums match.")


if __name__ == "__main__":
    main()
