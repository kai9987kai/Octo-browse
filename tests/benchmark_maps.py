"""Local work after text extraction. Timings are observations, not portable regression thresholds."""

from __future__ import annotations

import argparse
import gc
import json
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.landmarks import Block, Layout, Outline, align, fit  # noqa: E402
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.revision_map import scan  # noqa: E402
from octobrowse.ridge_lesson import guides  # noqa: E402
from octobrowse.saved_pages import SavedPage  # noqa: E402
from octobrowse.section_history import section  # noqa: E402

SEARCH = "øx-needle"
SOURCE = "https://sample.example.test"


def copies(samples: int, width: int, length: int, *, fixed=False):
    for n in range(samples):
        rows = []
        for i in range(width):
            key = i if fixed else n * width + i
            start = f"Passage {key:05d} · "
            end = SEARCH if key == samples * width - 1 else ""
            expanded = "Ü林舟" * (length // 3 + 1)
            rows.append(start + expanded[:length - len(start) - len(end)] + end)
        text = "\n\n".join(rows)
        yield SavedPage(n + 1, 1_742_000_000 + n, ReadablePage(text, f"Book {n}", SOURCE))


def measure(fn, repetitions):
    fn()  # prime caches and imports
    walls, cpus = [], []
    for _ in range(repetitions):
        gc.collect()
        start, cpu = time.perf_counter_ns(), time.process_time_ns()
        result = fn()
        cpus.append(round((time.process_time_ns() - cpu) / 1e6, 4))
        walls.append(round((time.perf_counter_ns() - start) / 1e6, 4))
        del result
    gc.collect()
    tracemalloc.start()
    result = fn()
    live, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del result
    return dict(wall_ms=walls, cpu_ms=cpus, median_ms=statistics.median(walls),
                median_cpu_ms=statistics.median(cpus), retained_python_bytes=live, peak_python_bytes=peak)


def landmarks(n, length, repetitions):
    a = Outline(tuple(Block(f"Station {i:04d}".ljust(length, "É"), 2) for i in range(n)))
    b = Outline(tuple(Block(item.text, 2) for item in a.blocks))
    first = Layout(660, n * 150 + 300, tuple(200 + i * 150 for i in range(n)))
    second = Layout(700, n * 197 + 530, tuple(422 + i * 197 for i in range(n)))

    def solve():
        return fit(first, second, align(a, b).pairs)

    path = solve()
    assert len(path.anchors) == n
    return dict(blocks=n, characters_per_page=n * length, build=measure(solve, repetitions),
                project_1000=measure(lambda: sum(path.project(i * first.extent / 1000)
                                                 for i in range(1000)), repetitions))


def revisions(fixture, repetitions):
    result = scan(fixture)
    stats = dict(versions=len(result.versions), characters=result.characters, occurrences=result.occurrences,
                 paragraphs=len(result.tracks))
    if len(fixture) == 100:
        assert result.select("all", SEARCH.upper()) == (19_999,)
    if len(fixture) == 250:
        stats["context"] = measure(lambda: section(result, 1, 0), repetitions)
    stats["scan"] = measure(lambda: scan(fixture), repetitions)
    stats["filter"] = measure(lambda: result.select("all", SEARCH.upper()), repetitions)
    return stats


def run():
    return dict(python=platform.python_version(), platform=platform.system(), repeats=5,
                units="Wall and process milliseconds. Python bytes in a separate traced run. Excludes input.",
                maps=[landmarks(n, length, 5) for n, length in ((12, 32), (800, 150))],
                saved=dict(example=revisions(guides(), 5),
                           repeated=revisions(tuple(copies(250, 320, 28, fixed=True)), 5),
                           distinct=revisions(tuple(copies(100, 200, 598)), 5)))


def validate(data):
    assert data["repeats"] == 5 and len(data["maps"]) == 2
    assert [m["blocks"] for m in data["maps"]] == [12, 800]
    assert data["maps"][1]["characters_per_page"] == 120_000
    r = data["saved"]
    assert r["example"]["versions"] == 6
    assert r["distinct"]["paragraphs"] == 20_000 and r["distinct"]["characters"] == 11_999_800
    assert r["repeated"]["occurrences"] == 80_000 and r["repeated"]["versions"] == 250
    components = [m[key] for m in data["maps"] for key in ("build", "project_1000")]
    components += [r[group][part] for group in r for part in ("scan", "filter")]
    components.append(r["repeated"]["context"])
    for item in components:
        for column, median in (("cpu_ms", "median_cpu_ms"), ("wall_ms", "median_ms")):
            assert len(item[column]) == 5 and min(item[column]) >= 0
            assert item[median] == statistics.median(item[column])
        assert item["peak_python_bytes"] >= item["retained_python_bytes"] >= 0


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true", help="Check receipt shape, sizes and arithmetic only.")
    args = ap.parse_args()
    if args.verify:
        validate(json.loads((ROOT / "docs/maps/resources.json").read_bytes()))
        print("Verified recorded sample sizes, allocation accounting and medians.")
    else:
        report = run()
        validate(report)
        print(json.dumps(report, indent=2))
