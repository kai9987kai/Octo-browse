"""Compare board citations with the current and preceding local versions, grouped by source."""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Generator, Iterable
from dataclasses import dataclass

from .boards import Board, Note, web_key
from .evidence import QuoteMatcher
from .page_changes import source_quotes
from .quote_anchor import QuoteAnchor
from .saved_pages import PageHit, SavedPages

MATCHES = {"exact", "normalized"}
UNCERTAIN = {"ambiguous", "missing"}
LABELS = {
    "exact": "Exact match", "normalized": "Spacing changed", "ambiguous": "Repeated", "missing": "Not found",
    "unsaved": "No saved copy", "unavailable": "Unavailable", "unquoted": "No quotation", "local": "No web source",
}
STORAGE_ERRORS = (ValueError, sqlite3.Error, OSError, OverflowError)


@dataclass(frozen=True, slots=True)
class Citation:
    number: int
    note_id: str
    role: str
    title: str
    url: str
    index: int
    quote: str
    anchor: QuoteAnchor | None
    multiple: bool


def citations(board: Board, notes: Iterable[Note]) -> list[Citation]:
    """Use exactly the passage order in Quote History, including summary anchors."""
    items = []
    for number, (card, note) in enumerate(board.entries(notes), 1):
        url = note["url"] if web_key(note["url"]) else ""
        title = note["title"] or "Research note"
        quotes = source_quotes([note], url) if url else []
        for index, (_, text, anchor) in enumerate(quotes or [(title, note["quote"], None)]):
            items.append(Citation(number, card.note_id, card.role, title, url, index, text, anchor, len(quotes) > 1))
    return items


@dataclass(frozen=True, slots=True)
class Observation:
    status: str
    detail: str
    copy_id: int | None = None
    saved: str = ""
    excerpt: str = ""


@dataclass(frozen=True, slots=True)
class Finding:
    item: Citation
    current: Observation
    previous: Observation | None = None

    @property
    def lost_match(self) -> bool:
        return (
            self.previous is not None and self.previous.status in MATCHES and self.current.status in UNCERTAIN
        )

    @property
    def category(self) -> str:
        if self.current.status in MATCHES:
            return "present"
        if self.current.status in UNCERTAIN:
            return "check"
        return "unverified"


@dataclass(slots=True)
class _Version:
    copy_id: int
    saved: str
    matcher: QuoteMatcher

    def observe(self, item: Citation) -> Observation:
        result = self.matcher.check(item.quote, item.anchor)
        return Observation(result.status, result.message, self.copy_id, self.saved, result.excerpt)


def _version(store: SavedPages, hit: PageHit, key: str) -> _Version | None:
    try:
        copy = store.get(hit.id)
        if copy and copy.id == hit.id and web_key(copy.page.url) == key and copy.saved_at == hit.saved_at:
            return _Version(copy.id, copy.timestamp, QuoteMatcher(copy.page.text))
    except STORAGE_ERRORS:
        pass
    return None


_UNAVAILABLE = Observation("unavailable", "This saved version could not be read. Try the check again.")


def review(items: Iterable[Citation], store: SavedPages) -> Generator[Finding, None, None]:
    """Read at most two bodies per source, in saved version order, never by timestamp."""
    groups: dict[str, list[Citation]] = {}
    for item in items:
        if not item.url:
            yield Finding(item, Observation("local", "Only ordinary web addresses can be matched to Saved Pages."))
        elif not item.quote:
            yield Finding(item, Observation("unquoted", "This card has no quoted passage to check."))
        else:
            groups.setdefault(web_key(item.url), []).append(item)
    for key, group in groups.items():
        try:
            hits = store.revisions(group[0].url)[:2]
        except STORAGE_ERRORS:
            for item in group:
                yield Finding(item, _UNAVAILABLE)
            continue
        if not hits:
            for item in group:
                yield Finding(item, Observation("unsaved", "Use Ctrl+Alt+S on the source to save text for review."))
            continue
        current = _version(store, hits[0], key)
        previous = _version(store, hits[1], key) if len(hits) == 2 else None
        for item in group:
            earlier = None
            if len(hits) == 2:
                earlier = previous.observe(item) if previous else _UNAVAILABLE
            yield Finding(item, current.observe(item) if current else _UNAVAILABLE, earlier)


def summary(findings: list[Finding]) -> str:
    counts = Counter(f.category for f in findings)
    return (
        f"Matched  {counts['present']}     ·     Needs review  {counts['check']}     ·     "
        f"Unchecked  {counts['unverified']}     ·     Lost match  {sum(f.lost_match for f in findings)}"
    )


def counts_report(findings: list[Finding]) -> str:
    """Deliberately omit source names, addresses, quotes and any notes."""
    counts = Counter(f.current.status for f in findings)
    return "\n".join([
        "OctoBrowse · Board review", f"{len({f.item.note_id for f in findings})} cards",
        *(f"{name}   {counts[code]}" for code, name in LABELS.items() if counts[code]),
        f"Previously matched, now repeated or absent   {sum(f.lost_match for f in findings)}",
        "Checks text presence in local saved versions only. A saved copy can be incomplete.",
    ])
