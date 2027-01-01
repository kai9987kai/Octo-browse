"""End-to-end command checks on fictional table files with no Qt or network dependencies."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from octobrowse.post_lesson import cargo  # noqa: E402
from octobrowse.table_files import pack  # noqa: E402


def check(folder: Path) -> int:
    calls = 0

    def run(*args: str, code: int = 0) -> dict:
        nonlocal calls
        calls += 1
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", ROOT / "examples/table_lens.py", *args],
            cwd=folder, timeout=25, capture_output=True,
        )
        assert result.returncode == code, (calls, result.returncode, code)
        assert b"hidden" not in result.stdout + result.stderr and b"North" not in result.stdout + result.stderr
        if code in {0, 1}:
            assert not result.stderr
            return json.loads(result.stdout)
        assert not result.stdout and b"Traceback" not in result.stderr
        return {}

    files = ("spring.octotable", "summer.octotable")
    for path, table in zip(files, cargo(), strict=True):
        (folder / path).write_bytes(pack(table).encode())
    keys = ("--key", "1:1", "--key", "2:2")
    counts = run(*files, *keys, "--output", "counts.html")
    assert counts == run("--example", "mail", "--fail-on-change", "--check", "counts.html", code=1)
    assert counts["Paired"] == 3 and counts["Only A"] == counts["Only B"] == counts["Same amount"] == 1
    raw = (folder / "counts.html").read_text(encoding="utf-8")
    assert all(x not in raw for x in ("North", "South", "Pier log", "1700", cargo()[0].fingerprint))
    run(*files, *keys, "--details", "--output", "counts.html", code=2)
    assert (folder / "counts.html").read_text(encoding="utf-8") == raw
    run(*files, *keys, "--details", "--check", "counts.html", code=3)
    run(*files, *keys, "--details", "--output", "full.html")
    assert counts == run("--example", "mail", "--details", "--check", "full.html")
    html = (folder / "full.html").read_text("utf-8")
    assert all(v in html for v in ("North", "row 4, cell 2", "800 g", "0.8 kg", cargo()[1].fingerprint))
    assert run(*files, "--key", "1:1")["Repeated keys"] == 4
    assert run("--example", "deliveries", "--value", "4:3")["Same amount"] == 1
    first = folder / "hidden.csv"
    second = folder / "b.tsv"
    first.write_bytes(b"ID,Load,Remark\n1,1 kg,hidden<script>\n2,0.5 kg,hidden")
    second.write_bytes(b"Load\tID\tRemark\n500 g\t2\thidden\n1000 g\t1\thidden<script>")
    args = ("hidden.csv", "b.tsv", "--key", "1:2", "--fail-on-change")
    same = run(*args)
    assert same["Same amount"] == same["Identical"] == 2
    second.write_bytes(second.read_bytes().replace(b"1000 g", b"1 min").replace(b"<script>", b"new"))
    changed = run(*args, "--details", "--output", "changes.html", code=1)
    assert changed["Changed"] == changed["Check units"] == changed["Affected pairs"] == 1
    html = (folder / "changes.html").read_text("utf-8")
    assert "&lt;script&gt;" in html and "<script" not in html
    first.write_bytes(b"1,2 kg\n2,1 kg")
    second.write_bytes(b"1000 g\t2\n2 kg\t1")
    run(*args, "--no-header", code=2)
    assert run(*args, "--no-header", "--value", "2:1")["Identical"] == 1
    run(*args, "--no-header", "--value", "2:2", code=2)
    run(*args, "--value", "2:1", "--output", "hidden.csv", code=2)
    assert first.read_bytes() == b"1,2 kg\n2,1 kg"
    first.write_bytes(b"\xff")
    run(*args, code=2)
    return calls


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python without optimization.")
    with tempfile.TemporaryDirectory(prefix="octo-table-review-") as directory:
        print(json.dumps({"commands": check(Path(directory).resolve()), "passed": True}))
