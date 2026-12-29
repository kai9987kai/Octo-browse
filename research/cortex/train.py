"""Fixed-seed, offline training for the reset-on-each-passage PICO browser GRU.

Run with Python 3.12.10, NumPy 2.4.6 and a new output directory.
Only the original training split is read during fitting.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
from pathlib import Path

from octobrowse.cortex.features import NAMES, SCHEMA, prepare
from octobrowse.cortex.model import HIDDEN, INPUTS, LAYOUT, OUTPUTS, PREFIX, Reference, validate
from octobrowse.cortex.tutorial import QUESTION, tutorial

from .fixtures import SEED, cases, inventory

for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np  # noqa: E402

EPOCHS = 36
BATCH = 128
LR = 0.006


def array(split: str) -> tuple[np.ndarray, np.ndarray]:
    if split not in {"train", "development"}:
        raise ValueError("Evaluation families cannot be used by training.")
    pinned = json.loads(Path(__file__).with_name("fixtures.json").read_text(encoding="utf-8"))
    if inventory(split) != pinned["splits"][split]:
        raise ValueError("Training corpus changed.")
    inputs, labels = [], []
    for case in cases(split):
        for row in prepare(case.query, case.pool):
            inputs.append(row.features)
            labels.append(case.grades[row.part.identifier])
    return np.array(inputs, dtype=np.float64), np.array(labels, dtype=np.int64)


def forward(x, weights):
    w, b, a, c = weights
    gates = x @ w.T + b
    free = 1 / (1 + np.exp(gates[:, :HIDDEN]))
    update = np.tanh(gates[:, HIDDEN:])
    hidden = free * update
    return hidden @ a.T + c, hidden, free, update


def fit(x, y):
    rng = np.random.default_rng(SEED)
    weights = [rng.normal(0, 0.14, (2 * HIDDEN, INPUTS)), np.zeros(2 * HIDDEN),
               rng.normal(0, 0.25, (OUTPUTS, HIDDEN)), np.zeros(OUTPUTS)]
    m = [np.zeros_like(w) for w in weights]
    v = [np.zeros_like(w) for w in weights]
    step = 0
    # One forward pass per passage. Down-weight background paragraphs, with no resampling.
    class_weight = np.sqrt(len(y) / (OUTPUTS * np.bincount(y)))
    for _ in range(EPOCHS):
        order = rng.permutation(len(y))
        for start in range(0, len(order), BATCH):
            idx = order[start:start + BATCH]
            batch, target = x[idx], y[idx]
            logits, hidden, free, update = forward(batch, weights)
            z = np.exp(logits - logits.max(axis=1, keepdims=True))
            grad = z / z.sum(axis=1, keepdims=True)
            grad[np.arange(len(idx)), target] -= 1.0
            grad *= class_weight[target, None] / len(idx)
            dh = grad @ weights[2]
            dg = np.concatenate((-dh * update * free * (1 - free), dh * free * (1 - update**2)), axis=1)
            gradients = (dg.T @ batch, dg.sum(axis=0), grad.T @ hidden, grad.sum(axis=0))
            step += 1
            for j, g in enumerate(gradients):
                if j in (0, 2):
                    g += 1e-4 * weights[j]
                m[j] = 0.9 * m[j] + 0.1 * g
                v[j] = 0.999 * v[j] + 0.001 * g**2
                weights[j] -= LR * m[j] / (1 - 0.9**step) / (np.sqrt(v[j] / (1 - 0.999**step)) + 1e-8)
    return [w.astype("<f4") for w in weights]


def export(weights) -> bytes:
    w, b, a, c = weights
    tensors = (np.vstack((np.zeros((HIDDEN, INPUTS)), w)), np.zeros((3 * HIDDEN, HIDDEN)),
               np.concatenate((np.zeros(HIDDEN), b)), np.zeros(3 * HIDDEN), a, c)
    raw = bytearray(PREFIX)
    for (_, rows, cols, dtype), t in zip(LAYOUT, tensors, strict=True):
        t = t.reshape(rows, cols).astype(np.float64)
        if dtype == "i8":
            scales = np.maximum(np.max(abs(t), axis=1) / 127, 2**-14).astype("<f2")
            matrix = np.clip(np.rint(t / scales.astype(np.float64)[:, None]), -127, 127).astype(np.int8)
            raw.extend(matrix.tobytes())
            raw.extend(scales.tobytes())
        else:
            raw.extend(t.astype("<f4").tobytes())
    raw.extend(hashlib.sha256(raw).digest())
    validate(bytes(raw))
    return bytes(raw)


def to_json(path: Path, obj: object) -> None:
    path.write_bytes((json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode())


def main(out: Path) -> None:
    from octobrowse.cortex.sources import collect

    out.mkdir(parents=True, exist_ok=False)
    x, y = array("train")
    weights = fit(x, y)
    raw = export(weights)
    packed = Reference.unpack(raw)
    (out / "browser.pico").write_bytes(raw)
    to_json(out / "float.json", [matrix.tolist() for matrix in weights])
    selection = tutorial("lesson")
    pool, _ = collect(selection, QUESTION)
    lesson = prepare(QUESTION, pool)
    vectors = [("zeros", (0.0,) * INPUTS), ("ones", (1.0,) * INPUTS), ("half", (0.5,) * INPUTS)]
    vectors.extend((f"lesson-{i}", r.features) for i, r in enumerate(lesson, 1))
    fixtures = []
    for label, feat in vectors:
        fp = forward(np.array([feat]), weights)[0][0]
        quant = packed.predict(feat)
        fixtures.append({"name": label, "input": list(feat), "float": fp.tolist(), "packed": list(quant),
                         "decision": int(np.argmax(quant)), "float_decision": int(np.argmax(fp))})
    to_json(out / "golden.json", fixtures)
    dev_x, dev_y = array("development")
    fl = forward(dev_x, weights)[0].argmax(axis=1)
    choices = np.array([np.argmax(packed.predict(tuple(map(float, f)))) for f in dev_x])
    receipt = {
        "schema": SCHEMA, "features": list(NAMES), "numpy": np.__version__, "seed": SEED,
        "training_rows": len(y), "class_counts": np.bincount(y).tolist(),
        "epochs": EPOCHS, "batch": BATCH, "adam_lr": LR, "float_parameter_bytes": sum(t.nbytes for t in weights),
        "full_model_bytes": len(raw), "header_bytes": len(PREFIX), "trailer_bytes": struct.calcsize("32s"),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "development": {"rows": len(dev_y), "float_correct": int((dev_y == fl).sum()),
                        "packed_correct": int((dev_y == choices).sum()),
                        "different_decisions": int((choices != fl).sum())},
        "golden": {"count": len(fixtures),
                   "different_decisions": sum(f["decision"] != f["float_decision"] for f in fixtures)},
    }
    to_json(out / "fit.json", receipt)
    print({k: v for k, v in receipt.items() if k != "features"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path, help="Fresh directory for a deterministic offline fit.")
    main(parser.parse_args().output)
