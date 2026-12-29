"""The only accepted PICO v1 browser schema, plus a portable offline reference.

No model-provided structure controls allocation. All tensor layouts are
constants. Runtime callers also pin the entire file before using the C ABI.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .budget import MAX_MODEL
from .features import NAMES, SCHEMA

INPUTS, HIDDEN, OUTPUTS = 55, 12, 4
NAME = "octo-passage-1"
CLASSES = ("unrelated", "topic", "supporting", "direct")
SCHEMA_HASH = hashlib.sha256("\n".join(NAMES).encode()).hexdigest()
LAYOUT = (
    ("w_ih", 3 * HIDDEN, INPUTS, "i8"), ("w_hh", 3 * HIDDEN, HIDDEN, "i8"),
    ("b_ih", 1, 3 * HIDDEN, "f32"), ("b_hh", 1, 3 * HIDDEN, "f32"),
    ("head_w", OUTPUTS, HIDDEN, "i8"), ("head_b", 1, OUTPUTS, "f32"),
)
MODEL_FILE = Path(__file__).resolve().parent / "data" / "browser.pico"
Vector = tuple[float, ...]
Matrix = tuple[Vector, ...]


class ModelError(ValueError):
    """The model is absent, damaged, out of scope or incompatible."""


def _layout() -> tuple[bytes, int]:
    tensors: list[dict[str, object]] = []
    offset = 0
    for name, rows, cols, dtype in LAYOUT:
        size = rows * cols * (1 if dtype == "i8" else 4)
        desc: dict[str, object] = {"name": name, "shape": [rows, cols], "dtype": dtype,
                                   "offset": offset, "nbytes": size}
        offset += size
        if dtype == "i8":
            desc["scale"] = {"offset": offset, "nbytes": 2 * rows}
            offset += 2 * rows
        tensors.append(desc)
    body = {"model": {"kind": "gru", "in_dim": INPUTS, "hidden": HIDDEN},
            "meta": {"name": NAME, "tag": SCHEMA},
            "feature_sha256": SCHEMA_HASH, "classes": list(CLASSES), "tensors": tensors}
    header = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("ascii")
    data = struct.pack("<4sHHI", b"PICO", 1, 0, len(header)) + header
    return data.ljust((len(data) + 7) & ~7, b"\0"), offset


PREFIX, BODY_BYTES = _layout()
FILE_BYTES = len(PREFIX) + BODY_BYTES + 32


def validate(raw: bytes) -> None:
    """Check magic/version, flags, lengths, metadata, tensor map and all data before use."""
    if type(raw) is not bytes or len(raw) != FILE_BYTES or FILE_BYTES > MAX_MODEL or not raw.startswith(PREFIX):
        raise ModelError("Unexpected PICO format, feature schema or size.")
    if hashlib.sha256(raw[:-32]).digest() != raw[-32:]:
        raise ModelError("Invalid PICO checksum.")
    pos = len(PREFIX)
    for name, rows, cols, dtype in LAYOUT:
        if dtype == "i8":
            matrix = raw[pos:pos + rows * cols]
            # Symmetric [-127,127]. This single-step policy fixes reset and recurrent rows at zero.
            if (128 in matrix or (name == "w_hh" and any(matrix))
                    or (name == "w_ih" and any(matrix[:HIDDEN * cols]))):
                raise ModelError("Unexpected quantization or recurrent state.")
            pos += rows * cols
            scales = struct.unpack_from(f"<{rows}e", raw, pos)
            if not all(0 < scale <= 1 for scale in scales):
                raise ModelError("Invalid per-row i8 scale.")
            pos += 2 * rows
        else:
            vector = struct.unpack_from(f"<{cols}f", raw, pos)
            if (not all(abs(v) <= 32 for v in vector) or (name == "b_hh" and any(vector))
                    or (name == "b_ih" and any(vector[:HIDDEN]))):
                raise ModelError("Invalid browser policy bias.")
            pos += 4 * cols
    if pos + 32 != len(raw):
        raise ModelError("Unexpected model payload.")


def installed() -> bytes:
    """Read exactly the built-in artifact. No arbitrary model selection or deserialization."""
    from .pins import MODEL_SHA256

    try:
        if MODEL_FILE.resolve(strict=True) != MODEL_FILE or not MODEL_FILE.is_file():
            raise ModelError("Bundled PICO model unavailable.")
        with MODEL_FILE.open("rb") as stream:
            raw = stream.read(MAX_MODEL + 1)
    except (OSError, RuntimeError):
        raise ModelError("Bundled PICO model unavailable.") from None
    if hashlib.sha256(raw).hexdigest() != MODEL_SHA256:
        raise ModelError("Model pin mismatch.")
    validate(raw)
    return raw


def check_input(row: Vector) -> None:
    if len(row) != INPUTS or not all(type(x) in (int, float) and 0.0 <= x <= 1.0 for x in row):
        raise ModelError("Expected a bounded 55-feature row.")


def _dot(row: Vector, vector: Vector) -> float:
    return sum(a * b for a, b in zip(row, vector, strict=True))


@dataclass(frozen=True, slots=True)
class Reference:
    """Offline parity oracle. An isolated step starts with h=0 for each candidate."""

    weights: Matrix = field(repr=False)
    bias: Vector = field(repr=False)
    head: Matrix = field(repr=False)
    output: Vector = field(repr=False)

    @classmethod
    def unpack(cls, raw: bytes) -> Reference:
        validate(raw)
        offset = len(PREFIX)
        matrices: dict[str, Matrix] = {}
        vectors: dict[str, Vector] = {}
        for name, rows, cols, dtype in LAYOUT:
            if dtype == "i8":
                data = struct.unpack_from(f"<{rows * cols}b", raw, offset)
                offset += rows * cols
                scales = struct.unpack_from(f"<{rows}e", raw, offset)
                offset += 2 * rows
                matrices[name] = tuple(tuple(x * scale for x in data[i * cols:(i + 1) * cols])
                                       for i, scale in enumerate(scales))
            else:
                vectors[name] = struct.unpack_from(f"<{cols}f", raw, offset)
                offset += 4 * cols
        return cls(matrices["w_ih"], vectors["b_ih"], matrices["head_w"], vectors["head_b"])

    def predict(self, row: Vector) -> Vector:
        check_input(row)
        gates = tuple(_dot(w, row) + b for w, b in zip(self.weights[HIDDEN:], self.bias[HIDDEN:], strict=True))
        hidden = tuple(math.tanh(gates[HIDDEN + i]) / (1.0 + math.exp(min(500, gates[i]))) for i in range(HIDDEN))
        return tuple(_dot(w, hidden) + b for w, b in zip(self.head, self.output, strict=True))


def utility(logits: Vector) -> float:
    """Expected normalized relevance, preserving all four model classes."""
    if len(logits) != OUTPUTS or not all(math.isfinite(x) and abs(x) <= 4096 for x in logits):
        raise ModelError("Invalid PICO output.")
    top = max(logits)
    exp = [math.exp(v - top) for v in logits]
    return sum(i * p for i, p in enumerate(exp)) / (3 * sum(exp))
