"""Offline integrity regression for the bundled relevance file. Accepts no model or library path."""

from __future__ import annotations

import argparse
import ctypes
import json
import math
from collections.abc import Iterator

from octobrowse.cortex import inference
from octobrowse.cortex.model import FILE_BYTES, INPUTS, OUTPUTS, ModelError, Reference, installed, validate
from octobrowse.cortex.pins import DLL_SHA256, GOLDEN_SHA256, MODEL_SHA256


def alterations(raw: bytes) -> Iterator[tuple[str, bytes]]:
    for i, byte in enumerate(raw):
        for bit in range(8):
            yield "bit", raw[:i] + bytes((byte ^ (1 << bit),)) + raw[i + 1:]
    for length in range(len(raw)):
        yield "short", raw[:length]
    for tail in range(256):
        yield "extra", raw + bytes((tail,))


def run(native: bool = False) -> dict:
    raw = installed()
    inputs, expected = inference._golden()
    if len(raw) != FILE_BYTES or not inputs or len(inputs) != len(expected):
        raise ValueError("Unexpected policy fixture.")
    adapter = inference._adapter() if native else None
    features = (ctypes.c_float * INPUTS)(*inputs[0])
    sentinels = tuple(-8000.0 - k for k in range(OUTPUTS))
    output = (ctypes.c_float * OUTPUTS)(*sentinels)

    def control() -> None:
        validate(raw)
        policy = Reference.unpack(raw)
        results = [(tuple(policy.predict(row) for row in inputs), 1e-7)]
        if adapter is not None:
            results.append((inference.predict(inputs).logits, 1e-4))
        for values, tolerance in results:
            if any(not math.isfinite(v) for row in values for v in row):
                raise ValueError("Invalid control output.")
            delta = inference._distance(values, expected)
            if not math.isfinite(delta) or delta >= tolerance:
                raise ValueError("Valid policy control failed.")

    control()
    counts = {"bit": 0, "short": 0, "extra": 0}
    for name, altered in alterations(raw):
        try:
            validate(altered)
        except ModelError:
            pass
        else:
            raise ValueError(f"Unexpected Python acceptance in {name} at {counts[name]}.")
        if adapter is not None:
            # Use the pinned adapter's typed ABI with the actual byte count and one valid row.
            rc = adapter.octo_pico_v1(altered, len(altered), features, 1, output)
            if rc != (-2 if name == "bit" else -1) or tuple(output) != sentinels:
                raise ValueError(f"Unexpected adapter result in {name} at {counts[name]}.")
        counts[name] += 1
    control()
    if counts != {"bit": FILE_BYTES * 8, "short": FILE_BYTES, "extra": 256}:
        raise ValueError("Incomplete integrity check.")
    return {
        "model_sha256": MODEL_SHA256, "bytes": len(raw), "vectors_sha256": GOLDEN_SHA256,
        "golden_per_control": len(expected), "controls": ["before", "after"],
        "python_rejected": counts,
        "native_adapter_sha256": DLL_SHA256 if native else None,
        "native_rejected_without_changing_output": counts if native else None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="Require and test the pinned x64 adapter as well.")
    print(json.dumps(run(parser.parse_args().native), indent=2))
