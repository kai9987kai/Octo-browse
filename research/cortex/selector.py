"""Research-only logistic selector for the marginal value of one inspection.

Targets are novel, relevant facets. The decoder sees only the current offer's
26 public features. Training conditions on mixed, predeclared inspection
histories, never on a held-out article, click stream or user preference.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
from collections.abc import Iterator
from pathlib import Path

from octobrowse.cortex.evidence import build_graph
from octobrowse.cortex.features import prepare
from octobrowse.cortex.inspection import SIGNALS, Offer, Policy, Trail, offers, priority
from octobrowse.cortex.model import Reference, installed
from octobrowse.cortex.ranking import rerank, supported

from .fixtures import SEED, cases, inventory

FILE = Path(__file__).parent / "weights/selector.json"


def examples() -> Iterator[tuple[tuple[float, ...], int]]:
    rng = random.Random(SEED)
    reference = Reference.unpack(installed())
    for case in cases("train"):
        if case.task == "absent":
            continue
        rows = prepare(case.query, case.pool)
        graph = build_graph(case.query, rows)
        if supported(rows):
            ranked, _ = rerank(rows, tuple(reference.predict(r.features) for r in rows))
        else:
            ranked = tuple(sorted(rows, key=lambda r: -r.simple))
        trail = Trail()
        seen = set()
        for _ in range(trail.limit):
            options = offers(graph, ranked, trail)
            for o in options:
                facet = case.facets[rows[o.index].part.identifier]
                yield o.features, int(bool(facet) and facet not in seen)
            # One third each of random, relevance and coverage exposure.
            policy = rng.choice([None, Policy.GREEDY, Policy.COVERAGE])
            choice = rng.choice(options) if policy is None else max(options, key=lambda o: priority(o, policy))
            trail = trail.visit(graph, choice.index)
            seen.add(case.facets[rows[choice.index].part.identifier])


def train() -> dict:
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[name] = "1"
    import numpy as np

    locked = json.loads(Path(__file__).with_name("fixtures.json").read_bytes())["splits"]["train"]
    if inventory("train") != locked:
        raise ValueError("Training families differ from the lock.")
    inputs, labels = zip(*examples(), strict=True)
    x = np.asarray(inputs, dtype=np.float64)
    y = np.asarray(labels, dtype=np.float64)
    weights = np.zeros(len(SIGNALS))
    rng = np.random.default_rng(SEED)
    for epoch in range(20):
        permutation = rng.permutation(len(y))
        for i in range(0, len(y), 256):
            idx = permutation[i:i + 256]
            batch = x[idx, :]
            errors = 1 / (1 + np.exp(-(batch @ weights))) - y[idx]
            grad = batch.T @ errors / len(idx) + 0.0003 * weights
            weights -= (0.24 / (1 + 0.08 * epoch)) * grad
    return {"version": 1, "training_digest": locked["sha256"], "seed": SEED, "signals": list(SIGNALS),
            "rows": len(y), "positive": int(y.sum()), "epochs": 20, "packed_bytes": 4 * len(weights),
            "weights": weights.astype("<f4").tolist()}


def read() -> tuple[float, ...]:
    data = json.loads(FILE.read_bytes())
    weights = tuple(data["weights"])
    if (data["signals"] != list(SIGNALS) or len(weights) != len(SIGNALS)
            or not all(math.isfinite(v) and abs(v) < 32 for v in weights)):
        raise ValueError("Invalid inspection selector.")
    return weights


def expected(o: Offer, weights: tuple[float, ...]) -> float:
    return 1 / (1 + math.exp(-sum(a * b for a, b in zip(o.features, weights, strict=True))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path)
    target = parser.parse_args().write
    fit = train()
    payload = (json.dumps(fit, indent=2) + "\n").encode("ascii")
    if target is not None:
        with target.open("xb") as file:
            file.write(payload)
    elif payload != FILE.read_bytes():
        raise SystemExit("Selector replay mismatch.")
    print(fit["rows"], "rows,", fit["positive"], "positive,", hashlib.sha256(payload).hexdigest())
