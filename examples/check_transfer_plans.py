"""Check Match quotes against every combination of best locations on four editions.

Each quotation has one of 15 nonempty sets of strongest locations, or none.
Duplicate sets cannot add a requirement. Check all 2**15 subsets, once at
equal lengths and once at unequal lengths. All input text here is fictional.
"""

from __future__ import annotations

import itertools
import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.trail_pack import MAX_STATES, MAX_TRIALS, plan  # noqa: E402
from tests.test_trails import scan  # noqa: E402


def choices(items):
    return itertools.chain.from_iterable(itertools.combinations(items, k) for k in range(len(items) + 1))


EDITIONS = tuple(range(4))
SUPPORT = tuple(frozenset(s) for s in choices(EDITIONS) if s)


def fixture(extra):
    """Use exact, spacing-only, weaker alternative, missing and repeated text."""
    quotes = [f"The bus for stop {i:02} leaves at noon." for i in range(len(SUPPORT))]
    repeated = "Always buy a ticket."
    pages = []
    for day in EDITIONS:
        parts = [repeated, repeated]
        for i, slots in enumerate(SUPPORT):
            exact = quotes[i]
            spaced = exact.replace(" leaves", "\n\nleaves")
            if day in slots:
                parts.append(spaced if i % 2 else exact)
            elif i % 2 == 0:
                parts.append(spaced)
        pages.append("\n\n".join(parts))
    longest = max(map(len, pages))
    texts = [text + "\n\n" + "x" * (longest + 8 + extra[day] - len(text)) for day, text in enumerate(pages)]
    data = scan(texts, [*quotes, "This service is suspended.", repeated])
    assert not data.partial and data.related == EDITIONS
    for i, required in enumerate(SUPPORT):
        row = data.tracks[i]
        target = "normalized" if i % 2 else "exact"
        assert {day for day in EDITIONS if row.status(day) == target} == required
        if i % 2:
            assert not row.exact
    assert data.tracks[-2].category == "absent" and data.tracks[-1].category == "repeated"
    return data, list(map(len, texts))


def exercise(extra):
    data, lengths = fixture(extra)

    def cost(selected):
        return len(selected), sum(lengths[d] for d in selected), tuple(-day for day in reversed(selected))

    # No dynamic programming, coverage masks or solver costs in the reference.
    ordered = sorted(choices(EDITIONS), key=cost)
    cases = shortcuts = extra_days = longer = different_ties = 0
    for indices in choices(tuple(range(len(SUPPORT)))):
        required = [SUPPORT[n] for n in indices]
        rows = tuple(data.tracks[n] for n in indices) + data.tracks[-2:]
        query = replace(data, tracks=rows)
        best = next(days for days in ordered if all(slots.intersection(days) for slots in required))
        exact = plan(query)
        fallback = plan(query, budget=0)
        assert exact.minimum and exact.selected == best
        assert fallback.trials == 0
        assert all(slots.intersection(fallback.selected) for slots in required)
        assert set(fallback.selected) <= set(EDITIONS)
        assert cost(fallback.selected) <= min(cost(exact.greedy), cost(exact.last_matches))
        if fallback.minimum:
            assert fallback.selected == best
        shortcuts += int(not fallback.minimum)
        if len(fallback.selected) != len(best):
            extra_days += 1
        elif cost(fallback.selected)[1] != cost(best)[1]:
            longer += 1
        elif fallback.selected != best:
            different_ties += 1
        cases += 1
    assert cases == 2 ** len(SUPPORT)
    return dict(edition_lengths=lengths, cases=cases, complete_optima=cases, zero_budget_full_coverage=cases,
                zero_budget_without_proof=shortcuts, zero_budget_more_copies=extra_days,
                zero_budget_same_count_more_text=longer, zero_budget_only_tie_differs=different_ties)


def bounded_case():
    """Each pair has a unique quote. Exhausting the state table must be safe."""
    quotes = [f"All buses for stop {i:02} have left." for i in range(16)]
    pages = [q + extra for q in quotes for extra in ("", " Later copy.")]
    data = scan(pages, quotes)
    assert not data.partial and len(data.tracks) == 16 and len(data.pages) == 32
    result = plan(data)
    assert 0 < result.trials < MAX_TRIALS and not result.minimum
    assert result.selected == tuple(range(0, 32, 2))
    assert all(any(quote in pages[i] for i in result.selected) for quote in quotes)
    return dict(editions=len(pages), quotes=len(quotes), saved=len(result.selected),
                state_limit=MAX_STATES, trials=result.trials, claimed_minimum=result.minimum)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O. This check needs assertions.")
    result = dict(four_editions=[exercise(layout) for layout in ((0, 0, 0, 0), (0, 164, 35, 280))],
                  bounded=bounded_case())
    if "--verify" in sys.argv:
        if result != json.loads((ROOT / "docs/trails/selection.json").read_bytes()):
            raise SystemExit("Four-edition results differ. Inspect the changed counts.")
        print("All 65,536 optima and 65,536 zero-budget coverage checks passed.")
    else:
        print(json.dumps(result, indent=2))
