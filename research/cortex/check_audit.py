"""Exercise the engineering audit with in-memory negative controls.

Run from an unpacked candidate. This never changes the records or executes
bundled binaries. Each change must trip its intended guard, not a later one.
"""

from __future__ import annotations

import json
from copy import deepcopy
from unittest.mock import patch

from . import audit


def controls() -> dict:
    valid = audit.audit()
    read = audit.read
    target = sorted(read("final")["matrix"])[0]
    matrix = ("matrix", target)
    probes = [
        ("tests", ("files_lf", "tests/test_cortex_ui.py"), "0" * 64, "Different test files"),
        ("final", matrix + ("unit", "passed"), 518, "incomplete"),
        ("final", matrix + ("runs", 0, "exit_code"), 1, "legacy workflow"),
        ("final", matrix + ("supplemental", "cases", 0, "name"), "unexpected", "supplementary run"),
        ("final", matrix + ("migration", "roundtrip", 2, "sidecar"), False, "migration omitted"),
        ("final", matrix + ("migration", "roundtrip", 3, "index_writes"), 1, "migration drift"),
        ("final", matrix + ("private_scan", "offscreen", 0), "seed 0 files", "Incomplete privacy"),
        ("protected", ("identical_source_files",), 0, "Preservation receipts"),
        ("cycles", ("runs", 0, "lingering_after_every_drain", "Document"), 1, "Session retention"),
        ("cycles", ("runs", 0, "lingering_after_every_drain", "PairPlan"), 1, "Session retention"),
        ("cycles", ("runs", 0, "qt_descendants", 23), 0, "Session retention"),
        ("cycles", ("runs", 1, "ranking_dialogs", "cancel_policy"), 0, "Session retention"),
        ("retention-windows", ("residual_markers",), 1, "Unverified control teardown."),
        ("brief", ("cases", 0, "inspection", 0, "methods"), 6, "Missing inspection views."),
        ("wheel", ("runs", 0, "pico_equals_cortex"), False, "Helper wheel"),
        ("review-recovery", ("checks", 1, "stale_resolves"), True, "Renderer recovery mismatch."),
        ("review-recovery", ("fallback_synthetic", "versions", 0, "output_sha256"), "", "Fallback stress replay"),
        ("review-layout", ("checks", 0, "compact_px", 0), 0, "Scaled lesson mismatch."),
        ("policy-integrity", ("runs", "native", "results", "native_rejected_without_changing_output", "bit"),
         0, "Incomplete model integrity probe."),
        ("wheel", ("runs", 1, "two_questions", 0, 1), "journal", "Helper wheel"),
        ("compatibility-final", ("cortex_modules_loaded",), 1, "Disabled outputs"),
        ("compatibility-desktop", ("median", "warm", "4.0", "total_ms"), -1, "Paired compatibility medians"),
        ("capacity", ("medians_before_after", "fts_disabled", "search_dispatch_ms", 1), -1, "Capacity medians"),
        ("fallback", ("nominal", "input_sha256"), "0" * 64, "Expected matched"),
        ("serving-decision", ("lf", "tasks.py"), "0" * 64, "Different serving inputs."),
        ("serving-dispatch", ("lf_after",), "0" * 64, "Different dispatch delta."),
        ("review-dispatch", ("lf_after",), "0" * 64, "Different ranking dispatch delta."),
        ("review-native", ("public", "positions"), 0, "Different review parity panel."),
        ("review-cost", ("workloads", "mixed", "times", "shared", "p95_ms"), -1, "Review timings disagree."),
        ("serving-native", ("worker", "cancelled_pairs"), 0, "Incomplete desktop parity."),
        ("serving-fallback", ("public", "confirmation", "row_sha256"), "0" * 64, "Different parity panels."),
        ("serving-cost-native", ("workloads", "long", "runs", "simple", "desktop", "p95_ms"),
         0, "Inconsistent serving timings."),
        ("serving-cost-fallback", ("workloads", "mixed", "input_sha256"), "0" * 64, "Unexpected serving workload."),
        ("reprint-results", ("panels", "first", "guarded", "rates", "twice", "distinct", "joint_count"), -1,
         "Reprint scores differ."),
        ("reprint-desktop", ("deterministic", "steps"), 0, "Unverified desktop decisions."),
        ("two-results", ("panels", "confirmation", "without_b", "b_offers"), -1, "Two-question scores differ."),
        ("two-traces", ("inputs",), "0" * 64, "Different inspection inputs."),
        ("two-cost", ("workloads", "long", "extra_ms", "p95_ms"), 0, "Different separate-check timings."),
        ("windows", ("application_inputs", "application_input_sha256", "main.py"), "0" * 64,
         "Different Windows input"),
        ("installer", ("checks", 0, "exit_code"), 1, "Windows smoke"),
    ]
    rejected = []
    for name, location, change, expected in probes:
        original = read(name)
        modified = deepcopy(original)
        item = modified
        for key in location[:-1]:
            item = item[key]
        audit.require(item[location[-1]] != change, "Ineffective negative control.")
        item[location[-1]] = change
        # Supply the modified object only for the current check. Use pristine
        # files for every other input and for the final positive control.
        def substitute(key: str, payload=modified, source=name) -> dict:
            return payload if key == source else read(key)

        with patch.object(audit, "read", substitute):
            try:
                audit.audit()
            except ValueError as exc:
                if expected not in str(exc):
                    raise
                rejected.append({"input": name, "location": list(location), "guard": expected})
            else:
                raise AssertionError(f"Undetected discrepancy in {name}.")
    audit.require(valid == audit.audit(), "Audit of unchanged source was not repeatable.")
    return {"unchanged_passes": 2, "rejected": rejected, "total": len(probes)}


if __name__ == "__main__":
    print(json.dumps(controls(), indent=2))
