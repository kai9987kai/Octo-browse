"""Check sequences of changes to a reading plan against direct enumeration.

These longer, synthetic histories supplement the exhaustive short histories
in check_reading_routes.py. They do not describe real browsing behavior.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.reading_plan import Included, plan  # noqa: E402
from octobrowse.reading_routes import routes  # noqa: E402
from octobrowse.revision_map import scan  # noqa: E402
from octobrowse.saved_pages import SavedPage  # noqa: E402

WORDS = ("Tram 🛤", "Montée", "Διαδρομή", "電車", "Straße", "מסילה")
SEED = 451007


def needs(editions, selected):
    """Use only the raw editions. Compare every unique pair in adjacent saves."""
    result = set()
    for word in selected:
        begin = 0
        for count, sequence in itertools.groupby(row.count(word) for row in editions):
            end = begin + len(tuple(sequence)) - 1
            result.add((begin, end, word, count, None))
            begin = end + 1
        for i, (left, right) in enumerate(itertools.pairwise(editions)):
            for other in WORDS:
                if word == other or any(doc.count(token) != 1 for doc in (left, right) for token in (word, other)):
                    continue
                if (left.index(word) < left.index(other)) != (right.index(word) < right.index(other)):
                    for v in (i, i + 1):
                        result.add((v, v, word, 1, (i, i + 1, other)))
    return result


def check(editions, selection, requests, stats):
    n = len(editions)
    versions = [SavedPage(i + 100, 1_700_000_000 + i, ReadablePage(
        "\n\n".join(("Index", *edition)), "Local", "https://example.test/fixed"
    )) for i, edition in enumerate(editions)]
    chart = scan(versions)
    rows = {t.text: i for i, t in enumerate(chart.tracks)}
    initial = plan(chart, tuple(rows[s] for s in selection))
    facts = needs(editions, selection)
    intervals = {frozenset(range(a, b + 1)) for a, b, *_ in facts}
    candidates = [(0, *middle, n - 1) for k in range(n - 1)
                  for middle in itertools.combinations(range(1, n - 1), k)]
    usable = [p for p in candidates if all(not segment.isdisjoint(p) for segment in intervals)]
    assert len(initial.stops) == len(usable[0]) and initial.stops in usable
    stats.update(histories=1, candidates=len(candidates), order_witnesses=sum(f[-1] is not None for f in facts))
    current = initial
    adjusted = False
    for chosen in requests:
        stats["after_adjustment"] += int(adjusted)
        adjusted = False
        wanted = set(chosen) - {0, n - 1}
        allowed = [p for p in usable if wanted.issubset(p)]
        solutions = [p for p in allowed if len(p) == len(allowed[0])]
        previous = set(current.stops)
        target = max(solutions, key=lambda p: (len(previous.intersection(p)), p))
        result = routes(current, chosen)
        preview = result.preview
        assert preview.included == tuple(sorted(wanted)) and preview.stops == target
        assert result.total == len(solutions) and result.through == tuple(
            sum(i in p for p in solutions) for i in range(n)
        )
        assert preview.reset() == initial
        for stop, reason in zip(target[1:-1], preview.reasons, strict=True):
            assert reason.first <= stop <= reason.last
            if isinstance(reason, Included):
                assert reason.first == reason.last and stop in wanted
            else:
                turn = reason.turn
                witness = None if turn is None else (turn.before, turn.after, chart.tracks[turn.witness].text)
                assert (reason.first, reason.last, chart.tracks[reason.row].text, reason.count, witness) in facts
        for i in range(len(target)):
            options = {p[i] for p in solutions if p[:i] + p[i + 1:] == target[:i] + target[i + 1:]}
            assert set(preview.options(i)) == options
            for v in options:
                assert preview.choose(i, v).stops in solutions
        assert all(word not in result.text() for word in (*WORDS, "example.test", "Local"))
        stats.update(edits=1, menus=len(target), counts=n, ties=int(len(solutions) > 1),
                     removals=int(bool(set(current.included) - wanted)),
                     changed_from_default=int(preview.stops != initial.stops))
        current = preview
        for i, stop in enumerate(target):
            alternatives = list(preview.options(i))
            if len(alternatives) > 1:
                current = preview.choose(i, next(v for v in alternatives if v != stop))
                adjusted = True
                stats.update(adjustments=1)
                break


def compute():
    if not __debug__:
        raise ValueError("Run without optimization so the reference checks are active.")
    rng = random.Random(SEED)
    dig = hashlib.sha256()
    totals = Counter()
    for length in range(6, 13):
        for j in range(60):
            editions = []
            for i in range(length):
                if not i or rng.randrange(3) == 0:
                    current = [rng.choice(WORDS) for _ in range(rng.randrange(1, 10))]
                elif rng.randrange(3) == 0:
                    current = current.copy()
                    rng.shuffle(current)
                editions.append(tuple(current))
            available = [s for s in WORDS if any(s in row for row in editions)]
            selection = rng.sample(available, k=rng.randint(1, len(available)))
            requests = [(), tuple(range(length)), ()]
            requests.extend(tuple(rng.randrange(length) for _ in range(rng.randrange(length + 1))) for _ in range(9))
            dig.update(json.dumps([editions, selection, requests], separators=(",", ":")).encode())
            try:
                check(editions, selection, requests, totals)
            except Exception:
                print(length, j, selection, editions, requests, file=sys.stderr)
                raise
    return dict(seed=SEED, inputs=dig.hexdigest(), **totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Compare with the recorded results.")
    args = parser.parse_args()
    result = compute()
    if args.verify:
        saved = json.loads((ROOT / "docs/maps/validation.json").read_bytes())["route_edits"]
        if result != saved:
            raise SystemExit("Reading plan edit counts or inputs differ from the recorded run.")
        print(f"Verified {result['edits']:,} edits across {result['histories']} fictional histories.")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
