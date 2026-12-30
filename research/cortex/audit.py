"""Cross-check the stored engineering receipts with a trusted source tree using only Python.

This verifies internal consistency, including the actual test files and optional
downloaded executables. It does not authenticate a publisher or rerun WebEngine.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import median

from . import evolution
from .dock_memory import summarize as memory_summary
from .inspection_audit import validate as check_inspection
from .lock import verify
from .regression import ROOT, tests
from .review_audit import validate as check_review
from .runtime_pairs import summarize
from .serving_audit import validate as check_serving

PROOF = ROOT / "docs/cortex/validation"
LABEL = "OctoBrowse-4.1"
BINARIES = {LABEL + ".exe", LABEL + "-Setup.exe"}
LIVE = {"probe", "sources", "lesson", "boards-bridge", "lifecycle", "privacy"}
CONSOLE = {"stdlib", "receipts", "tables", "assets", "signatures"}
LAB_CASES = ({(mode, name) for mode in ("offscreen", "windows") for name in LIVE}
             | {("console", name) for name in CONSOLE} | {("windows", "migration")})


def require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read(name: str) -> dict:
    return json.loads((PROOF / (name + ".json")).read_bytes())


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_tests(start: dict, final: dict, signatures: dict, manifest: dict) -> int:
    original, added = manifest["legacy"], manifest["added"]
    fingerprint = digest(json.dumps(original, sort_keys=True).encode())
    require(len(original) == 519 and fingerprint == start["test_method_ast_sha256"], "Different 4.0 suite.")
    require(not original.keys() & added.keys(), "Reused a pre-existing test name.")
    delta = evolution.read()
    all_methods = {"tests/" + k: v for k, v in tests(ROOT).items()}
    methods = {k: v for k, v in all_methods.items() if k.split(":", 1)[0] in manifest["files_lf"]}
    require(len(methods) == delta["prior_tests"] and len(all_methods) == len(methods) + delta["added_tests"],
            "Different test counts in the current source.")
    require(methods.keys() == (original | added).keys(), "Different methods on disk.")
    # Python's AST representation can change between versions. Check file bytes everywhere.
    if sys.version_info[:2] == (3, 12) and sys.implementation.name == "cpython":
        require(methods == original | added, "Different test implementations.")
    files = {n: evolution.digest(p.read_bytes()) for n, p in evolution.files(ROOT, "tests").items()}
    require(not manifest["files_lf"].keys() & delta["new_test_files"].keys()
            and files == manifest["files_lf"] | delta["new_test_files"], "Different test files.")
    for name in (n for n in start["files"] if n.startswith("tests/") and n.endswith(".py")):
        require(name in files, "Lost a test file.")
        lf = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        require(start["files"][name] in (digest(lf), digest(lf.replace(b"\n", b"\r\n"))), f"Changed {name}.")
    require(signatures["legacy_tests"] == len(original) and signatures["current_tests"] == len(methods)
            and signatures["signatures"] == 820 and signatures["test_files_checked"] == 64, "Different inventory.")
    for key in ("lost_or_changed_tests", "changed_signatures", "changed_test_files"):
        require(not signatures[key], f"Nonempty {key}.")
    for item in signatures["inventory"].values():
        require(not item["missing"] and item["before"] + len(item["added"]) == item["after"], "Missing command.")
    for key in ("shortcut_actions", "settings_without_api_keys", "stored_fields", "trace", "loaded_cortex_modules"):
        require(start["survey"][key] == final["survey"][key], f"Disabled mode changed {key}.")
    require(not final["survey"]["loaded_cortex_modules"], "Lab imported while disabled.")
    return len(methods)


def check_matrix(start: dict, final: dict, count: int) -> tuple[int, int]:
    raw = json.dumps(start["files"], sort_keys=True, separators=(",", ":")).encode()
    require(digest(raw) == start["tree_sha256"] == final["protected_v4_tree"]
            and start["commit"] == final["reference"], "Different baseline.")
    require(start["matrix"].keys() == final["matrix"].keys() and len(final["matrix"]) == 4, "Different targets.")
    base_runs, lab_runs = 0, 0
    for name, old in start["matrix"].items():
        new = final["matrix"][name]
        require(old["environment"] == new["environment"], f"{name} environment changed.")
        for group, expected in ((old, 519), (new, count)):
            require(group["unit"]["count"] == group["unit"]["passed"] == expected
                    and len(group["runs"]) == 25, f"{name} incomplete.")
        for a, b in zip(old["runs"], new["runs"], strict=True):
            require(all(a[k] == b[k] for k in ("command", "mode", "coverage", "exit_code"))
                    and b["exit_code"] == 0, f"{name} legacy workflow changed or failed.")
            base_runs += 1
        supplemental = new["supplemental"]
        cases = supplemental["cases"]
        require(len(cases) == len(LAB_CASES) and {(c["mode"], c["name"]) for c in cases} == LAB_CASES
                and supplemental["native_adapter_required"] and all(c["exit_code"] == 0 for c in cases),
                f"{name} supplementary run failed.")
        lab_runs += len(cases)
        stages = new["migration"]["roundtrip"]
        require([r["phase"] for r in stages] == ["seed", "disabled", "enabled", "rollback", "return", "clean"]
                and [r["sidecar"] for r in stages] == [False, False, True, True, False, False],
                f"{name} migration omitted a stage or left preferences behind.")
        require(len({(r["settings_sha256"], r["archive_sha256"]) for r in stages}) == 1
                and all(r["restore_undo"] and not r["index_writes"] for r in stages), f"{name} migration drift.")
        for path, minimum in (("octobrowse/", 90), ("octobrowse_ui/", 80)):
            stats = new["coverage"][path]
            require(100 * stats["missed"] <= (100 - minimum) * stats["statements"], f"{name} low coverage.")
    return base_runs, lab_runs


def check_preservation(start: dict, final: dict) -> int:
    protected = read("protected")
    require(protected["head"] == start["commit"] and protected["source_sha256"] == start["tree_sha256"]
            and protected["status-v2.bin"] == start["status_sha256"]
            and protected["packaged_sha256"] == start["protected_sha256"]
            and protected["identical_source_files"] == len(start["files"])
            and protected["identical_packaged_files"] == start["protected_files"]
            and protected["artifacts"]["build/preview40/release/OctoBrowse-4.0-source.zip"]
            == start["preview_source_sha256"], "Preservation receipts disagree.")
    expected = set()
    for item in final["matrix"].values():
        env = item["environment"]
        for mode in ("windows", "offscreen"):
            expected.add((env["python"], env["pyqt"], mode))
            seed, restart, last = item["private_scan"][mode]
            for phase, text in (("seed", seed), ("restart", restart)):
                fields = text.split()
                require(fields[0] == phase and int(fields[1]) > 0
                        and text.endswith("No canary in files or child output."), "Incomplete privacy scan.")
            require(last.endswith("preservation passed."), "Privacy scan failed.")
    cycles = read("cycles")
    probe = (ROOT / "research/cortex/cycles.py").read_bytes().replace(b"\r\n", b"\n")
    runs = cycles["runs"]
    require(digest(probe) == cycles["probe_sha256"] and len(runs) == len(expected) == 8
            and {(r["python"], r["pyqt"], r["platform"]) for r in runs} == expected, "Session probe changed.")
    for run in runs:
        tracked = run["lingering_after_every_drain"]
        require(run["cycles"] == len(run["qt_descendants"]) == 24 and run["votes_per_session"] == 1
                and min(run["qt_descendants"]) > 0 and len(set(run["qt_descendants"][1:])) == 1
                and run["per_end_condition"] == {"close": 8, "disable": 8, "cancel_burst": 8}
                and run["additional_two_question_cycles"] == {"close": 8, "private": 8, "pending": 8}
                and run["ranking_dialogs"] == {"close": 8, "cancel_initial": 8, "cancel_policy": 8}
                and set(tracked) == {"Document", "Passage", "Request", "Result", "Receipt", "Preview", "Job",
                                     "PairRequest", "PairPlan", "Match", "GroupedMatch",
                                     "Comparison", "Positions", "Rankings"}
                and not any(tracked.values()) and not run["profile_files_after_each"], "Session retention.")
    require(sum(r["cycles"] for r in runs) == cycles["sessions"], "Session count disagrees.")
    for mode in ("windows", "offscreen"):
        retention = read("retention-" + mode)
        require(retention["platform"] == mode and retention["markers"] == 7 and not retention["residual_markers"]
                and len(retention["text_surfaces_checked"]) == len(retention["counts"]) == 24
                and min(retention["text_surfaces_checked"]) > 0 and retention["later_original_type_counts_stable"]
                and retention["paired_type_counts_stable"]
                and retention["counts"][2] - retention["counts"][0] == (
                    sum(retention["added_same_phase"].values()) - sum(retention["removed_same_phase"].values()))
                and len(set(retention["counts"][2::2])) == len(set(retention["counts"][1::2])) == 1,
                "Unverified control teardown.")
    wheel = read("wheel")
    require(wheel["wheel"]["model_sha256"] == read("resources")["model_sha256"]
            and len(wheel["runs"]) == 3 and {r["python"] for r in wheel["runs"]} == {k[0] for k in expected}
            and all(r["site_disabled"] and r["pico_equals_cortex"] and r["orders"] == 3 and r["vectors"] == 12
                    and r["citations"] == 27 and r["distinct_all_orders"] and r["desktop_reference_equal"]
                    and r["two_questions"] == [["A", "station"], ["B", "journal"]]
                    and r["review_positions"] == 27 and r["split_parity"]
                    for r in wheel["runs"]), "Helper wheel mismatch.")
    brief = read("brief")
    report_hash = digest((PROOF.parent / "REPORT.html").read_bytes().replace(b"\r\n", b"\n"))
    panels = ("field-test", "field-confirmation", "public-test", "public-confirmation")
    expected_views = {(w, panel, contrast) for w in (360, 775, 1360) for panel in panels for contrast in (0, 1)}
    more = {(w, p, c) for w in (360, 775, 1360) for p in ("first", "confirmation")
            for c in ("once", "twice", "without_b")}
    require(len(brief["cases"]) == 2 and {c["platform"] for c in brief["cases"]} == {"offscreen", "windows"},
            "Incomplete HTML checks.")
    for case in brief["cases"]:
        require(case["html_lf_sha256"] == report_hash and not case["page_scripts"] and not case["external_requests"]
                and len(case["checked"]) == 24
                and {(c["width"], c["panel"], c["contrast"]) for c in case["checked"]} == expected_views,
                "Different report or missing views.")
        require(len(case["inspection"]) == len(more) and all(c["methods"] == 7 for c in case["inspection"])
                and {(c["width"], c["panel"], c["scenario"]) for c in case["inspection"]} == more,
                "Missing inspection views.")
    return cycles["sessions"]


def check_controls(start: dict) -> dict:
    """Reconcile the optional desktop probes and model controls without loading Qt or a DLL."""
    from octobrowse.cortex.model import FILE_BYTES
    from octobrowse.cortex.pins import DLL_SHA256, GOLDEN_SHA256, MODEL_SHA256

    def source(name: str) -> str:
        return digest((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))

    versions = {(item["environment"]["python"], item["environment"]["qt_runtime"])
                for item in start["matrix"].values()}
    interpreters = {tag for tag, _ in versions}
    recovery = read("review-recovery")
    checks = recovery["checks"]
    required = {(tag, qt, qpa, mode) for tag, qt in versions
                for qpa in ("windows", "offscreen") for mode in ("original", "review")}
    items = ["citations", "manual pair", "comments", "preview", "live binding"]
    extra = ["ranking comparison", "two-question plan", "inspection trail"]
    require(recovery["probe_lf_sha256"] == source("research/cortex/renderer_loss.py")
            and len(checks) == len(required) == 16
            and {(r["python"], r["qt"], r["qpa"], r["mode"]) for r in checks} == required
            and all(r["owned_direct_renderer"] and r["exit"] == "CrashedTerminationStatus"
                    and r["same_url_new_generation"] and r["recapture"] == "explicit" and not r["stale_resolves"]
                    and not r["external_requests"] and not r["preference_files"]
                    and r["invalidated"] == (items + extra if r["mode"] == "review" else items) for r in checks),
            "Renderer recovery mismatch.")
    fallback = recovery["fallback_synthetic"]
    expected = {k: v for k, v in read("review-fallback").items() if k != "public"}
    expected_hash = digest((json.dumps(expected, indent=2) + "\n").encode())
    require(expected == fallback["expected"] and len(fallback["versions"]) == len(interpreters)
            and {r["python"] for r in fallback["versions"]} == interpreters
            and all(r["output_sha256"] == expected_hash for r in fallback["versions"]),
            "Fallback stress replay mismatch.")

    layouts = read("review-layout")
    screens = layouts["checks"]
    modes = {("windows", n, "Segoe UI") for n in (125, 150, 200)}
    modes.update(("offscreen", n, f) for n in (125, 200) for f in ("process-only Segoe UI", "empty catalog"))
    pairings = {(s["python"], s["qt"]) for s in screens}
    require(layouts["lesson_lf_sha256"] == source("tests/live_cortex_lesson.py")
            and pairings <= versions and {qt for _, qt in pairings} == {qt for _, qt in versions}
            and len(pairings) == 2 and len(screens) == 14
            and {(s["python"], s["qt"], s["qpa"], s["percent"], s["font"]) for s in screens}
            == {(v, q, *m) for v, q in pairings for m in modes}
            and all(s["captures"] == 16 and s["native_pico_required"] == (s["percent"] == 150)
                    and s["compact_px"] == [n * s["percent"] // 100 for n in (980, 700)] for s in screens),
            "Scaled lesson mismatch.")

    integrity = read("policy-integrity")
    counts = {"bit": 8 * FILE_BYTES, "short": FILE_BYTES, "extra": 256}
    require(integrity["probe_lf_sha256"] == source("research/cortex/check_payload.py")
            and set(integrity["runs"]) == {"python", "native"}, "Policy probe changed.")
    for mode, row in integrity["runs"].items():
        native = mode == "native"
        result = row["results"]
        output = (json.dumps(result, indent=2) + "\n").replace("\n", "\r\n")
        require(result["model_sha256"] == MODEL_SHA256 and result["bytes"] == FILE_BYTES
                and result["golden_per_control"] == 12 and result["vectors_sha256"] == GOLDEN_SHA256
                and result["controls"] == ["before", "after"] and result["python_rejected"] == counts
                and result["native_adapter_sha256"] == (DLL_SHA256 if native else None)
                and result["native_rejected_without_changing_output"] == (counts if native else None)
                and row["output_sha256"] == dict.fromkeys(interpreters, digest(output.encode())),
                "Incomplete model integrity probe.")
    return {"renderer_runs": len(checks), "scaled_lessons": len(screens),
            "altered_files_per_check": sum(counts.values())}


def check_samples(report: dict, key: str, count: int) -> None:
    samples = report["samples"][key]
    require(set(samples) == {"4.0", "4.1"} and all(len(rows) == count for rows in samples.values()),
            "Partial timing run.")
    fields = set(samples["4.0"][0])
    require(bool(fields) and all(set(row) == fields and all(type(v) in (float, int) and math.isfinite(v)
                                                           and v >= 0 for v in row.values())
                                 for rows in samples.values() for row in rows), "Invalid timing samples.")
    medians = {version: {k: round(median(r[k] for r in rows), 4) for k in fields}
               for version, rows in samples.items()}
    deltas = {k: round(median(b[k] - a[k] for a, b in zip(samples["4.0"], samples["4.1"], strict=True)), 4)
              for k in fields}
    require(medians == report["median"][key] and deltas == report["paired_median_delta"][key],
            "Paired compatibility medians disagree.")


def check_timings() -> None:
    reference = read("compatibility-first")["unchanged_sha256"]
    for suffix, cold, warm in (("first", 4, 8), ("second", 6, 16), ("final", 12, 18), ("desktop", 12, 18)):
        trial = read("compatibility-" + suffix)
        require(trial["unchanged_sha256"] == reference and len(reference) == 17
                and trial["cortex_modules_loaded"] == 0, "Disabled outputs differ.")
        for key, expected in (("cold", cold), ("warm", warm), ("flows", 6)):
            check_samples(trial, key, expected)
    capacity = read("capacity")
    sources = {"fixture": "research/cortex/capacity.py", "candidate_lab": "octobrowse_ui/cortex/lab.py"}
    updated = evolution.read()["updated"]
    for key, name in sources.items():
        content = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        if name in updated:
            content = evolution.original(content, updated[name])
        require(digest(content) == capacity[key + "_sha256"], f"Different capacity input {name}.")
    modes, sides = ("fts_requested", "fts_disabled"), ("before", "after")
    pairs = capacity["pairs"]
    records = [(mode, pair[k][mode]) for pair in pairs for k in sides for mode in modes]
    require(len(records) == 16 and len({r["identities_sha256"] for _, r in records}) == 1
            and all(r["fts5"] == (mode == modes[0]) and r["copies"] == 250 and r["characters"] == 12000000
                    and r["selected"] == r["body_reads_on_accept"] == 10 and r["selected_characters"] == 480000
                    and r["ranked"] == 64 and r["scanned"] == 320 and r["clipped"]
                    and r["capacity_failure_preserved_result"] and not r["unchanged_audit_reads_20"]
                    and not r["writes_by_lab"] and not r["body_reads_before_confirmation"] for mode, r in records),
            "Incomplete or divergent full-library check.")
    keys = ("catalog_traced_ms", "picker_construct_ms", "choose_ms", "search_dispatch_ms",
            "worker_and_render_ms", "largest_timer_interval_ms", "cancel_to_quiescence_ms")
    medians = {mode: {key: [round(median(p[s][mode][key] for p in pairs), 4) for s in sides] for key in keys}
               for mode in modes}
    require(medians == capacity["medians_before_after"], "Capacity medians disagree.")
    paired = read("runtime-pairs")
    require(paired["lock"] == verify() and paired["summary"] == summarize(paired["pairs"]),
            "Paired runtime timings disagree.")
    memory = read("dock-memory")
    require(memory["summary"] == memory_summary(memory["pairs"]), "Session memory report disagrees.")
    for name in ("nominal", "maximum_length"):
        a, b = read("resources")[name], read("fallback")[name]
        require(a["input_sha256"] == b["input_sha256"] == paired["pairs"][0]["native"][name]["input_sha256"]
                and a["backend"] != b["backend"],
                "Expected matched native and fallback inputs.")


def check_inputs(inputs: dict) -> int:
    # Derive the set independently of the supplied hashes. Never open a path
    # read from a manifest, including when inspecting an unpacked source ZIP.
    names = {"main.py", "examples/__init__.py", "examples/field_reports.py", "examples/estuary.html",
             "examples/harbor.html", "octobrowse/cortex/data/browser.pico", "octobrowse/cortex/data/golden.json",
             "native/cortex/upstream/LICENSE", "research/cortex/weights/selector.json"}
    for directory, pattern in (("octobrowse", "*.py"), ("octobrowse_ui", "*.py"),
                               ("assets", "*"), ("examples/mv3_hello", "*")):
        names.update(p.relative_to(ROOT).as_posix() for p in (ROOT / directory).rglob(pattern)
                     if p.is_file() and "__pycache__" not in p.parts)
    hashes = inputs["application_input_sha256"]
    delta = evolution.read()
    changes, new = delta["updated"], delta["new_inputs"]
    require(changes.keys() <= hashes.keys() and not hashes.keys() & new.keys()
            and set(hashes) | set(new) == names and len(hashes) == inputs["python_sources"] + inputs["assets"],
            "Application input set differs from Windows build.")
    for name in sorted(names):
        path = ROOT / name
        require(path.resolve(strict=True) == path and path.is_file(), "Redirected application input.")
        data = path.read_bytes()
        if name in new:
            require(evolution.digest(data) == new[name], f"Different newly added input {name}.")
            continue
        if name in changes:
            data = evolution.original(data, changes[name])
        variants = {digest(data)}
        if path.suffix in {".py", ".js", ".html", ".json", ".css"} or path.name == "LICENSE":
            lf = data.replace(b"\r\n", b"\n")
            variants.update((digest(lf), digest(lf.replace(b"\n", b"\r\n"))))
        require(hashes[name].lower() in variants, f"Different Windows input {name}.")
    return len(hashes)


def check_windows(lock: str, directory: Path | None) -> int:
    build, setup = read("windows"), read("installer")
    require(build["version"] == setup["version"] == "4.1" and build["target"] == "Windows x64"
            and build["application_inputs"]["cortex"]["lock"] == lock, "Different Windows build.")
    require(len(build["validation"]) >= 10 and set(build["validation"].values()) == {"passed"}, "Incomplete build.")
    require(setup["matching_names_and_sha256"] == setup["payload_file_count"] == build["onedir"]["files"]
            and setup["payload_bytes"] == build["onedir"]["bytes"] and not setup["hardlinks_to_staging"]
            and setup["archive_integrity"]["exit_code"] == setup["extraction"]["exit_code"] == 0, "Payload mismatch.")
    checks = setup["checks"]
    expected = {(form, flag) for form in ("folder", "portable", "extracted")
                for flag in ("--smoke-test", "--workflow-smoke", "--demo-smoke", "--cortex-smoke")}
    require(len(checks) == len(expected) and {(r["app"], r["mode"]) for r in checks if not r["exit_code"]} == expected,
            "Missing or failed Windows smoke check.")
    offline = read("frozen-fallback")
    require(offline["staged_payload_sha256"] == setup["sorted_utf8_path_nul_binary_sha256_digest"]
            and offline["version"] == setup["version"], "Fallback checks used a different payload.")
    expected_runs = [
        ("--smoke-test", False, False, False, 0), ("--workflow-smoke", False, False, False, 0),
        ("--demo-smoke", False, False, False, 0), ("--cortex-smoke", False, False, False, 1),
        ("--cortex-smoke", True, False, False, 0), ("--cortex-smoke", True, False, True, 1),
        ("--cortex-smoke", True, True, True, 0),
    ]
    require([(r["mode"], r["model_present"], r["dll_present"], r["require_native"], r["exit_code"])
             for r in offline["checks"]] == expected_runs
            and all(r["expected"] == r["exit_code"] for r in offline["checks"]), "Incorrect frozen fallback behavior.")
    records = {r["file"]: r for r in build["artifacts"]}
    require(records.keys() == BINARIES and setup["installer_sha256"] == records[LABEL + "-Setup.exe"]["sha256"].lower(),
            "Different installer.")
    delta = read("distribution-delta")
    old, new = delta["before"], delta["after"]
    require(new["sorted_utf8_path_nul_binary_sha256_digest"] == setup["sorted_utf8_path_nul_binary_sha256_digest"]
            and new["files"] == setup["matching_names_and_sha256"] and new["bytes"] == setup["payload_bytes"]
            and new["files"] == old["files"] + len(delta["added"]) and not delta["removed"]
            and delta["unchanged_raw_files"] + len(delta["changed"]) == old["files"]
            and set(delta["changed"]) == {"OctoBrowse.exe", "_internal/base_library.zip"}
            and delta["changed"]["OctoBrowse.exe"]["after"][1] == setup["app_executable_sha256"]
            and delta["base_library_identical_entries"] == 155, "Different payload comparison.")
    require(new["bytes"] - old["bytes"] == sum(r[0] for r in delta["added"].values()) + sum(
        v["after"][0] - v["before"][0] for v in delta["changed"].values()), "Package byte totals differ.")
    previous = read("protected")["artifacts"]
    for key, suffix in (("portable", ".exe"), ("installer", "-Setup.exe")):
        r = records[LABEL + suffix]
        require(delta[key]["after"] == [r["bytes"], r["sha256"].lower()]
                and delta[key]["before"][1] == previous["build/preview40/release/OctoBrowse-4.0" + suffix],
                "Wrong executable reference.")
    warnings = read("build-warnings")
    require(warnings["reference_40"]["diagnostics"] == warnings["candidate_41"]["diagnostics"]
            and [sum(c.values()) for c in warnings["candidate_41"]["diagnostics"]] == [94, 94]
            and len(warnings["candidate_41"]["smoke_successes"]) == 10, "Review build diagnostics.")
    if directory:
        folder = directory.resolve(strict=True)
        for name in sorted(BINARIES):
            file = folder / name
            require(file.resolve(strict=True) == file and file.is_file()
                    and file.stat().st_size == records[name]["bytes"],
                    f"Unexpected binary {name}.")
            h = hashlib.sha256()
            with file.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1 << 20), b""):
                    h.update(chunk)
            require(h.hexdigest() == records[name]["sha256"].lower(), f"Digest mismatch for {name}.")
    return check_inputs(build["application_inputs"])


def audit(directory: Path | None = None) -> dict:
    lock = verify()
    start, final = read("baseline"), read("final")
    count = check_tests(start, final, read("regression"), read("tests"))
    legacy, lab = check_matrix(start, final, count)
    cycles = check_preservation(start, final)
    controls = check_controls(start)
    check_timings()
    serving = check_serving(read)
    inspection = check_inspection(read)
    review = check_review(read)
    inputs = check_windows(lock, directory)
    delta = evolution.read()
    workspace = {"version": delta["version"], "additional_tests_on_disk": delta["added_tests"],
                 "updated_inputs": len(delta["updated"]), "new_inputs": len(delta["new_inputs"])}
    return {"reference": start["tree_sha256"], "tests_per_target": count, "legacy_workflows": legacy,
            "historical_receipts": "4.1", "current_source": workspace,
            "additional_checks": lab, "teardown_cycles": cycles, "application_inputs": inputs, "controls": controls,
            "paired_teardown_cycles": cycles, "inspection": inspection, "review": review,
            "compared_binaries": len(BINARIES) if directory else 0, "desktop": serving}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, help="Check both historical 4.1 binaries without executing them.")
    print(json.dumps(audit(parser.parse_args().artifacts), indent=2))
