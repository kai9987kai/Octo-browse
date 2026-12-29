"""Multi-source reprint stress check. Only two hash-pinned SQuAD files may supply articles."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

from octobrowse.cortex.budget import MAX_PASSAGE, MAX_QUERY
from octobrowse.cortex.evidence import Relation
from octobrowse.cortex.features import terms
from octobrowse.cortex.inspection import Policy, Trail, offers, priority, suggest
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex.sources import Document, Kind, Selection, check_plain
from octobrowse.cortex_serving import analyze
from octobrowse_ui.cortex.advisor import Trial, choose
from .lock import ROOT, verify
from .panels import DATE, FILES, hashed, read
from .reprint_scores import METHODS, PANELS, summarize
from .serving import check

PROTOCOL = "e9304b5d40faa76e3d983499975ad1421139c2ecb5c8b7ca4d7cb65c82625055"
EXTRA = (
    "docs/cortex/REPRINT_PROTOCOL.md", "research/cortex/reprints.py", "research/cortex/reprint_scores.py",
    "octobrowse/cortex_serving.py", "research/cortex/serving.py", "octobrowse_ui/cortex/advisor.py",
)
PROOF = ROOT / "docs/cortex/validation"
CONDITIONS = ("once", "twice")
PAIRS = tuple(itertools.combinations(range(4), 2))


def inputs() -> dict:
    check()
    files = {}
    for key in EXTRA:
        path = ROOT / key
        if path.resolve(strict=True) != path:
            raise ValueError("Unexpected protocol input path.")
        files[key] = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if files[EXTRA[0]] != PROTOCOL:
        raise ValueError("Unexpected reprint design.")
    return {"study_lock": verify(), "extra_lf": files, "data_files": FILES}


def validate_lock() -> str:
    path = PROOF / "reprint-inputs.json"
    expected = inputs()
    if expected != json.loads(path.read_bytes()):
        raise ValueError("Reprint evaluation inputs have changed.")
    return hashed(json.dumps(expected, sort_keys=True, separators=(",", ":")))


def articles(folder: Path) -> tuple[list[dict], set[str]]:
    dev = {a["title"] for a in read(folder, "dev-v1.1.json")}
    train = [a for a in read(folder, "train-v1.1.json")
             if a["title"] not in dev and len(a["paragraphs"]) >= 10]
    train.sort(key=lambda a: hashed(a["title"]))
    used = {hashed(a["title"]) for a in train[:64]} | {hashed(title) for title in dev}
    selected = train[64:320]
    keys = {hashed(article["title"]) for article in selected}
    if len(train) != 440 or len(keys) != 256 or keys & used:
        raise ValueError("Unexpected source split.")
    return selected, used


def prepare_group(group: int, data: list[dict]):
    owner = f"public-{group}"
    docs, choices, slots = [], [], {}
    clipped = 0
    blocked = False
    for article, item in enumerate(data):
        parts = item["paragraphs"][:8]
        questions = sorted(((hashed(q["id"]), i, q) for i, part in enumerate(parts)
                            for q in part["qas"] if q.get("answers")), key=lambda t: t[0])[:3]
        choices.append(questions)
        raw = [part["context"] for part in parts]
        lines = [t[:MAX_PASSAGE].replace("\n", " ").replace("\r", " ").strip() for t in raw]
        trimmed = sum(len(t) > MAX_PASSAGE for t in raw)
        clipped += trimmed
        if not all(lines):
            blocked = True
        for copy in (0, 1):
            number = article + copy * 4
            key = f"s{number}"
            pos = 0
            for i, line in enumerate(lines):
                slots[key, pos] = (8 * number + i, line)
                pos += len(line) + 1
            try:
                docs.append(Document(owner, key, Kind.EXAMPLE, 1, item["title"].replace("_", " "),
                                     f"https://s{number}.example.test/article", "\n".join(lines), DATE,
                                     clipped=bool(trimmed)))
            except ValueError:
                blocked = True
    selections = {}
    if not blocked:
        docs.sort(key=lambda d: d.key)
        for name, size in zip(CONDITIONS, (4, 8), strict=True):
            selections[name] = Selection(owner, tuple(docs[:size]))
    return selections, slots, choices, clipped


def question(group: int, number: int, pair, choices):
    questions, labels, ids = [], [], []
    clipped = outside = 0
    for doc in pair:
        peer = pair[0] if doc == pair[1] else pair[1]
        index = [i for i in range(4) if i != doc].index(peer)
        if index >= len(choices[doc]):
            return "", {"blocked": "missing"}
        ident, pos, q = choices[doc][index]
        questions.append(q["question"][:159])
        ids.append(ident)
        clipped += int(len(q["question"]) > 159)
        outside += int(not any(a["answer_start"] + len(a["text"]) <= MAX_PASSAGE for a in q["answers"]))
        labels.append(doc * 8 + pos)
    if (group + number) % 2:
        questions.reverse()
    text = " ".join(questions)
    info = {"targets": labels, "ids": ids, "truncated_questions": clipped, "outside": outside}
    try:
        check_plain(text, MAX_QUERY)
        if not terms(text):
            raise ValueError("No terms")
    except ValueError:
        info["blocked"] = "question"
        return "", info
    return text, info


def select(result, method: str, guarded: bool):
    graph, ranked = result.graph, result.ranked
    trail = Trail(limit=4)
    fallback = 0
    policies = {"original": Policy.ORIGINAL, "rank": Policy.GREEDY, "coverage": Policy.COVERAGE}
    if guarded and result.insufficient:
        return (), 0
    for _ in range(4):
        if method in policies and guarded:
            choice = suggest(graph, ranked, trail, policies[method])
        else:
            candidates = offers(graph, ranked, trail)
            if method == "selector":
                choice = choose(Trial(1, candidates)).offer
                if guarded and (not choice.features[6] or not graph.rows[choice.index].matched):
                    fallback += 1
                    choice = suggest(graph, ranked, trail)
            elif method == "distinct":
                fresh = tuple(o for o in candidates if o.features[6] and
                              (not guarded or graph.rows[o.index].matched))
                use = fresh if fresh or guarded else candidates
                choice = max(use, key=lambda o: priority(o, Policy.GREEDY), default=None)
            else:
                choice = max(candidates, key=lambda o: priority(o, policies[method]))
        if choice is None:
            break
        trail = trail.visit(graph, choice.index)
    return trail.visited, fallback


def observe(selection, query, slots) -> dict:
    result = analyze(Request(1, selection, query, Order.SIMPLE))
    graph = result.graph
    indices = []
    for row in graph.rows:
        p = row.part
        expected, text = slots[p.source.key, p.start]
        if (not selection.resolves(p) or p.quote != text or p.end != p.start + len(text)
                or not result.current(1, selection)):
            raise ValueError("Citation mismatch.")
        indices.append(expected)
    if (result.clipped != any(d.clipped for d in selection.documents)
            or sorted(indices) != list(range(len(selection.documents) * 8))):
        raise ValueError("Candidate coverage changed.")
    exact, extra = set(), 0
    for edge in graph.edges:
        if edge.relation == Relation.DUPLICATE:
            i, j = indices[edge.left], indices[edge.right]
            if abs(i - j) == 32:
                exact.add(i % 32)
            else:
                extra += 1
    record = {"abstain": result.insufficient, "citations": len(indices), "duplicate_links": len(exact),
              "other_exact_links": extra, "coverage_fallbacks": 0}
    for mode in ("guarded", "forced"):
        traces = {}
        for method in METHODS:
            visited, fallback = select(result, method, mode == "guarded")
            traces[method] = [indices[i] for i in visited]
            record["coverage_fallbacks"] += fallback
        record[mode] = traces
    return record


def evaluate(folder: Path, fingerprint: str) -> dict:
    data, previous = articles(folder)
    output = {"inputs": fingerprint, "panels": {key: [] for key in PANELS}}
    blocked: Counter[str] = Counter()
    for group in range(64):
        entries = data[4 * group:4 * group + 4]
        families = [hashed(a["title"]) for a in entries]
        if set(families) & previous:
            raise ValueError("Repeated source family.")
        previous.update(families)
        selections, slots, choices, clipped = prepare_group(group, entries)
        rows = []
        for i, pair in enumerate(PAIRS):
            text, item = question(group, i, pair, choices)
            if not selections:
                item["blocked"] = "source"
            if "blocked" in item:
                blocked[item["blocked"]] += 1
            else:
                for name in CONDITIONS:
                    item[name] = observe(selections[name], text, slots)
            rows.append(item)
        output["panels"][PANELS[group // 32]].append({"titles": families, "clipped": clipped, "cases": rows})
        if group % 8 == 7:
            print("Processed", group + 1, "of 64 groups.", flush=True)
    print("Blocked cases", dict(blocked))
    return output


def validate(traces: dict, result: dict) -> None:
    if traces["inputs"] != validate_lock() or summarize(traces) != result:
        raise ValueError("Reprint summary does not match the archived traces.")


def store(path: Path, data: dict, compact: bool = False) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, separators=(",", ":") if compact else None, indent=None if compact else 2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", type=Path, help="Check a saved receipt pair using the standard library.")
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error("Enable assertions.")
    if args.verify and not args.public and not args.output:
        validate(json.loads((args.verify / "reprint-traces.json").read_bytes()),
                 json.loads((args.verify / "reprint-results.json").read_bytes()))
        print("Reprint input hashes, 64 groups and paired summaries verified.")
    elif args.public and args.output and not args.verify:
        lock = validate_lock()
        args.output.mkdir(parents=True, exist_ok=False)
        logs = evaluate(args.public, lock)
        store(args.output / "reprint-traces.json", logs, True)
        scores = summarize(logs)
        store(args.output / "reprint-results.json", scores)
        print("Saved both panels with input digest", lock)
    else:
        parser.error("Provide --verify or both --public and --output.")
