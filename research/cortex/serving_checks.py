"""Deterministic differential checks of the post-study lexical fast path.

The small suite uses no third-party packages. Pass --public with the two
pinned JSON files to check every official public pool. No text is exported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from octobrowse import ai_context, cortex_serving as serving
from octobrowse.cortex import features, ranking
from octobrowse.cortex.budget import Cancelled
from octobrowse.cortex.feedback import Adjustment, Cue, Preferences, Rule, Vote
from octobrowse.cortex.inference import NATIVE, diagnose
from octobrowse.cortex.ranking import Order, Request
from .fixtures import SPLITS, cases
from .lock import verify
from .panels import public
from .resources import QUESTION, fixture
from .serving import MODULE, check

SEED = 417603
EXAMPLES = (
    "", "a'z'b", "we’ll've", "A_A a…b 'a'a'9", "’Äther’", "İsn't it? Maß", "\u212b ß ﬁ",
    "ＱＵＯＴＥ① ➊ ¼", "家123楽!猫2", "İ΄Ι Σς\u0300", "e\u0301", "🚢🛶 #17", "لَمْ يَتَغَيَّرْ",
    "a\x00b \r\tc\x1c", "a"*1600, "a'"*800, "_"*1600, "’"*1600,
)


def texts() -> Iterator[str]:
    yield from EXAMPLES
    # Every possible adjacent ASCII pair at a word boundary.
    for a in range(128):
        for b in range(128):
            yield "a" + chr(a) + chr(b) + "9"
    # Include all code points including surrogate values. These tests operate
    # on strings in memory only. The source boundary rejects unsafe inputs.
    for start in range(0, sys.maxunicode + 1, 512):
        yield "".join(map(chr, range(start, start + 512)))
    rng = random.Random(SEED)
    for alphabet in ("".join(map(chr, range(128))), "AabZ'123\t‘ä’伊אßΐ_!¡？\u00ad\u200b"):
        for _ in range(2048):
            yield "".join(rng.choices(alphabet, k=rng.randrange(321)))


def tokenizer_check() -> int:
    count = 0
    for count, text in enumerate(texts(), 1):
        if ai_context._tokenize(text) != serving._tokenize(text) or features.words(text) != serving.words(text):
            raise AssertionError(f"Token boundary differs on input {count}")
    return count


def flows(native: bool) -> dict:
    values = Counter()
    prefs = Preferences().update(Cue.NUMBER, Vote.HELPFUL, 3)
    for repeats in (1, 10):
        selection = fixture(repeats)
        for order in Order:
            for query in (QUESTION, "entirelyunmatched"):
                for choice in (None, Adjustment(prefs, Rule.DECAY), Adjustment(prefs, Rule.LANTERN)):
                    req = Request(1, selection, query, order, choice)
                    a, b = ranking.analyze(req), serving.analyze(req)
                    if a != b or any(a.explanation(row) != b.explanation(row) for row in a.ranked):
                        raise AssertionError("Complete result differs.")
                    if bool(a.scores) != (native and order == Order.PICO and query == QUESTION):
                        raise AssertionError("Unexpected runtime selection.")
                    values["complete_requests"] += 1
                    values["observations"] += len(a.ranked)
                    values["edges"] += len(a.graph.edges)
    # Compare real cancellation at each stage on a small selection.
    case = next(cases("development"))
    for order in Order:
        req = Request(0, case.selection, case.query, order)
        counts = []
        for run in (ranking.analyze, serving.analyze):
            visits = 0

            def checkpoint() -> None:
                nonlocal visits
                visits += 1

            run(req, checkpoint)
            counts.append(visits)
        if counts[0] != counts[1] or not counts[0]:
            raise AssertionError("Cancellation checkpoints differ.")
        for target in sorted({1, counts[0] // 2, counts[0]}):
            for run in (ranking.analyze, serving.analyze):
                calls = 0

                def cancel(at: int = target) -> None:
                    nonlocal calls
                    calls += 1
                    if calls == at:
                        raise Cancelled

                try:
                    run(req, cancel)
                except Cancelled:
                    if calls != target:
                        raise AssertionError("Late cancellation.") from None
                else:
                    raise AssertionError("Cancellation did not stop the worker.")
            values["cancelled_pairs"] += 1
    return dict(values)


def pools(stream) -> dict:
    totals = Counter()
    families = set()
    digest = hashlib.sha256()
    for case in stream:
        families.add(case.family)
        totals["questions"] += 1
        if getattr(case, "rejected", False):
            if case.pool or case.query:
                raise AssertionError("Unexpected disallowed content.")
            totals["rejected_at_source"] += 1
            continue
        refs = features.prepare(case.query, case.pool)
        current = serving.prepare(case.query, case.pool)
        if refs != current:
            raise AssertionError("Different feature, source or score.")
        before = ranking.build_graph(case.query, refs)
        after = serving.build_graph(case.query, current)
        if before != after:
            raise AssertionError("Different evidence graph.")
        if sorted(refs, key=lambda v: -v.simple) != sorted(current, key=lambda v: -v.simple):
            raise AssertionError("Different stable order.")
        totals["accepted"] += 1
        totals["rows"] += len(refs)
        totals["edges"] += len(before.edges)
        totals["non_ascii_rows"] += sum(not r.part.quote.isascii() for r in refs)
        for r in refs:
            digest.update(r.part.identifier.encode())
            digest.update(json.dumps((r.baseline, r.features, r.simple), separators=(",", ":")).encode())
    return {**totals, "families": len(families), "row_sha256": digest.hexdigest()}


def evaluate(folder: Path | None, require_native: bool, complete: bool) -> dict:
    check()
    probe = diagnose()
    native = probe.backend == NATIVE
    if require_native and not native:
        raise ValueError("Requested native inference was unavailable.")
    counts = {"python": platform.python_version(), "lock": verify(), "backend": probe.backend,
              "module_sha256": hashlib.sha256(MODULE.read_text(encoding="utf-8").encode()).hexdigest(),
              "seed": SEED, "tokenizer_pairs": tokenizer_check(), "worker": flows(native)}
    if complete:
        counts["fixtures"] = {s: pools(cases(s)) for s in SPLITS}
    if folder:
        counts["public"] = {s: pools(public(folder, s)) for s in ("test", "confirmation")}
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path)
    p.add_argument("--public", type=Path)
    p.add_argument("--full", action="store_true", help="Compare all four synthetic panels.")
    p.add_argument("--require-native", action="store_true")
    opts = p.parse_args()
    if sys.flags.optimize:
        p.error("Use an interpreter with assertions enabled.")
    result = evaluate(opts.public, opts.require_native, opts.full)
    print(json.dumps(result, ensure_ascii=True))
    if opts.output:
        with opts.output.open("x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
