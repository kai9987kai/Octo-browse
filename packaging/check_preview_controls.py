"""Check that damaged copies of the preview reports fail validation. No executable is run."""

from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import verify_preview as verify  # noqa: E402

FILES = ("validation", "differential", "shutdown", "windows", "installer", "distribution",
         "paths", "fallback", "histories", "changes", "search", "workflows", "final-workflows", "before-search")


def validate(name: str, docs: dict):
    if name in {"validation", "differential"}:
        verify.matrix(docs["validation"], docs["differential"])
    elif name == "shutdown":
        verify.shutdown(docs[name])
    elif name in {"windows", "installer", "distribution", "paths", "fallback"}:
        verify.application(docs["windows"]["application_inputs"])
        verify.packages(docs, None)
    else:
        with patch.object(verify, "read", side_effect=docs.__getitem__):
            verify.studies()


def main():
    reports = {name: verify.read(name) for name in FILES}
    for group in ("validation", "shutdown", "windows", "workflows"):
        validate(group, reports)
    changes = [
        ("validation", ("reference", "lost_or_changed_tests"), ["a lost test"]),
        ("validation", ("environments", 0, "cases", "units.offscreen", "tests"), 706),
        ("validation", ("environments", 1, "cases", "session.windows", "exit"), 1),
        ("validation", ("environments", 2, "guide", "other_requests"), 1),
        ("validation", ("environments", 3, "profile_41", -1, "notes"), 0),
        ("validation", ("offline_replay", "review_checks", "matched_reference"), False),
        ("differential", (2, "seed"), 1),
        ("shutdown", ("final", "runs", 0, "delayed", "profiles"), 1),
        ("shutdown", ("final", "runs", -1, "immediate", "preferences"), 1),
        ("shutdown", ("locks", "after", -1, "unrelated_left"), 1),
        ("shutdown", ("locks", "before", -1, "unrelated_left"), 0),
        ("windows", ("artifacts", 0, "sha256"), "0" * 64),
        ("windows", ("application_inputs", "application_input_sha256", "main.py"), "0" * 64),
        ("installer", ("checks", -1, "exit_code"), 1),
        ("distribution", ("diagnostics", "warnings_per_build"), [94, 95]),
        ("paths", ("checks", 1, "profile_or_preferences_left"), True),
        ("fallback", ("checks", 0, "exit_code"), 77),
        ("histories", ("summary", "cells"), 0),
        ("changes", ("samples", 1, "methods", "changes", "equal_histories"), 2),
        ("search", ("pairs",), 1),
        ("workflows", ("unchanged_sha256",), {}),
        ("final-workflows", ("cortex_modules_loaded",), 1),
    ]
    for name, route, replacement in changes:
        damaged = reports | {name: deepcopy(reports[name])}
        target = damaged[name]
        for key in route[:-1]:
            target = target[key]
        if target[route[-1]] == replacement:
            raise ValueError(f"Control did not change {name} {route}.")
        target[route[-1]] = replacement
        try:
            validate(name, damaged)
        except ValueError:
            continue
        raise ValueError(f"Accepted an incorrect {name} {route}.")
    print(f"Accepted all four unchanged report groups and rejected all {len(changes)} damaged copies.")


if __name__ == "__main__":
    main()
