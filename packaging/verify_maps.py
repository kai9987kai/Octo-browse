"""Replay the 4.5 preview records offline. Never load a binary or open a browsing profile."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "packaging"), str(ROOT)]
import verify_numbers as numbers  # noqa: E402
import verify_preview as trails  # noqa: E402
import verify_timeline as timeline  # noqa: E402
from table_checks import previous_launcher, previous_workflow  # noqa: E402
from examples.check_landings import receipt as landing_receipt  # noqa: E402
from examples.check_timeline_compatibility import verify_runs  # noqa: E402
from examples.check_timing_controls import verify as verify_timings  # noqa: E402
from examples.field_guide import manifest as guide_manifest  # noqa: E402
from examples.pause_guide import guide as pause_guide  # noqa: E402
from examples.pause_report import check as pause_check, report as pause_report  # noqa: E402
from examples.reading_exercise import guide as reading_exercise  # noqa: E402
from research.cortex import evolution  # noqa: E402
from research.cortex.audit import require  # noqa: E402

PROOF = ROOT / "docs/maps"
VERSION = "4.5"
TREE = "14164d0da9dd8a4168941bb92d921d0b8dd5bd15"
BASE_ZIP = "ed944045d1cb9056d07b8cb7bad9d38df594341a5eae00906048bc4be2305eea"
PLANS = {
    "PLAN.md": "d44a3dcd460613b0e5193c7f01c283e50a98560d3fbe958c84629c71e96e1f7d",
    "FOLLOWUP.md": "261b3ad2893a536454d32da5e1f4f1cdc568cf301421d8095696b0c44f3053f4",
    "CONTEXT.md": "10b66bd1a62624ee31a6f0e7932e5865fc12d006cf5a11be71b5c7836c782f3d",
    "CHOICES.md": "2c69c3b2d458ba4537c4abaa587058b1a23e685d418c3d761bff4a172950ea11",
    "ROUTES.md": "1cfc73085b32d7bbd2429c0e81e719edf8a434c0fba9bb22ad3293066afb0e0e",
    "READING.md": "187125c88231b0126a7893444908421b615471f4ec0a2fadfba5c44a0b5a3d48",
    "PAUSES.md": "0fe1e91c1fd2611d838d387b5c7b808106baf24c3ec1f9bc47b590a431fd0700",
}
WIDTHS = [1320, 1080, 865, 864, 863, 768, 641, 640, 639, 390, 360, 320]


def local(name: str) -> Path:
    path = PROOF / name
    require(path.parent == PROOF and path.resolve(strict=True) == path and path.is_file()
            and path.stat().st_size <= 2 << 20, "Missing, redirected or oversized preview record.")
    return path


def read(name: str) -> dict:
    return json.loads(local(name + ".json").read_bytes())


def commands(*, checkpoint: bool = False) -> dict[str, list[str]]:
    expected = numbers.commands()
    for minor in range(1, 5):
        version = f"4.{minor}"
        args = ["tests/upgrade_maps_smoke.py", f"<v{version}>"]
        if minor != 4:
            args.extend(("--version", version))
        expected[f"transfer4{minor}.console"] = args
    extra = {
        "inputs44": "-S -m research.cortex.evolution <v4.4>",
        "public44": "-m research.cortex.regression <v4.4>",
        "ferry": "-I -S examples/ferry_workspace.py --check",
        "field": "-I -S examples/check_field_reference.py",
        "previous44": "-I -S packaging/verify_numbers.py",
        "guards44": "-I -S packaging/check_number_controls.py",
        "retention44": "-I -S examples/check_timeline_compatibility.py --verify --numbers",
        "ridge": "-I -S examples/map_guide.py --check",
        "rebuild": "-I -S examples/ridge_workspace.py --check",
        "return": "-I -S examples/revision_map.py --example --check docs/maps/RETURN.html",
        "order": "-I -S examples/revision_map.py --example --row 9 --turn 2 --details --check docs/maps/ORDER.html",
        "replay": "-I -S tests/benchmark_maps.py --verify",
        "holds": "-I -S examples/pause_report.py --verify",
        "plot": "-I -S examples/pause_guide.py --check",
    }
    expected.update({key + ".console": value.split() for key, value in extra.items()})
    for name in ("alignment", "reflow", "revisions", "context", "choices", "reading_plan"):
        expected[f"repeat-{name}.console"] = ["-I", "-S", f"examples/check_{name}.py", "--verify"]
    browser = {
        "maps": "main.py --map-smoke", "panes45": "tests/live_map_smoke.py",
        "safety45": "tests/live_map_safety.py", "revisions45": "tests/live_revision_smoke.py",
        "journey45": "tests/live_journey_smoke.py", "lesson45": "tests/live_map_lesson.py",
        "pairs45": "tests/live_pair_review.py",
        "limits45": "tests/live_map_limits.py", "landings45": "tests/live_map_benchmark.py",
        "guide45": "-I examples/check_map_guide.py", "workshop44": "-I examples/check_ferry_workspace.py",
        "workshop45": "-I examples/check_ridge_workspace.py", "stall45": "tests/live_map_lesson.py --stall",
        "plan45": "tests/live_reading_plan.py", "queue45": "tests/live_map_queue.py",
        "plot45": "-I examples/check_pause_guide.py",
    }
    if not checkpoint:
        expected["repeat-reading_routes.console"] = ["-I", "-S", "examples/check_reading_routes.py", "--verify"]
        for key, page in (("stops", "reading_exercise"), ("home", "field_guide")):
            expected[key + ".console"] = ["-I", "-S", f"examples/{page}.py", "--check"]
            browser[key + "45"] = f"-I examples/check_{page}.py"
        browser["routes45"] = "tests/live_reading_routes.py"
    for display in ("windows", "offscreen"):
        expected.update({key + "." + display: args.split() for key, args in browser.items()})
    return expected


def upgrade(items: list, previous: str) -> None:
    timeline.upgrade(items, previous, current=VERSION)
    for key, names in (("round_trip", {"settings.json", "trip.octopagesx", "time.html"}),
                       ("maps", {"guide.octopages", "guide.octopagesx", "counts.html", "order.html"})):
        expected = items[1][key]
        require(expected.keys() == names and all(re.fullmatch("[0-9a-f]{64}", v) for v in expected.values())
                and all(row[key] == expected for row in items[1:]), f"Changed {key} files across a rollback.")
    require(items[1]["maps"]["guide.octopages"] == "bdbbbd40900fb004f8ae8cfd23a553388770615e51af82891663baea6eecef8e",
            "Unexpected plain archive.")


def finite(value: object) -> bool:
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def drawing(data: dict) -> None:
    for mode in ("offscreen", "windows"):
        for stage in ("before", "cached"):
            sample = data[stage][mode]
            values = sample["warm_and_cold_grab_ms"]
            require(sample["display"] == mode and sample["landmarks"] == 800 and len(values) == 12
                    and all(finite(n) for n in values) and statistics.median(values[1:]) == sample["warm_median_ms"],
                    "Invalid rendering sample.")
            limits(sample, mode)


def limits(item: dict, mode: str) -> None:
    scan = item["revisions"]
    require(item["display"] == mode and item["landmarks"] == 800 and finite(item["read_ms"])
            and len(item["filter_ms"]) == 6 and len(item["warm_and_cold_grab_ms"]) == 12
            and all(finite(x) for x in item["filter_ms"] + item["warm_and_cold_grab_ms"])
            and (scan["characters"], scan["rows"]) == (11_999_800, 20_000)
            and finite(scan["max_gap_ms"]) and finite(scan["total_ms"]) and scan["max_gap_ms"] <= scan["total_ms"]
            and type(scan["ticks"]) is int and scan["ticks"] > 0, "Incomplete limit test.")


def examples(items: list) -> None:
    require(items == [
        dict(file=f"{name}.html", widths=WIDTHS, states=24 if i == 0 else 1, keyboard_groups=3 if i == 0 else 0,
             local_requests=1, other_requests=0, pdf=True, painted=[1320, 768, 390])
        for i, name in enumerate(("RIDGE", "RETURN", "ORDER"))
    ], "Unexpected offline guide, layout, network or print result.")


def profiles(run: dict, baseline: dict, version: str) -> None:
    prior = baseline["profile_40"]
    current = run["profile_40"]
    require(run["legacy_profiles"] == baseline["legacy_profiles"], "Upgrade result differs from 4.4.")
    for source in ("3.7", "3.8", "3.9"):
        require(run["legacy_profiles"][source] == dict(
            unchanged_legacy_settings_fields=28 if source == "3.7" else 29,
            preserved_saved_versions=0 if source == "3.7" else 3, session_tabs=3, active_index=2, workspaces=1,
            anchored_notes=1, history_visits=2, unchanged_index_refresh_writes=0, separate_saved_pages=True,
        ), "Lost a legacy settings field or saved version.")
    phases = ["seed", "disabled", "enabled", "rollback", "return", "clean"]
    versions = ["4.0", version, version, "4.0", version, "4.0"]
    require([row["phase"] for row in current["roundtrip"]] == phases and all(
        r["settings_fields"] == 33 and r["saved"] == r["notes"] == 3 and r["index_writes"] == 0
        and r["restore_undo"] is True for r in current["roundtrip"]), "Unexpected 4.0 profile.")
    require(current["roundtrip"] == [dict(row, version=v) for row, v in zip(prior["roundtrip"], versions, strict=True)],
            "4.0 rollback differs from the benchmark.")
    for direction in ("from_40", "to_40"):
        row = current[direction]
        record = row["identity_after_export_import_and_reopen"]
        digest = record["content_sha256"]
        require(row["pages_first"] is (direction == "from_40") and re.fullmatch("[0-9a-f]{64}", digest)
                and record == dict(boards=2, card_links=5, notes=4, versions=4, present=3, lost=1,
                                   content_sha256=digest), "Changed transfer identity.")
    graphics = run["graphics_context_diagnostics"]
    require(len(graphics) == len(set(graphics)) and all(
        k in run["cases"] and k.endswith(".offscreen") for k in graphics), "Invalid graphics diagnostics.")


def matrix(data: dict) -> None:
    step = evolution.maps_release()
    before, added = step["prior_tests"], step["added_tests"]
    require(data["version"] == step["version"] == VERSION and data["base"] == step["base"] == evolution.NUMBERS_RELEASE
            and data["tree"] == TREE and data["files"] == 712 and data["source_sha256"] == BASE_ZIP
            and before == 1015 and added > 0, "Invalid 4.4 comparison.")
    ref = data["reference"]
    require((ref["reference"], ref["current"], ref["legacy_tests"], ref["current_tests"], ref["modules"],
             ref["signatures"], ref["public_declarations"], ref["test_files_checked"])
            == ("4.4", VERSION, before, before + added, 124, 1391, 1545, 135)
            and not any(ref[k] for k in ("lost_or_changed_tests", "changed_test_files",
                                         "changed_signatures", "changed_declarations")), "Recorded regression.")
    for name, totals in {"features": (102, 106), "menus": (100, 104), "commands": (91, 95),
                         "shortcuts": (39, 39)}.items():
        values = ref["inventory"][name]
        require((values["before"], values["after"]) == totals and not values["missing"]
                and len(values["added"]) == totals[1] - totals[0], f"Unexpected {name}.")
    baseline = data["baseline"]
    timeline.check_run(baseline, numbers.commands(), before)
    profiles(baseline, numbers.read("validation")["environments"][0], "4.4")
    require(data["commands"] == commands() and len(data["commands"]) == 176, "Different suite.")
    envs = data["environments"]
    require(len(envs) == 4 and {(r["python"], r["qt"]) for r in envs} == timeline.PLATFORMS,
            "Incomplete Python or Qt matrix.")
    for run in envs:
        timeline.check_run(run, data["commands"], before + added)
        profiles(run, baseline, VERSION)
        for old in ("4.1", "4.2", "4.3", "4.4"):
            upgrade(run["upgrade"][old], old)
        for mode in ("offscreen", "windows"):
            examples(run["guide"][mode])
            limits(run["limits"][mode], mode)
            require(run["workshop"][mode]["other_requests"] == 0, "Unexpected external request in 4.4 lesson.")
            switched(run["queue"][mode])
            require(run["plot"][mode] == dict(
                widths=WIDTHS, views=24, plotted_values=432, arrow_groups=3, explanations=2,
                pdf=True, local_requests=1, other_requests=0,
            ), "The scroll guide has missing or unexpected output.")
            require(run["ridge"][mode] == dict(
                missing_after=0, added=4, undone=4, counts=[1, 1, 0, 0, 1, 1], crossing_version=5,
                draft_preserved=True, first=2, protected=6, preserved_inputs=7, other_requests=0,
                report_sha256="00a06a9e69735d4d80cb2593e39ea0357822609ca53269a545931a35916f718b",
            ), "Inconsistent Ridge Line restore, undo, inspection or report.")
            require(run["renderers"][mode]["display"] == mode and run["renderers"][mode]["landings"] == 144
                    and run["renderers"][mode]["external_requests"] == 0, "Incomplete renderer measurements.")
    first = data["checkpoint"]
    require(len(first) == 4 and {(r["python"], r["qt"]) for r in first} == timeline.PLATFORMS
            and all(a["started"] < b["started"] for a in first for b in envs),
            "Missing the complete earlier preview or invalid chronology.")
    previous = commands(checkpoint=True)
    require(len(previous) == 167 and all(data["commands"].get(k) == v for k, v in previous.items()),
            "Missing earlier browser checks.")
    for run in first:
        timeline.check_run(run, previous, 1137)
        profiles(run, baseline, VERSION)
    history(data)
    display_scale(data)
    edits_and_saves(data)


def edits_and_saves(data: dict) -> None:
    """Check the extra enumeration and the file left on disk in each real lock case."""
    edits = data["route_edits"]
    require(edits == dict(
        seed=451007, inputs="f76dd7bbbccb477386d74f9bd1f57d653a8c743617a1516f912e68b721a59b14",
        histories=420, candidates=121920, order_witnesses=1774, after_adjustment=964, edits=5040,
        menus=30325, counts=45360, ties=1038, removals=2887, changed_from_default=3438, adjustments=1038,
    ), "Different edit histories. Run examples/check_route_edits.py --verify.")
    writes = data["settings_writes"]
    require(len(writes) == len(data["environments"]) == 4, "Missing settings checks.")
    original = hashlib.sha256(b'{"bookmarks":["original"]}').hexdigest()
    saved = "8441c7182fabb1799fd98da97dfee31e1ad7854ea34f6d6acdd457828d27a065"
    for series, run in zip(writes, data["environments"], strict=True):
        focus = series["focused_settings"]
        require(all(series[k] == run[k] for k in ("python", "pyqt", "qt"))
                and focus["exit"] == 0 and finite(focus["seconds"]) and focus["seconds"] > 0
                and focus["cmd"] == "-m unittest discover -s tests -p test_settings*.py -v".split(),
                "Settings command failed or used a different runtime.")
        for version in ("4.4", "checkpoint", "4.5"):
            fixed = version == "4.5"
            codes = {"open": [0], "collision": [0], "brief": [5, 0] if fixed else [5],
                     "lasting": [5] * (4 if fixed else 1)}
            cases = series[version]
            require(cases.keys() == codes.keys() and cases["collision"]["unrelated_preserved"] is fixed,
                    "Missing file case or unrelated temporary file changed.")
            for name, expected in codes.items():
                row = cases[name]
                success = expected[-1] == 0
                require(row["saved"] is success and row["codes"] == expected
                        and row["staged"] is (not fixed and not success)
                        and row["sha256"] == (saved if success else original)
                        and finite(row["ms"]) and row["ms"] > 0, "Unexpected settings outcome.")


def display_scale(data: dict) -> None:
    """Do not substitute a single successful viewport probe for the full Qt 6.8 rerun."""
    proof = data["qt_scale"]
    failed = {name + ".windows" for name in
              ("panes45", "safety45", "lesson45", "pairs45", "limits45", "landings45", "stall45", "queue45")}
    require(proof["rounded"] == "0.666667" and proof["exact"] == "0.6666666666666666" and proof["desktop"] is None
            and len(proof["failed_geometry"]) == len(failed) and set(proof["failed_geometry"]) == failed,
            "Different display settings or missing timeouts.")
    original = [r for r in data["earlier_runs"] if r["label"] == "trial45g-68"]
    require(len(original) == 1 and original[0]["cases"].keys() == commands(checkpoint=True).keys()
            and original[0]["cases"]["units.offscreen"]["tests"] == 1137
            and original[0]["failures"] == {name: 1 for name in failed | {"boards.offscreen"}},
            "Missing original Qt 6.8 attempt.")
    for run in data["checkpoint"] + data["environments"]:
        if run["qt"] == "6.8.2":
            require(all(run[key] == original[0][key] for key in ("host", "python", "qt", "pyqt", "webengine", "sqlite"))
                    and run["started"] > original[0]["started"] and run["windows_scale"] == proof["exact"],
                    "Different host or missing full display rerun.")
        else:
            require(run["windows_scale"] == proof["rounded"], "Unexpected reference scale.")
    probes = proof["probes"]
    require(set(probes) == {"rounded", "physical", "exact", "desktop", "desktop_zoom", "exact_zoom"},
            "Missing display controls.")
    for mode, probe in probes.items():
        old = mode == "rounded"
        samples = probe["samples"]
        require(probe["exit"] == int(old) and len(samples) == (1 if old else 2)
                and probe["criterion"] == ("physical" if mode == "physical" else "logical")
                and finite(probe["seconds"]) and 0 < probe["seconds"] < 600, "Unexpected geometry decision.")
        for index, rows in enumerate(samples):
            require(len(rows) == 2, "Missing pane.")
            for side, row in enumerate(rows):
                height, client, _, _, ratio, _, _ = row["js"]
                logical = abs(row["qt_h"] / row["zoom"] - height)
                physical = abs(row["qt_h"] * row["dpr"] - height * ratio)
                zoom = 1.25 if mode.endswith("_zoom") and index == 1 and side == 0 else 1
                require(height == client == row["map_h"] and row["zoom"] == zoom
                        and row["dpr"] == (1.5 if mode.startswith("desktop") else 1.0)
                        and abs(row["dpr"] * zoom - ratio) < 0.000001
                        and row["old_diff"] == round(logical, 4) and row["physical_diff"] == round(physical, 4)
                        and physical < 3 and (logical == 2 if mode in ("rounded", "physical") else logical < 1),
                        "Unexpected viewport or scale difference.")
    require(probes["rounded"]["samples"][0] == probes["physical"]["samples"][0],
            "Unmatched geometry comparison.")


def history(data: dict) -> None:
    """Validate the interrupted baseline, later checkpoints and any retries separately."""
    attempts = data["earlier_runs"]
    milestones = [
        ("baseline312", 109, 5, 1015), ("baseline312retry", 10, 4, None), ("baseline312retry2", 12, 1, None),
        ("trial45a-312", 32, 1, 1088), ("trial45b-312", 20, 1, 1097),
        ("trial45d-312", 154, 0, 1110), ("trial45e-312", 161, 0, 1126), ("trial45f-312", 53, 1, 1131),
    ]
    observed = [(trial["label"], len(trial["cases"]), len(trial["failures"]),
                 trial["cases"].get("units.offscreen", {}).get("tests")) for trial in attempts]
    require(observed[:len(milestones)] == milestones, "Missing early trial or incorrect sample size.")
    for trial in attempts:
        failures = {k: row["exit"] for k, row in trial["cases"].items() if row["exit"]}
        require(failures == trial["failures"] and trial["cases"] and set(trial["cases"]) <= data["commands"].keys(),
                "Different earlier attempt.")
    for run in data["checkpoint"] + data["environments"]:
        previous = [trial for trial in attempts[len(milestones):] if trial["started"] == run["started"]]
        if not previous:
            require("retried" not in run, "Unrecorded initial failure.")
            continue
        require(len(previous) == 1 and previous[0]["failures"].keys() == run["retried"].keys()
                and all(run["started"] < when for when in run["retried"].values())
                and all(run["cases"][k] == row for k, row in previous[0]["cases"].items() if not row["exit"]),
                "Retry has different controls or replaced a passing result.")


def queue(data: dict, *, before: bool = False) -> None:
    require(data == dict(external_requests=0, moves=[
        dict(driver=i % 2, row=n, stayed=before and i == 0, arrived=not before)
        for i, n in enumerate((3, 5, 2, 6))
    ]), "Inconsistent split results after delayed replies.")


def switched(data: dict, *, before: bool = False, cycles: int = 1) -> None:
    """Require a real opposing scroll after the delayed event. Holding both panes would fail."""
    require(data["external_requests"] == 0 and len(data["moves"]) == 4 * cycles, "Missing link movement.")
    for offset in range(0, 4 * cycles, 4):
        queue(dict(moves=data["moves"][offset:offset + 4], external_requests=0))
    case = data["handoff"]
    fields = ("source", "target", "reverse", "after_switch", "after_scroll", "expected")
    require(all(finite(case[key]) for key in fields)
            and type(case["notifications"]) is int and case["notifications"] > 0
            and abs(case["source"] - case["reverse"]) > 3
            and (abs(case["after_switch"] - case["reverse"]) < 2 if before else case["source"] == case["after_switch"])
            and abs(case["after_scroll"] - case["after_switch"]) > 5
            and abs(case["after_scroll"] - case["expected"]) < 2,
            "Unexpected movement at handoff or missing real scroll.")


def handoffs(data: dict) -> None:
    """Check the original failed setup and the two independent motion probes."""
    delay = data["late_signal"]
    require(delay["completed"] == 9 and delay["side"] == 1 and delay["before"] != delay["delivered"]
            and delay["reply_ms"] < delay["new_measure_ms"] < delay["signal_ms"] <= delay["held_ms"]
            and delay["dirty_at_hold"] is True, "Missing late notification.")
    for mode in ("windows", "offscreen"):
        case = data[mode]
        switched(case["before"], before=True)
        switched(case["after"])
        for key in ("source", "target", "reverse", "expected"):
            require(case["before"]["handoff"][key] == case["after"]["handoff"][key], "Different starting position.")
        require(len(case["repeats"]) == 3, "Missing repeated driver switches.")
        for result in case["repeats"]:
            switched(result, cycles=5)
        for phase in ("before", "after"):
            sample = case["separate"][phase]
            drift = abs(sample["original"] - sample["after_switch"])
            require(sample["events"] > 0 and sample["external_requests"] == 0
                    and abs(sample["original"] - sample["projection"]) > 20
                    and (drift > 20 if phase == "before" else drift == 0)
                    and abs(sample["after_genuine_scroll"] - sample["original"]) > 100,
                    "Different handoff result.")


def resources(data: dict) -> None:
    """Verify the sample sizes and arithmetic without imposing a speed threshold."""
    require(data["repeats"] == 5 and data["python"] == "3.12.10" and data["platform"] == "Windows",
            "Different resource run.")
    require([(m["blocks"], m["characters_per_page"]) for m in data["maps"]] == [(12, 384), (800, 120000)],
            "Different map sizes.")
    groups = [m[step] for m in data["maps"] for step in ("build", "project_1000")]
    for name, counts in {"example": (6, 6511, 118, 21), "repeated": (250, 2399500, 80000, 320),
                         "distinct": (100, 11999800, 20000, 20000)}.items():
        row = data["saved"][name]
        require(tuple(row[k] for k in ("versions", "characters", "occurrences", "paragraphs")) == counts,
                "Different revision inputs.")
        groups.extend((row["scan"], row["filter"]))
    groups.append(data["saved"]["repeated"]["context"])
    for item in groups:
        peak, live = item["peak_python_bytes"], item["retained_python_bytes"]
        require(type(peak) is type(live) is int and peak >= live >= 0, "Invalid allocation counts.")
        for key, summary in (("cpu_ms", "median_cpu_ms"), ("wall_ms", "median_ms")):
            times = item[key]
            require(len(times) == 5 and all(finite(ms) for ms in times)
                    and (key == "cpu_ms" or min(times) > 0) and item[summary] == statistics.median(times),
                    "Invalid resource timing.")


def errors(sample: dict, count: int) -> None:
    require(sample.keys() == {"proportional", "two_points", "matched"} and count > 0, "Missing comparison.")
    for item in sample.values():
        require(item["n"] == count, "Unequal probe counts.")
        for unit in ("css_pixels", "viewports"):
            metrics = item[unit]
            require(all(finite(value) for value in metrics.values())
                    and metrics["median"] <= metrics["p95"] <= metrics["max"], "Invalid error distribution.")


def paired_results(alignment: dict, reflow: dict) -> None:
    """Keep abstentions, outliers, both directions and the two simpler controls visible."""
    families = alignment["families"]
    require(len(families) == 11 and families["unrelated"]["counts"]["declined"] == 12
            and all(v["counts"]["mispaired"] == 0 for v in families.values()), "Changed alignment exclusions.")
    errors(alignment["changed_unseen"], 2490)
    for row in families.values():
        if row["counts"]["pairs"]:
            errors(row["used"], 2 * row["counts"]["pairs"])
            errors(row["unseen"], row["unseen"]["matched"]["n"])
            if row["excluded"]:
                errors(row["excluded"], row["excluded"]["matched"]["n"])
    require(reflow["families"]["unrelated"]["counts"]["declined"] == 32
            and reflow["families"]["homonym"]["counts"]["wrong_anchor"] == 256, "Changed ambiguity evidence.")
    for key, group in reflow["families"].items():
        if key == "unrelated":
            continue
        counts = group["counts"]
        n = 1994 if key == "equal" else 1966
        require(counts["probes"] == n and n + counts["off_page"] == 2048
                and counts["declined"] == 0 and 0 <= counts["paused"] < n, "Changed reflow probes.")
        errors(group["all"], n)
        errors(group["allowed"], n - counts["paused"])
        for direction in ("forward", "reverse"):
            errors(group[direction], n // 2)
    for k, n in (("all", 13762), ("forward", 6881), ("reverse", 6881), ("allowed", 10991)):
        errors(reflow["automatic"][k], n)
    for k in ("proportional", "two_points"):
        pair = reflow["paired"][k]
        low, high = pair["ci95"]
        require(pair["pairs"] == 224 == sum(pair[key] for key in ("positive", "zero", "negative"))
                and low <= pair["mean_pair_median_error_saved_px"] <= high and pair["negative"] > 0,
                "Missing or invalid paired control.")


def studies(reports: dict) -> None:
    for name, expected in PLANS.items():
        raw = local(name).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(raw).hexdigest() == expected, f"Changed plan {name}.")
    alignment, reflow = reports["alignment"], reports["reflow"]
    require(alignment["protocol_lf_sha256"] == PLANS["PLAN.md"]
            and (alignment["page_pairs"], alignment["linked"]) == (132, 120)
            and alignment["changed_unseen"]["matched"]["n"] == 2490
            and len(alignment["targets"]) == 5 and all(alignment["targets"].values()),
            "Changed reference alignment control.")
    require(reflow["plan_lf_sha256"] == PLANS["FOLLOWUP.md"] and (reflow["seed"], reflow["pairs_per_family"])
            == (450627, 32) and len(reflow["families"]) == 10 and len(reflow["targets"]) == 3
            and all(reflow["targets"].values()), "Changed uneven-layout control.")
    paired_results(alignment, reflow)
    revisions, context = reports["revisions"], reports["context"]
    rows = list(revisions["cases"].values())
    require(revisions["protocol_lf_sha256"] == PLANS["PLAN.md"] and revisions["all_checks_matched"] is True
            and [sum(row[k] for row in rows) for k in ("intervals", "citations", "paragraph_histories",
                                                       "count_variations", "endpoint_count_missed")]
            == [19967, 178402, 86959, 7640, 1940], "Inconsistent paragraph history.")
    require(context["plan_lf_sha256"] == PLANS["CONTEXT.md"] and context["all_checks_matched"] is True
            and context["observations"] == dict(declined=15184, empty=2956, exact_locations=20460,
                                                histories=1296, later_occurrences=3616, references=19008,
                                                sequences=15296, supported=3824), "Changed section evidence.")
    results = reports["choices"]
    cases = results["lengths"]
    require(results["plan_lf_sha256"] == PLANS["CHOICES.md"] and results["mismatches"] == 0
            and (results["swaps"], results["fixed"], results["descending"]) == (2**32, 2**31, 800)
            and [r["length"] for r in cases] == list(range(1, 7))
            and all(r["permutations"] == math.factorial(r["length"]) and
                    r["trials"] == r["permutations"] * (1 + r["length"]**2) for r in cases)
            and [sum(r.get(k, 0) for r in cases) for k in
                 ("trials", "several_orders", "candidates", "selected_ties", "other_ties")]
            == [30240, 9169, 201602, 9993, 11578], "Missing order or tied pair.")
    reading(reports["reading"])
    reading_routes(reports["routes"], reports["reading"])
    route_costs(reports["route-costs"])
    drawing(reports["drawing"])
    for name in ("resources", "resources-repeat"):
        resources(reports[name])
    verify_runs(reports["compatibility"], reports["repeat"], before="4.4", after=VERSION)
    verify_timings(reports["timing"], maps=True)


def reading(data: dict) -> None:
    panels = data["panels"]
    totals = dict(histories=9324, cases=27736, subsets=202235, disjoint_reasons=43458, reads=98930,
                  full=133342, endpoints=4510, spaced=19530, shorter=20907, several=5988, solutions=34510,
                  alternative_sets=122396, accepted_choices=137516)
    require(data["plan_lf_sha256"] == PLANS["READING.md"] and data["mismatches"] == 0
            and data["editions"] == ["", "A", "B", "AB", "BA", "AAB"]
            and [p["histories"] for p in panels] == [6**n for n in range(2, 6)]
            and all(p.keys() == totals.keys() and all(type(v) is int and v >= 0 for v in p.values())
                    and p["subsets"] == p["cases"] * 2**(n - 2) and p["full"] == p["cases"] * n
                    and p["reads"] == 2 * p["cases"] + p["disjoint_reasons"]
                    for n, p in enumerate(panels, 2))
            and totals == data["total"] == {key: sum(p[key] for p in panels) for key in totals},
            "Reading plan controls or coverage changed.")


def route_costs(data: dict) -> None:
    """Check the recorded warm runs, including every sample, independently of the reported medians."""
    fixed = {"endpoints": (2, 1), "multiple": (85, 2 * 3 ** 82), "requested": (86, 2 * 3 ** 81),
             "all_dates": (250, 1), "alternating": (250, 1)}
    inputs = ("examples/check_reading_routes.py", "octobrowse/reading_plan.py", "octobrowse/reading_routes.py")
    require(data["platform"] == "Windows" and data["python"] == "3.12.10" and data["saves"] == 250
            and data["cases"].keys() == fixed.keys()
            and data["inputs_lf_sha256"] == {
                (ROOT / name).name: hashlib.sha256((ROOT / name).read_text("utf-8").encode()).hexdigest()
                for name in inputs
            }, "Missing or different route measurement inputs.")
    for name, (visits, count) in fixed.items():
        result = data["cases"][name]
        raw = result["samples_ns"]
        require((result["visits"], result["solutions"]) == (visits, count)
                and len(raw) == 50 and all(type(t) is int and 0 < t < 60_000_000_000 for t in raw)
                and type(result["peak_python_bytes"]) is int and result["peak_python_bytes"] > 0
                and result["median_ms"] == statistics.median(raw) / 1e6
                and result["p95_ms"] == sorted(raw)[47] / 1e6, "Changed costs or results for reading choices.")


def reading_routes(data: dict, original: dict) -> None:
    """Link all requests to the original scopes. Check the interaction example separately."""
    totals = dict(histories=9324, scopes=27736, requests=202235, every=840269, some=22474, extra=130385,
                  solutions=213865, ties=10844, minimum_visits=851113, append_visits=863501,
                  fewer=12388, no_single_swap=0, stop_menus=894003)
    panels = data["panels"]
    require(data["plan_lf_sha256"] == PLANS["ROUTES.md"] and data["mismatches"] == 0
            and len(panels) == len(original["panels"]) == 4
            and all(p.keys() == totals.keys() and all(type(v) is int and v >= 0 for v in p.values())
                    and (p["histories"], p["scopes"], p["requests"]) == (r["histories"], r["cases"], r["subsets"])
                    and p["requests"] * n == p["every"] + p["some"] + p["extra"]
                    and 0 <= p["fewer"] <= p["append_visits"] - p["minimum_visits"]
                    for n, (p, r) in enumerate(zip(panels, original["panels"], strict=True), 2))
            and totals == data["total"] == {key: sum(p[key] for p in panels) for key in totals},
            "Incomplete constrained reading plans or different visit counts.")
    require(data["large"] == dict(saves=250, minimum=85, plans=3 ** 82 * 2, unchanged=2, all_included=250),
            "Inconsistent full-library optimum.")
    examples = {
        "original": dict(plans=3, stops=[1, 3, 5, 6], through=[3, 1, 2, 2, 1, 3]),
        "v2": dict(plans=1, stops=[1, 2, 4, 6], through=[1, 1, 0, 1, 0, 1]),
        "v5": dict(plans=1, stops=[1, 3, 5, 6], through=[1, 0, 1, 0, 1, 1]),
        "v2+v5": dict(plans=2, stops=[1, 2, 3, 5, 6], through=[2, 2, 1, 1, 2, 2]),
    }
    require(data["coordinated"] == dict(examples=examples, totals=dict(
        requests=48, solutions=69, ties=18, extra=48, every=198, some=42, scopes=1, append_visits=240,
        minimum_visits=219, stop_menus=312, no_single_swap=4, fewer=19,
    )), "Incorrect interaction between choices.")


STUDIES = ("alignment", "reflow", "revisions", "context", "choices", "reading", "routes", "drawing",
           "resources", "resources-repeat", "compatibility", "repeat", "timing", "route-costs")


def verify_repeats(display: str) -> None:
    """Both runs must stand on their own. Compare every observation except elapsed time."""
    first, second = read("pauses-" + display), read("repeat-" + display)
    for data in (first, second):
        pause_check(data)
        for row in data["readings"]:
            del row["observed_ms"]
    require(first == second and first["display"] == display, "Different positions in the second pause test.")


def landings(matrix_data: dict) -> None:
    """Look up fixed filenames independently of the contents of any JSON file."""
    environments = {("3.12", "6.12"): "312", ("3.13", "6.8"): "68",
                    ("3.10", "6.12"): "310", ("3.13", "6.12"): "313"}
    paths = []
    snapshots = [("renderer", run) for run in matrix_data["checkpoint"]]
    snapshots.extend(("renderer-final", run) for run in matrix_data["environments"])
    for prefix, run in snapshots:
        group = environments[run["python"].rsplit(".", 1)[0], run["qt"].rsplit(".", 1)[0]]
        for mode in ("windows", "offscreen"):
            file = local(f"{prefix}-{group}-{mode}.json")
            record = json.loads(file.read_bytes())
            require(all(run[k] == record[k] for k in ("python", "qt", "webengine", "pyqt"))
                    and record["display"] == mode and record["external_requests"] == 0
                    and record["unrelated_declined"] is True and len(record["readings"]) == 144,
                    "Wrong renderer or incomplete reading positions.")
            actual = hashlib.sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            require(run["renderers"][mode]["sha256"] == actual, "Different renderer outputs.")
            paths.append(file)
    paths.extend(local(f"renderer-first-{mode}.json") for mode in ("windows", "offscreen"))
    require(landing_receipt(sorted(paths)) == read("landings"), "Different paired landing calculations.")
    for display in ("windows", "offscreen"):
        verify_repeats(display)
    require(pause_report() == read("pauses") and local("PAUSES.html").read_bytes() == pause_guide().encode("utf-8"),
            "The pause measurements or the field guide have changed.")


def launchers(records: dict) -> None:
    """Validate the observed target and argument of every Windows demo wrapper."""
    lessons = {"boards": ("research-demo", 0), "cortex": ("cortex-demo", 1), "temporary": ("temporary", 2),
               "trails": ("trails-demo", 2), "timeline": ("timeline-demo", 3), "numbers": ("numbers-demo", 4),
               "map": ("map-demo", 5)}
    require(len(records) == len(lessons), "Missing launcher.")
    for name, (mode, first) in lessons.items():
        file = ROOT / "packaging" / f"try_{name}.cmd"
        require(file.resolve(strict=True) == file and file.is_file(), "Redirected launcher.")
        record = records[file.name]
        choices = [[f"OctoBrowse-4.{minor}.exe", "--" + mode] for minor in range(first, 6)]
        choices.append(["python.exe", "main.py|--" + mode])
        raw = previous_launcher(file, mode)
        require(record == dict(sha256_lf=hashlib.sha256(raw).hexdigest(), recorded=choices),
                "Launcher or selected argument differs.")


def ci_controls(record: dict) -> None:
    """The exit-code simulations are separate from every real browser run."""
    workflow = ROOT / ".github/workflows/quality.yml"
    require(workflow.resolve(strict=True) == workflow and workflow.is_file(), "Missing workflow.")
    text = previous_workflow(workflow.read_text("utf-8"))
    require(hashlib.sha256(text.encode()).hexdigest() == record["workflow_lf_sha256"], "Different workflow.")
    lines = [line.strip() for line in text.split("  windows:\n", 1)[-1].splitlines() if line.strip()]
    steps = record["commands"]
    start = lines.index("python main.py --map-smoke")
    require(len(set(steps)) == len(steps) == 18 and lines[start:start + 2 * len(steps)] ==
            [line for step in steps for line in (step, "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }")],
            "Missing command or unchecked exit.")
    trials = record["simulated"]
    require(len(trials) == 2 * (len(steps) + 1) and {(r["version"].split(".")[0], r["fail_at"]) for r in trials}
            == {(major, i) for major in ("5", "7") for i in range(len(steps) + 1)},
            "Incomplete PowerShell simulations.")
    for r in trials:
        i = r["fail_at"]
        require(type(i) is int and r["exit"] == (80 + i if i else 0)
                and r["visited"] == list(range(1, (i or len(steps)) + 1)),
                "Unexpected step after a failure.")


def development(data: dict) -> None:
    """Keep the early failures separate from the later, frozen browser checks."""
    runs = data["series"]
    rows = [item for group in runs.values() for item in group.values()]
    require((data["python"], data["qt"], data["webengine"]) == ("3.12.10", "6.12.1", "6.140.1")
            and len(runs) == 108 and data["attempts"] == len(rows) == 153
            and data["failed"] == sum(r["exit"] != 0 for r in rows) == 38
            and all(r["exit"] in (0, 1) and 0 < r["seconds"] < 600 for r in rows),
            "Invalid development trial totals.")
    for mode, number in (("windows", 4), ("offscreen", 3)):
        require(runs[f"queuebefore{number}"][mode]["exit"] == 1 and runs["queueafter1"][mode]["exit"] == 0
                and runs["raceafter2"][mode]["exit"] == 0 and runs["lessonstall3"][mode]["exit"] == 0
                and runs[f"gaps{number - 1}"][mode]["exit"] == 0 and runs[f"paints{number + 2}"][mode]["exit"] == 0,
                "Missing scroll or guide regression case.")
    require(runs["racebefore"]["offscreen"]["exit"] == runs["lessonstall1"]["windows"]["exit"] == 1,
            "Expected the original delayed-scroll or stalled-GUI failure.")


def field_guide(data: dict) -> None:
    """Keep the later offline menu checks separate from the frozen application run."""
    require(data["pages_lf_sha256"] == guide_manifest(), "Different field guide or example pages.")
    for name in ("field_guide.py", "check_field_guide.py"):
        source = ROOT / "examples" / name
        require(source.resolve(strict=True) == source and source.is_file() and source.stat().st_size < 1 << 20
                and hashlib.sha256(source.read_text("utf-8").encode()).hexdigest() == data["scripts_lf_sha256"][name],
                "Different guide checker.")
    runs = data["runs"]
    platforms = {("source", py, qt) for py, qt in timeline.PLATFORMS} | {("portable", "3.12.10", "6.12.1")}
    require(len(runs) == 10 and {(r["layout"], r["python"], r["qt"], r["display"]) for r in runs}
            == {(*platform, mode) for platform in platforms for mode in ("windows", "offscreen")},
            "Missing field guide checks.")
    for run in runs:
        count = run["results"]["local_requests"]
        expected = dict(widths=[1320, 960, 865, 864, 863, 768, 721, 720, 719, 390, 360, 320], links=13, returns=13,
                        keyboard=5, prints=4, groups=[13, 5, 6, 2], local_requests=count, other_requests=0)
        require(type(run["exit"]) is int and run["exit"] == 0 and type(count) is int and 14 <= count <= 27
                and finite(run["seconds"]) and 0 < run["seconds"] < 600
                and json.dumps(run["results"], sort_keys=True) == json.dumps(expected, sort_keys=True),
                "Different navigation, keyboard, layout, print or request result.")


def exercise(data: dict) -> None:
    """Rebuild all 64 plans and check the separate, later browser runs."""
    names = ("octobrowse/reading_plan.py", "octobrowse/revision_map.py", "octobrowse/ridge_lesson.py",
             "octobrowse/ridge_article.py", "examples/reading_exercise.py", "examples/check_reading_exercise.py",
             "docs/maps/STOPS.html")
    inputs = {}
    for name in names:
        path = ROOT / name
        require(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size < (1 << 20),
                "Invalid exercise source.")
        inputs[name] = hashlib.sha256(path.read_text("utf-8").encode()).hexdigest()
    require(data["inputs_lf_sha256"] == inputs and local("STOPS.html").read_bytes() == reading_exercise().encode(),
            "Reading exercise differs from the checked version.")
    runs = data["runs"]
    require(len(runs) == 8 and {(r["python"], r["qt"], r["display"]) for r in runs}
            == {(py, qt, display) for py, qt in timeline.PLATFORMS for display in ("windows", "offscreen")},
            "Incomplete exercise runs.")
    expected = dict(widths=[1320, 960, 801, 800, 799, 768, 661, 660, 659, 390, 360, 320],
                    plans=64, checks_per_width=176, shortest=9, keyboard=6, toggles=19, pdf=True,
                    local_requests=1, other_requests=0)
    for run in runs:
        require(type(run["exit"]) is int and run["exit"] == 0
                and finite(run["seconds"]) and 0 < run["seconds"] < 600
                and json.dumps(run["results"], sort_keys=True) == json.dumps(expected, sort_keys=True),
                "Changed exercise choices, interactions, print result or requests.")


def documentation(intervals: dict) -> None:
    source = local("README.md").read_text("utf-8")
    commands = [s for block in source.split("```bash\n")[1:]
                for s in block.split("```")[0].strip().splitlines() if s.startswith("python ")]
    samples = source.split("```python\n")[1:]
    require(len(commands) == len(set(commands)) == 14 and len(samples) == 1
            and intervals.keys() == {*commands, "python_example"}, "Unverified documentation commands.")
    program = samples[0].split("```")[0]
    require(intervals["python_example"] == dict(exit=0, program_sha256=hashlib.sha256(program.encode()).hexdigest())
            and all(intervals[cmd]["exit"] == 0 and re.fullmatch("[0-9a-f]{64}", intervals[cmd]["stdout_sha256"])
                    for cmd in commands), "Incomplete documentation check.")


def offline(data: dict) -> None:
    timeline.disposable(data, maps=True)
    launchers(data["launchers"])
    ci_controls(data["ci_exit_controls"])
    for mode in ("windows", "offscreen"):
        item = data["delayed_scroll"][mode]
        queue(item["before"], before=True)
        queue(item["after"])
    documentation(data["documentation"])
    legacy = data["legacy_comparison"]
    compared = [k for group in legacy["groups"].values() for k in group]
    require(legacy["baseline"] == "4.4" and legacy["candidate"] == "4.5" and legacy["unchanged_commands"] == 111
            and len(compared) == 114 and set(compared) == numbers.commands().keys()
            and "unknown" not in legacy["groups"], "Unexplained difference in the prior workflows.")
    require(set(legacy["groups"]["versioned_wrapper"]) ==
            {f"transfer4{minor}.console" for minor in (1, 2, 3)}, "Unexpected transfer comparison.")


def windows(reports: dict, folder: Path | None = None) -> None:
    info = reports["windows"]["application_inputs"]
    trails.application(info, maps=True)
    trails.packages(reports, folder, maps=True)
    prior = numbers.read("windows")["application_inputs"]
    require(info["python_sources"] == prior["python_sources"] + len(evolution.maps_release()["new_inputs"])
            and info["assets"] == prior["assets"] and info["deferred_imports"] == prior["deferred_imports"],
            "Incorrect package input inventory.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--artifacts", type=Path, help="Also check all three local packages against this source.")
    args = cli.parse_args()
    validation = read("validation")
    matrix(validation)
    studies({key: read(key) for key in STUDIES})
    landings(validation)
    development(read("iterations"))
    handoffs(read("handoffs"))
    offline(read("offline"))
    exercise(read("stops"))
    field_guide(read("field-guide"))
    packages = {name: read(name) for name in timeline.WINDOWS}
    windows(packages, args.artifacts)
    print("Checked the recorded 4.5 matrix, upgrade paths, study controls, landings and Windows package results.")
    if args.artifacts:
        folder = args.artifacts.resolve(strict=True)
        timeline.source(folder, bundle="OctoBrowse-4.5", windows_report=packages["windows"])
        print("The local portable EXE, installer, source and checksum records match.")
