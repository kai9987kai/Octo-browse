"""Offline coverage and text-presence checks for named workspaces.

Only explicitly saved text may supply a document. The plan groups repeated
tabs by the same source key as Saved Pages, preserving their positions.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .evidence import MAX_QUOTE_CHECKS, check_quotes, same_source_url
from .page_changes import QuoteItem, source_quotes
from .research import MAX_RESEARCH_NOTES
from .saved_pages import MAX_COPIES, PageHit, SavedPage, source_key
from .workspaces import normalize_workspaces


@dataclass(frozen=True, slots=True)
class QuoteTally:
    copy_id: int
    timestamp: str
    exact: int
    normalized: int
    ambiguous: int
    missing: int
    unchecked: int

    @property
    def summary(self) -> str:
        counts = (
            (self.exact, "exact"), (self.normalized, "normalized"),
            (self.ambiguous, "ambiguous"), (self.missing, "missing"), (self.unchecked, "unchecked"),
        )
        return " · ".join(f"{count} {label}" for count, label in counts if count)


@dataclass(frozen=True, slots=True)
class ReviewSource:
    title: str
    url: str
    tab_numbers: tuple[int, ...]
    versions: tuple[int, ...]
    notes: int
    quotes: tuple[QuoteItem, ...]

    @property
    def copy_id(self) -> int | None:
        return self.versions[0] if self.versions else None

    @property
    def checkable(self) -> bool:
        return bool(self.quotes and self.versions)

    @property
    def description(self) -> str:
        copies = len(self.versions)
        saved = f"{copies} version{'s' if copies != 1 else ''}" if copies else "No saved text"
        return (
            f"{saved}  ·  {self.notes} note{'s' if self.notes != 1 else ''}  ·  "
            f"{len(self.quotes)} quote{'s' if len(self.quotes) != 1 else ''}"
        )

    def check(self, copy: SavedPage) -> QuoteTally:
        """Count complete quotes against the planned revision, without retaining its body."""
        if self.copy_id != copy.id or not same_source_url(self.url, copy.page.url):
            raise ValueError("This copy does not match the workspace review.")
        pairs = [(quote, anchor) for _, quote, anchor in self.quotes[:MAX_QUOTE_CHECKS]]
        counts = Counter(result.status for result in check_quotes(copy.page.text, pairs))
        return QuoteTally(
            copy.id, copy.timestamp, counts["exact"], counts["normalized"], counts["ambiguous"],
            counts["missing"], len(self.quotes) - len(pairs) + counts["empty"],
        )


@dataclass(frozen=True, slots=True)
class WorkspaceReview:
    name: str
    sources: tuple[ReviewSource, ...]
    skipped_tabs: int

    @property
    def coverage(self) -> str:
        available = sum(bool(source.versions) for source in self.sources)
        details = f"{available} of {len(self.sources)} web sources saved"
        if self.skipped_tabs:
            details += f"  ·  {self.skipped_tabs} unsupported tab{'s' if self.skipped_tabs != 1 else ''}"
        return details

    def report(self, tallies: Mapping[int, QuoteTally]) -> str:
        """Keep a clipboard report small and omit bodies, quotes and unsupported URLs."""
        lines = [
            self.name, self.coverage,
            "Latest saved copies only. No live pages were requested.",
            "These checks describe text presence. Extraction limits can affect the results.",
        ]
        for source in self.sources:
            positions = ", ".join(map(str, source.tab_numbers))
            lines.extend(["", f"[{positions}] {source.title}", source.url, source.description])
            if source.checkable and source.copy_id is not None:
                tally = tallies.get(source.copy_id)
                if tally and tally.copy_id == source.copy_id:
                    lines.append(f"Copy #{tally.copy_id} saved {tally.timestamp}  ·  {tally.summary}")
                else:
                    lines.append("Quotes have not been checked.")
        return "\n".join(lines) + "\n"


def build_review(
    workspace: Mapping[str, Any], notes: Sequence[Mapping[str, Any]], copies: Sequence[PageHit],
) -> WorkspaceReview:
    """Plan a local review, counting a source only once even if several tabs share it."""
    valid = normalize_workspaces([dict(workspace)])
    if not valid:
        raise ValueError("Choose a workspace with saved tabs.")
    record = valid[0]
    tabs: dict[str, list[int]] = {}
    skipped = 0
    for number, tab in enumerate(record["tabs"], 1):
        try:
            key = source_key(tab["url"])
        except ValueError:
            skipped += 1
            continue
        tabs.setdefault(key, []).append(number)
    versions: dict[str, list[PageHit]] = defaultdict(list)
    for hit in copies[:MAX_COPIES]:
        key = source_key(hit.url)
        if key in tabs:
            versions[key].append(hit)
    grouped_notes: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for note in notes[-MAX_RESEARCH_NOTES:]:
        try:
            key = source_key(note.get("url", ""))
        except ValueError:
            continue
        if key in tabs:
            grouped_notes[key].append(note)
    sources = []
    for key, positions in tabs.items():
        first = record["tabs"][positions[0] - 1]
        url = first["url"]
        items = grouped_notes[key]
        ordered = sorted(versions[key], key=lambda hit: hit.position or hit.id, reverse=True)
        sources.append(ReviewSource(
            first["title"] or url, url, tuple(positions), tuple(hit.id for hit in ordered),
            len(items), tuple(source_quotes(items, url)),
        ))
    return WorkspaceReview(record["name"], tuple(sources), skipped)
