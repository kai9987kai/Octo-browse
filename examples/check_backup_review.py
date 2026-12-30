"""Independently test ordered version retention and real backup comparisons on disposable files."""

from __future__ import annotations

import argparse
import hashlib
import io
import itertools
import json
import os
import secrets
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "examples"), str(ROOT)]

import backup_review as tool  # noqa: E402
from octobrowse.page_archive import write_backup  # noqa: E402
from octobrowse.phrase_match import Phrases  # noqa: E402
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.saved_pages import SavedPage, SavedPages  # noqa: E402
from octobrowse.trail_lesson import lesson  # noqa: E402


def sequences() -> dict:
    options = [s for n in range(5) for s in itertools.product(range(3), repeat=n)]
    sets = {s: {u for n in range(len(s) + 1) for u in itertools.combinations(s, n)} for s in options}
    different = 0
    digest = hashlib.sha256()
    for a, b in itertools.product(options, repeat=2):
        shared = sum(min(a.count(i), b.count(i)) for i in range(3))
        ordered = max(map(len, sets[a] & sets[b]))
        assert tool.overlap(a, b) == (shared, ordered)
        different += shared != ordered
        digest.update(bytes((shared, ordered)))
    return dict(cases=len(options) ** 2, order_matters=different, answers_sha256=digest.hexdigest())


def rejected(call, *args) -> None:
    try:
        call(*args)
    except (ValueError, OSError):
        return
    raise AssertionError("Expected a rejection.")


def sensitive() -> None:
    page = ReadablePage("Private phrase <script> never render this", 'Sensitive title <img src=x>\u202e',
                        "https://internal.example/facts?key=synthetic", byline="Extra name")
    first = SavedPage(0, 1234, page)
    second = replace(first, page=replace(page, byline="Revised name"))
    third = replace(first, saved_at=1235)
    fourth = replace(first, page=replace(page, url="https://other.example/"))
    data = tool.compare((first, first, second, third, fourth), (third, first), Phrases("private phrase"))
    assert tool.totals(data) == (2, 3, 0, 1)
    assert len(data) == 2 and data[0].left[0].token == data[0].left[1].token
    report = tool.render(data)
    for text in (tool.summary(data), report, repr(data)):
        assert all(word not in text.lower() for word in (
            "internal.example", "synthetic", "extra name", "revised name", "private phrase", "sensitive title",
            "1234", "never render this", "<script", "<img", "other.example",
        ))
    assert "1 of 2 identical copies shared" in report and "Order differs" in report
    identified = tool.compare((first,), (first,), titles=True)
    rendered = tool.render(identified)
    assert "Sensitive title &lt;img src=x&gt;" in rendered and "\u202e" not in rendered
    assert "<img" not in rendered and "Sensitive title" not in tool.summary(identified)


def filters() -> None:
    _, pages = lesson()
    a, b, other = pages[:3]
    untouched = tool.compare((a, other, b), (other, a, b))
    assert not any(s.changed for s in untouched)
    equal = tool.render(untouched, differences=True)
    assert "<input" not in equal and "All sources have the same copies in the same order" in equal
    assert "No saved copies" in tool.render(())
    reordered = tool.compare((other, a, b), (b, other, a))
    assert [s.changed for s in reordered] == [False, True]
    assert reordered[1].difference() == "Order differs"
    console = tool.summary(reordered, differences=True)
    assert "Source 1 " not in console and "Source 2 " in console and "Order differs" in console
    report = tool.render(reordered, differences=True)
    assert 'autocomplete="off" checked' in report
    assert 'class="same" open' in report and 'class="changed" open' in report
    assert "1 of 2" in report and "Order differs" in report
    assert tool.compare((a, a), (a,))[0].difference() == "1 only in first"
    assert tool.compare((), (a, other))[1].difference() == "1 only in second"
    assert tool.compare((a,), (b,))[0].difference() == "1 only in first · 1 only in second"


def inspect_cli(left, right, *options, answers=()):
    stdout, stderr = io.StringIO(), io.StringIO()
    argv = ["backup_review.py", str(left), str(right), *map(str, options)]
    with patch.object(sys, "argv", argv), patch.object(tool, "prompt", side_effect=answers), \
            redirect_stdout(stdout), redirect_stderr(stderr):
        code = tool.main()
    assert all(word not in stdout.getvalue() + stderr.getvalue() for word in (*answers, str(left), str(right)) if word)
    return code, stdout.getvalue()


def file_cases(root: Path, protected: bool) -> dict:
    _, pages = lesson()
    archives = []
    secrets_by_path = {}
    for name, indices in (("before", range(6)), ("after", (0, 1, 2, 4))):
        selected = tuple(replace(pages[i], id=0) for i in indices)
        with SavedPages(root / (name + ".sqlite"), enable_fts=False) as store:
            store.restore((), selected)
            path = root / (name + ".octopages")
            write_backup(store, path)
            versions = [path]
            if protected:
                version = root / (name + ".octopagesx")
                password = secrets_by_path[version] = secrets.token_urlsafe(24)
                write_backup(store, version, password=password)
                versions.append(version)
            archives.append(versions)
    initial = {path: path.read_bytes() for files in archives for path in files}
    expected = tool.summary(tool.example()) + "\n"
    verified = 0
    for lhs, rhs in itertools.product(*archives):
        answers = [secrets_by_path[p] for p in (lhs, rhs) if p in secrets_by_path] + ["23:40", "23:15"]
        code, text = inspect_cli(lhs, rhs, "--phrases", answers=answers)
        assert code == 0 and text == expected
        verified += 1
    left, right = (row[0] for row in archives)
    if protected:
        code, text = inspect_cli(archives[0][-1], right, answers=["wrong but valid length"])
        assert code == 1 and not text
        with patch.object(sys, "stdin", io.StringIO("do not consume")), \
                patch.object(tool.getpass, "getpass", side_effect=AssertionError):
            rejected(tool.load, archives[0][-1], "Test")
    output = root / "result.html"
    assert inspect_cli(left, right, "--html", output)[0] == 0
    saved = output.read_bytes()
    assert b"Only here" in saved and b"night-line" not in saved and b"Weekend schedule" not in saved
    assert inspect_cli(right, left, "--html", output)[0] == 1 and output.read_bytes() == saved
    assert inspect_cli(left, right, "--html", left)[0] == 1
    filtered = root / "filtered.html"
    code, text = inspect_cli(left, right, "--html", filtered, "--differences")
    assert code == 0 and "Source 1 " in text and "Source 2 " not in text
    assert 'autocomplete="off" checked' in filtered.read_text("utf-8")
    assert "Source 2" in filtered.read_text("utf-8")  # Filtered HTML still includes the complete comparison.
    assert all(path.read_bytes() == initial[path] for path in initial)
    corrupt = root / "corrupt.octopages"
    corrupt.write_bytes(initial[left][:-10])
    assert inspect_cli(corrupt, right, "--html", root / "incomplete.html")[0] == 1
    assert not (root / "incomplete.html").exists()
    if os.name == "nt":
        assert not any(tool.local(Path(p)) for p in ("NUL.html", "foo:alt.html", r"\\example.invalid\a\b.html"))
    return dict(combinations=verified, protected=protected, preserved_inputs=len(initial), missing=2, shared=4)


def check(protected: bool) -> dict:
    sensitive()
    filters()
    data = tool.example()
    assert tool.totals(data) == (4, 2, 0, 4)
    assert tool.render(data, example=True) == (ROOT / "docs/timeline/BACKUPS.html").read_text("utf-8")
    with tempfile.TemporaryDirectory(prefix="octo-compare-") as tmp:
        return dict(ordered=sequences(), archives=file_cases(Path(tmp), protected))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protected", action="store_true", help="Exercise encrypted files with the optional backend.")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    print(json.dumps(check(args.protected), indent=2))
