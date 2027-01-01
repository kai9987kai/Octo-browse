"""Check coordinated reading plans against complete subset enumeration and the full library boundary."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.check_reading_plan import ALPHABET, FOLDER, URL, requirements  # noqa: E402
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.reading_plan import Included, plan  # noqa: E402
from octobrowse.reading_routes import routes  # noqa: E402
from octobrowse.revision_map import scan  # noqa: E402
from octobrowse.saved_pages import MAX_COPIES, SavedPage  # noqa: E402


def chart_for(sequence):
    return scan(
        SavedPage(i, 1_700_000_000 + i, ReadablePage("\n\n".join(("Fixed", *words)), "An edition", URL))
        for i, words in enumerate(sequence, 1)
    )


def subsets(n):
    return [(0, *middle, n - 1) for k in range(n - 1)
            for middle in itertools.combinations(range(1, n - 1), k)]


def verify_reasons(result, facts, chart):
    previous = 0
    assert len(result.reasons) == len(result.stops) - 2
    for r, stop in zip(result.reasons, result.stops[1:-1], strict=True):
        assert previous < r.first <= stop <= r.last < result.versions - 1
        if isinstance(r, Included):
            assert r.first == r.last and stop in result.included
        else:
            turn = r.turn
            crossing = (turn.before, turn.after, chart.tracks[turn.witness].text) if turn else None
            assert (r.first, r.last, chart.tracks[r.row].text, r.count, crossing) in facts
        previous = r.last


def compare(chart, facts, initial, candidates, totals, *, all_origins=False):
    valid = [p for p in candidates if all(any(a <= v <= b for v in p) for a, b, *_ in facts)]
    first = [p for p in valid if len(p) == len(valid[0])]
    assert initial.stops in first
    totals["scopes"] += 1
    for origin in first if all_origins else [initial.stops]:
        current = replace(initial, stops=origin)
        for request in candidates:
            included = set(request)
            possible = [p for p in valid if included.issubset(p)]
            size = len(possible[0])
            best = [p for p in possible if len(p) == size]
            suggested = max(best, key=lambda p: (len(set(p).intersection(origin)), p))
            actual = routes(current, request[1:-1])
            preview = actual.preview
            assert preview.included == request[1:-1] and preview.stops == suggested
            assert actual.total == len(best) and preview.reset() == initial
            for v in range(preview.versions):
                count = sum(v in p for p in best)
                assert actual.through[v] == count
                assert min(len(p) for p in possible if v in p) == size + int(count == 0)
                totals["extra" if not count else "every" if count == len(best) else "some"] += 1
            for solution in best:
                variant = replace(preview, stops=solution)
                verify_reasons(variant, facts, chart)
                for i in range(size):
                    allowed = {p[i] for p in best if p[:i] == solution[:i] and p[i+1:] == solution[i+1:]}
                    assert set(variant.options(i)) == allowed
            simple = len(included.union(origin))
            totals.update(requests=1, solutions=len(best), ties=int(len(best) > 1), minimum_visits=size,
                          append_visits=simple, fewer=int(size < simple), stop_menus=size * len(best),
                          no_single_swap=int(size == len(origin) and not any(
                              len(set(p).difference(origin)) <= 1 for p in best
                          )))


def panel(n):
    counts = Counter()
    candidates = subsets(n)
    for sequence in itertools.product(ALPHABET, repeat=n):
        chart = chart_for(sequence)
        table = {t.text: i for i, t in enumerate(chart.tracks)}
        counts["histories"] += 1
        for group in ("A", "B", "AB"):
            if set(group) <= set(table):
                original = plan(chart, tuple(table[word] for word in group))
                compare(chart, set(requirements(sequence, group)), original, candidates, counts)
    return counts


def coordination():
    sequence = ("", "A", "AB", "BC", "C", "")
    chart = chart_for(sequence)
    initial = plan(chart, chart.select("changed", ""))
    facts = set()
    for start, letter in enumerate("ABC", 1):
        assert [i for i, text in enumerate(sequence) if letter in text] == [start, start + 1]
        facts.update({(0, start - 1, letter, 0, None), (start, start + 1, letter, 1, None),
                      (start + 2, 5, letter, 0, None)})
    counts = Counter()
    compare(chart, facts, initial, subsets(6), counts, all_origins=True)
    examples = {}
    for fixed in ((), (1,), (4,), (1, 4)):
        result = routes(initial, fixed)
        examples["+".join(f"v{i + 1}" for i in fixed) or "original"] = dict(
            plans=result.total, stops=[v + 1 for v in result.preview.stops], through=list(result.through)
        )
    return dict(totals=counts, examples=examples)


def large():
    runs = [3] * 82 + [2]
    words = [()] + [(f"Passage {i + 1}",) for i, n in enumerate(runs) for _ in range(n)] + [()]
    assert len(words) == MAX_COPIES
    chart = chart_for(words)
    original = plan(chart, chart.select("changed", ""))
    result = routes(original, ())
    expected = 3 ** 82 * 2
    assert result.total == expected and len(result.preview.stops) == len(runs) + 2
    assert result.through == (expected, *(expected // n for n in runs for _ in range(n)), expected)
    all_stops = routes(original, tuple(range(MAX_COPIES)))
    assert all_stops.total == 1 and all_stops.through == (1,) * MAX_COPIES
    empty = routes(plan(chart, (0,)), ())
    assert chart.tracks[0].text == "Fixed" and empty.preview.stops == (0, MAX_COPIES - 1)
    assert empty.through == (1, *((0,) * (MAX_COPIES - 2)), 1)
    return dict(saves=len(words), minimum=len(result.preview.stops), plans=expected,
                all_included=len(all_stops.preview.stops), unchanged=len(empty.preview.stops))


def timings():
    """Advisory costs once the map and original plan already exist. Exclude drawing and file I/O."""
    import math
    import platform
    import statistics
    import time
    import tracemalloc

    chart = chart_for([()] + [(f"Run {i // 3}",) for i in range(MAX_COPIES - 2)] + [()])
    sparse = plan(chart, (0,))
    runs = plan(chart, chart.select("changed", ""))
    dense = chart_for(["A" if i % 2 else "" for i in range(MAX_COPIES)])
    fixed = plan(dense, dense.select("changed", ""))
    cases = {
        "endpoints": (sparse, (), 2, 1),
        "multiple": (runs, (), 85, 2 * 3 ** 82),
        "requested": (runs, (1, 2), 86, 2 * 3 ** 81),
        "all_dates": (sparse, tuple(range(MAX_COPIES)), MAX_COPIES, 1),
        "alternating": (fixed, (), MAX_COPIES, 1),
    }
    groups = list(cases)
    measurements = {k: [] for k in groups}
    for iteration in range(51):
        offset = iteration % len(groups)
        for key in groups[offset:] + groups[:offset]:
            original, include, visits, count = cases[key]
            start = time.perf_counter_ns()
            choice = routes(original, include)
            elapsed = time.perf_counter_ns() - start
            assert (len(choice.preview.stops), choice.total) == (visits, count)
            if iteration:  # one warm-up per input
                measurements[key].append(elapsed)
    data = {}
    for key in groups:
        original, include, visits, count = cases[key]
        tracemalloc.start()
        try:
            choice = routes(original, include)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        values = measurements[key]
        p95 = sorted(values)[math.ceil(len(values) * .95) - 1]
        data[key] = dict(visits=visits, solutions=count, peak_python_bytes=peak, samples_ns=values,
                         median_ms=statistics.median(values) / 1e6, p95_ms=p95 / 1e6)
    inputs = {}
    for path in (Path(__file__), ROOT / "octobrowse/reading_plan.py", ROOT / "octobrowse/reading_routes.py"):
        inputs[path.name] = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return dict(python=platform.python_version(), platform=platform.system(), saves=MAX_COPIES,
                inputs_lf_sha256=inputs, cases=data)


def result():
    panels = [panel(n) for n in range(2, 6)]
    keys = sorted(set().union(*panels))
    panels = [{k: p[k] for k in keys} for p in panels]
    totals = {k: sum(p[k] for p in panels) for k in keys}
    document = (FOLDER / "ROUTES.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(plan_lf_sha256=hashlib.sha256(document).hexdigest(), panels=panels,
                total=totals, coordinated=coordination(), large=large(), mismatches=0)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--timings", action="store_true", help="Measure 50 warm completions for five full libraries.")
    args = parser.parse_args()
    if args.timings:
        print(json.dumps(timings(), indent=2, sort_keys=True))
        raise SystemExit(0)
    data = result()
    if args.verify:
        if data != json.loads((FOLDER / "routes.json").read_bytes()):
            raise SystemExit("The reading routes results changed.")
        print(f"Checked {data['total']['requests']:,} combinations of saves and all minimum completions.")
    else:
        print(json.dumps(data, indent=2, sort_keys=True))
