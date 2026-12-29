"""Protocol-defined ranking, binary correctness and paired source-family summaries."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Iterable

import numpy as np

from .fixtures import SEED

RESAMPLES = 2_000
Metrics = dict[str, float]


def rank_metrics(grades: Iterable[int], *, public: bool = False) -> Metrics:
    values = tuple(grades)
    threshold = 1 if public else 2
    indexes = [i for i, grade in enumerate(values, 1) if grade >= threshold]
    first = indexes[0] if indexes else None

    def dcg(order) -> float:
        return sum((2**grade - 1) / math.log2(i + 2) for i, grade in enumerate(order[:10]))

    ideal = dcg(sorted(values, reverse=True))
    return {
        "ndcg10": dcg(values) / ideal if ideal else 0.0,
        "mrr10": 1 / first if first and first <= 10 else 0.0,
        "recall5": sum(i <= 5 for i in indexes) / max(len(indexes), 1),
        "recall10": sum(i <= 10 for i in indexes) / max(len(indexes), 1),
        "first_useful_at_10": min(first or 11, 11),
    }


def binary(gold: Iterable[bool], decisions: Iterable[bool]) -> dict:
    pairs = list(zip(gold, decisions, strict=True))
    tp = sum(a and b for a, b in pairs)
    tn = sum(not a and not b for a, b in pairs)
    fp = sum(not a and b for a, b in pairs)
    fn = sum(a and not b for a, b in pairs)
    return {"tp": tp, "tn": tn, "fp": fp, "fn": fn, "n": len(pairs),
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "specificity": tn / (tn + fp) if tn + fp else None}


def mean(records: list[Metrics]) -> Metrics:
    return {key: statistics.fmean(item[key] for item in records) for key in records[0]}


def paired(candidate: list[float], control: list[float]) -> dict:
    if not candidate or len(candidate) != len(control):
        raise ValueError("Paired comparisons require the same families.")
    diff = np.asarray(candidate, dtype=np.float64) - np.asarray(control, dtype=np.float64)
    if not np.isfinite(diff).all():
        raise ValueError("Non-finite scores.")
    indices = np.random.default_rng(SEED).integers(0, len(diff), (RESAMPLES, len(diff)))
    low, high = np.percentile(diff[indices].mean(axis=1), [2.5, 97.5])
    return {"mean_delta": float(diff.mean()), "lower95": float(low), "upper95": float(high),
            "won": int((diff > 1e-12).sum()), "tied": int((np.abs(diff) <= 1e-12).sum()),
            "lost": int((diff < -1e-12).sum())}


class Families:
    """Aggregate within-family before resampling, retaining the complete paired input rows."""

    def __init__(self):
        self.values: dict[str, dict[str, list[Metrics]]] = defaultdict(lambda: defaultdict(list))

    def add(self, family: str, method: str, metrics: Metrics) -> None:
        self.values[family][method].append(metrics)

    def summarize(self, pairs: list[tuple[str, str]], primary: str) -> tuple[dict, dict]:
        groups = {name: {mode: mean(items) for mode, items in arms.items()} for name, arms in self.values.items()}
        if not groups:
            raise ValueError("No source families.")
        modes = tuple(next(iter(groups.values())))
        if any(set(entry) != set(modes) for entry in groups.values()):
            raise ValueError("Unmatched methods.")
        means = {mode: mean([value[mode] for value in groups.values()]) for mode in modes}
        detailed = {}
        for candidate, control in pairs:
            scores = {}
            for metric in means[candidate]:
                scores[metric] = paired([r[candidate][metric] for r in groups.values()],
                                        [r[control][metric] for r in groups.values()])
            detailed[candidate + " minus " + control] = scores
        return ({"families": len(groups), "primary": primary, "mean": means, "comparisons": detailed},
                {key: {mode: record[primary] for mode, record in value.items()} for key, value in groups.items()})
