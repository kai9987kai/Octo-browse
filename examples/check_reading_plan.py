"""Check the minimum reading plan against exhaustive subsets and raw edition sequences."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.reading_plan import plan  # noqa: E402
from octobrowse.revision_map import scan  # noqa: E402
from octobrowse.saved_pages import SavedPage  # noqa: E402

FOLDER = ROOT / "docs/maps"
ALPHABET = ("", "A", "B", "AB", "BA", "AAB")
URL = "https://reading.example.test/sequence"


def requirements(sequence, selected):
    """Reference uses only the raw lists. It knows nothing about map rows, bits or greedy choices."""
    for word in selected:
        first = 0
        for count, block in itertools.groupby(edition.count(word) for edition in sequence):
            last = first + len(list(block)) - 1
            yield first, last, word, count, None
            first = last + 1
        for i, (a, b) in enumerate(itertools.pairwise(sequence)):
            other = "A" if word == "B" else "B"
            if all(edition.count(term) == 1 for term in (word, other) for edition in (a, b)):
                if (a.index(word) < a.index(other)) != (b.index(word) < b.index(other)):
                    for j in (i, i + 1):
                        yield j, j, word, 1, (i, i + 1, other)


def exercise(sequence, chart, subset, table, candidates, totals):
    facts = set(requirements(sequence, subset))

    def valid(stops):
        return all(any(a <= v <= b for v in stops) for a, b, *_ in facts)

    covered = [s for s in candidates if valid(s)]
    n = len(sequence)
    assert tuple(range(n)) in covered
    size = min(map(len, covered))
    best = {s for s in covered if len(s) == size}
    result = plan(chart, tuple(table[word] for word in subset))
    assert result.stops in best, (sequence, subset, result)
    assert result.suggested == result.stops and len(result.reasons) == size - 2
    previous = 0
    for r in result.reasons:
        turn = r.turn
        witness = (turn.before, turn.after, chart.tracks[turn.witness].text) if turn else None
        assert (r.first, r.last, chart.tracks[r.row].text, r.count, witness) in facts
        assert previous < r.first <= r.last < n - 1
        previous = r.last
    for solution in best:
        variant = replace(result, stops=solution)
        for i in range(size):
            alternatives = {s[i] for s in best if s[:i] == solution[:i] and s[i + 1:] == solution[i + 1:]}
            assert set(variant.options(i)) == alternatives, (sequence, subset, solution, i)
            for choice in alternatives:
                revised = variant.choose(i, choice)
                assert revised.stops in best and revised.reset() == result
            if 0 < i < size - 1:
                constraint = result.reasons[i - 1]
                assert constraint.first <= solution[i] <= constraint.last
            totals["alternative_sets"] += 1
            totals["accepted_choices"] += len(alternatives)
    spaced = tuple(int(Fraction(i * (n - 1), size - 1) + Fraction(1, 2)) for i in range(size))
    assert len(set(spaced)) == size
    totals.update(cases=1, full=n, reads=size, endpoints=int(valid((0, n - 1))),
                  spaced=int(valid(spaced)), shorter=int(size < n), solutions=len(best),
                  disjoint_reasons=size - 2, subsets=len(candidates), several=int(len(best) > 1))


def panel(n):
    candidates = [(0, *middle, n - 1) for k in range(n - 1)
                  for middle in itertools.combinations(range(1, n - 1), k)]
    totals = Counter()
    for sequence in itertools.product(ALPHABET, repeat=n):
        pages = [ReadablePage("\n\n".join(("Fixed", *words)), "An edition", URL) for words in sequence]
        chart = scan(SavedPage(i, 1_700_000_000 + i, page) for i, page in enumerate(pages, 1))
        table = {item.text: i for i, item in enumerate(chart.tracks)}
        totals["histories"] += 1
        for subset in ("A", "B", "AB"):
            if set(subset) <= set("".join(sequence)):
                exercise(sequence, chart, subset, table, candidates, totals)
    assert totals["histories"] == len(ALPHABET) ** n
    return totals


def result():
    data = [panel(n) for n in range(2, 6)]
    total = sum(data, Counter())
    assessment = (FOLDER / "READING.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(plan_lf_sha256=hashlib.sha256(assessment).hexdigest(), editions=list(ALPHABET),
                panels=data, total=total, mismatches=0)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    observed = result()
    if args.verify:
        if observed != json.loads((FOLDER / "reading.json").read_bytes()):
            raise SystemExit("The reading plan results changed.")
        print(f"Checked {observed['total']['cases']:,} reading plans against all subsets and minimum alternatives.")
    else:
        print(json.dumps(observed, indent=2, sort_keys=True))
