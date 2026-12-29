"""Numeric worker adapter for the optional, post-study C1 inspection control.

The research policy sees 26 offer features, never the text or a document handle.
The dock may abstain on repeats and unrelated passages even if the policy would
spend its full inspection budget on them in the comparison harness.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from octobrowse.cortex.budget import MAX_CANDIDATES, Check, proceed
from octobrowse.cortex.inspection import SIGNALS, Offer

PATH = Path(__file__).resolve().parents[2] / "research/cortex/weights/selector.json"
SHA256 = "afbc0d47956a1b38c3e916c7aa7bc3554ee797b49ed643bb5779f0eef653136d"
LIMIT = 2048
TRIAL = "C1 · experimental"
CUES = ("general", "rank", "lexical match", "query match", "new terms", "another document", "new wording",
        "other account", "difference", "figure", "date", "negation", "correction", "count query", "date query",
        "question", "primary label", "secondary label", "earlier version", "duplicate", "already seen", "attribution",
        "proximity", "exact phrase", "another site", "coverage")


def coefficients() -> tuple[float, ...]:
    """Accept only the reviewed training output at its fixed packaged path."""
    if PATH.resolve(strict=True) != PATH or not PATH.is_file():
        raise ValueError("Inspection weights unavailable.")
    with PATH.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Inspection weight digest mismatch.")
    payload = json.loads(data)
    weights = tuple(payload["weights"])
    if (payload["version"] != 1 or payload["signals"] != list(SIGNALS)
            or len(weights) != len(CUES) or len(weights) != len(SIGNALS)
            or not all(type(w) is float and math.isfinite(w) and abs(w) < 32 for w in weights)):
        raise ValueError("Unsupported inspection policy.")
    return weights


@dataclass(frozen=True, slots=True)
class Trial:
    serial: int
    candidates: tuple[Offer, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class Choice:
    offer: Offer
    cue: str


def choose(task: Trial, check: Check = proceed) -> Choice:
    if not 1 <= len(task.candidates) <= MAX_CANDIDATES:
        raise ValueError("Invalid inspection batch.")
    check()
    weights = coefficients()
    best, choice = -1.0, None
    for candidate in task.candidates:
        check()
        if not (0 <= candidate.index < MAX_CANDIDATES and len(candidate.features) == len(weights)
                and all(math.isfinite(x) and 0 <= x <= 1 for x in candidate.features)):
            raise ValueError("Invalid inspection features.")
        terms = tuple(v * w for v, w in zip(candidate.features, weights, strict=True))
        score = 1 / (1 + math.exp(-sum(terms)))
        if score > best:
            best = score
            positive = max(range(1, len(terms)), key=terms.__getitem__)
            choice = Choice(candidate, CUES[positive] if terms[positive] > 0 else "combined cues")
    if not choice:
        raise ValueError("No inspection.")
    return choice
