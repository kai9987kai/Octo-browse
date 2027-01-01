"""A second, fixed geometric panel with local jitter, false friends and withheld check positions."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.check_alignment import HERE, METHODS, score  # noqa: E402
from octobrowse.landmarks import Block, Layout, Outline, align, fit  # noqa: E402

AUTO = ("reflow", "intro", "missing", "alternating", "repeated", "swapped", "homonym")
FAMILIES = ("equal", *AUTO, "manual", "unrelated")
SEED, N, BOOTSTRAPS = 450627, 32, 2000
MANUAL = ((1, 1), (9, 9), (21, 21), (28, 28))


@dataclass(frozen=True)
class Side:
    outline: Outline
    layout: Layout
    ids: tuple[int, ...]
    truth: dict[int, float]


def make(name: str, run: int) -> tuple[Side, Side]:
    """Ground-truth section IDs never enter the algorithm. Labels can be deliberately misleading."""
    rng = random.Random(SEED + 997 * run)
    heights = [rng.randint(240, 620) for _ in range(16)]
    order = list(range(len(heights)))
    viewport = rng.randint(370, 905)

    def page(right: bool):
        h = rng.randint(380, 920) if right else viewport
        y = rng.randint(50, 375)
        if right and name == "intro":
            y += 860 + 11 * run
        keys = order.copy()
        if right and name == "swapped":
            keys[3:5], keys[11:13] = keys[11:13], keys[3:5]
        blocks, points, ids = [], [], []
        truth = {}
        for k in keys:
            if (name == "missing" and not right and k == 6 + run % 5
                    or name == "alternating" and k % 6 == (1 if right else 4)):
                y += 430 + 27 * run
            height = heights[k] * (rng.randint(63, 158) / 100 if right else 1)
            cut = height * rng.randint(34, 67) / 100
            for half, offset, length in ((0, 0.0, cut), (1, cut, height - cut)):
                identity = k * 2 + half
                text = f"Overlook {k}" if not half else f"Survey team at the overlook on trail {k}."
                if right and name in ("manual", "unrelated"):
                    text = f"Estación {k}" if not half else f"Excursión a la montaña por el sendero {k}."
                if name == "repeated" and k in (2, 6, 12):
                    text = "Opening hours" if not half else "Check the museum board for details."
                if right and name == "homonym" and 5 <= k <= 9:
                    # The same names now refer to different sections. Equal text can mislead.
                    text = f"Overlook {k - 1}" if not half else f"Survey team at the overlook on trail {k - 1}."
                ids.append(identity)
                points.append(y + offset)
                blocks.append(Block(text, 2 if not half else 0))
                truth[identity] = y + offset + length * rng.randint(24, 76) / 100 - 0.18 * h
            y += height
        return Side(Outline(tuple(blocks)), Layout(h, y + rng.randint(100, 960) - h, tuple(points)), tuple(ids), truth)

    left = page(False)
    return left, left if name == "equal" else page(True)


def describe(samples) -> dict:
    return {m: score(samples[m]) if samples[m] else None for m in METHODS}


def bootstrap(deltas) -> dict:
    rng = random.Random(SEED + 1)
    result = {}
    for control in METHODS[:2]:
        groups = [deltas[name][control] for name in AUTO]
        means = []
        for _ in range(BOOTSTRAPS):
            sampled = [rng.choice(batch) for batch in groups for _ in range(len(batch))]
            means.append(sum(sampled) / len(sampled))
        means.sort()
        values = [v for batch in groups for v in batch]
        result[control] = {
            "pairs": len(values), "mean_pair_median_error_saved_px": round(statistics.mean(values), 5),
            "ci95": [round(means[i], 5) for i in (49, 1949)],
            "positive": sum(x > 0 for x in values), "negative": sum(x < 0 for x in values),
            "zero": values.count(0),
        }
    return result


def compare() -> dict:
    reports = {}
    deltas = {name: defaultdict(list) for name in FAMILIES}
    pools = defaultdict(lambda: defaultdict(list))
    for name in FAMILIES:
        samples = defaultdict(lambda: defaultdict(list))
        counts = Counter(dict.fromkeys(("declined", "off_page", "anchors", "wrong_anchor", "paused", "probes"), 0))
        for run in range(N):
            left, right = make(name, run)
            match = align(left.outline, right.outline, MANUAL if name == "manual" else ())
            path = fit(left.layout, right.layout, match.pairs)
            if not path:
                counts["declined"] += 1
                continue
            counts["anchors"] += len(path.anchors)
            counts["wrong_anchor"] += sum(left.ids[i] != right.ids[j] for i, j in path.anchors)
            delta = defaultdict(list)
            for reverse in (False, True):
                a, b = (right, left) if reverse else (left, right)
                x, y = (path.right, path.left) if reverse else (path.left, path.right)
                for key, here in a.truth.items():
                    there = b.truth[key]
                    if not (0 <= here <= a.layout.extent and 0 <= there <= b.layout.extent):
                        counts["off_page"] += 1
                        continue
                    counts["probes"] += 1
                    paused = path.uncertain(here, match.excluded, reverse=reverse)
                    counts["paused"] += int(paused)
                    line = y[1] + (here - x[1]) * (y[-2] - y[1]) / (x[-2] - x[1])
                    guesses = (here / x[-1] * y[-1], min(max(0, line), y[-1]), path.project(here, reverse=reverse))
                    errors = tuple(abs(v - there) for v in guesses)
                    for method, error in zip(METHODS, errors, strict=True):
                        item = error, error / b.layout.viewport
                        groups = ["all", "reverse" if reverse else "forward"]
                        if not paused:
                            groups.append("allowed")
                        for group in groups:
                            samples[group][method].append(item)
                            if name in AUTO:
                                pools[group][method].append(item)
                        if method != "matched":
                            delta[method].append(error - errors[-1])
            for control, values in delta.items():
                deltas[name][control].append(statistics.median(values))
        reports[name] = {"counts": dict(counts)} | {g: describe(v) for g, v in samples.items()}
    pooled = {g: describe(v) for g, v in pools.items()}
    checks = {
        "equal_max_two_pixels": reports["equal"]["all"]["matched"]["css_pixels"]["max"] <= 2,
        "unrelated_declined": reports["unrelated"]["counts"]["declined"] == N,
        "automatic_half_median": pooled["all"]["matched"]["css_pixels"]["median"] * 2
        <= pooled["all"]["proportional"]["css_pixels"]["median"],
    }
    return {"plan_lf_sha256": hashlib.sha256((HERE / "FOLLOWUP.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
            "seed": SEED, "pairs_per_family": N, "families": reports, "automatic": pooled,
            "paired": bootstrap(deltas), "targets": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = compare()
    if args.verify:
        if report != json.loads((HERE / "reflow.json").read_bytes()):
            raise SystemExit("Different results for the second geometric panel.")
        print("All families, directions, abstentions and paired differences replayed.", report["targets"])
    else:
        print(json.dumps(report, indent=2))
