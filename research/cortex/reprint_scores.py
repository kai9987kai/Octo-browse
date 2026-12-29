"""Score numeric reprint inspection traces. The scorer never needs articles or a model."""

from __future__ import annotations

import hashlib
import itertools
import json
import random
import statistics
from collections import Counter

PANELS = ("first", "confirmation")
METHODS = ("original", "rank", "distinct", "coverage", "selector")
CONTRASTS = (("coverage", "rank"), ("distinct", "rank"), ("distinct", "coverage"),
             ("selector", "rank"), ("selector", "distinct"), ("selector", "coverage"))
CONDITIONS = ("once", "twice")
MODES = ("guarded", "forced")
SEED = 401714
REPEATS = 4000


def require(ok: object) -> None:
    if not ok:
        raise ValueError("Invalid reprint trace.")


def check_digest(value: str) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def rate(x: float) -> float:
    return round(x, 7)


def matched(a: list[int], b: list[int], resamples: list[list[int]]) -> dict:
    """Vectors are success counts out of six, one count per independent group."""
    delta = [x - y for x, y in zip(a, b, strict=True)]
    denom = 6 * len(delta)
    draws = sorted(sum(delta[i] for i in sample) for sample in resamples)
    return {"delta": rate(sum(delta) / denom),
            "interval": [rate(draws[99] / denom), rate(draws[3899] / denom)],
            "wins": sum(x > 0 for x in delta), "ties": delta.count(0), "losses": sum(x < 0 for x in delta)}


def validate(groups: list[dict], families: set[str], questions: set[str]) -> None:
    require(len(groups) == 32)
    for group in groups:
        titles = group["titles"]
        require(len(set(titles)) == len(titles) == 4 and not families.intersection(titles)
                and all(map(check_digest, titles)) and 0 <= group["clipped"] <= 32)
        families.update(titles)
        for pair, case in zip(itertools.combinations(range(4), 2), group["cases"], strict=True):
            if "targets" in case:
                require(tuple(i // 8 for i in case["targets"]) == pair)
                ids = case["ids"]
                require(len(set(ids)) == len(ids) == 2 and all(map(check_digest, ids))
                        and not questions.intersection(ids))
                questions.update(ids)
            if "blocked" in case:
                require(case["blocked"] in ("question", "missing", "source") and not case.keys() & set(CONDITIONS))
                continue
            require("targets" in case and case["outside"] in range(3) and case["truncated_questions"] in range(3))
            for name, size in zip(CONDITIONS, (32, 64), strict=True):
                sample = case[name]
                require(sample["citations"] == size and type(sample["abstain"]) is bool
                        and 0 <= sample["duplicate_links"] <= size - 32
                        and 0 <= sample["coverage_fallbacks"] <= 4 and sample["other_exact_links"] >= 0)
                for mode in MODES:
                    require(set(sample[mode]) == set(METHODS))
                    for trail in sample[mode].values():
                        require(len(set(trail)) == len(trail) <= 4
                                and all(type(i) is int and 0 <= i < size for i in trail))
                        if mode == "forced":
                            require(len(trail) == 4)
                        elif sample["abstain"]:
                            require(not trail)


def score(trail: list[int], goals: set[int]) -> tuple[int, ...]:
    seen = [i % 32 for i in trail]
    found = goals.intersection(seen)
    return (int(len(found) == 2), int(len(goals.intersection(seen[:2])) == 2), len(found),
            len(seen) - len(set(seen)), len(seen))


def panel(groups: list[dict]) -> dict:
    cases = [case for group in groups for case in group["cases"]]
    refusals = Counter(c["blocked"] for c in cases if "blocked" in c)
    allowed = [case for case in cases if "blocked" not in case]
    out = {"cases": len(cases), "blocked": dict(refusals), "accepted": len(allowed),
           "clipped_original_paragraphs": sum(group["clipped"] for group in groups),
           "clipped_questions": sum(c.get("truncated_questions", 0) for c in cases),
           "clipped_answer_positions": sum(c.get("outside", 0) for c in cases)}
    rng = random.Random(SEED)
    draws = [rng.choices(range(32), k=32) for _ in range(REPEATS)]
    for name in CONDITIONS:
        items = [c[name] for c in allowed]
        out[name] = {key: sum(item[key] for item in items)
                     for key in ("citations", "duplicate_links", "abstain", "coverage_fallbacks", "other_exact_links")}
    for mode in MODES:
        differences = {}
        by_method = {}
        values = {}
        for name in CONDITIONS:
            overall = {}
            for method in METHODS:
                grouped = [[score(case[name][mode][method], set(case["targets"])) if name in case
                            else (0, 0, 0, 0, 0) for case in group["cases"]] for group in groups]
                joint = [sum(entry[0] for entry in block) for block in grouped]
                measures = zip(*(entry for block in grouped for entry in block), strict=True)
                summary = dict(zip(("both", "both_at_two", "locations", "repeats", "steps"),
                                   (rate(statistics.mean(column)) for column in measures), strict=True))
                overall[method] = {"joint_count": sum(joint), **summary}
                values[name, method] = joint
            by_method[name] = overall
            differences[name] = {f"{a}-{b}": matched(values[name, a], values[name, b], draws)
                                 for a, b in CONTRASTS}
        differences["twice-once"] = {method: matched(values["twice", method], values["once", method], draws)
                                     for method in METHODS}
        out[mode] = {"rates": by_method, "paired": differences}
    return out


def summarize(traces: dict) -> dict:
    groups = traces["panels"]
    require(set(groups) == set(PANELS) and check_digest(traces["inputs"]))
    titles: set[str] = set()
    questions: set[str] = set()
    for name in PANELS:
        validate(groups[name], titles, questions)
    raw = json.dumps(traces, sort_keys=True, separators=(",", ":")).encode()
    return {"trace_sha256": hashlib.sha256(raw).hexdigest(), "seed": SEED, "resamples": REPEATS,
            "article_families": len(titles), "question_ids": len(questions),
            "panels": {name: panel(groups[name]) for name in PANELS}}
