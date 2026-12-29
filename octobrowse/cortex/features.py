"""Bounded lexical features shared by the transparent ranker and PICO v1.

Values are scaled to [0,1]. No raw text or stable URL features enter the
model. Feature names and ordering are part of the immutable model ABI.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from ..ai_context import SourceChunk, lexical_relevance_score
from .budget import MAX_CANDIDATES, MAX_QUERY, MAX_SCAN, MAX_TERMS, Check, proceed
from .sources import Kind, Passage, SourceType, check_plain

SCHEMA = "octo-rank-55-v1"
NAMES = (
    "original", "bm25", "coverage", "title", "phrase", "proximity", "bigrams", "weighted_coverage",
    "density", "early", "characters", "words", "short", "substantial", "heading",
    "number", "date", "unit", "negative", "attribution", "correction", "query_numbers", "wants_count",
    "wants_date", "wants_person", "wants_reason", "definition", "title_phrase", "hit_density",
    "first_sentence", "repetition", "prefix", "position", "newest", "primary", "secondary", "saved",
    "live", "duplicate", "same_site", "fresh", "earlier_version", "clipped", "query_size", "specificity",
    "omissions", "concentrated", "repeated_phrase", "count_match", "date_match", "direct_quote",
    "reported_speech", "negation_change", "question", "bias",
)
PROVENANCE = tuple(range(33, 43))
_STOP = frozenset(("a an and are as at be by can did do does for from has have how in is it of on or that the this to "
                   "was were what when where which who why with would many much could its these those "
                   "de el en un una la et le du les que los y der die das und").split())
_WORD = re.compile(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+", re.UNICODE)
NUMBER = re.compile(r"(?<!\w)\d{1,12}(?:[.,]\d{1,6})?%?(?!\w)")
DATE = re.compile(r"\b(?:1[89]\d\d|20\d\d|21\d\d)(?:-\d\d-\d\d)?\b|"
                  r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}\b", re.I)
NEGATION = re.compile(r"\b(?:no|not|never|without|none|neither|didn['’]t|isn['’]t|cannot|non|sin|nicht|pas)\b", re.I)
_ATTRIBUTION = re.compile(r"\b(?:according|reported|announced|said|survey|recorded|measured|source|found)\b")
_CORRECTION = re.compile(r"\b(?:corrected|correction|updated|revised|instead|amended|supersedes)\b")
_UNIT = re.compile(r"(?:%|\b(?:km|kg|kwh|mm|cm|percent|days|hours|miles|meters|million)\b)")
_UNIT_TOKENS = frozenset("km kg kwh mm cm percent days hours miles meters million".split())
_NEGATIVES = frozenset("no not never without none neither cannot non sin nicht pas".split())
_ATTRIBUTED = frozenset("according reported announced said survey recorded measured source found".split())
_CORRECTED = frozenset("corrected correction updated revised instead amended supersedes".split())
_DEFINITIONS = frozenset("means defined is are was were".split())
_DATE_PREFIXES = ("18", "19", "20", "21", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
                  "oct", "nov", "dec")


def possible_date(text: str) -> bool:
    """Cheap negative filter for folded ASCII text before the full date expressions."""
    return not text.isascii() or any(prefix in text for prefix in _DATE_PREFIXES)


def words(text: str) -> tuple[str, ...]:
    return tuple(_WORD.findall(unicodedata.normalize("NFKC", text).casefold()))


def terms(query: str) -> tuple[str, ...]:
    return content_terms(words(query))


def content_terms(tokens: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(t for t in tokens if t not in _STOP))[:MAX_TERMS]


def original(query: str, p: Passage, n: int) -> int:
    return lexical_relevance_score(SourceChunk(n, p.source.title, p.source.url, p.quote), query)


@dataclass(frozen=True, slots=True)
class Row:
    part: Passage
    baseline: int
    features: tuple[float, ...]
    simple: float
    matched: tuple[str, ...] = field(repr=False)

    @property
    def reason(self) -> str:
        if not self.matched:
            return "No content term matched. Check the question or choose another source."
        detail = [f"{len(self.matched)} terms", f"{self.features[2]:.0%} coverage"]
        if self.features[4]:
            detail.append("exact phrase")
        elif self.features[5] >= 0.6:
            detail.append("terms close together")
        if self.features[38]:
            detail.append("repeated wording")
        return " · ".join(detail)


def _window(tokens: tuple[str, ...], hit: set[str]) -> float:
    """Ratio of distinct matched terms to their smallest enclosing interval."""
    if len(hit) < 2:
        return 0.0
    recent: dict[str, int] = {}
    span = len(tokens)
    for index, token in enumerate(tokens):
        if token in hit:
            recent[token] = index
            if len(recent) == len(hit):
                span = min(span, index - min(recent.values()) + 1)
    return len(hit) / span


def prepare(query: str, pool: tuple[Passage, ...], check: Check = proceed) -> tuple[Row, ...]:
    """Keep the original rank, then compute common features only on its first 64 rows."""
    check_plain(query, MAX_QUERY)
    if not pool or len(pool) > MAX_SCAN:
        raise ValueError("Expected a bounded passage pool.")
    if len({p.source.owner for p in pool}) != 1 or len({p.identifier for p in pool}) != len(pool):
        raise ValueError("Expected unique passages from one session.")
    q = terms(query)
    if not q:
        raise ValueError("Use a question with at least one specific term.")
    base = []
    for i, p in enumerate(pool):
        check()
        base.append((original(query, p, i + 1), p))
    base.sort(key=lambda item: -item[0])
    top = base[:MAX_CANDIDATES]
    tokenized = [words(p.quote) for _, p in top]
    counts = [Counter(token) for token in tokenized]
    avg = max(1.0, sum(map(len, tokenized)) / len(top))
    freq: Counter[str] = Counter()
    for count in counts:
        freq.update(count.keys())
    n = len(top)
    idf = {t: math.log(1 + (n - freq[t] + 0.5) / (freq[t] + 0.5)) for t in q}
    denom, size = sum(idf.values()), len(q)
    normalized = [" ".join(t) for t in tokenized]
    duplicates = Counter(normalized)
    hosts = [urlsplit(p.source.url).hostname for _, p in top]
    sites = Counter(hosts)
    latest: dict[str, float] = {}
    sources = {p.source.identity: p.source for p in pool}
    versions = Counter(s.url for s in sources.values())
    now = max(s.captured for s in sources.values())
    for s in sources.values():
        latest[s.url] = max(latest.get(s.url, 0.0), s.dated if s.dated is not None else s.captured)
    query_fold = query.casefold()
    literal = re.search(r'["“]([^"”]{2,160})["”]', query)
    phrase = " ".join(words(literal.group(1) if literal else query))
    q_nums = set(NUMBER.findall(query_fold))
    count_q = bool(re.search(r"\b(?:how many|how much|number|count|total|amount|cuántos|combien)\b", query_fold))
    date_q = bool(re.search(r"\b(?:when|year|month|date|day|cuándo|quand)\b", query_fold))
    person_q = bool(re.search(r"\b(?:who|whom|quién|qui)\b", query_fold))
    why_q = bool(re.search(r"\b(?:why|reason|cause|pourquoi)\b", query_fold))
    negative_q = bool(NEGATION.search(query_fold))
    pairs = set(zip(q, q[1:], strict=False))
    rows = []
    for i, (raw, part) in enumerate(top):
        check()
        src = part.source
        token, count, line = tokenized[i], counts[i], normalized[i]
        text = part.quote.casefold()
        title = words(src.title)
        matched = tuple(t for t in q if t in count)
        cover = len(matched) / size
        weight = sum(idf[t] for t in matched) / denom
        proximity = _window(token, set(matched))
        title_score = len(set(title).intersection(q)) / size
        exact = bool(phrase and f" {phrase} " in f" {line} ")
        joint = len(pairs.intersection(zip(token, token[1:], strict=False))) / max(1, len(pairs))
        k = 1.2 * (0.25 + 0.75 * len(token) / avg)
        bm25 = sum(idf[t] * count[t] * 2.2 / (count[t] + k) for t in matched) / (2.2 * denom)
        num = set(NUMBER.findall(text))
        dated = possible_date(text) and bool(DATE.search(text))
        # In ASCII without underscores, token boundaries and regex word boundaries coincide.
        if text.isascii() and "_" not in text:
            has_unit = "%" in text or not _UNIT_TOKENS.isdisjoint(count)
            negative = not _NEGATIVES.isdisjoint(count) or ("'" in text and bool(NEGATION.search(text)))
            attribution = not _ATTRIBUTED.isdisjoint(count)
            correction = not _CORRECTED.isdisjoint(count)
            definition = not _DEFINITIONS.isdisjoint(count)
        else:
            has_unit = bool(_UNIT.search(text))
            negative = bool(NEGATION.search(text))
            attribution = bool(_ATTRIBUTION.search(text))
            correction = bool(_CORRECTION.search(text))
            definition = bool(re.search(r"\b(?:means|defined|is|are|was|were)\b", text))
        has_numbers = bool(num)
        when = src.dated if src.dated is not None else src.captured
        newer = when == latest[src.url]
        count_match, date_match = count_q and has_numbers, date_q and dated
        density = len(matched) / max(1, len(token))
        occurrences = sum(count[t] for t in matched)
        first = next((j for j, t in enumerate(token) if t in idf), None)
        duplicate = duplicates[line] > 1
        f = (
            raw / (raw + 60), bm25, cover, title_score, exact, proximity, joint, weight, density,
            0.0 if first is None else 1 / (1 + first / 12), len(text) / (len(text) + 400),
            len(token) / (len(token) + 80), len(token) <= 8, 12 <= len(token) <= 130,
            part.start == 0 and len(text) < 100, has_numbers, dated, has_unit,
            negative, attribution, correction,
            len(q_nums & num) / max(1, len(q_nums)), count_q, date_q, person_q, why_q,
            definition,
            bool(phrase and f" {phrase} " in f" {' '.join(title)} "), occurrences / max(1, len(token)),
            len(set(token[:24]).intersection(q)) / size, min(1.0, (occurrences - len(matched)) / 8),
            len(set(token[:8]).intersection(q)) / size, part.start / len(src.text), newer,
            src.label == SourceType.PRIMARY, src.label == SourceType.SECONDARY,
            src.kind == Kind.SAVED, src.kind == Kind.LIVE, duplicate, sites[hosts[i]] / n,
            1 / (1 + max(0.0, now - when) / 86400), versions[src.url] > 1 and not newer,
            src.clipped, min(1.0, size / 12), denom / (size * math.log(2 * n + 2)),
            1 - cover, proximity * weight, bool(phrase and line.count(phrase) > 1),
            count_match, date_match, bool(literal), '"' in text or "“" in text,
            negative_q != negative, "?" in text, 1.0,
        )
        score = 0.42 * bm25 + 0.28 * weight + 0.16 * cover + 0.06 * joint + 0.05 * proximity * cover
        score += 0.09 * exact + 0.03 * cover * (count_match or date_match)
        rows.append(Row(part, raw, tuple(map(float, f)), min(score, 1.0), matched))
    return tuple(rows)
