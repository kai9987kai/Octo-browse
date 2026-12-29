"""Score numeric two-question traces without articles, UI, model or original questions."""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from collections import Counter

from .reprint_scores import PANELS, REPEATS, check_digest, matched, score

JOINT = ("original", "rank", "coverage", "distinct")
SPLIT = ("a_first", "alternating", "two_questions")
POLICIES = JOINT + SPLIT
CONDITIONS = ("once", "twice", "without_b")
SEED = 401715


def check(value: object) -> None:
    if not value:
        raise ValueError("Invalid two-question trace.")


def locations(name: str, goals: list[int]) -> list[int]:
    return [i for i in range(32 if name == "once" else 64)
            if name != "without_b" or i % 32 // 8 != goals[1] // 8]


def split_order(method: str, sides: list[list[int]], groups: dict[int, int]) -> list[int]:
    """Reconstruct from ranked numeric positions independently of the desktop policy."""
    check(method in SPLIT)
    trail: list[int] = []
    for step in range(4):
        prefer_b = method != "a_first" and step % 2
        seen = {groups[i] for i in trail}
        available = (i for side in (sides[::-1] if prefer_b else sides) for i in side if i not in trail)
        pick = next((i for i in available if method == "alternating" or groups[i] not in seen), None)
        if pick is None:
            break
        trail.append(pick)
    return trail


def check_sample(name: str, goals: list[int], sample: dict) -> None:
    places = locations(name, goals)
    groups = dict(zip(places, sample["groups"], strict=True))
    check(all(type(g) is int and g in groups and groups[g] == g for g in groups.values()))
    sides = sample["sides"]
    check(len(sides) == 2 and type(sample["abstain"]) is bool)
    for side in sides:
        check(len(set(side)) == len(side) and all(type(i) is int and i in groups for i in side))
    check(set(sample["steps"]) == set(POLICIES))
    for method, trail in sample["steps"].items():
        check(len(set(trail)) == len(trail) <= 4 and all(type(i) is int and i in groups for i in trail))
        if method in SPLIT:
            check(trail == split_order(method, sides, groups))
        elif sample["abstain"]:
            check(not trail)


def verify(groups: list, families: set, questions: set) -> None:
    check(len(groups) == 15)
    for block in groups:
        titles = block["titles"]
        check(len(titles) == len(set(titles)) == 4 and not families.intersection(titles)
              and all(map(check_digest, titles)))
        families.update(titles)
        check(0 <= block["clipped"] <= 32 and block["breaks"] >= 0)
        for pair, case in zip(itertools.combinations(range(4), 2), block["cases"], strict=True):
            if case.get("blocked") == "missing":
                check(not set(CONDITIONS).intersection(case))
                continue
            ids = case["ids"]
            check(len(ids) == len(set(ids)) == 2 and all(map(check_digest, ids)) and not questions.intersection(ids))
            questions.update(ids)
            goals = case["targets"]
            check(sorted(i // 8 for i in goals) == list(pair) and case["outside"] in range(3)
                  and case["trimmed"] in range(3))
            if "blocked" in case:
                check(case["blocked"] in ("source", "query") and not set(CONDITIONS).intersection(case))
                continue
            for name in CONDITIONS:
                check_sample(name, goals, case[name])


def condition(blocks: list, name: str, draws: list) -> dict:
    cases = [c for g in blocks for c in g["cases"] if name in c]
    stats = {"accepted": len(cases), "citations": sum(len(c[name]["groups"]) for c in cases),
             "joint_abstentions": sum(c[name]["abstain"] for c in cases),
             "a_offers": sum(bool(c[name]["sides"][0]) for c in cases),
             "b_offers": sum(bool(c[name]["sides"][1]) for c in cases),
             "both_offer": sum(all(c[name]["sides"]) for c in cases)}
    results, vectors = {}, {}
    for method in POLICIES:
        totals: Counter[str] = Counter()
        vector = []
        for block in blocks:
            count = 0
            for case in block["cases"]:
                if name not in case:
                    continue
                path = case[name]["steps"][method]
                targets = case["targets"]
                both, early, hits, repeats, steps = score(path, set(targets))
                count += both
                totals.update({"both": both, "both_at_two": early, "hits": hits, "repeats": repeats, "steps": steps,
                               "early_stops": int(steps < 4), "a_hits": int(targets[0] in {p % 32 for p in path})})
            vector.append(count)
        results[method], vectors[method] = dict(totals), vector
    out = {**stats, "policies": results}
    if name != "without_b":
        out["two_minus"] = {m: matched(vectors["two_questions"], vectors[m], draws) for m in POLICIES[:-1]}
    return out


def panel(blocks: list) -> dict:
    cases = [c for g in blocks for c in g["cases"]]
    rng = random.Random(SEED)
    draws = [rng.choices(range(15), k=15) for _ in range(REPEATS)]
    out = {name: condition(blocks, name, draws) for name in CONDITIONS}
    repeated = out["twice"]["two_minus"]
    single = out["once"]["two_minus"]
    negative = out["without_b"]
    checks = {
        "reprints": all(repeated[m]["delta"] >= 0.05 and repeated[m]["interval"][0] > 0 for m in JOINT),
        "single": all(single[m]["delta"] >= 0 for m in JOINT),
        "missing": 10 * negative["b_offers"] <= negative["accepted"] and negative["accepted"] > 0,
    }
    return {"cases": len(cases), "blocked": dict(Counter(c["blocked"] for c in cases if "blocked" in c)),
            "clipped_paragraphs": sum(g["clipped"] for g in blocks),
            "replaced_breaks": sum(g["breaks"] for g in blocks),
            "clipped_questions": sum(c.get("trimmed", 0) for c in cases),
            "clipped_answer_positions": sum(c.get("outside", 0) for c in cases), **out, "checks": checks}


def summarize(traces: dict) -> dict:
    panels = traces["panels"]
    check(set(panels) == set(PANELS) and check_digest(traces["inputs"]))
    titles: set[str] = set()
    questions: set[str] = set()
    for label in PANELS:
        verify(panels[label], titles, questions)
    raw = json.dumps(traces, sort_keys=True, separators=(",", ":")).encode()
    results = {name: panel(blocks) for name, blocks in panels.items()}
    return {"trace_sha256": hashlib.sha256(raw).hexdigest(), "seed": SEED, "resamples": REPEATS,
            "article_families": len(titles), "question_ids": len(questions), "panels": results,
            "passes_joint_criteria": all(all(p["checks"].values()) for p in results.values())}
