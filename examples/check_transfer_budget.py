"""Independent, deterministic enumeration of small transfer decisions. No Qt needed."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from dataclasses import replace
from itertools import combinations, pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.trail_lesson import NIGHT, STATION, lesson  # noqa: E402
from octobrowse.trail_pack import plan  # noqa: E402
from octobrowse.trails import Trails, trace  # noqa: E402
from octobrowse.transfer_review import omissions, review  # noqa: E402

SEED = 4307


def generated(rng: random.Random) -> Trails:
    """Use real quote matching on two interleaved sources. Each has three claims."""
    library, examples = lesson()
    stories = []
    for i, note in enumerate(library.notes):
        stories.append(dict(note, url=NIGHT if i < 3 else STATION, quote=f"Quay {i} is open."))
    pages = []
    for index in range(8):
        column = []
        url = NIGHT if index % 2 == 0 else STATION
        for note in stories:
            if note["url"] == url:
                q = note["quote"]
                column.append(rng.choice(("", q, q.replace(" is", "\n is"), q + " " + q)))
        text = f"Day {index // 2 + 1} " + " ".join(column) + "." * rng.randrange(1, 7)
        page = replace(examples[0].page, url=url, text=text)
        pages.append(replace(examples[0], id=index + 1, page=page))
    return trace(library.boards.current, stories, tuple(pages))


def subsets(items):
    return (frozenset(group) for n in range(len(items) + 1) for group in combinations(sorted(items), n))


def observations(data):
    """Read adjacent states directly, without the change index or a bit mask."""
    edges = []
    for track in data.tracks:
        for a, b in pairwise(track.positions):
            old, new = track.status(a), track.status(b)
            if not {old, new}.intersection({"unchecked", "unquoted"}) and old != new:
                edges.append((a, b))
    return edges


def exercise(data, digest):
    edges = observations(data)
    counters = Counter()
    universe = frozenset(data.related)
    current = {source[-1] for source in data.sources}

    def value(chosen):
        return (sum(a in chosen and b in chosen for a, b in edges), len(current & chosen), -len(chosen),
                -sum(len(data.pages[i].page.text) for i in chosen), tuple(sorted(chosen, reverse=True)))

    scores = {choice: value(choice) for choice in subsets(universe)}
    for fixed in scores:
        result = review(data, fixed)
        gaps = omissions(data, result.events, fixed)
        expected = {(a, b) for a, b in edges if not {a, b} <= fixed}
        observed = {(p.before, p.after) for p in gaps.missing}
        if (expected != observed or set(gaps.latest) != current - fixed
                or gaps.included != scores[fixed][0] or gaps.total_changes != len(edges)):
            raise ValueError("Omission report differs.")
        remaining = universe - fixed
        expansions = [fixed | additions for additions in subsets(remaining)]
        recent = sorted(remaining, key=lambda i: (i in current, i), reverse=True)
        greedy = fixed
        for limit in range(len(remaining) + 1):
            if limit:
                greedy = max((greedy | {i} for i in universe - greedy), key=scores.__getitem__)
            latest = fixed | set(recent[:limit])
            exact = max((s for s in expansions if len(s) <= len(fixed) + limit), key=scores.__getitem__)
            actual = result.for_limit(limit)
            chosen = fixed | set(actual.added)
            if (chosen != exact or not remaining.issuperset(actual.added) or len(actual.added) > limit
                    or (actual.retained, actual.latest) != scores[exact][:2]
                    or actual.characters != scores[fixed][3] - scores[exact][3]):
                raise ValueError("Mismatch with exhaustive subsets.")
            record = (sorted(fixed), limit, actual.added, actual.retained, actual.latest, actual.characters)
            digest.update((json.dumps(record) + "\n").encode())
            counters["decisions"] += 1
            for name, other in (("greedy", greedy), ("latest", latest)):
                gain = actual.retained - scores[other][0]
                outcome = "win" if gain > 0 else "loss" if gain < 0 else "tie"
                counters[name + "_" + outcome] += 1
                counters[name + "_net_changes"] += gain
    return counters


def study():
    library, pages = lesson()
    data = trace(library.boards.current, library.notes, pages)
    book = review(data, plan(data).selected)
    cases = {"latest": data.latest, "match_quotes": book.fixed, "keep_changes": book.events.retained,
             "all": data.related}
    choices = {}
    for name, fixed in cases.items():
        result = review(data, fixed)
        gaps = omissions(data, result.events, fixed)
        choices[name] = dict(selected=sorted(fixed), omitted_latest=len(gaps.latest), missing_pairs=len(gaps.missing),
                             missing_changes=gaps.missing_changes,
                             curve=[[p.retained, p.latest, list(p.added), p.characters] for p in result.options])
    digest = hashlib.sha256()
    rng = random.Random(SEED)
    results = exercise(data, digest)
    for _ in range(32):
        results.update(exercise(generated(rng), digest))
    keys = ["decisions"] + [c + "_" + k for c in ("greedy", "latest") for k in ("win", "loss", "tie", "net_changes")]
    return dict(seed=SEED, panels=33, initial_selections=64 + 32 * 256, tram=choices,
                totals={k: results[k] for k in keys}, decisions_sha256=digest.hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--output", type=Path)
    modes.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = study()
    if args.verify and result != json.loads((ROOT / "docs/timeline/budget.json").read_bytes()):
        raise ValueError("Transfer budget decisions changed.")
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            print(json.dumps(result, indent=2), file=output)
    print(result["totals"])
