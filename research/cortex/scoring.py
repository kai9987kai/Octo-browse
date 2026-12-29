"""Evaluate ranking and budgeted inspection on matched, immutable passages."""

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from octobrowse.cortex.evidence import Difference, Relation, build_graph
from octobrowse.cortex.features import PROVENANCE, Row, prepare
from octobrowse.cortex.feedback import Adjustment, Rule
from octobrowse.cortex.inference import predict
from octobrowse.cortex.inspection import Policy, Trail, offers, priority
from octobrowse.cortex.model import HIDDEN, INPUTS, Matrix, Reference, installed
from octobrowse.cortex.ranking import combined, rerank, supported
from octobrowse.cortex.sources import Document, Kind, Passage, Selection, collect, digest

from .fixtures import cases
from .metrics import Families, binary, rank_metrics
from .pairs import PANEL
from .panels import public
from .selector import expected, read

RANKED = ("B0", "B1", "C0", "float", "no_metadata")
RANK_PAIRS = [("B1", "B0"), ("C0", "B0"), ("C0", "B1"), ("C0", "float"), ("C0", "no_metadata")]
STRATEGIES = ("original", "greedy", "coverage", "C1", "C2", "C3", "no_inspection_state")
CHOICE_PAIRS = [("coverage", "greedy"), ("coverage", "original"), ("C1", "original"), ("C1", "coverage"),
                ("C1", "greedy"), ("C1", "no_inspection_state"), ("C2", "C1"), ("C3", "C1"), ("C3", "C2")]


def float_policy() -> Reference:
    path = Path(__file__).parent / "weights/float.json"
    w, b, a, c = json.loads(path.read_bytes())
    return Reference(((0.0,) * INPUTS,) * HIDDEN + tuple(map(tuple, w)), (0.0,) * HIDDEN + tuple(b),
                     tuple(map(tuple, a)), tuple(c))


@dataclass
class Parity:
    native: bool
    total: int = 0
    float_different: int = 0
    native_different: int = 0
    max_native_error: float = 0.0
    max_float_error: float = 0.0
    changed_top: int = 0
    packed: Reference = field(default_factory=lambda: Reference.unpack(installed()), repr=False)
    floats: Reference = field(default_factory=float_policy, repr=False)

    def forward(self, features: Matrix) -> tuple[Matrix, Matrix]:
        oracle = tuple(self.packed.predict(f) for f in features)
        full = tuple(self.floats.predict(f) for f in features)
        c99 = predict(features).logits if self.native else oracle
        for a, b, c in zip(oracle, full, c99, strict=True):
            self.total += 1
            self.float_different += int(a.index(max(a)) != b.index(max(b)))
            self.native_different += int(a.index(max(a)) != c.index(max(c)))
            for x, y, z in zip(a, b, c, strict=True):
                self.max_native_error = max(self.max_native_error, abs(x - z))
                self.max_float_error = max(self.max_float_error, abs(x - y))
        return c99, full

    def report(self) -> dict:
        return {"decisions": self.total, "float_packed_different": self.float_different,
                "max_float_packed_logit_delta": self.max_float_error, "float_packed_top1_different": self.changed_top,
                "native": self.native, "native_packed_different": self.native_different if self.native else None,
                "max_native_packed_logit_delta": self.max_native_error if self.native else None}


def ranking(question: str, pool: tuple[Passage, ...], parity: Parity):
    rows = prepare(question, pool)
    passed = supported(rows)
    b1 = tuple(sorted(rows, key=lambda r: -r.simple))
    features = tuple(row.features for row in rows)
    packed, floats = parity.forward(features)
    masked = tuple(tuple(0.0 if i in PROVENANCE else x for i, x in enumerate(f)) for f in features)
    ablated = predict(masked).logits if parity.native else tuple(parity.packed.predict(f) for f in masked)
    c0, utilities = rerank(rows, packed)
    full = rerank(rows, floats)[0]
    without = rerank(rows, ablated)[0]
    if not passed:
        c0 = full = without = b1
    parity.changed_top += int(c0[0].part.identifier != full[0].part.identifier)
    scores = {r.part.identifier: combined(r, utilities[i]) if passed else r.simple for i, r in enumerate(rows)}
    orders = {"B0": rows, "B1": b1, "C0": c0, "float": full, "no_metadata": without}
    return orders, scores, passed


def verify(pool, orders):
    actual = {part.identifier: part for part in pool}
    if len(actual) != len(pool):
        raise AssertionError("Duplicate passage ID.")
    checked = 0
    for rows in orders.values():
        if len(rows) != len(pool) or {row.part.identifier for row in rows} != actual.keys():
            raise AssertionError("Candidate mismatch.")
        for row in rows:
            part = row.part
            original = actual[part.identifier]
            doc = original.source
            if (not part.matches(doc) or doc.generation != part.source.generation
                    or doc.fingerprint != part.source.fingerprint
                    or part.identifier != digest(doc.identity, original.start, original.end)
                    or (part.start, part.end) != (original.start, original.end)
                    or part.quote != doc.text[original.start:original.end]):
                raise AssertionError("Citation failed.")
            checked += 1
    return checked


def seal(pool, previous):
    """Recompute each distinct source once, without retaining plaintext in any report."""
    for part in pool:
        doc = part.source
        if doc.identity not in previous:
            clean = replace(doc)
            if clean != doc or doc.fingerprint != digest(doc.url, doc.title, doc.text, doc.dated):
                raise AssertionError("Invalid identity.")
            if part.matches(replace(doc, generation=doc.generation + 1)):
                raise AssertionError("A stale document incorrectly resolved.")
            previous.add(doc.identity)


def choose(graph, ranked, strategy, weights):
    """Equal four-click comparison. The app may stop earlier if all remaining wording repeats."""
    trail = Trail()
    static = {o.index: o for o in offers(graph, ranked, trail)} if strategy == "no_inspection_state" else {}
    for _ in range(trail.limit):
        options = offers(graph, ranked, trail)
        if strategy in ("original", "greedy", "coverage"):
            mode = {"original": Policy.ORIGINAL, "greedy": Policy.GREEDY, "coverage": Policy.COVERAGE}[strategy]
            best = max(options, key=lambda o: priority(o, mode))
        else:
            best = max(options, key=lambda o: expected(static.get(o.index, o), weights))
        trail = trail.visit(graph, best.index)
    return trail


def inspection(case, graph, ranked, strategy, weights):
    trail = choose(graph, ranked, strategy, weights)
    rows = tuple(graph.rows[i] for i in trail.visited)
    found = [case.facets[r.part.identifier] for r in rows]
    uncovered = {f for f in case.facets.values() if f}
    duplicates = len(trail.visited) - len({graph.groups[i] for i in trail.visited})
    rank: tuple[Row, ...] = rows + tuple(r for r in ranked if r not in rows)
    metrics = {"distinct_facets": float(len(set(found) - {""})),
               "facet_recall": len(set(found) - {""}) / max(1, len(uncovered)),
               "useful": float(sum(bool(f) for f in found)), "repeated_inspections": float(duplicates),
               "first_useful_at_4": float(next((i for i, f in enumerate(found, 1) if f), 5))}
    return rank, metrics


def _summary(families, pairs, primary):
    summary, raw = families.summarize(pairs, primary)
    return {**summary, "paired_primary": raw}


def _ranking_summary(ranks):
    summary = _summary(ranks, RANK_PAIRS, "ndcg10")
    strongest = max(("B0", "B1"), key=lambda method: summary["mean"][method]["ndcg10"])
    summary["strongest_simple"] = strongest
    result = summary["comparisons"]["C0 minus " + strongest]["ndcg10"]
    summary["passes_effect_gate"] = bool(result["mean_delta"] >= 0.03 and result["lower95"] > 0)
    return summary


def synthetic(split: str, histories, native: bool, *, smoke=False):
    start = time.perf_counter()
    policy = Parity(native)
    weights = read()
    ranks, inspections, composition = Families(), Families(), Families()
    families_seen, checked = set(), 0
    inputs = hashlib.sha256()
    gold, abstained = [], []
    moved = Counter()
    cases_seen = 0
    for case in cases(split):
        index = int(case.family.rsplit("-", 1)[1])
        if smoke and index >= 2:
            break
        inputs.update(json.dumps([case.family, case.task, case.query, list(case.grades.items())]).encode())
        seal(case.pool, families_seen)
        orders, scores, enough = ranking(case.query, case.pool, policy)
        checked += verify(case.pool, orders)
        gold.append(case.task == "absent")
        abstained.append(not enough)
        cases_seen += 1
        if case.task == "absent":
            continue
        for mode, ranked in orders.items():
            ranks.add(case.family, mode, rank_metrics(case.grades[r.part.identifier] for r in ranked))
        graph = build_graph(case.query, orders["B0"], documents=case.selection.documents)
        prefs = histories[index][{"count": 80, "date": 240, "cause": 400}[case.task]]
        composed = {}
        for mode in STRATEGIES:
            ranked = orders["C0"]
            if mode in ("C2", "C3") and enough:
                update = Adjustment(prefs, Rule.DECAY if mode == "C2" else Rule.LANTERN)
                changed = update.apply(ranked, lambda r, lookup=scores: lookup[r.part.identifier])
                moved[mode] += int(changed != ranked)
                ranked = changed
            ordering, summary = inspection(case, graph, ranked, mode, weights)
            inspections.add(case.family, mode, summary)
            composed[mode] = ordering
            composition.add(case.family, mode, rank_metrics(case.grades[r.part.identifier] for r in ordering))
        checked += verify(case.pool, composed)
    return {"queries": cases_seen, "supported_labels": gold.count(False), "sources": len(families_seen),
            "pool_digest": inputs.hexdigest(), "citations_verified": checked, "citation_failures": 0,
            "abstain_is_positive": binary(gold, abstained), "ranking": _ranking_summary(ranks),
            "inspection": _summary(inspections, CHOICE_PAIRS, "distinct_facets"),
            "composed": _summary(composition, CHOICE_PAIRS, "ndcg10"),
            "personalization_changed_rank_cases": {k: moved[k] for k in ("C2", "C3")},
            "parity": policy.report(), "seconds": time.perf_counter() - start}


def external(folder: Path, split: str, native: bool):
    start = time.perf_counter()
    stats = Families()
    policy = Parity(native)
    sources = set()
    counts: Counter[str] = Counter()
    panel = hashlib.sha256()
    for case in public(folder, split):
        panel.update(f"{case.family}-{case.question}-{case.gold}".encode())
        counts["queries"] += 1
        counts["queries_clipped"] += int(case.query_clipped)
        counts["gold_clipped"] += int(case.gold_clipped)
        counts["answer_beyond_cutoff"] += int(not case.answer_visible)
        counts["rejected"] += int(case.rejected)
        if case.rejected:
            for policy_id in RANKED:
                stats.add(case.family, policy_id, rank_metrics((), public=True))
            continue
        seal(case.pool, sources)
        orders, _, enough = ranking(case.query, case.pool, policy)
        counts["abstentions"] += int(not enough)
        counts["citations_verified"] += verify(case.pool, orders)
        gold = case.pool[case.gold].identifier
        for policy_id, ranked in orders.items():
            labels = (int(r.part.identifier == gold) for r in ranked)
            stats.add(case.family, policy_id, rank_metrics(labels, public=True))
    return {**counts, "sources": len(sources), "panel_digest": panel.hexdigest(), "citation_failures": 0,
            "ranking": _ranking_summary(stats), "parity": policy.report(), "seconds": time.perf_counter() - start}


def disagreements():
    outcomes, labels = [], []
    repeat_gold, repeat_actual = [], []
    records = []
    for i, case in enumerate(PANEL):
        docs = tuple(Document("study", f"account-{j}", Kind.EXAMPLE, 1, f"Account {j}",
                              f"https://report{j}.example.test/article", text, 12345)
                     for j, text in enumerate((case.a, case.b)))
        pool, _ = collect(Selection("study", docs), case.query)
        graph = build_graph(case.query, prepare(case.query, pool))
        flags = sorted({flag.value for edge in graph.edges for flag in edge.flags})
        labels.append(case.expected)
        outcomes.append(flags)
        repeat_gold.append(case.repeat)
        repeat_actual.append(any(e.relation in (Relation.DUPLICATE, Relation.NEAR) for e in graph.edges))
        records.append({"index": i, "gold": case.expected, "flags": flags,
                        "repeat": case.repeat, "detected_repeat": repeat_actual[-1]})
    return {"any": binary(map(bool, labels), map(bool, outcomes)),
            "types": {k.value: binary((k.value in label for label in labels), (k.value in obs for obs in outcomes))
                      for k in Difference},
            "repetition": binary(repeat_gold, repeat_actual), "pairs": records}
