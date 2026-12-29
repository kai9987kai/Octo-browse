"""Two deterministic orders from one immutable, already shortlisted passage set.

The public plan_pair in cortex_pair remains the frozen full-feature reference.
This worker computes only the terms of its simple score, with the same operations
and stable tie order. Nothing survives the call except numeric match records.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from .cortex.budget import MAX_CANDIDATES, Check, proceed
from .cortex.features import Row, _window
from .cortex.model import INPUTS
from .cortex_pair import Match, PairPlan, PairRequest, questions
from .cortex_serving import original, terms, words


@dataclass(frozen=True, slots=True, repr=False)
class _Passage:
    row: Row
    tokens: tuple[str, ...]
    counts: Counter[str]


@dataclass(frozen=True, slots=True)
class _Hit:
    score: float
    matched: int
    eligible: bool
    index: int


def _rank(query: str, passages: list[_Passage], avg: float, check: Check) -> tuple[Match, ...]:
    check()
    q = terms(query)
    n, size = len(passages), len(q)
    freq = {t: sum(t in p.counts for p in passages) for t in q}
    idf = {t: math.log(1 + (n - freq[t] + 0.5) / (freq[t] + 0.5)) for t in q}
    denom = sum(idf.values())
    pairs = set(zip(q, q[1:], strict=False))
    literal = re.search(r'["“]([^"”]{2,160})["”]', query)
    phrase = " ".join(words(literal.group(1) if literal else query))
    folded = query.casefold()
    count_q = bool(re.search(r"\b(?:how many|how much|number|count|total|amount|cuántos|combien)\b", folded))
    date_q = bool(re.search(r"\b(?:when|year|month|date|day|cuándo|quand)\b", folded))
    hits = []
    for i, passage in enumerate(passages):
        check()
        token, count = passage.tokens, passage.counts
        matched = tuple(t for t in q if t in count)
        cover = len(matched) / size
        weight = sum(idf[t] for t in matched) / denom
        proximity = _window(token, set(matched))
        exact = bool(phrase and f" {phrase} " in f" {' '.join(token)} ")
        joint = len(pairs.intersection(zip(token, token[1:], strict=False))) / max(1, len(pairs))
        k = 1.2 * (0.25 + 0.75 * len(token) / avg)
        bm25 = sum(idf[t] * count[t] * 2.2 / (count[t] + k) for t in matched) / (2.2 * denom)
        # Presence of numbers and dates in the exact quote is independent of the question.
        count_match = count_q and bool(passage.row.features[15])
        date_match = date_q and bool(passage.row.features[16])
        score = 0.42 * bm25 + 0.28 * weight + 0.16 * cover + 0.06 * joint + 0.05 * proximity * cover
        score += 0.09 * exact + 0.03 * cover * (count_match or date_match)
        eligible = len(matched) >= min(2, size) and (cover >= 0.5 or exact)
        hits.append(_Hit(min(score, 1.0), len(matched), eligible, i))

    # Full sorting starts with Original and then uses stable descending
    # simple score. Original matters only inside a tie containing an offer.
    # Nonoffers still occupy their places, including inside such ties.
    counts = Counter(h.score for h in hits)
    tied = {h.score for h in hits if h.eligible and counts[h.score] > 1}

    def key(hit: _Hit) -> tuple[float, int]:
        check()
        i = hit.index
        raw = original(query, passages[i].row.part, i + 1) if hit.score in tied else 0
        return -hit.score, -raw

    hits.sort(key=key)
    check()
    return tuple(Match(h.index, rank, h.matched, size) for rank, h in enumerate(hits, 1) if h.eligible)


def plan_pair(task: PairRequest, check: Check = proceed) -> PairPlan:
    """Only for the direct desktop result. Both questions see every original passage once."""
    check()
    result = task.result
    a, b = questions(result.request.query)
    rows = result.graph.rows
    if not 0 < len(rows) <= MAX_CANDIDATES or rows != result.original:
        raise ValueError("Expected a current candidate set.")
    if len({row.part.identifier for row in rows}) != len(rows):
        raise ValueError("Duplicate observation.")

    wanted = set(terms(a)) | set(terms(b))
    passages = []
    for row in rows:
        check()
        if not result.request.selection.resolves(row.part) or len(row.features) != INPUTS:
            raise ValueError("The original citations changed.")
        tokens = words(row.part.quote)
        passages.append(_Passage(row, tokens, Counter(t for t in tokens if t in wanted)))
    avg = max(1.0, sum(len(p.tokens) for p in passages) / len(passages))
    return PairPlan(task, _rank(a, passages, avg, check), _rank(b, passages, avg, check))
