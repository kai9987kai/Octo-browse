"""Immutable research inputs. Offsets always address the unmodified captured Unicode text."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum
from urllib.parse import unquote, urlsplit, urlunsplit

from ..readability import MAX_READABLE_CHARS, MAX_READABLE_TITLE_CHARS
from ..saved_pages import SavedPage, source_key
from .budget import MAX_DOCUMENTS, MAX_PASSAGE, MAX_QUERY, MAX_SCAN, MAX_TOTAL, Check, proceed

_RISK_PATH = re.compile(
    r"(?:^|[^a-z0-9])(?:sign[-_]?in|log[-_]?in|signup|register|password|passwd|reset[-_]?pass|"
    r"passkey|oauth2?|auth(?:entication|orize)?|sso|verify|wallet|checkout|pay(?:ment|ments)?|"
    r"banking|billing|credit[-_]?card|consent|2fa|otp|token|my[-_]?account)(?:$|[^a-z0-9])", re.I
)
_KEY = re.compile(
    r"(?:^|[?&;])[^?&;=]*(?:key|auth|pass|token|secret|session|code|ticket|cookie|sig|jwt|saml|credential|otp)"
    r"[^?&;=]*=", re.I
)
_SECRET = re.compile(
    r"\b(?:bearer\s+[a-z0-9._~+/=-]{8,}|(?:password|passwd|api[-_ ]?key|access[-_ ]?token|sessionid|"
    r"credit[-_ ]?card|private[-_ ]?key|authorization|cookie|secret)\s*[:=]\s*\S|"
    r"(?:sk-|ghp_|github_pat_)[a-z0-9_-]{16,}|(?:\d[ -]?){13,19}\b)", re.I
)
_UNSAFE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\u202a-\u202e\u2066-\u2069]")
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_PARAGRAPH = re.compile(r"[^\r\n]+")


class Kind(str, Enum):
    LIVE = "live"
    SAVED = "saved"
    EXAMPLE = "example"


class SourceType(str, Enum):
    UNKNOWN = "Unspecified"
    PRIMARY = "Primary (your label)"
    SECONDARY = "Secondary (your label)"


def safe_address(address: str) -> str:
    """Reuse the Saved Pages boundary and reject likely account or token-bearing addresses."""
    source_key(address)
    url = urlsplit(address)
    decoded = unquote(unquote(address))
    path = unquote(unquote(url.netloc + url.path))
    if (_RISK_PATH.search(path) or _KEY.search(decoded) or _UNSAFE.search(decoded) or _SECRET.search(decoded)
            or re.search(r"[A-Za-z0-9_-]{64,}", decoded) or _RISK_PATH.search(unquote(unquote(url.fragment)))):
        raise ValueError("Choose a public article without sign-in, account, payment or token fields.")
    return urlunsplit((url.scheme, url.netloc.lower(), url.path or "/", url.query, ""))


def check_plain(text: str, maximum: int) -> None:
    if (not isinstance(text, str) or not 0 < len(text) <= maximum or not text.strip()
            or _UNSAFE.search(text) or _SECRET.search(text)):
        raise ValueError("Choose bounded, readable, non-sensitive text.")


def digest(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Document:
    """The owner and local tab identifier are random session keys, never web metadata."""

    owner: str = field(repr=False)
    key: str
    kind: Kind
    generation: int
    title: str = field(repr=False)
    url: str = field(repr=False)
    text: str = field(repr=False)
    captured: float
    dated: float | None = None
    label: SourceType = SourceType.UNKNOWN
    clipped: bool = False
    fingerprint: str = field(init=False, repr=False)
    identity: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if any(not isinstance(key, str) or not _ID.fullmatch(key) for key in (self.owner, self.key)):
            raise ValueError("Missing session or document identifier.")
        if not isinstance(self.kind, Kind) or not isinstance(self.label, SourceType):
            raise ValueError("Unknown source type.")
        if type(self.generation) is not int or not 0 <= self.generation < 2**63:
            raise ValueError("Invalid version or generation.")
        if self.kind == Kind.SAVED and (not self.generation or self.dated is None):
            raise ValueError("A saved source requires a version and timestamp.")
        if self.captured is None or type(self.clipped) is not bool:
            raise ValueError("Missing capture information.")
        for t in (self.captured, self.dated):
            if t is not None and (type(t) not in (int, float) or not 0 <= t < 253402300800 or not math.isfinite(t)):
                raise ValueError("Invalid timestamp.")
        check_plain(self.title, MAX_READABLE_TITLE_CHARS)
        check_plain(self.text, MAX_READABLE_CHARS)
        canonical = safe_address(self.url)
        object.__setattr__(self, "url", canonical)
        fingerprint = digest(canonical, self.title, self.text, self.dated)
        object.__setattr__(self, "fingerprint", fingerprint)
        object.__setattr__(self, "identity", digest(self.owner, self.key, self.kind, self.generation, fingerprint))

    @property
    def revision(self) -> str:
        return f"{self.kind.value} #{self.generation}"

    @classmethod
    def saved(cls, owner: str, item: SavedPage, captured: float) -> Document:
        return cls(owner, f"saved-{item.id}", Kind.SAVED, item.id, item.page.title or item.page.url,
                   item.page.url, item.page.text, captured, item.saved_at)


@dataclass(frozen=True, slots=True)
class Passage:
    source: Document
    start: int
    end: int
    identifier: str = field(init=False)

    def __post_init__(self) -> None:
        if (type(self.start) is not int or type(self.end) is not int
                or not 0 <= self.start < self.end <= len(self.source.text) or self.end - self.start > MAX_PASSAGE):
            raise ValueError("A quote must be a bounded span of one selected source.")
        object.__setattr__(self, "identifier", digest(self.source.identity, self.start, self.end))

    @property
    def quote(self) -> str:
        return self.source.text[self.start:self.end]

    def matches(self, other: Document) -> bool:
        return self.source.identity == other.identity and self.quote == other.text[self.start:self.end]


@dataclass(frozen=True, slots=True)
class Selection:
    owner: str = field(repr=False)
    documents: tuple[Document, ...] = ()

    def __post_init__(self) -> None:
        if (not isinstance(self.owner, str) or not _ID.fullmatch(self.owner)
                or not isinstance(self.documents, tuple) or len(self.documents) > MAX_DOCUMENTS):
            raise ValueError(f"Select up to {MAX_DOCUMENTS} sources per question.")
        if any(d.owner != self.owner for d in self.documents):
            raise ValueError("Source belongs to a different session.")
        if len({d.key for d in self.documents}) != len(self.documents):
            raise ValueError("A source has two active generations.")
        if sum(len(d.text) for d in self.documents) > MAX_TOTAL:
            raise ValueError(f"Selection exceeds {MAX_TOTAL:,} characters. Remove a source first.")

    def add(self, source: Document) -> Selection:
        return Selection(self.owner, tuple(d for d in self.documents if d.key != source.key) + (source,))

    def without(self, key: str) -> Selection:
        return Selection(self.owner, tuple(d for d in self.documents if d.key != key))

    def resolves(self, part: Passage) -> bool:
        return any(part.matches(d) for d in self.documents)


def paragraphs(source: Document) -> Iterator[Passage]:
    """Split only on real boundaries. Carry source offsets through trimming and hard limits."""
    body = source.text
    for line in _PARAGRAPH.finditer(body):
        start, limit = line.span()
        while start < limit:
            while start < limit and body[start].isspace():
                start += 1
            if start == limit:
                break
            stop = min(start + MAX_PASSAGE, limit)
            if stop < limit:
                space = body.rfind(" ", start + MAX_PASSAGE // 2, stop)
                if space > start:
                    stop = space
            end = stop
            while end > start and body[end - 1].isspace():
                end -= 1
            if end > start:
                yield Passage(source, start, end)
            start = stop


def collect(selection: Selection, query: str, check: Check = proceed) -> tuple[tuple[Passage, ...], bool]:
    """Round-robin scanning lets a long first source share the budget with later sources."""
    check_plain(query, MAX_QUERY)
    if not selection.documents:
        raise ValueError("Choose at least one article or saved version.")
    streams = [paragraphs(d) for d in selection.documents]
    found: list[Passage] = []
    while streams:
        active = []
        for stream in streams:
            check()
            candidate = next(stream, None)
            if candidate is not None:
                if len(found) == MAX_SCAN:
                    return tuple(found), True
                found.append(candidate)
                active.append(stream)
        streams = active
    return tuple(found), False
