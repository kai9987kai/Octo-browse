"""Local passage graph. Edges flag textual cues for inspection, never truth or publisher quality."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from .budget import MAX_CANDIDATES, MAX_PAIRS, Check, proceed
from .features import NUMBER, Row, content_terms, possible_date, terms, words
from .sources import Document, Passage

_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
          r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_YEAR = r"(?:18|19|20|21)\d{2}"
_DAY = r"(?:0?[1-9]|[12]\d|3[01])"
_DATE = re.compile(rf"\b(?:{_YEAR}(?:-\d{{2}}-\d{{2}})?|{_MONTH}\s+(?:{_YEAR}|{_DAY}(?:,?\s+{_YEAR})?)|"
                   rf"{_DAY}\s+{_MONTH}(?:\s+{_YEAR})?)\b", re.I)
_AFTER = re.compile(r"^\s*([^\W\d_]{1,32})\b")
_BEFORE = re.compile(r"([^\W\d_]{1,32})\s*(?:[:=]\s*)?$")
_IGNORE = frozenset(("no not never without none neither cannot non sin nicht pas yet still only also these those "
                     "would may did didn isn are was were in and for from with at of around about").split())
_NONUNIT = _IGNORE | frozenset("including after before since near last this but or more less over under to by".split())
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


class Difference(str, Enum):
    NUMBER = "number"
    DATE = "date"
    NEGATION = "negation"


class Relation(str, Enum):
    DIFFERENCE = "Check differences"
    DUPLICATE = "Repeated wording"
    NEAR = "Similar reporting"
    SHARED = "Shared terms"


class Layer(str, Enum):
    QUOTE = "Observed text"
    ANNOTATION = "Your annotation"
    INFERENCE = "Possible interpretation"
    DRAFT = "Unverified draft"


@dataclass(frozen=True, slots=True)
class Edge:
    left: int
    right: int
    relation: Relation
    flags: tuple[Difference, ...] = ()
    anchors: tuple[str, ...] = field(default=(), repr=False)

    @property
    def title(self) -> str:
        if self.relation == Relation.DIFFERENCE:
            return "Check " + ", ".join(f.value for f in self.flags)
        return self.relation.value

    @property
    def hint(self) -> str:
        if self.relation in (Relation.DUPLICATE, Relation.NEAR):
            return "Repeated reporting may share a source. Check attribution before counting it twice."
        if self.relation == Relation.SHARED:
            return "These passages share language. Similar terms alone cannot establish agreement."
        return "Candidate difference. Check scope, dates, units and wording before drawing a conclusion."


@dataclass(frozen=True, slots=True)
class Graph:
    """All vertices point at original quotes. Group indices are local to this immutable result."""

    rows: tuple[Row, ...] = field(repr=False)
    edges: tuple[Edge, ...] = field(repr=False)
    groups: tuple[int, ...]
    timeline: tuple[Document, ...] = field(repr=False)
    query_terms: tuple[str, ...] = field(repr=False)
    conflict_links: tuple[frozenset[int], ...] = field(repr=False)

    @property
    def differences(self) -> tuple[Edge, ...]:
        return tuple(edge for edge in self.edges if edge.relation == Relation.DIFFERENCE)

    @property
    def repeated(self) -> int:
        return len(self.rows) - len(set(self.groups))

    def pair(self, edge: Edge) -> tuple[Passage, Passage]:
        return self.rows[edge.left].part, self.rows[edge.right].part

    def visible(self) -> tuple[Edge, ...]:
        """Keep one difference per wording group. All reprints remain accessible."""
        return tuple(e for e in self.edges if (
            (self.groups[e.left] == e.left and self.groups[e.right] == e.right)
            or (e.relation in (Relation.NEAR, Relation.DUPLICATE) and self.groups[e.right] == e.left)
        ))


@dataclass(frozen=True, slots=True, repr=False)
class _Cues:
    tokens: tuple[str, ...]
    numeric_order: tuple[str, ...]
    keys: frozenset[str]
    shingles: frozenset[tuple[str, ...]]
    figures: dict[str, set[str]]
    dates: dict[str, set[str]]
    negative: bool


def _date(value: str) -> tuple[str, str]:
    if value[:4].isdecimal():
        return ("year" if len(value) == 4 else "day", value)
    parts = value.replace(",", " ").split()
    month = next(p[:3] for p in parts if p.isalpha())
    nums = [p for p in parts if p.isdecimal()]
    year = next((s for s in nums if len(s) == 4), "")
    day = next((f"{int(s):02}" for s in nums if len(s) <= 2), "")
    value = f"{year}-{_MONTHS.index(month) + 1:02}" + (f"-{day}" if day else "")
    return ("day" if day and year else "month-day" if day else "month", value)


def _cues(row: Row) -> _Cues:
    text = row.part.quote
    lower = text.casefold()
    tokens = words(text)
    dates: dict[str, set[str]] = {}
    if possible_date(lower):
        for index, m in enumerate(_DATE.finditer(lower)):
            if index == 24:
                break
            precision, value = _date(m.group())
            dates.setdefault(precision, set()).add(value)
    numbers_only = _DATE.sub(" ", lower) if dates else lower
    figures: dict[str, set[str]] = {}
    for index, match in enumerate(NUMBER.finditer(numbers_only)):
        if index == 24:
            break
        raw = match.group()
        unit = "%" if raw.endswith("%") else ""
        if not unit:
            after = _AFTER.match(numbers_only[match.end():match.end() + 40])
            if after and after[1] not in _NONUNIT:
                unit = after[1]
            else:
                prior = _BEFORE.search(numbers_only[max(0, match.start() - 40):match.start()])
                if prior and prior[1] not in _NONUNIT:
                    unit = prior[1]
        figures.setdefault(unit, set()).add(raw)
    content = terms(numbers_only) if dates else content_terms(tokens)
    anchors = frozenset(t for t in content if t not in _IGNORE and not t[0].isdigit())
    shingles = frozenset(zip(tokens, tokens[1:], tokens[2:], strict=False))
    numeric_order = tuple(t for t in tokens if t[0].isdigit())
    return _Cues(tokens, numeric_order, anchors, shingles, figures, dates, bool(row.features[18]))


def _different(a: dict[str, set[str]], b: dict[str, set[str]]) -> bool:
    """Only compare values measured against a common unit or date precision."""
    if not a or not b or a == b:
        return False
    for unit, values in a.items():
        if unit in b and b[unit] != values:
            return True
    return False


def _relate(i: int, j: int, a: _Cues, b: _Cues, q: frozenset[str]) -> Edge | None:
    equal_values = (a.figures == b.figures and a.dates == b.dates and a.negative == b.negative
                    and a.numeric_order == b.numeric_order)
    if equal_values and a.tokens and a.tokens == b.tokens:
        return Edge(i, j, Relation.DUPLICATE)
    keys = a.keys & b.keys
    if not keys:
        return None
    shared = tuple((sorted(keys & q) + sorted(keys - q))[:6])
    if equal_values and min(len(a.shingles), len(b.shingles)) >= 6:
        # A high containment threshold still permits a short, added attribution.
        largest = max(len(a.shingles), len(b.shingles))
        if (min(len(a.shingles), len(b.shingles)) >= 0.70 * largest
                and len(a.shingles & b.shingles) >= 0.72 * largest):
            return Edge(i, j, Relation.NEAR, anchors=shared)
    if not keys.intersection(q) or len(keys) < 2:
        return None
    if len(keys) < 3 and len(keys) < min(len(a.keys), len(b.keys)) * 0.5:
        return None
    flags = []
    if _different(a.figures, b.figures):
        flags.append(Difference.NUMBER)
    if _different(a.dates, b.dates):
        flags.append(Difference.DATE)
    if a.negative != b.negative and len(keys) / max(1, len(a.keys | b.keys)) >= 0.45:
        flags.append(Difference.NEGATION)
    if flags:
        return Edge(i, j, Relation.DIFFERENCE, tuple(flags), shared)
    if len(keys) >= 3 or len(keys) == len(a.keys | b.keys):
        return Edge(i, j, Relation.SHARED, anchors=shared)
    return None


def build_graph(query: str, rows: tuple[Row, ...], check: Check = proceed,
                *, documents: tuple[Document, ...] | None = None) -> Graph:
    if not 0 < len(rows) <= MAX_CANDIDATES:
        raise ValueError("Expected up to 64 ranked passages.")
    if len({r.part.source.owner for r in rows}) != 1 or len({r.part.identifier for r in rows}) != len(rows):
        raise ValueError("Expected different observations from one source selection.")
    query_terms = terms(query)
    q = frozenset(query_terms)
    sources = {d.identity: d for d in documents} if documents else {r.part.source.identity: r.part.source for r in rows}
    if (any(r.part.source.identity not in sources for r in rows)
            or any(d.owner != rows[0].part.source.owner for d in sources.values())):
        raise ValueError("A passage or source is no longer current.")
    timeline = tuple(sorted(sources.values(), key=lambda d: d.dated if d.dated is not None else d.captured))
    edges: list[Edge] = []
    groups = list(range(len(rows)))
    links: list[set[int]] = [set() for _ in rows]
    parsed: list[_Cues] = []
    for row in rows:
        check()
        parsed.append(_cues(row))
    for i, a in enumerate(parsed):
        check()
        for j in range(i + 1, len(parsed)):
            if rows[i].part.source.identity == rows[j].part.source.identity:
                continue
            edge = _relate(i, j, a, parsed[j], q)
            if edge:
                edges.append(edge)
                if edge.relation in (Relation.NEAR, Relation.DUPLICATE):
                    if groups[i] == i and groups[j] == j:
                        groups[j] = i
                elif edge.flags:
                    links[i].add(j)
                    links[j].add(i)
    if len(edges) > MAX_PAIRS:
        raise ValueError("Comparison budget exceeded.")
    priority = {relation: n for n, relation in enumerate(Relation)}
    edges.sort(key=lambda e: priority[e.relation])
    return Graph(rows, tuple(edges), tuple(groups), timeline, query_terms, tuple(frozenset(x) for x in links))
