"""Two-question desktop experiment. Read only pinned public files and emit numeric inspection traces."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from octobrowse.cortex.budget import MAX_PASSAGE
from octobrowse.cortex.inspection import Trail
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex.sources import Selection
from octobrowse.cortex_distinct import distinct_rank
from octobrowse.cortex_pair import PairRequest, plan_pair, questions
from octobrowse.cortex_serving import analyze
from .lock import ROOT
from .panels import hashed, read
from .reprints import PAIRS, PROOF, prepare_group, select, store, validate_lock
from .two_scores import CONDITIONS, JOINT, PANELS, SPLIT, check, check_sample, locations, split_order, summarize

INPUTS = ("docs/cortex/TWO_PROTOCOL.md", "research/cortex/two_questions.py", "research/cortex/two_scores.py",
          "octobrowse/cortex_pair.py", "octobrowse/cortex_distinct.py")


def manifest() -> dict:
    files = {}
    for name in INPUTS:
        p = ROOT / name
        check(p.resolve(strict=True) == p)
        files[name] = hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return {"reprint_inputs": validate_lock(), "extra_lf": files}


def lock() -> str:
    actual = manifest()
    check(actual == json.loads((PROOF / "two-inputs.json").read_bytes()))
    return hashed(json.dumps(actual, sort_keys=True, separators=(",", ":")))


def articles(folder: Path) -> list[dict]:
    dev = {a["title"] for a in read(folder, "dev-v1.1.json")}
    ordered = [a for a in read(folder, "train-v1.1.json") if a["title"] not in dev and len(a["paragraphs"]) >= 10]
    ordered.sort(key=lambda a: hashed(a["title"]))
    titles = [hashed(a["title"]) for a in ordered]
    prior = json.loads((PROOF / "reprint-traces.json").read_bytes())
    used = [t for p in PANELS for g in prior["panels"][p] for t in g["titles"]]
    check(titles[64:320] == used and len(set(titles)) == len(titles) == 440)
    check(not set(titles[320:]).intersection(set(titles[:320]) | {hashed(t) for t in dev}))
    return ordered[320:]


def prompt(group: int, number: int, pair: tuple[int, int], choices: list) -> tuple[str, dict]:
    texts, ids, targets = [], [], []
    trimmed = outside = 0
    for doc in (pair[::-1] if (group + number) % 2 else pair):
        peer = pair[1] if doc == pair[0] else pair[0]
        index = [i for i in range(4) if i != doc].index(peer)
        if index >= len(choices[doc]):
            return "", {"blocked": "missing"}
        ident, pos, question = choices[doc][index]
        ids.append(ident)
        targets.append(doc * 8 + pos)
        texts.append(question["question"][:158])
        trimmed += int(len(question["question"]) > 158)
        outside += int(not any(a["answer_start"] + len(a["text"]) <= MAX_PASSAGE for a in question["answers"]))
    info = {"targets": targets, "ids": ids, "trimmed": trimmed, "outside": outside}
    text = " || ".join(texts)
    try:
        check(questions(text) == tuple(t.strip() for t in texts))
    except ValueError:
        info["blocked"] = "query"
    return text, info


def observe(selection: Selection, slots: dict, text: str) -> dict:
    result = analyze(Request(1, selection, text, Order.SIMPLE))
    graph = result.graph
    check(result.current(1, selection))
    indices = []
    for row in graph.rows:
        part = row.part
        index, quote = slots[part.source.key, part.start]
        check(selection.resolves(part) and part.quote == quote and part.end == part.start + len(quote))
        indices.append(index)
    check(len(indices) == len(set(indices)) == len(selection.documents) * 8)
    groups = {slot: indices[graph.groups[i]] for i, slot in enumerate(indices)}
    paths = {m: [indices[i] for i in select(result, m, True)[0]] for m in JOINT}
    trail = Trail(limit=4)
    while choice := distinct_rank(result, trail).offer:
        trail = trail.visit(graph, choice.index)
    check(paths["distinct"] == [indices[i] for i in trail.visited])
    plan = plan_pair(PairRequest(1, result))
    sides = [[indices[hit.index] for hit in side] for side in (plan.a, plan.b)]
    for m in SPLIT[:-1]:
        paths[m] = split_order(m, sides, groups)
    trail = Trail(limit=4)
    while pair := plan.next_match(result, trail):
        trail = trail.visit(graph, pair[1].index)
    paths["two_questions"] = [indices[i] for i in trail.visited]
    return {"groups": [groups[i] for i in sorted(indices)], "sides": sides,
            "abstain": result.insufficient, "steps": paths}


def trial(group: int, entries: list[dict]) -> dict:
    selections, slots, choices, clipped = prepare_group(group, entries)
    breaks = sum(p["context"][:MAX_PASSAGE].count(c) for a in entries for p in a["paragraphs"][:8] for c in "\r\n")
    cases = []
    for number, pair in enumerate(PAIRS):
        text, info = prompt(group, number, pair, choices)
        cases.append(info)
        if not selections and "blocked" not in info:
            info["blocked"] = "source"
        if "blocked" in info:
            continue
        goals = info["targets"]
        all_copies = selections["twice"]
        keep = {f"s{i // 8}" for i in locations("without_b", goals)}
        partial = Selection(all_copies.owner, tuple(d for d in all_copies.documents if d.key in keep))
        for name in CONDITIONS:
            info[name] = observe(selections.get(name, partial), slots, text)
            check_sample(name, goals, info[name])
    return {"titles": [hashed(a["title"]) for a in entries], "clipped": clipped, "breaks": breaks, "cases": cases}


def evaluate(folder: Path, fingerprint: str) -> dict:
    data = articles(folder)
    cases: dict[str, list] = {label: [] for label in PANELS}
    for group in range(30):
        cases[PANELS[group // 15]].append(trial(group, data[group * 4:group * 4 + 4]))
        if group % 5 == 4:
            print("Processed", group + 1, "of 30 groups.", flush=True)
    return {"inputs": fingerprint, "panels": cases}


def validate(path: Path) -> None:
    traces = json.loads((path / "two-traces.json").read_bytes())
    scores = json.loads((path / "two-results.json").read_bytes())
    check(traces["inputs"] == lock() and summarize(traces) == scores)
    print("Two-question input hashes, decisions, groups and summary verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error("Enable assertions.")
    if args.verify and not args.public and not args.output:
        validate(args.verify)
    elif args.public and args.output and not args.verify:
        fingerprint = lock()
        args.output.mkdir(parents=True, exist_ok=False)
        traces = evaluate(args.public, fingerprint)
        store(args.output / "two-traces.json", traces, True)
        store(args.output / "two-results.json", summarize(traces))
        validate(args.output)
    else:
        parser.error("Use --verify or both --public and --output.")
