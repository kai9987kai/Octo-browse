"""Paired delayed-feedback replay. No UI input or file-backed preferences are read."""

from __future__ import annotations

import hashlib
import json
import statistics
import time
from dataclasses import replace

from octobrowse.cortex.feedback import Cue, Preferences, Record, Rule, Vote

from .metrics import Families
from .schedules import PHASE, REGIMES, SIZES, STEPS, stream

METHODS = ("static", "simple", "lantern", "no_slow_state")
COMPARISONS = [("simple", "static"), ("lantern", "static"), ("lantern", "simple"), ("lantern", "no_slow_state")]


def probability(score: int) -> float:
    return 0.5 + score / 254


def calibration(probs: list[float], latent: list[float]) -> float:
    """Ten fixed bins against true preference probabilities, weighted by prediction count."""
    bins: list[list[float]] = [[] for _ in range(10)]
    for p, target in zip(probs, latent, strict=True):
        bins[min(9, int(10 * p))].append(p - target)
    return sum(abs(sum(errors)) for errors in bins) / len(probs)


def regret(pred: float, p: float) -> float:
    # A tie chooses each arm with probability 1/2. Expected reward is then 1/2.
    value = p if pred > 0.5 else 1 - p if pred < 0.5 else 0.5
    return max(p, 1 - p) - value


def recovery(accuracy: list[float], change: int) -> int:
    """First of eight consecutive ticks with the correct sign in at least six of eight buckets."""
    for t in range(change, min(len(accuracy), change + PHASE) - 7):
        if min(accuracy[t:t + 8]) >= 0.75:
            return t - change
    return PHASE + 1


def _score(probs, latent, all_accuracy, scenario):
    n = len(latent)
    loss = [(p - target)**2 for p, target in zip(probs, latent, strict=True)]
    irreducible = sum(target * (1 - target) for target in latent) / n
    result = {
        "brier": sum(loss) / n + irreducible, "probability_mse": sum(loss) / n,
        "calibration_error": calibration(probs, latent),
        "regret": sum(regret(p, target) for p, target in zip(probs, latent, strict=True)) / n,
        "sign_accuracy": statistics.fmean(all_accuracy),
    }
    if scenario in ("change", "bursts"):
        result["recovery_ticks"] = statistics.fmean(recovery(all_accuracy, t) for t in (PHASE, 2 * PHASE))
    if scenario == "omitted":
        # Read the final 16 ticks of each gap. The longest delivery delay is 18.
        early = statistics.fmean(v for t, v in enumerate(all_accuracy) if 54 <= t % PHASE < 70)
        late = statistics.fmean(v for t, v in enumerate(all_accuracy) if 94 <= t % PHASE < 110)
        result.update(pre_gap_accuracy=early, late_gap_accuracy=late, retention_delta=late - early)
    if scenario == "bursts":
        result["post_burst_accuracy"] = statistics.fmean(
            v for t, v in enumerate(all_accuracy) if 54 <= t % PHASE < 78)
    return result


def _replay(split, index, scenario, trace):
    full = [Record() for _ in Cue]
    short = [Record() for _ in Cue]
    forecasts: dict[str, list[float]] = {method: [] for method in METHODS}
    accuracy: dict[str, list[float]] = {method: [] for method in METHODS}
    truth, snapshots = [], {}
    sequence, cost_ns = 0, 0
    for tick in stream(split, index, scenario):
        if scenario == "change" and tick.time in (80, 240, 400):
            snapshots[tick.time] = Preferences(tuple(full))
        p = tick.probabilities
        truth.append(p[tick.item])
        for method, records, rule in (
            ("static", full, Rule.STATIC), ("simple", full, Rule.DECAY), ("lantern", full, Rule.LANTERN),
            ("no_slow_state", short, Rule.LANTERN),
        ):
            forecasts[method].append(probability(records[tick.item].value(rule)))
            signs = [(r.value(rule) * (target - 0.5)) for r, target in zip(records, p, strict=True)]
            accuracy[method].append(sum(1.0 if v > 0 else 0.0 if v < 0 else 0.5 for v in signs) / len(Cue))
        trace.update(bytes((tick.item, len(tick.arrivals))))
        for event in tick.arrivals:
            trace.update(bytes((event.item, event.reward + 1, tick.time - event.issued)))
            key, vote, lag = event.item, Vote(event.reward), sequence - event.sequence
            start = time.perf_counter_ns()
            full[key] = full[key].update(vote, lag)
            cost_ns += time.perf_counter_ns() - start
            short[key] = replace(short[key].update(vote, lag), slow=0)
            sequence += 1
    scores = {method: _score(forecasts[method], truth, accuracy[method], scenario) for method in METHODS}
    return scores, snapshots, sequence, cost_ns


def replay(split: str, *, smoke: bool = False):
    count = 2 if smoke else SIZES[split]
    scenarios, histories = {}, {}
    for scenario in REGIMES:
        measurements = Families()
        trace = hashlib.sha256()
        events, ns = 0, 0
        for i in range(count):
            results, snapshots, accepted, time_ns = _replay(split, i, scenario, trace)
            if scenario == "change":
                histories[i] = snapshots
            for method, scores in results.items():
                measurements.add(str(i), method, scores)
            events += accepted
            ns += time_ns
        summary, data = measurements.summarize(COMPARISONS, "regret")
        scenarios[scenario] = {**summary, "arrivals": events, "predictions_per_policy": count * STEPS,
                               "stream_sha256": trace.hexdigest(), "mean_joint_update_us": ns / events / 1000,
                               "regret_by_stream": data}
    return scenarios, histories


if __name__ == "__main__":
    summary, _ = replay("calibration", smoke=True)
    print(json.dumps({name: values["arrivals"] for name, values in summary.items()}))
