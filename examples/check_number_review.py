"""Replay the registered two-archive controls on synthetic records and temporary backup files."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import itertools
import json
import secrets
import sys
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples import backup_review, number_review  # noqa: E402
from octobrowse.ferry_lesson import FERRY, FIELD, SHUTTLE, notices  # noqa: E402
from octobrowse.measurements import parse  # noqa: E402
from octobrowse.page_archive import write_backup  # noqa: E402
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.saved_pages import MAX_COPIES, SavedPage, SavedPages  # noqa: E402

PROOF = ROOT / "docs/numbers"
LABEL = "Trip"
LIMIT = parse("75 min")


def copy(text: str, url: str = FERRY) -> SavedPage:
    return SavedPage(0, 1_800_000_000, ReadablePage(text, "Synthetic notice", url))


def histories() -> dict:
    # Three distinct records, all with the same amount, time and source.
    pool = [copy(f"Route {x}\n\nTrip: 1 h") for x in "abc"]
    words = [word for size in range(4) for word in itertools.product(range(3), repeat=size)]
    counts = Counter()
    for a, b in itertools.product(words, repeat=2):
        if not a and not b:
            continue
        row, = number_review.review(tuple(pool[i] for i in a), tuple(pool[i] for i in b), LABEL)
        if not a or not b:
            expected = "Only in A" if a else "Only in B"
        elif a == b:
            expected = "Same history"
        elif Counter(a) == Counter(b):
            expected = "Reordered copies"
        elif all(x == y for x, y in zip(a, b, strict=False)):
            expected = "B continues A" if len(b) > len(a) else "B ends earlier in A"
        else:
            expected = "Different histories"
        new = len(b) - len(a) if expected == "B continues A" else 0
        assert row.condition == expected and len(row.steps) == new and not row.returned
        assert not row.changes and not row.withheld
        assert (row.first.position if row.first else 0) == len(a)
        assert (row.second.position if row.second else 0) == len(b)
        counts[expected] += 1
    assert sum(counts.values()) == 1599 and len(counts) == 7
    return dict(sorted(counts.items()))


def decisions() -> dict:
    amounts = (60, 60, 75, 90, None, None, 12)
    kinds = ("time", "time", "time", "time", None, None, "mass")
    fields = ("60 min", "1 h", "75 min", "90 min", "", "65 min\nTrip: 80 min", "12 kg")
    copies = [copy(f"Trip: {field}" if field else "No trip given.") for field in fields]
    counts = Counter()
    performance = {key: {"correct": 0, "missed": 0, "false_positive": 0} for key in ("endpoints", "steps")}
    checksum = hashlib.sha256()
    for word in itertools.product(range(len(copies)), repeat=4):
        pages = tuple(copies[i] for i in word)
        row, = number_review.review(pages[:1], pages, LABEL, LIMIT)
        assert row.condition == "B continues A" and len(row.steps) == 3
        clear, crossing, change = True, 0, 0
        for j, (step, x, y) in enumerate(zip(row.steps, word[:-1], word[1:], strict=True), 1):
            valid = kinds[x] is not None and kinds[x] == kinds[y]
            changed = valid and amounts[x] != amounts[y]
            equivalent = valid and not changed and x != y
            crossing_label = "Unavailable"
            if valid and kinds[x] == "time":
                crossing_label = "Crossed" if (amounts[x] > 75) != (amounts[y] > 75) else "Same side"
            assert (step.start.position, step.end.position) == (j, j + 1)
            assert step.comparable == valid and step.changed == changed and step.limit == crossing_label
            assert (step.description == "Equivalent value") == equivalent
            clear &= valid
            crossing += crossing_label == "Crossed"
            change += changed
            counts.update(edges=1, withheld=int(not valid), equivalent=int(equivalent))
            checksum.update(bytes((x, y, valid, changed, equivalent, crossing_label == "Crossed")))
        assert row.changes == change and row.crossings == crossing
        counts.update(chains=1, changes=change, crossings=crossing, complete=int(clear))
        endpoints_differ = amounts[word[0]] != amounts[word[-1]]
        assert row.returned == (clear and not endpoints_differ and change > 0)
        if clear:
            for name, decision in (("endpoints", endpoints_differ), ("steps", row.changes > 0)):
                key = "correct" if decision == (change > 0) else "false_positive" if decision else "missed"
                performance[name][key] += 1
        counts.update(returns=int(row.returned))
    assert counts["chains"] == 2401 and counts["edges"] == 7203
    assert counts["returns"] == performance["endpoints"]["missed"] > 0
    assert performance["steps"]["correct"] == counts["complete"] and not performance["steps"]["false_positive"]
    return {"counts": dict(counts), "complete_chains": performance, "trace_sha256": checksum.hexdigest()}


def boundaries() -> None:
    a, b = copy("Trip: 60 min"), copy("Trip: 90 min", SHUTTLE)
    c, d = copy("Trip: 90 min"), copy("Trip: 60 min", SHUTTLE)
    # Reordering across sources is fine. A changed timestamp within a source breaks the common history.
    one, two = number_review.review((a, b), (b, a, c, d, a), LABEL, LIMIT)
    assert one.returned and one.changes == one.crossings == 2 and not two.returned
    assert [(s.start.position, s.end.position) for s in one.steps] == [(2, 3), (3, 5)]
    assert two.first.position == 2 and two.second.position == 4 and two.crossings == 1
    for revised in (replace(a, saved_at=a.saved_at + 1), replace(a, page=replace(a.page, title="Renamed"))):
        item, = number_review.review((a,), (revised, c), LABEL, LIMIT)
        assert item.condition == "Different histories" and not item.steps
    assert number_review.review((), (), LABEL) == ()
    wide, = number_review.review((a,), (a, c) * (MAX_COPIES // 2), LABEL)
    assert len(wide.steps) == MAX_COPIES - 1 == wide.changes
    try:
        number_review.review((a,), (a,) * (MAX_COPIES + 1), LABEL)
    except ValueError:
        pass
    else:
        raise AssertionError("Oversized archive accepted.")
    label = "<em>{{cards}}</em>"
    hostile = copy(f"{label}: 90 min\n\nPrivate context 87255\n\n<input onfocus=oops()>")
    hostile = replace(hostile, page=replace(hostile.page, title="Untrusted <script>"))
    sample = number_review.review((hostile,), (hostile, copy(f"{label}: <img src=bad>")), label, LIMIT)
    assert sample[0].withheld == 1 and not sample[0].changes
    html = number_review.render(sample, label, LIMIT)
    assert "&lt;em&gt;{{cards}}&lt;/em&gt;" in html and "default-src 'none'" in html
    for output in (html, number_review.lines(sample)):
        assert not any(s in output for s in ("87255", "Untrusted", "<script", "<em>", "<img", "<input", FERRY))


def exercise(args: list, *, passwords: tuple[str, ...] = (), code: int = 0) -> str:
    stream = io.StringIO()
    with patch.object(backup_review, "prompt", side_effect=passwords), \
            patch.object(number_review, "prompt", side_effect=(FIELD, "75 min")), \
            contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
        returned = number_review.run([str(arg) for arg in args])
    text = stream.getvalue()
    assert returned == code and not any(p in text for p in passwords)
    return text


def archives(protected: bool) -> dict:
    with tempfile.TemporaryDirectory(prefix="between-") as name:
        root = Path(name).resolve()
        files = {}
        with SavedPages() as store:
            for i, p in enumerate(notices(), 1):
                store.save(p.page, private=False, now=p.saved_at)
                if i not in (4, 9):
                    continue
                path = root / f"Trip 旅 {i}.octopages"
                write_backup(store, path)
                files[path] = ()
                if protected:
                    encrypted = path.with_suffix(".octopagesx")
                    secret = secrets.token_urlsafe(24)
                    write_backup(store, encrypted, password=secret)
                    files[encrypted] = (secret,)
        original = {path: path.read_bytes() for path in files}
        left = [path for path in files if path.stem.endswith("4")]
        right = [path for path in files if path.stem.endswith("9")]
        reference = PROOF / "BETWEEN.html"
        expected = reference.read_bytes()
        exercise(["--example", "--check", reference])
        result = root / "Report.html"
        exercise([left[0], right[0], "--html", result])
        assert result.read_bytes() == expected
        assert b"https://" not in expected and b"Cedar" not in expected and b"Adult fare" not in expected
        pairs = 0
        for a, b in itertools.product(left, right):
            assert "Exact displayed" in exercise([a, b, "--check", result], passwords=files[a] + files[b])
            pairs += 1
        assert "Limit crossings" in exercise([left[0], right[0], "--ask-limit"])
        assert "B ends earlier" in exercise([right[0], left[0]])
        exercise(["--example", "--html", result], code=1)
        assert result.read_bytes() == expected
        result.write_bytes(expected.replace(b"55 min", b"56 min"))
        assert "Different report" in exercise(["--example", "--check", result], code=1)
        malformed = root / "unreadable.octopages"
        malformed.write_bytes(b"unexpected content")
        exercise([left[0], malformed], code=1)
        if protected:
            exercise([left[1], right[0]], passwords=(secrets.token_urlsafe(24),), code=1)
        assert all(path.read_bytes() == data for path, data in original.items())
        return {"pairs": pairs, "preserved": len(original), "wrong_password_rejected": protected,
                "report_sha256": hashlib.sha256(expected).hexdigest()}


def main() -> None:
    if not __debug__:
        raise ValueError("Run without Python optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protected", action="store_true", help="Check actual plain and encrypted archive pairs.")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--verify", action="store_true", help="Compare with the registered finite control results.")
    choice.add_argument("--output", type=Path, help="New file for the deterministic results.")
    args = parser.parse_args()
    if args.protected:
        if args.verify or args.output:
            parser.error("Run --protected separately from deterministic results.")
        print(json.dumps(archives(True), sort_keys=True))
        return
    boundaries()
    data = {"histories": histories(), "decisions": decisions(), "archives": archives(False)}
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    if args.verify and (PROOF / "between.json").read_bytes() != text.encode():
        raise ValueError("Different two-backup controls.")
    if args.output:
        with args.output.open("xb") as stream:
            stream.write(text.encode())
    print(text, end="")


if __name__ == "__main__":
    main()
