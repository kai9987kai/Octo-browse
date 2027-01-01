"""Recompute real pane movements without crediting a held page as a correct landing."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.check_landings import CASES, POINTS, compute, error, stats, verify  # noqa: E402

DOCS = ROOT / "docs/maps"
PROTOCOL = "0fe1e91c1fd2611d838d387b5c7b808106baf24c3ec1f9bc47b590a431fd0700"
MODES = ("default", "fraction", "matched")
DISPLAYS = ("windows", "offscreen")


def digest(path: Path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check(data: dict):
    """Validate every triple and return it by (family, reverse, position)."""
    if not __debug__:
        raise ValueError("Use Python with assertions enabled.")
    assert data["display"] in DISPLAYS
    rows = data["readings"]
    assert len(rows) == len(CASES) * 2 * len(MODES) * len(POINTS)
    # Replay the earlier controls, including actual movement of the original link.
    compute(dict(data, readings=[row for row in rows if row["mode"] != "default"]))
    groups = {}
    for row in rows:
        verify(row["source"])
        verify(row["target"])
        assert type(row["reverse"]) is type(row["paused"]) is bool
        assert type(row["observed_ms"]) is int and 193 <= row["observed_ms"] < 300_000
        before = row["before"]
        target = row["target"]
        assert type(before) in (int, float) and math.isfinite(before) and 0 <= before <= target["height"] - target["h"]
        change = abs(target["y"] - before)
        if row["paused"]:
            assert row["mode"] == "default" and change <= 1
            assert row["family"] != "equal" and not row["point"].startswith("a")
        else:
            assert change > 2
        assert error(row["source"]) <= 2
        key = row["family"], row["reverse"], row["point"]
        case = groups.setdefault(key, {})
        assert row["mode"] not in case
        case[row["mode"]] = row
    assert groups.keys() == set(itertools.product(CASES, (False, True), POINTS))
    for readings in groups.values():
        assert tuple(readings) == MODES
        usual = readings["default"]
        for other in ("fraction", "matched"):
            test = readings[other]
            assert abs(usual["source"]["y"] - test["source"]["y"]) <= 2
            for field in ("source", "target"):
                a, b = usual[field], test[field]
                assert all(a[key] == b[key] for key in ("w", "h", "height"))
                assert abs((a["element"] + a["y"]) - (b["element"] + b["y"])) <= .01
        if not usual["paused"]:
            assert abs(usual["target"]["y"] - readings["matched"]["target"]["y"]) <= 2
    return groups


def series(points):
    kept = [r for r in points if not r["default"]["paused"]]
    held = [r for r in points if r["default"]["paused"]]

    def readings(samples, modes):
        return {k: stats(error(r[k]["target"]) for r in samples) for k in modes} if samples else {}

    return dict(total=len(points), moved=len(kept), paused=len(held), same_positions=readings(kept, MODES),
                controls_when_paused=readings(held, ("fraction", "matched")))


def summarize(groups):
    def family(name):
        return {group: series([r for (case, _, point), r in groups.items()
                              if (name == "all" or case == name) and point.startswith(prefix)])
                for prefix, group in (("a", "headings"), ("u", "inside"))}

    return {name: family(name) for name in (*CASES, "all")}


def read(path):
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 500_000:
        raise ValueError("Use a local JSON measurement file.")
    return json.loads(path.read_bytes())


def first_attempt():
    """Keep the original failed measurement outside the fixed build's comparisons."""
    path = DOCS / "stalled-offscreen.json"
    assert digest(path) == "a5bfba74297d7fea898b1d92a52c6faca51b1fa20d7d8ee1d7af2ccdbfa3f71f"
    data = read(path)
    rows = data["readings"]
    assert data["display"] == "offscreen" and len(rows) == 216
    missed = [r for r in rows if not r["paused"] and abs(r["target"]["y"] - r["before"]) <= 2]
    failed, = missed
    assert (failed["family"], failed["reverse"], failed["mode"], failed["point"]) == ("manual", True, "matched", "u6")
    try:
        check(data)
    except AssertionError:
        return dict(sha256=digest(path), observations=len(rows), rejected=True,
                    missed={k: failed[k] for k in ("family", "reverse", "mode", "point", "before")},
                    landed=failed["target"]["y"])
    raise ValueError("Unexpected acceptance of the missed movement.")


def report():
    assert digest(DOCS / "PAUSES.md") == PROTOCOL
    result = dict(protocol=PROTOCOL, first_attempt=first_attempt(),
                  measurement=digest(ROOT / "examples/measure_pauses.py"),
                  fixtures=digest(ROOT / "tests/live_map_benchmark.py"))
    for display in DISPLAYS:
        path = DOCS / f"pauses-{display}.json"
        data = read(path)
        assert data["display"] == display
        result[display] = dict(sha256=digest(path), summary=summarize(check(data)))
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    choices = cli.add_mutually_exclusive_group()
    choices.add_argument("--input", type=Path, help="Check a new run and summarize the results.")
    choices.add_argument("--verify", action="store_true", help="Recompute the two included comparisons.")
    args = cli.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    if args.input:
        print(json.dumps(summarize(check(read(args.input.absolute()))), indent=2))
    elif args.verify:
        assert report() == read(DOCS / "pauses.json")
        print("432 observations verified. Pauses excluded from landing accuracy.")
    else:
        print(json.dumps(report(), indent=2))


if __name__ == "__main__":
    main()
