"""Check every order decision against independent subset enumeration on small page pairs."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from itertools import pairwise, permutations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.landmarks import Block, Outline, Pair  # noqa: E402
from octobrowse.pair_choices import review  # noqa: E402

FOLDER = ROOT / "docs/maps"


def page(labels) -> Outline:
    return Outline(tuple(Block(f"Station number {i} on the hillside") for i in labels))


def reference(pairs: tuple[Pair, ...], manual: tuple[Pair, ...]) -> tuple[dict, list[frozenset[Pair]]]:
    """Try every subset. Include manual ties even if the two blocks differ."""
    candidates = set(pairs) | set(manual)
    options = sorted(candidates - set(manual))
    legal = []
    for mask in range(1 << len(options)):
        choice = sorted(manual + tuple(pair for k, pair in enumerate(options) if mask & (1 << k)))
        if all(i < x and j < y for (i, j), (x, y) in pairwise(choice)):
            legal.append(frozenset(choice))
    best = max(map(len, legal))
    optimal = [alignment for alignment in legal if len(alignment) == best]
    roles = {}
    for pair in candidates:
        alternatives = [row for row in legal if pair in row]
        if pair in manual:
            roles[pair] = ("fixed", 0)
        elif not alternatives:
            roles[pair] = ("blocked", None)
        elif all(pair in alignment for alignment in optimal):
            roles[pair] = ("every", 0)
        else:
            cost = best - max(map(len, alternatives))
            roles[pair] = ("shorter" if cost else "tie", cost)
    return roles, optimal


def check() -> dict:
    details = []
    for n in range(1, 7):
        total: Counter[str] = Counter()
        left = page(range(n))
        for order in permutations(range(n)):
            total["permutations"] += 1
            right = page(order)
            pairs = tuple((i, order.index(i)) for i in range(n))
            for manual in ((), *((p,) for p in product(range(n), repeat=2))):
                roles, best = reference(pairs, manual)
                report = review(left, right, manual)
                picked = report.selected.pairs
                mandatory = set.intersection(*(set(combo) for combo in best))
                if not (
                    len(report.items) == len(roles)
                    and {c.pair: (c.role, c.loss) for c in report.items} == roles
                    and list(picked) == sorted(set(picked)) and frozenset(picked) in best
                    and report.orders == len(best)
                    and report.without_ties().pairs == tuple(sorted(mandatory))
                    and set(report.without_ties().excluded) == set(pairs) - mandatory
                ):
                    raise ValueError(f"Different order or loss at {order} with {manual}.")
                total["trials"] += 1
                total["orders"] += len(best)
                total["several_orders"] += int(len(best) > 1)
                total["candidates"] += len(roles)
                for pair, (role, _) in roles.items():
                    total[role] += 1
                    if role == "tie":
                        total["selected_ties" if pair in picked else "other_ties"] += 1
        details.append(dict(length=n, **dict(sorted(total.items()))))

    order = [0, *(i for k in range(1, 65, 2) for i in (k + 1, k)), 65]
    a, b = page(range(66)), page(order)
    original, fixed = review(a, b), review(a, b, ((1, 2),))
    limit = review(page(range(800)), page(reversed(range(800))))
    if (original.orders != 2**32 or original.without_ties().pairs != ((0, 0), (65, 65))
            or fixed.orders != 2**31 or fixed.without_ties().pairs != ((0, 0), (1, 2), (65, 65))
            or limit.orders != 800 or limit.without_ties().pairs):
        raise ValueError("Wrong count or missed tie in a longer sequence.")
    try:
        review(a, b, ((1, 2), (2, 1)))
    except ValueError:
        pass
    else:
        raise ValueError("Accepted crossing constraints.")
    plan = (FOLDER / "CHOICES.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(plan_lf_sha256=hashlib.sha256(plan).hexdigest(), lengths=details,
                swaps=original.orders, fixed=fixed.orders, descending=limit.orders, mismatches=0)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data = check()
    if args.verify:
        if data != json.loads((FOLDER / "choices.json").read_bytes()):
            raise SystemExit("Unexpected result.")
        print("Each role, length loss, total and intersection matches exhaustive search.")
    else:
        print(json.dumps(data, indent=2))
