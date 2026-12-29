"""Identical exogenous event streams for feedback controls, calibration and ablations."""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass

from octobrowse.cortex.feedback import Cue, Record, Vote, rate_index

from .fixtures import SEED

PHASE = 160
STEPS = PHASE * 3
REGIMES = ("immediate", "delayed", "reordered", "omitted", "bursts", "change")
SIZES = {"calibration": 96, "test": 64, "confirmation": 64}


@dataclass(frozen=True)
class Event:
    issued: int
    item: int
    reward: int
    sequence: int


@dataclass(frozen=True)
class Tick:
    time: int
    item: int
    probabilities: tuple[float, ...]
    arrivals: tuple[Event, ...]
    gap: bool


def stream(split: str, index: int, scenario: str) -> tuple[Tick, ...]:
    if scenario not in REGIMES or index not in range(SIZES[split]):
        raise ValueError("Unknown stream.")
    rng = random.Random(f"{SEED}-schedule-{split}-{index}")
    delay = random.Random(f"{SEED}-arrival-{split}-{index}-{scenario}")
    count = len(Cue)
    base = [rng.choice((0.16, 0.28, 0.72, 0.84)) for _ in range(count)]
    if split == "confirmation":
        base = [rng.choice((0.10, 0.33, 0.67, 0.90)) for _ in range(count)]
    pending: dict[int, list[Event]] = defaultdict(list)
    ticks = []
    delivered = 0
    for t in range(STEPS):
        phase = t // PHASE
        probs = tuple(1 - p if (phase == 1 and scenario in ("change", "bursts")) else p for p in base)
        key = rng.randrange(count)
        vote = 1 if rng.random() < probs[key] else -1
        gap = scenario == "omitted" and 70 <= t % PHASE < 110
        if scenario == "bursts" and 24 <= t % PHASE < 54:
            vote = -vote
        if scenario == "delayed":
            lag = 12
        elif scenario in ("reordered", "omitted", "bursts", "change"):
            lag = delay.randint(0, 18)
        else:
            lag = 0
        if not gap and not (scenario == "omitted" and delay.random() < 0.22):
            pending[t + lag].append(Event(t, key, vote, delivered))
        # Score the current prediction before delivering this tick's events.
        ticks.append(Tick(t, key, probs, tuple(reversed(pending.pop(t, []))), gap))
        delivered += len(ticks[-1].arrivals)
    return tuple(ticks)


def fit_rates() -> tuple[tuple[int, ...], tuple[int, ...]]:
    """One least-squares step-size estimate in each fixed state cell, regularized to 1/8.

    Latent preferences are available only in the original calibration simulator.
    The teacher trajectory uses simple decay, no fitted updates or evaluation outcomes.
    """
    num = [0.0] * 12
    denom = [0.0] * 12
    counts = [0] * 12
    fallback = (16,) * 12
    for i in range(SIZES["calibration"]):
        for scenario in REGIMES:
            state = [Record() for _ in Cue]
            sequence = 0
            for tick in stream("calibration", i, scenario):
                for event in tick.arrivals:
                    r = state[event.item]
                    lag = sequence - event.sequence
                    sequence += 1
                    cell = rate_index(r.simple, r.slow, event.reward, lag)
                    old = r.simple / 127
                    direction = event.reward - old
                    target = 2 * tick.probabilities[event.item] - 1
                    num[cell] += direction * (target - old)
                    denom[cell] += direction**2
                    counts[cell] += 1
                    state[event.item] = r.update(Vote(event.reward), lag, rates=fallback)
    rates = tuple(min(96, max(4, round(128 * (s + 32) / (d + 256)))) for s, d in zip(num, denom, strict=True))
    return rates, tuple(counts)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", type=Path)
    destination = parser.parse_args().write
    rates, counts = fit_rates()
    blob = ('"""Offline calibration output. Rebuild with python -m research.cortex.schedules."""\n\n'
            + f"RATES = {rates!r}\n").encode("ascii")
    if destination:
        with destination.open("xb") as f:
            f.write(blob)
    else:
        from octobrowse.cortex.rates import RATES

        if RATES != rates:
            raise SystemExit("Update rule replay failed.")
    print("Cell sizes", counts, "\n128ths", rates)
