"""Compare selection modes on a frozen, entirely fictional sequence of transit notices."""

from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from itertools import groupby, pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.trail_changes import changes  # noqa: E402
from octobrowse.trail_pack import coverage, plan  # noqa: E402
from tests.test_trails import scan  # noqa: E402

SEED = 42023
PROTOCOL = "41eccb410c6340276be872df063f3dc9547d6dcdf5e30ec30a6348a379a7a1d7"
MODES = ("current", "compact", "changes", "all")
OUTCOMES = ("exact", "normalized", "ambiguous", "missing")


def cases():
    rng = random.Random(SEED)
    quotes = tuple(f"Line {i} leaves the depot at 22:{i * 7:02}." for i in range(4))
    forms = [(q, q.replace(" ", "\n\n"), q + "\n\n" + q, "Other service.") for q in quotes]
    for rate in (0.05, 0.2, 0.5, 0.9):
        for repeat in range(16):
            state = [rng.randrange(4) for _ in quotes]
            pages, expected = [], []
            for day in range(30):
                if day:
                    for i in range(len(quotes)):
                        if rng.random() < rate:
                            state[i] = (state[i] + rng.randrange(1, 4)) % 4
                body = [row[s] for row, s in zip(forms, state, strict=True)]
                pages.append("\n\n".join([f"Notice {day + 1}", *body]))
                expected.append([OUTCOMES[s] for s in state])
            yield rate, repeat, quotes, pages, expected


def runs(history):
    return [name for name, _ in groupby(history)]


def study():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    protocol = (ROOT / "docs/trails/CHANGES.md").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(protocol).hexdigest() == PROTOCOL
    totals, samples = {}, []
    for rate, repeat, quotes, pages, expected in cases():
        result = scan(pages, quotes)
        pairs = [(i, i + 1, j) for i, (a, b) in enumerate(pairwise(expected))
                 for j in range(len(quotes)) if a[j] != b[j]]
        index = changes(result)
        actual = [(t.before, t.after, j) for t in index.pairs for j in range(len(quotes)) if t.rows() & 1 << j]
        assert not result.partial and not index.partial_sources and actual == pairs
        assert all(result.detail(row, day).status == label
                   for day, outcomes in enumerate(expected) for row, label in enumerate(outcomes))
        choices = result.latest, plan(result).selected, index.retained, result.related
        stats = {}
        for name, selected in zip(MODES, choices, strict=True):
            copied = scan([pages[d] for d in selected], quotes)
            same = 0
            for j, track in enumerate(copied.tracks):
                labels = [track.status(d) for d in track.positions]
                assert labels == [expected[d][j] for d in selected]
                same += runs(labels) == runs(outcomes[j] for outcomes in expected)
            complete = sum(a in selected and b in selected for a, b, _ in pairs)
            stats[name] = dict(versions=len(selected), paired=complete, equal_histories=same,
                               strongest=coverage(result, selected).strongest)
        assert stats["changes"]["paired"] == len(pairs)
        assert stats["changes"]["equal_histories"] == len(quotes)
        assert stats["changes"]["strongest"] == stats["all"]["strongest"]
        row = totals.setdefault(str(rate), {key: Counter() for key in MODES})
        for name, values in stats.items():
            row[name].update(values)
        samples.append({"rate": rate, "repeat": repeat, "events": len(pairs), "methods": stats})
    return dict(plan_lf_sha256=PROTOCOL, seed=SEED, histories=len(samples), quotes_per_history=4,
                days_per_history=30, totals=totals, samples=samples)


if __name__ == "__main__":
    measured = study()
    if "--verify" in sys.argv:
        if measured != json.loads((ROOT / "docs/trails/changes.json").read_bytes()):
            raise SystemExit("Change retention results differ.")
        print("All 64 daily histories agree with the change retention study.")
    else:
        print(json.dumps(measured, indent=2))
