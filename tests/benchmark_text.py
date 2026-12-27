"""Paired local timings and output parity against a trusted 3.8 checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import runpy
import statistics
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.ai_context import clean_page_text


def compare(old, new, rounds: int) -> dict:
    rng = random.Random(390)
    trials = {
        "plain": "Open water and seasonal migrations. ",
        "multilingual": "Straße, café, 島の鳥, migração, 🐦 and e\u0301grets.\r\n",
        "paragraphs": "  First   paragraph.\t\r\nFourth line.\n\n \u200bSection ２. \n\n",
        "controls": "".join(map(chr, range(160))) + "\u200c\u2060\u2067",
    }
    report = {}
    for name, sample in trials.items():
        text = (sample * (120000 // len(sample) + 1))[:120000]
        baseline = old(text)
        assert baseline == new(text), name
        order = [("3.8", old), ("3.9", new)]
        timings: dict[str, list[float]] = {label: [] for label, _ in order}
        for _ in range(rounds):
            order.reverse()
            for label, method in order:
                start = time.perf_counter_ns()
                result = method(text)
                timings[label].append((time.perf_counter_ns() - start) / 1_000_000)
                assert baseline == result, name
        report[name] = {
            "characters": len(text),
            "sha256_utf8": hashlib.sha256(baseline.encode("utf-8")).hexdigest(),
            "median_ms": {label: round(statistics.median(times), 3) for label, times in timings.items()},
            "paired_runs_ms": {label: [round(n, 3) for n in times] for label, times in timings.items()},
        }
    # Every code point, including isolated surrogates. No terminal encoding
    # or file round-trip is needed to compare the two Python strings.
    for start in range(0, sys.maxunicode + 1, 4096):
        text = "".join(chr(i) for i in range(start, min(start + 4096, sys.maxunicode + 1)))
        assert old(text) == new(text), start
    pool = "".join(trials.values()) + "\x00\u00ad\t\r\n\n\u200b\u2028" * 20
    for case in range(1000):
        text = "".join(rng.choices(pool, k=rng.randrange(600)))
        assert old(text) == new(text), case
    return {
        "python": platform.python_version(), "unicode": unicodedata.unidata_version, "seed": 390,
        "code_points_in_blocks": sys.maxunicode + 1, "mixed_cases": 1000, "all_equal": True, "samples": report,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_38_source", type=Path)
    args = parser.parse_args()
    package = args.trusted_38_source / "octobrowse"
    assert runpy.run_path(str(package / "version.py"))["__version__"] == "3.8"
    original = runpy.run_path(str(package / "ai_context.py"))["clean_page_text"]
    print(json.dumps(compare(original, clean_page_text, 7), indent=2))
