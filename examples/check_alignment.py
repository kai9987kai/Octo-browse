"""Geometric controls for Page Map, with the locations of the probes kept out of the match."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.landmarks import Block, Layout, Outline, align, fit  # noqa: E402

FAMILIES = ("equal", "height", "introduction", "middle", "deletion", "alternating",
            "reordered", "repeated", "viewports", "manual", "unrelated")
METHODS = ("proportional", "two_points", "matched")
HERE = ROOT / "docs/maps"


def page(name: str, run: int, right: bool) -> tuple:
    """Return visible content and separately labelled reference positions in this synthetic layout."""
    order = list(range(27))
    if name == "reordered" and right:
        order[4:8], order[18:22] = order[18:22], order[4:8]
    viewport = 410 + run * 23
    if name == "viewports" and right:
        viewport = 970 - run * 24
    y = 36 if run == 0 else 200 + run * 4
    tops, blocks, truth = [], [], {}
    direction = "eastern" if right else "western"
    for k in order:
        height = 140 + ((71 * k + 23 * run) % 161)
        size = 730 + run * 61
        if right and name == "introduction" and k == 0:
            y += size
        if name == "middle" and right and k == 10 + 2 * (run % 5):
            y += size
        if name == "deletion" and not right and k == 8 + (run % 5):
            y += size
        if name in ("alternating", "manual") and k % 8 == (2 if right else 6):
            y += size // 2
        if name in ("height", "viewports") and right:
            height = round(height * (1.42 if k < 14 else 0.81))
        if k % 2:
            # The measurement point is deliberately absent from the landmarks.
            text = f"A field log for the {direction} side, page {k}"
        elif name in ("unrelated", "manual") and right:
            text = f"Capítulo {k} del viaje"
        elif name == "repeated" and k in (4, 10, 16, 20):
            text = "Trail notice"
        else:
            text = f"Field station {k}"
        blocks.append(Block(text, 0 if k % 2 else 2))
        tops.append(y)
        truth[k] = y - 0.18 * viewport
        y += height
    end = y + (0 if run == 1 else 920) - viewport
    return Outline(tuple(blocks)), Layout(viewport, end, tuple(tops)), truth, order


def score(values: list[tuple[float, float]]) -> dict:
    def describe(group: list[float]) -> dict:
        return {"median": round(statistics.median(group), 5),
                "p95": round(sorted(group)[math.ceil(0.95 * len(group)) - 1], 5),
                "max": round(max(group), 5)}

    return {"n": len(values), "css_pixels": describe([x for x, y in values]),
            "viewports": describe([y for x, y in values])}


def compare() -> dict:
    output, pooled = {}, defaultdict(list)
    linked = 0
    for name in FAMILIES:
        samples = {"used": defaultdict(list), "unseen": defaultdict(list), "excluded": defaultdict(list)}
        counts = {"declined": 0, "pairs": 0, "off_page": 0, "mispaired": 0, "repeated_labels": 0}
        for run in range(12):
            first, a, truth_a, u = page(name, run, False)
            second, b, truth_b, v = page(name, run, True)
            ties = ((2, 2), (8, 8), (16, 16), (24, 24)) if name == "manual" else ()
            match = align(first, second, ties)
            counts["repeated_labels"] += match.repeated
            path = fit(a, b, match.pairs)
            if path is None:
                counts["declined"] += 1
                continue
            linked += 1
            counts["mispaired"] += sum(u[i] != v[j] for i, j in path.anchors)
            counts["pairs"] += len(path.anchors)
            anchor_ids = {u[i] for i, _ in path.anchors}
            for reverse in (False, True):
                src, dst = (b, a) if reverse else (a, b)
                p, q = (truth_b, truth_a) if reverse else (truth_a, truth_b)
                x, y = (path.right, path.left) if reverse else (path.left, path.right)
                for key in p:
                    if not (0 <= p[key] <= src.extent and 0 <= q[key] <= dst.extent):
                        counts["off_page"] += 1
                        continue
                    group = "unseen" if key % 2 else "used" if key in anchor_ids else "excluded"
                    straight = y[1] + (p[key] - x[1]) * (y[-2] - y[1]) / (x[-2] - x[1])
                    results = (p[key] / src.extent * dst.extent, max(0, min(straight, dst.extent)),
                               path.project(p[key], reverse=reverse))
                    for method, estimate in zip(METHODS, results, strict=True):
                        error = abs(estimate - q[key])
                        row = (error, error / dst.viewport)
                        samples[group][method].append(row)
                        if name not in ("manual", "unrelated", "equal") and group == "unseen":
                            pooled[method].append(row)
        output[name] = {"counts": counts} | {
            g: {m: score(values) for m, values in data.items()} for g, data in samples.items()
        }
    changed = {m: score(values) for m, values in pooled.items()}
    checks = {
        "correct_pairs": all(f["counts"]["mispaired"] == 0 for f in output.values()),
        "unrelated_declined": output["unrelated"]["counts"]["declined"] == 12,
        "all_comparable": all(f["counts"]["declined"] == 0 for n, f in output.items() if n != "unrelated"),
        "equal_max_two_pixels": output["equal"]["unseen"]["matched"]["css_pixels"]["max"] <= 2,
        "half_median_pixels": changed["matched"]["css_pixels"]["median"] * 2
        <= changed["proportional"]["css_pixels"]["median"],
    }
    return {"protocol_lf_sha256": hashlib.sha256((HERE / "PLAN.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
            "page_pairs": len(FAMILIES) * 12, "linked": linked, "families": output, "targets": checks,
            "changed_unseen": changed}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    report = compare()
    if args.verify:
        if report != json.loads((HERE / "alignment.json").read_bytes()):
            raise SystemExit("Different geometric results.")
        print("Replayed all geometric controls.", report["changed_unseen"], report["targets"])
    else:
        print(json.dumps(report, indent=2))
