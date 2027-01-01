"""Validate the exact additive 4.6 CI and launcher edits before replaying older receipts."""

from __future__ import annotations

from pathlib import Path

STUDIES = (
    "python -I -S -B examples/check_table_lens.py --verify",
    "python -I -S -B examples/check_reversals.py --verify",
    "python -I -S -B examples/check_table_keys.py --verify",
    "python -I -S -B examples/check_table_review.py",
    "python -I -S -B examples/table_guide.py --check",
    "python -I -S -B examples/check_timeline_compatibility.py --verify --tables",
    "python -I -S -B examples/check_timing_controls.py --verify --tables",
    "python -I -S -B packaging/verify_tables.py",
    "python -I -S -B packaging/check_table_controls.py",
)
WINDOWS = (
    "python main.py --table-smoke",
    "python tests/live_table_safety.py",
    "python tests/live_tables_smoke.py",
    "python tests/live_table_lesson.py",
    "python -I -B examples/check_table_guide.py",
)
STOP = "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }"
UNIX_BLOCK = ("      - name: Check Table Lens examples, controls and compatibility\n        run: |\n"
              + "".join(f"          {step}\n" for step in STUDIES))
WINDOWS_BLOCK = ("      - name: Test Table Lens on Windows\n        shell: pwsh\n        run: |\n"
                 + "".join(f"          {step}\n          {STOP}\n" for step in WINDOWS))


def commands(previous: dict[str, list[str]]) -> dict[str, list[str]]:
    """Keep all 4.5 tasks, extending the upgrade exercise to include independent snapshots."""
    expected = dict(previous)
    for minor in range(1, 6):
        version = f"4.{minor}"
        args = ["tests/upgrade_tables_smoke.py", f"<v{version}>"]
        if minor != 5:
            args.extend(("--version", version))
        expected[f"transfer4{minor}.console"] = args
    checks = {
        "inputs45": "-S -m research.cortex.evolution <v4.5>",
        "public45": "-m research.cortex.regression <v4.5>",
        "previous45": "-I -S packaging/verify_maps.py",
        "guards45": "-I -S packaging/check_map_controls.py",
        "retention45": "-I -S examples/check_timeline_compatibility.py --verify --maps",
        "controls45": "-I -S examples/check_timing_controls.py --verify --maps",
    }
    checks.update(zip(("quality46", "reverse46", "keys46", "review46", "harbor46", "retention46", "controls46"),
                      (s.removeprefix("python ").replace("-B ", "") for s in STUDIES[:-2]), strict=True))
    expected.update({f"{k}.console": v.split() for k, v in checks.items()})
    for mode in ("offscreen", "windows"):
        for key, cmd in zip(("tables46", "safety46", "panes46", "lesson46", "guide46"), WINDOWS, strict=True):
            expected[f"{key}.{mode}"] = cmd.removeprefix("python ").replace("-B ", "").split()
    return expected


def previous_workflow(text: str) -> str:
    """Only the two new steps at their exact job positions can be removed for comparison."""
    for addition, anchor in ((UNIX_BLOCK, "\n  windows:\n"),
                             (WINDOWS_BLOCK, "      - name: Check complete and partial package checksum handling\n")):
        if text.count(addition + anchor) != 1:
            raise ValueError("Missing Table Lens checks or exit guard.")
        text = text.replace(addition + anchor, anchor, 1)
    return text


def previous_launcher(file: Path, mode: str) -> bytes:
    raw = file.read_bytes().replace(b"\r\n", b"\n")
    start = b"@echo off\nsetlocal\n"
    choice = (f'if exist "%~dp0OctoBrowse-4.6.exe" (\n'
              f'    start "" "%~dp0OctoBrowse-4.6.exe" --{mode}\n    exit /b\n)\n').encode("ascii")
    if file.resolve(strict=True) != file or not raw.startswith(start + choice):
        raise ValueError("Unexpected 4.6 launcher.")
    return start + raw[len(start + choice):]
