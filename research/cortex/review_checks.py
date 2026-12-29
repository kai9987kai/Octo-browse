"""Exact, paired implementation checks on previously used passages. No quality claims."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from dataclasses import replace
from pathlib import Path

from octobrowse.cortex.budget import Cancelled
from octobrowse.cortex.inference import diagnose
from octobrowse.cortex.ranking import Order, Request
from octobrowse.cortex.sources import Document, Kind, Selection, _SECRET
from octobrowse.cortex_pair import PairRequest, plan_pair as reference, questions
from octobrowse.cortex_positions import Comparison, PolicyStatus, compare
from octobrowse.cortex_rescore import plan_pair
from octobrowse.cortex_serving import analyze
from .reprints import PAIRS, PROOF, prepare_group, store
from .two_questions import articles, lock, prompt
from .two_scores import CONDITIONS, PANELS, locations

SEED = 411702
STRESS = 192
WORDS = ("estuary", "birds", "Baie", "dock", "café", "海岸", "ｈａｒｂｏｒ", "delta", "rain", "harbor", "mooring",
         "inlet", "hours", "e\u0301", "O’Brien", "1964", "42", "A_A", "Māori", "spring", "Mar 26", "50%", "Ⅲ", "no")
ASK = ("How many", "When", "Where", "¿Cuántos", "combien", "Which year", "الشتاء", "Quel jour", "quand")


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("The worker disagrees with the full reference or the archived observations.")


def stress():
    """Unequal sources, dense ties, repeated quotes, Unicode boundaries, dates and exact phrases."""
    rng = random.Random(SEED)
    for i in range(STRESS):
        words = rng.sample(WORDS, 8)
        a = f'{rng.choice(ASK)} "{words[0]} {words[1]}" {words[2]}'
        b = " ".join([rng.choice(ASK), *words[3:rng.randrange(4, 9)]])
        if i % 7 == 0:
            a = words[0]
        if i % 11 == 0:
            b = '"in the" ' + words[1]
        if i % 13 == 0:
            b = a
        docs = []
        blocked = False
        for j in range(1 + i % 8):
            repeated = " ".join(words[:4]) + " in the dock"
            lines = []
            for k in range(1 + i % 9):
                tail = " ".join(rng.choices(words, k=rng.randrange(1, 48)))
                lines.append(repeated if not k or (i + k) % 4 == 0 else tail)
            # Titles and addresses can break score ties even with identical quotes.
            text = "\n".join(lines)
            try:
                docs.append(Document("stress", f"s{j}", Kind.EXAMPLE, i, words[j],
                                     f"https://demo{j}.example.test/harbor", text, 1780531200))
            except ValueError:
                # Random numbers can form a long identifier. Count the refusal
                # and finish generating this case so subsequent draws stay fixed.
                if not _SECRET.search(text):
                    raise
                blocked = True
        yield None if blocked else Request(i, Selection("stress", tuple(docs)), f"{a} || {b}", tuple(Order)[i % 3])


def public_cases(folder: Path, identity: str):
    traces = json.loads((PROOF / "two-traces.json").read_bytes())
    require(traces["inputs"] == identity)
    data = articles(folder)
    for group in range(30):
        panel = PANELS[group // 15]
        saved = traces["panels"][panel][group % 15]
        selections, slots, choices, _ = prepare_group(group, data[4 * group:4 * group + 4])
        for number, pair in enumerate(PAIRS):
            text, info = prompt(group, number, pair, choices)
            old = saved["cases"][number]
            require("blocked" not in old and "blocked" not in info and info["ids"] == old["ids"])
            all_copies = selections["twice"]
            keep = {f"s{i // 8}" for i in locations("without_b", info["targets"])}
            partial = Selection(all_copies.owner, tuple(d for d in all_copies.documents if d.key in keep))
            for name in CONDITIONS:
                request = Request(group, selections.get(name, partial), text, Order.SIMPLE)
                yield request, slots, old[name]


def parity(cases, native: bool) -> dict:
    totals: Counter[str] = Counter()
    digest = hashlib.sha256()
    for job, slots, baseline in cases:
        if job is None:
            require(baseline is None)
            totals["blocked_before_ranking"] += 1
            digest.update(b"blocked")
            continue
        result = analyze(job)
        task = PairRequest(job.serial, result)
        try:
            questions(job.query)
        except ValueError as reason:
            require(baseline is None)
            for method in (reference, plan_pair):
                try:
                    method(task)
                except ValueError as error:
                    require(str(error) == str(reason))
                else:
                    raise ValueError("A question missing specific terms was accepted.") from None
            totals["both_declined_split"] += 1
            sides = []
        else:
            standard = reference(task)
            fast = plan_pair(task)
            require(fast == standard and fast.request is task)
            sides = [[(m.index, m.rank, m.hits, m.total) for m in matches] for matches in (fast.a, fast.b)]
            totals["plans"] += 1
        if baseline:
            places = []
            for row in result.original:
                p = row.part
                site, text = slots[p.source.key, p.start]
                require(p.quote == text and job.selection.resolves(p))
                places.append(site)
            require(result.insufficient == baseline["abstain"])
            require([[places[m[0]] for m in side] for side in sides] == baseline["sides"])
            totals["archived"] += 1

        sheet = compare(Comparison(result, True))
        if result.insufficient:
            expected = PolicyStatus.DECLINED
        else:
            expected = PolicyStatus.READY if native else PolicyStatus.UNAVAILABLE
        require(sheet.status == expected)
        totals[expected.name.lower()] += 1
        total = len(result.original)
        for order, ranks in ((Order.ORIGINAL, tuple(range(1, total + 1))), (Order.SIMPLE, sheet.cortex),
                             (Order.PICO, sheet.pico or sheet.cortex)):
            other = result if job.order == order else analyze(replace(job, order=order))
            require(len(other.ranked) == total == len(ranks))
            for i, row in enumerate(result.original):
                require(other.ranked[ranks[i] - 1] == row and result.ranked[sheet.shown[i] - 1] is row)
            totals["positions"] += total
        totals["cases"] += 1
        totals["passages"] += total
        totals["offers"] += sum(map(len, sides))
        digest.update(json.dumps([sides, sheet.cortex, sheet.shown, sheet.pico], separators=(",", ":")).encode())
        if totals["cases"] % 90 == 0:
            print("Identical", totals["cases"], "cases", flush=True)
    return {**totals, "decision_sha256": digest.hexdigest()}


def cancellations() -> int:
    task = PairRequest(0, analyze(next(stress())))
    count = 0

    def visit() -> None:
        nonlocal count
        count += 1

    plan_pair(task, visit)
    for target in range(1, count + 1):
        calls = 0

        def stop(at=target) -> None:
            nonlocal calls
            calls += 1
            if calls == at:
                raise Cancelled

        try:
            plan_pair(task, stop)
        except Cancelled:
            require(calls == target)
        else:
            raise ValueError("Worker passed an expired cancellation point.")
    return count


def run(folder: Path | None, native: bool) -> dict:
    key = lock()
    require(diagnose().verified == native)
    cases = parity(((job, None, None) for job in stress()), native)
    require(cases["plans"] == 180 and cases["both_declined_split"] == 3
            and cases["cases"] + cases["blocked_before_ranking"] == STRESS)
    result = {"lock": key, "native": native, "stress": cases, "seed": SEED, "cancellations": cancellations()}
    if folder:
        panel = parity(public_cases(folder, key), native)
        require(panel["archived"] == panel["cases"] == 540 and panel["passages"] == 25920)
        result["public"] = panel
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path)
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.public, args.native)
    store(args.output, report)
    print(json.dumps(report, indent=2))
