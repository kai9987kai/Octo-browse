"""Recompute errors from raw, isolated Chromium measurements. Standard library only."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "docs/maps"
CASES = ("equal", "intro", "heights", "gap", "swapped", "manual")
METHODS = ("fraction", "matched")
POINTS = ("a2", "a5", "u1", "u3", "u4", "u6")


def verify(fields):
    assert fields.keys() == {"w", "h", "height", "element", "y"}
    assert all(type(v) in {int, float} and math.isfinite(v) for v in fields.values())
    assert fields["w"] > 0 and 0 < fields["h"] < fields["height"]
    assert 0 <= fields["y"] <= fields["height"] - fields["h"]
    assert 0 <= fields["element"] + fields["y"] < fields["height"]


def error(position):
    return abs(position["element"] - 0.18 * position["h"])


def stats(series):
    items = sorted(series)
    return dict(n=len(items), median=round(statistics.median(items), 5),
                p95=round(items[math.ceil(0.95 * len(items)) - 1], 5), maximum=round(items[-1], 5))


def compute(data):
    assert data["schema"] == 1 and data["external_requests"] == 0 and data["unrelated_declined"] is True
    rows = data["readings"]
    lookup = {}
    for row in rows:
        source, target = row["source"], row["target"]
        verify(source)
        verify(target)
        assert type(row["reverse"]) is bool and error(source) <= 2
        if row["mode"] == "fraction":
            fraction = source["y"] / (source["height"] - source["h"])
            assert abs(fraction * (target["height"] - target["h"]) - target["y"]) < 2
        key = (row["family"], row["reverse"], row["mode"], row["point"])
        assert key not in lookup
        lookup[key] = row
    assert set(lookup) == set(itertools.product(CASES, (False, True), METHODS, POINTS))
    for case, reverse, point in itertools.product(CASES, (False, True), POINTS):
        a, b = (lookup[case, reverse, m, point] for m in METHODS)
        for part in ("source", "target"):
            first, other = a[part], b[part]
            for k in ("w", "h", "height"):
                assert first[k] == other[k]
            assert abs((first["y"] + first["element"]) - (other["y"] + other["element"])) <= 0.01
        assert abs(a["source"]["y"] - b["source"]["y"]) <= 2

    def by_method(group):
        results = {}
        for method in METHODS:
            readings = [r["target"] for r in group if r["mode"] == method]
            results[method] = dict(css_px=stats(error(r) for r in readings),
                                   viewports=stats(error(r) / r["h"] for r in readings))
        return results

    families = {}
    for name in (*CASES, "changed_auto", "changed_all"):
        eligible = set(CASES[1:] if name == "changed_all" else CASES[1:-1] if name == "changed_auto" else (name,))
        series = [r for r in rows if r["family"] in eligible]
        anchors = by_method([r for r in series if r["point"][0] == "a"])
        other = by_method([r for r in series if r["point"][0] == "u"])
        families[name] = {"anchors": anchors, "unseen": other}
    tests = {}
    for name in ("changed_auto", "changed_all"):
        x = families[name]["unseen"]
        tests[name + "_median_halved"] = x["matched"]["css_px"]["median"] * 2 <= x["fraction"]["css_px"]["median"]
    tests["equal_within_two_px"] = all(error(r["target"]) <= 2 for r in rows if r["family"] == "equal")
    tests["matched_anchors_within_two_px"] = all(
        error(r["target"]) <= 2 for r in rows if r["point"][0] == "a" and r["mode"] == "matched"
    )
    base = {k: v for k, v in data.items() if k != "readings"}
    return dict(**base, observations=len(rows), tests=tests, families=families)


def receipt(files):
    def digest(path):
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

    result = {"plan": digest(HERE / "FOLLOWUP.md"), "script": digest(HERE.parents[1] / "tests/live_map_benchmark.py")}
    for path in files:
        result[path.name] = dict(sha256=digest(path), **compute(json.loads(path.read_bytes())))
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurements", type=Path, nargs="*")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = args.measurements or sorted(HERE.glob("renderer-*.json"))
    if len({file.name for file in paths}) != len(paths) or not paths:
        parser.error("Supply uniquely named renderer measurements.")
    output = receipt(paths)
    if args.verify:
        if output != json.loads((HERE / "landings.json").read_bytes()):
            raise SystemExit("The inputs or results changed.")
        print(f"Checked {len(paths)} sets of paired Chromium landings, including every outlier.")
    else:
        print(json.dumps(output, indent=2))
