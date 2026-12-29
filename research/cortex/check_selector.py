"""Post-study conformance of the desktop trial control. No fitting or new performance selection."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from octobrowse.cortex.evidence import build_graph
from octobrowse.cortex.features import prepare
from octobrowse.cortex.inference import diagnose, predict
from octobrowse.cortex.inspection import Trail, offers, suggest
from octobrowse.cortex.model import Reference, installed
from octobrowse.cortex.ranking import rerank, supported
from octobrowse_ui.cortex.advisor import SHA256, Trial, choose

from .fixtures import cases
from .lock import verify
from .selector import expected, read


def exercise(split: str, native: bool) -> dict:
    """Compare every raw four-step action with the locked research implementation on identical offers."""
    totals: Counter[str] = Counter()
    trace = hashlib.sha256()
    weights = read()
    reference = Reference.unpack(installed())
    for case in cases(split):
        if case.task == "absent":
            continue  # The locked four-step comparison uses the three labeled tasks per family.
        totals["queries"] += 1
        rows = prepare(case.query, case.pool)
        graph = build_graph(case.query, rows, documents=case.selection.documents)
        if supported(rows):
            logits = (predict(tuple(r.features for r in rows)).logits if native else
                      tuple(reference.predict(r.features) for r in rows))
            ranked, _ = rerank(rows, logits)
        else:
            ranked = tuple(sorted(rows, key=lambda r: -r.simple))
            totals["abstained_queries"] += 1
        trail = Trail()
        for _ in range(4):
            candidates = offers(graph, ranked, trail)
            chosen = choose(Trial(1, candidates)).offer
            target = max(candidates, key=lambda o: expected(o, weights))
            totals["decisions"] += 1
            if chosen != target:
                raise ValueError("Policy mismatch.")
            trail = trail.visit(graph, chosen.index)
            trace.update(bytes([chosen.index]))
        if not supported(rows):
            continue
        # Simulate the stricter, early-stopping product interaction separately.
        trial = Trail()
        for _ in range(4):
            chosen = choose(Trial(2, offers(graph, ranked, trial))).offer
            if not chosen.features[6] or not graph.rows[chosen.index].matched:
                totals["coverage_fallbacks"] += 1
                chosen = suggest(graph, ranked, trial)
            if not chosen:
                totals["early_stops"] += 1
                break
            if (not chosen.features[6] or not graph.rows[chosen.index].matched
                    or not case.selection.resolves(graph.rows[chosen.index].part)):
                raise ValueError("Unsafe or stale inspection.")
            totals["eligible_inspections"] += 1
            trial = trial.visit(graph, chosen.index)
    return {**totals, "action_digest": trace.hexdigest(), "mismatches": 0}


def main(target: Path, require_native: bool) -> None:
    lock = verify()
    native = diagnose().verified
    if require_native and not native:
        raise SystemExit("Native backend required.")
    data = {"research_lock": lock, "native": native, "weights": SHA256,
            "scope": "Exploratory UI parity and abstention, no new efficacy claim."}
    for split in ("test", "confirmation"):
        data[split] = exercise(split, native)
        print(split, data[split], flush=True)
    with target.open("x", encoding="ascii", newline="\n") as file:
        file.write(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--require-native", action="store_true")
    args = parser.parse_args()
    main(args.output, args.require_native)
