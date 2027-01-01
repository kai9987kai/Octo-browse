"""Differential test for Revision Map. Original text only, with no browser, network or installed packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from itertools import combinations, permutations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.revision_map import KINDS, scan  # noqa: E402
from octobrowse.saved_pages import SavedPage  # noqa: E402

HERE = ROOT / "docs/maps"
SOURCE = "https://archives.example.test/sample"
OPTIONS = ("A", "B", "AB", "BA", "AA")
SENTENCES = ("灯台 🪼", "A\nsingle newline", "É", "E\u0301", '<a href="file:///x">Read this</a>')


def nested(left, right):
    """Deliberately quadratic. Look at every pair of unique, shared paragraphs."""
    eligible = [x for x in left if left.count(x) == right.count(x) == 1]
    witnesses = {x: set() for x in eligible}
    for x, y in combinations(eligible, 2):
        if right.index(x) > right.index(y):
            witnesses[x].add(y)
            witnesses[y].add(x)
    return witnesses


def classify(counts):
    if all(counts):
        return "throughout" if min(counts) == max(counts) else "counts"
    if counts[0] and counts[-1]:
        return "returned"
    if counts[-1]:
        return "added"
    return "lost" if counts[0] else "between"


def run(versions, totals):
    copies = [SavedPage(190 - j * 7, 1_700_000_000 + (j * 7) % 9,
                        ReadablePage("\n\n".join(paras), f"Edition {j}", SOURCE + f"#{j}"))
              for j, paras in enumerate(versions)]
    chart = scan(copies)
    n = len(versions)
    totals["intervals"] += 1
    labels = list(dict.fromkeys(label for v in versions for label in v))
    assert labels == [row.text for row in chart.tracks]
    assert [v.edition.copy_id for v in chart.versions] == [c.id for c in copies]
    turns = [nested(versions[i - 1], versions[i]) for i in range(1, n)]
    endpoints = nested(versions[0], versions[-1])
    unseen = set(chart.select("hidden"))
    for k, label in enumerate(labels):
        row = chart.tracks[k]
        counts = [v.count(label) for v in versions]
        totals["paragraph_histories"] += 1
        assert row.kind == classify(counts)
        totals[row.kind] += 1
        differs = counts[0] != counts[-1]
        changed = len(set(counts)) > 1
        totals["count_variations"] += int(changed)
        totals["endpoint_count_detected"] += int(differs)
        totals["endpoint_count_missed"] += int(changed and not differs)
        assert (k in unseen) == (changed and not differs)
        assert row.counts(n) == tuple(counts)
        assert row.variations == sum(1 << i for i in range(1, n) if counts[i] != counts[i - 1])
        assert row.present == sum(1 << i for i in range(n) if counts[i])
        assert row.repeated == sum(1 << i for i in range(n) if counts[i] > 1)
        if label in endpoints:
            shifted = versions[0].index(label) != versions[-1].index(label)
            reversed_order = bool(endpoints[label])
            totals["eligible_at_ends"] += 1
            totals["index_shift_" + ("true_" if shifted == reversed_order else "false_")
                   + ("positive" if shifted else "negative")] += 1
        if row.endpoints:
            assert (row.endpoints.before, row.endpoints.after) == (0, n - 1)
            assert labels[row.endpoints.witness] in endpoints[label]
            totals["end_reversal_witnesses"] += 1
        assert bool(row.endpoints) == bool(endpoints.get(label))
        assert [(w.before, w.after) for w in row.turns] == [
            (i, i + 1) for i, step in enumerate(turns) if step.get(label)
        ]
        for w in row.turns:
            assert labels[w.witness] in turns[w.before][label]
            totals["step_reversal_witnesses"] += 1
        assert row.changed == bool(changed or row.endpoints or row.turns)
        for j, paras in enumerate(versions):
            indices = [i for i, word in enumerate(paras) if word == label]
            assert [p.paragraph for p in row.in_version(j)] == [i + 1 for i in indices]
            for occurrence, position in enumerate(indices, 1):
                place = chart.locate(copies[j], k, j, occurrence)
                start = sum(len(s) + 2 for s in paras[:position])
                assert (place.start, place.end) == (start, start + len(label))
                assert copies[j].page.text[place.start:place.end] == label
                totals["citations"] += 1


def compare():
    groups = {}
    for name in ("histories", "permutations", "edits"):
        totals = Counter(dict.fromkeys((*KINDS, "index_shift_true_positive", "index_shift_true_negative",
                                        "index_shift_false_positive", "index_shift_false_negative"), 0))
        if name == "histories":
            for history in product(OPTIONS, repeat=4):
                for first, last in combinations(range(len(history)), 2):
                    run(history[first:last + 1], totals)
        elif name == "permutations":
            for size in range(1, 6):
                words = SENTENCES[:size]
                for versions in product(permutations(words), repeat=2):
                    run(versions, totals)
        else:
            # Explicitly include insertions and missing, duplicated, reversed and restored rows.
            for a, b, c, d, e in permutations(SENTENCES):
                versions = ((a, b, c), (d, a, b, c), (a, e, e, c, b), (c, a, e), (a, b, c))
                for first, last in combinations(range(len(versions)), 2):
                    run(versions[first:last + 1], totals)
        assert totals["intervals"] == {"histories": 3750, "permutations": 15017, "edits": 1200}[name]
        groups[name] = dict(sorted(totals.items()))
    return {"protocol_lf_sha256": hashlib.sha256((HERE / "PLAN.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
            "history_alphabet": list(OPTIONS), "max_permutation_size": len(SENTENCES),
            "cases": groups, "all_checks_matched": True}


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    report = compare()
    if parser.parse_args().verify:
        if report != json.loads((HERE / "revisions.json").read_bytes()):
            raise SystemExit("The reference results changed.")
        print("Replayed all reference histories, witnesses and quote locations.")
    else:
        print(json.dumps(report, indent=2))
