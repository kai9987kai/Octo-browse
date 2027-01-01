"""Check 4.2 preview evidence offline, optionally hashing the two Windows binaries without executing them."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from research.cortex import audit, evolution  # noqa: E402
from research.cortex.audit import require  # noqa: E402

PROOF = ROOT / "docs/trails"
MODES = {"--smoke-test", "--demo-smoke", "--workflow-smoke", "--cortex-smoke", "--trails-smoke", "--temporary-smoke"}
EXE = "OctoBrowse-4.2.exe"
SETUP = "OctoBrowse-4.2-Setup.exe"


def read(name: str):
    path = PROOF / (name + ".json")
    require(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size < 1 << 20,
            "Missing, redirected or oversized result.")
    return json.loads(path.read_bytes())


def matrix(data: dict, searches: list) -> None:
    source = data["source"]
    require(source["commit"] == evolution.BASE and source["reference_files"] == 466
            and source["verified_prior_artifacts"] == 29, "Different baseline.")
    baseline = data["baseline"]
    original = baseline["cases"]
    # Retain the initial invocation with the incorrect v4.0 argument.
    require(len(original) == 46 and original["units.offscreen"]["tests"] == 706
            and [k for k, v in original.items() if v["exit"]] == ["signatures.console"]
            and original["signatures.console"]["cmd"][-1] == "<v4.0>", "Baseline history changed.")
    rerun = baseline["retry"]["signatures.console"]
    require(rerun["cmd"][-1] == "<v3.9>" and rerun["result"]["signatures_checked"] == 615
            and not rerun["result"]["incompatible"], "Missing signature retry.")
    reference = data["reference"]
    require((reference["legacy_tests"], reference["current_tests"], reference["test_files_checked"],
             reference["signatures"], reference["public_declarations"]) == (706, 839, 85, 847, 1047)
            and not any(reference[k] for k in ("lost_or_changed_tests", "changed_test_files",
                                               "changed_signatures", "changed_declarations")), "Regression found.")
    expected = {"features": (93, 97), "menus": (93, 96), "commands": (84, 87), "shortcuts": (39, 39)}
    for key, sizes in expected.items():
        item = reference["inventory"][key]
        require((item["before"], item["after"]) == sizes and not item["missing"], f"Missing {key}.")
    groups = data["groups"]
    require({k: len(v) for k, v in groups.items()} == {
        "unit_and_coverage": 3, "existing_browser": 25, "cortex": 18, "preview": 17,
    }, "Different suite coverage.")
    cases = {n for values in groups.values() for n in values}
    require(len(cases) == 63 and cases == data["commands"].keys()
            and cases - set(groups["preview"]) == original.keys(), "Different checks.")
    envs = data["environments"]
    require(len(envs) == 4 and {(e["python"], e["qt"]) for e in envs} == {
        ("3.10.22", "6.12.1"), ("3.12.10", "6.12.1"), ("3.13.14", "6.8.2"), ("3.13.14", "6.12.1")
    }, "Incomplete local matrix.")
    for e, replay in zip(envs, searches, strict=True):
        results = e["cases"]
        unit = results["units.offscreen"]
        require(cases == results.keys() and all(not t["exit"] and t["seconds"] > 0 for t in results.values())
                and unit["tests"] == 839 and unit["verdict"] == "OK", "Missing or failing check.")
        for name, floor in (("octobrowse", 90), ("octobrowse_ui", 80)):
            count = results[f"coverage-{name}.console"]["total"].split()[-1]
            require(int(count.rstrip("%")) >= floor, "Coverage below threshold.")
        phases = e["profile_41"]
        require([p["phase"] for p in phases] == ["seed", "send", "legacy-edit", "merge", "rollback", "return"]
                and len({p["preferences_sha256"] for p in phases}) == 1
                and len({p["settings_sha256"] for p in phases[3:]}) == 1
                and all(p["current_version"] == 2 for p in phases)
                and all((p["notes"], p["boards"], p["copies"]) == (2, 2, 3) for p in phases[3:]),
                "Profile round trip changed.")
        require((e["python"], e["sqlite"]) == (replay["python"], replay["sqlite"])
                and replay["versions"] == ["4.1", "4.2"] and replay["seed"] == 42027
                and replay["groups"] == searches[0]["groups"] and len(replay["groups"]) == 4
                and all(g["searches"] == 2500 and g["returned"] == 24945 for g in replay["groups"].values()),
                "Different ordered-search comparison.")
    for guide in [data["offscreen_guide"], *(e["guide"] for e in envs)]:
        require(guide["checks"] == 60 and guide["keyboard"] and guide["expanded_reports"] == 6
                and len(set(guide["widths"])) == 15 and guide["selections"] == {
                    "match": [2, 5, 0], "changes": [6, 5, 6], "latest": [2, 2, 0], "all": [6, 5, 6]}
                and guide["local_requests"] == 1 and not guide["other_requests"] and guide["paints_checked"] == 4,
                "Missing offline guide verification.")
    science = data["offline_replay"]
    require(len(science) == 15 and all(c["exit"] == 0 for c in science.values())
            and science["reproduce"]["citations"] == 355976 and science["audit_controls"]["negative_controls"] == 40
            and science["review_checks"]["matched_reference"], "Incomplete Cortex replay.")


def shutdown(data: dict) -> None:
    for group in ("before", "after"):
        runs = data["locks"][group]
        require([r["hold_seconds"] for r in runs] == [0.45, 2.1, None]
                and all(r["clean_after_release"] and r["cleanup_seconds"] > 0 for r in runs),
                "Different Windows handle controls.")
        expected = [(True, False, 0), (False, True, 4), (False, True, 4)] if group == "before" else [
            (True, False, 0), (True, False, 0), (False, True, 0)]
        require([(r["removed"], r["held_file_left"], r["unrelated_left"]) for r in runs] == expected,
                "Different Windows lock outcomes.")
    report = data["final"]
    runs = report["runs"]
    require(report["rounds"] == 3 and report["delay_ms"] == 350 and len(runs) == 36
            and {(r["mode"], r["qt"], r["round"]) for r in runs if r["exit"] == 0 and r["seconds"] > 0}
            == {(mode, qt, n) for mode in MODES for qt in ("windows", "offscreen") for n in (1, 2, 3)},
            "Incomplete temporary session checks.")
    require(all(r[when]["profiles"] == r[when]["preferences"] == 0 for when in ("immediate", "delayed") for r in runs),
            "Temporary profile data left after exit.")


def studies() -> None:
    histories, changes, search = read("histories"), read("changes"), read("search")
    summary = histories["summary"]
    for name, sha in (("PROTOCOL", summary["protocol_sha256"]), ("CHANGES", changes["plan_lf_sha256"]),
                      ("SEARCH", search["plan_lf_sha256"])):
        require(evolution.digest((PROOF / (name + ".md")).read_bytes()) == sha, f"Different plan {name}.")
    require(len(histories["cases"]) == summary["families"] == 96 and summary["quotes"] == 624
            and sum(summary["observations"].values()) == summary["cells"] == 4124
            and summary["totals"]["compact"]["strongest"] == summary["totals"]["all_related"]["strongest"] == 605,
            "History replay differs.")
    days = changes["samples"]
    require(len(days) == 64 and sum(r["events"] for r in days) == 3005
            and sum(r["methods"]["changes"]["versions"] for r in days) == 1495, "Different change study.")
    for r in days:
        kept, all_copies = r["methods"]["changes"], r["methods"]["all"]
        require(kept["equal_histories"] == 4 and kept["paired"] == all_copies["paired"] == r["events"]
                and kept["strongest"] == all_copies["strongest"], "An observed transition was lost.")
    require(search["library_lf_sha256"]["4.2"] == evolution.digest((ROOT / "octobrowse/library_index.py").read_bytes())
            and search["pairs"] == 8 and len(search["comparisons"]) == 18, "Different search implementation.")
    for name, comparison in search["comparisons"].items():
        samples = [[r[name] for r in search["samples"][v]] for v in ("4.1", "4.2")]
        require(all(len(s) == 8 and all(math.isfinite(x) and x > 0 for x in s) for s in samples)
                and [round(statistics.median(s), 4) for s in samples] == comparison["median"], "Search samples differ.")
        gains = [(a - b) * 100 / a for a, b in zip(*samples, strict=True)]
        require(round(statistics.median(gains), 2) == comparison["paired_reduction_percent"], "Search gain differs.")
    before = read("before-search")["unchanged_sha256"]
    for name in ("workflows", "final-workflows"):
        timing = read(name)
        require(timing["cortex_modules_loaded"] == 0 and len(before) == 17 and timing["unchanged_sha256"] == before,
                "Comparison results changed.")
        for group, n in (("cold", 6), ("warm", 10), ("flows", 6)):
            for v in ("4.1", "4.2"):
                rows = timing["samples"][group][v]
                require(len(rows) == n, "Partial timing series.")
                for key, value in timing["median"][group][v].items():
                    require(math.isclose(statistics.median(r[key] for r in rows), value, abs_tol=0.0001),
                            f"Different timing median for {key}.")


def application(info: dict, *, timeline: bool = False, numbers: bool = False, maps: bool = False,
                tables: bool = False) -> None:
    maps = maps or tables
    prior = audit.read("windows")["application_inputs"]
    # audit() independently enumerates files and checks the sidecar against
    # the original package. A report never gets to pick paths to open.
    paths = set(prior["application_input_sha256"]) | set(evolution.historical()["new_inputs"])
    changes = evolution.step()["updated"]
    require(changes.keys() <= paths, "Unexpected 4.2 application comparison.")
    if timeline or numbers or maps:
        paths.update(evolution.timeline()["new_inputs"])
        changes = evolution.since_timeline()["updated"]
        require(changes.keys() <= paths, "Unexpected 4.3 application comparison.")
    if numbers or maps:
        paths.update(evolution.numbers_release()["new_inputs"])
        changes = evolution.maps()["updated"]
        require(changes.keys() <= paths, "Unexpected 4.4 application comparison.")
    expected = 169 if numbers else 150 if timeline else 134
    if maps:
        additions = evolution.maps_release()["new_inputs"]
        paths.update(additions)
        expected = 169 + len(additions)
        changes = evolution.tables()["updated"]
        require(changes.keys() <= paths, "Unexpected 4.5 application comparison.")
    if tables:
        additions = evolution.tables()["new_inputs"]
        paths.update(additions)
        expected += len(additions)
        changes = {}
    hashes = info["application_input_sha256"]
    require(info["cortex"] == prior["cortex"] and hashes.keys() == paths
            and len(hashes) == info["python_sources"] + info["assets"] == expected,
            "Wrong packaged inputs.")
    for name in paths:
        file = ROOT / name
        require(file.resolve(strict=True) == file and file.is_file(), "Redirected input.")
        raw = file.read_bytes()
        if name in changes:
            raw = evolution.original(raw, changes[name])
        variants = {audit.digest(raw)}
        if file.suffix in {".py", ".html", ".js", ".css", ".json"} or file.name == "LICENSE":
            lf = raw.replace(b"\r\n", b"\n")
            variants.update((audit.digest(lf), audit.digest(lf.replace(b"\n", b"\r\n"))))
        require(hashes[name].lower() in variants, f"Different preview input {name}.")


def packages(reports: dict, folder: Path | None, *, timeline: bool = False, numbers: bool = False,
             maps: bool = False, tables: bool = False) -> None:
    """Check each retained release independently, with a fixed set of probes for each."""
    maps = maps or tables
    version = "4.6" if tables else "4.5" if maps else "4.4" if numbers else "4.3" if timeline else "4.2"
    exe, setup = f"OctoBrowse-{version}.exe", f"OctoBrowse-{version}-Setup.exe"
    modes = MODES | {"--timeline-smoke"} if timeline or numbers or maps else MODES
    validation = {
        "embedded_versions", "qt_resources", "python_archives", "compiled_code_and_assets",
        "runtime_files_and_embedded_entries", "browser_assets", "startup_smoke_tests",
        "offline_workflow_both_formats", "isolated_demo_both_formats", "isolated_cortex_both_formats",
        "isolated_trails_both_formats", "temporary_session_both_formats",
    }
    if timeline or numbers or maps:
        validation.add("isolated_timeline_both_formats")
    if numbers or maps:
        modes = modes | {"--numbers-smoke"}
        validation.add("isolated_numbers_both_formats")
    if maps:
        modes = modes | {"--map-smoke"}
        validation.add("isolated_map_both_formats")
    if tables:
        modes = modes | {"--table-smoke"}
        validation.add("isolated_table_both_formats")
    build, installer, diff = (reports[n] for n in ("windows", "installer", "distribution"))
    paths, fallback = reports["paths"], reports["fallback"]
    require({r["version"] for r in (build, installer, paths, fallback)} == {version}
            and build["target"] == "Windows x64" and build["architecture"] == "win-amd64:64"
            and build["signed"] is False and build["validation"].keys() == validation
            and set(build["validation"].values()) == {"passed"}, "Incomplete Windows checks.")
    entries = {a["file"]: a for a in build["artifacts"]}
    require(len(build["artifacts"]) == 2 and entries.keys() == {exe, setup} and all(
        a["authenticode"] == "NotSigned" and a["file_version"] == a["product_version"] == version + ".0.0"
        for a in entries.values()), "Different Windows artifacts.")
    require(entries[setup]["sha256"].lower() == installer["installer_sha256"]
            and entries[setup]["bytes"] == installer["installer_bytes"]
            and entries[exe]["sha256"].lower() == paths["portable_sha256"], "Wrong package hashes.")
    program = build["onedir"]
    require(installer["matching_names_and_sha256"] == installer["payload_file_count"] == program["files"] == 2660
            and program["bytes"] == installer["payload_bytes"] == diff["after"]["bytes"]
            and installer["app_executable_sha256"] == program["executable_sha256"].lower()
            and installer["hardlinks_to_staging"] == 0
            and installer["adapter_sha256"] == build["application_inputs"]["cortex"]["adapter_sha256"]
            and installer["archive_integrity"]["exit_code"] == installer["extraction"]["exit_code"] == 0,
            "Installer payload differs.")
    require(len(installer["checks"]) == 3 * len(modes) and {(r["app"], r["mode"]) for r in installer["checks"]
            if r["exit_code"] == 0} == {(app, flag) for app in ("folder", "extracted", "portable") for flag in modes},
            "Incomplete package launches.")
    previous = read("installer") if timeline else audit.read("installer")
    if numbers:
        previous = json.loads((ROOT / "docs/timeline/installer.json").read_bytes())
    if maps:
        previous = json.loads((ROOT / "docs/numbers/installer.json").read_bytes())
    if tables:
        previous = json.loads((ROOT / "docs/maps/installer.json").read_bytes())
    changed = diff["changed"]
    require(diff["reference"] == previous["version"] and diff["candidate"] == version
            and installer["unpacker_archive_sha256"] == previous["unpacker_archive_sha256"]
            and diff["before"]["tree_sha256"] == previous["sorted_utf8_path_nul_binary_sha256_digest"]
            and diff["after"]["tree_sha256"] == installer["sorted_utf8_path_nul_binary_sha256_digest"]
            == fallback["staged_payload_sha256"] and diff["before"]["files"] == diff["after"]["files"] == 2660
            and not diff["added"] and not diff["removed"] and diff["unchanged_files"] + len(changed) == 2660
            and diff["base_library_identical_entries"] == 155
            and changed.keys() <= {"OctoBrowse.exe", "_internal/base_library.zip", "_internal/examples/harbor.html"}
            and changed["OctoBrowse.exe"][0][1] == previous["app_executable_sha256"]
            and changed["OctoBrowse.exe"][1][1] == installer["app_executable_sha256"]
            and diff["before"]["bytes"] + sum(y[0] - x[0] for x, y in changed.values()) == diff["after"]["bytes"],
            "Unexpected runtime difference.")
    if "_internal/examples/harbor.html" in changed:
        require(diff["same_after_lf_sha256"]["_internal/examples/harbor.html"]
                == evolution.digest((ROOT / "examples/harbor.html").read_bytes()), "Different lesson text.")
    diagnostics = diff["diagnostics"]
    require(diagnostics["same_as_41"] and diagnostics["warnings_per_build"] == [94, 94]
            and diagnostics["passed_launches"] == {m: 4 if m == "--smoke-test" else 2 for m in modes},
            "Different build diagnostics.")
    require(paths["required_native"] and len(paths["checks"]) == len(modes) and {
        r["arguments"][-1] for r in paths["checks"] if not r["exit_code"] and not r["profile_or_preferences_left"]
        and not r["files_after_exit"]["temp"]
    } == modes, "Portable path check changed.")
    expected = Counter((mode, False, False, False, 0) for mode in modes if mode != "--cortex-smoke")
    expected.update(("--cortex-smoke", *flags) for flags in (
        (False, False, False, 1), (True, False, False, 0), (True, False, True, 1), (True, True, True, 0)
    ))
    observed = Counter((r["mode"], r["model_present"], r["dll_present"], r["require_native"], r["exit_code"])
                       for r in fallback["checks"] if r["expected"] == r["exit_code"])
    require(len(fallback["checks"]) == len(modes) + 3 and observed == expected, "Incorrect missing-model controls.")
    if folder is not None:
        folder = folder.resolve(strict=True)
        for name in (exe, setup):
            path = folder / name
            require(path.resolve(strict=True) == path and path.is_file()
                    and path.stat().st_size == entries[name]["bytes"], f"Unexpected artifact {name}.")
            h = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1 << 20), b""):
                    h.update(chunk)
            require(h.hexdigest() == entries[name]["sha256"].lower(), f"Incorrect artifact {name}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, help="Check both preview EXEs in this directory.")
    args = parser.parse_args()
    audit.audit()
    matrix(read("validation"), read("differential"))
    shutdown(read("shutdown"))
    studies()
    reports = {name: read(name) for name in ("windows", "installer", "distribution", "paths", "fallback")}
    application(reports["windows"]["application_inputs"])
    packages(reports, args.artifacts)
    print("4.1 lineage, 4.2 application inputs, 4 environments, studies and local package reports agree.")
    if args.artifacts:
        print("Portable and installer sizes and SHA-256 values match the reports.")


if __name__ == "__main__":
    main()
