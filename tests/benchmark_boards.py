"""Check 4.0 quote positions and compare the same inputs with a trusted 3.9 checkout."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import platform
import random
import statistics
import sys
import tracemalloc
from itertools import product
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse import evidence


def load_previous(root: Path):
    package = root.resolve(strict=True) / "octobrowse"
    name = "_trusted_39"
    spec = importlib.util.spec_from_file_location(name, package / "__init__.py")
    if spec is None or spec.loader is None:
        raise ValueError("Supply the root of a trusted 3.9 checkout.")
    sys.modules[name] = library = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(library)
    assert importlib.import_module(name + ".version").__version__ == "3.9"
    return importlib.import_module(name + ".evidence")


def fields(result):
    return result.status, result.candidates, result.matched_text, result.message, result.excerpt


def parity(old):
    rng = random.Random(409)
    counts = {}
    for i in range(2000):
        paragraph = "".join(rng.choice("aabbccde  \t\n\u00a0鳥🌊") for _ in range(100))
        text = paragraph + ("\n\n" + paragraph if i % 4 == 0 else "")
        start = rng.randrange(80)
        quote = text[start:start + rng.randint(1, 18)]
        if i % 3:
            quote = " ".join(quote.split())
        if i % 7 == 0:
            quote += "?"

        def run(module, text=text, quote=quote, start=start, i=i):
            anchor = module.capture_quote_anchor(text, quote, offset=start) if i % 5 else None
            return anchor.to_dict() if anchor else None, module.check_quote(text, quote, anchor)

        before, expected = run(old)
        after, actual = run(evidence)
        assert before == after and fields(expected) == fields(actual), (i, before, after, expected, actual)
        if actual.matched_text:
            assert text[actual.start:actual.end] == actual.matched_text
        else:
            assert (actual.start, actual.end) == (-1, -1)
        counts[actual.status] = counts.get(actual.status, 0) + 1
    return counts


def overlapping_parity():
    checked = 0
    for size in range(1, 8):
        for letters in product("ab", repeat=size):
            text = "".join(letters) * 20
            for width in range(1, min(len(text), 33) + 1):
                quote = text[:width]
                expected = sum(text.startswith(quote, i) for i in range(len(text)))
                assert evidence.check_quote(text, quote).candidates == expected
                checked += 1
    return checked


def benchmark(old, rounds):
    report = {}
    text = ("Estuary survey 🌊. Observations were made at low tide.\n\n" * 2300)[:120_000]
    items = [(f"Station {i} reported its first sighting.", None) for i in range(100)]
    batch = ("\n".join(q for q, _ in items) + text)[:120_000]
    for name, source, pairs in (
        ("one_quote", text, [("Estuary survey", None)]),
        ("100_quotes", batch, items),
        ("overlapping", "a" * 120_000, [("a" * 32, None)]),
    ):
        order = [("3.9", old), ("4.0", evidence)]
        samples: dict[str, list[float]] = {key: [] for key, _ in order}
        expected = [fields(r) for r in old.check_quotes(source, pairs)]
        for i in range(rounds + 1):
            for key, module in order:
                start = perf_counter()
                results = module.check_quotes(source, pairs)
                elapsed = perf_counter() - start
                assert [fields(r) for r in results] == expected
                if i:
                    samples[key].append(elapsed * 1000)
            order.reverse()
        report[name] = {}
        for key, module in order:
            tracemalloc.start()
            module.check_quotes(source, pairs)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            report[name][key] = {"median_ms": round(statistics.median(samples[key]), 3), "peak_python_bytes": peak}
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use a regular Python interpreter with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_39_source", type=Path)
    parser.add_argument("--rounds", type=int, default=11)
    args = parser.parse_args()
    previous = load_previous(args.trusted_39_source)
    print(json.dumps({
        "python": platform.python_version(), "paired_rounds": args.rounds,
        "matching_cases": parity(previous), "overlap_count_cases": overlapping_parity(),
        "checks": benchmark(previous, args.rounds),
    }, indent=2))
