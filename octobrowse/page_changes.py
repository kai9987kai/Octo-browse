"""Align bounded reading passages and compare revisions and quotes from the same source."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from .evidence import MAX_QUOTE_CHECKS, check_quotes, same_source_url
from .quote_anchor import QuoteAnchor
from .readability import MAX_READABLE_CHARS, ReadablePage

QuoteItem = tuple[str, str, QuoteAnchor | None]
MAX_DIFF_BLOCKS = 800
MAX_INLINE_TOKENS = 220
Spans = tuple[tuple[str, bool], ...]
_TOKENS = re.compile(r"\w+|\s+|[^\w\s]")


def source_quotes(
    notes: Iterable[Mapping[str, Any]], url: str, note_id: str | None = None,
) -> list[QuoteItem]:
    """Keep the same source and anchor rules for live and offline reports."""
    items: list[QuoteItem] = []
    for note in notes:
        if note_id is not None and str(note.get("id")) != note_id:
            continue
        if not same_source_url(str(note.get("url", "")), url):
            continue
        title = str(note.get("title") or "Research note")
        anchors = [
            anchor for value in note.get("anchors", [])
            if (anchor := QuoteAnchor.from_dict(value)) is not None
        ]
        quote = str(note.get("quote", ""))
        if quote:
            folded = " ".join(quote.split())
            anchor = next((item for item in anchors if " ".join(item.exact.split()) == folded), None)
            items.append((title, quote, anchor))
        else:
            items.extend((title, anchor.exact, anchor) for anchor in anchors)
    return items


@dataclass(frozen=True, slots=True)
class Change:
    """One aligned range. Empty sides represent insertions and deletions."""

    label: str
    before: str
    after: str

    def highlights(self) -> tuple[Spans, Spans]:
        """Preserve both texts verbatim. Limit fine-grained comparison to short replacements."""
        plain = (((self.before, False),), ((self.after, False),))
        if not self.before or not self.after or max(len(self.before), len(self.after)) > 3000:
            return plain
        left, right = _TOKENS.findall(self.before), _TOKENS.findall(self.after)
        if max(len(left), len(right)) > MAX_INLINE_TOKENS:
            return plain
        matcher = SequenceMatcher(None, left, right, autojunk=False)
        if matcher.ratio() < 0.5:
            return plain
        before, after = [], []
        for tag, a, b, c, d in matcher.get_opcodes():
            if a != b:
                before.append(("".join(left[a:b]), tag != "equal"))
            if c != d:
                after.append(("".join(right[c:d]), tag != "equal"))
        return tuple(before), tuple(after)


def _blocks(text: str, group: int) -> list[str]:
    paragraphs = text.split("\n\n")
    return ["\n\n".join(paragraphs[i:i + group]) for i in range(0, len(paragraphs), group)]


def _alignment(first: str, second: str) -> tuple[int, list[str], list[str], Sequence[tuple[str, int, int, int, int]]]:
    # Limit the number of blocks even on a page of one-word paragraphs.
    group = 1 + max(first.count("\n\n"), second.count("\n\n")) // MAX_DIFF_BLOCKS
    left, right = _blocks(first, group), _blocks(second, group)
    if first == second:
        return group, left, right, [("equal", 0, len(left), 0, len(right))]
    return group, left, right, SequenceMatcher(None, left, right, autojunk=False).get_opcodes()


@dataclass(frozen=True, slots=True)
class AlignedSection:
    """A single pair of ranges in visual pane order. No temporal claim is implied."""

    left_label: str
    right_label: str
    left: str
    right: str

    @property
    def shared(self) -> bool:
        return self.left == self.right

    def highlights(self) -> tuple[Spans, Spans]:
        if self.shared:
            return ((self.left, False),), ((self.right, False),)
        return Change("", self.left, self.right).highlights()

    def find_phrases(self) -> tuple[str, str]:
        """Use short literal phrases for WebEngine, which finds the first occurrence."""
        def lead(text: str) -> str:
            first = " ".join(text.split("\n\n", 1)[0].split())
            if len(first) <= 140:
                return first
            return first[:140].rsplit(" ", 1)[0]

        return lead(self.left), lead(self.right)


def align_panes(left: ReadablePage, right: ReadablePage) -> tuple[AlignedSection, ...]:
    """Align two independent articles, preserving shared text and unmatched ranges.

    Literal matching gives stable landmarks, even if one article includes extra
    paragraphs. Pair equal-sized replacements by position, otherwise leave the
    whole range together. This never treats two URLs as revisions or checks notes.
    """
    if max(len(left.text), len(right.text)) > MAX_READABLE_CHARS:
        raise ValueError("Page text exceeds the readable extraction limit.")
    if not left.text or not right.text:
        raise ValueError("Both panes need readable text.")
    group, first, second, codes = _alignment(left.text, right.text)
    # Semantic extraction often returns the same H1 as metadata and as
    # the first full paragraph. Count the heading only once when both do.
    repeated = first[0] == left.title and second[0] == right.title
    sections = [
        AlignedSection(name if a else "", name if b else "", a, b)
        for name, a, b in (("Title", left.title, right.title), ("Byline", left.byline, right.byline))
        if (a or b) and not (repeated and name == "Title")
    ]

    def label(index: int, text: str) -> str:
        if not text:
            return ""
        if repeated and index == 0 and "\n\n" not in text:
            return "Title and paragraph 1"
        start = index * group + 1
        end = start + text.count("\n\n")
        return f"Paragraph {start}" if start == end else f"Paragraphs {start}–{end}"

    for _, a, b, c, d in codes:
        if b - a == d - c:
            for i in range(b - a):
                x, y = first[a + i], second[c + i]
                sections.append(AlignedSection(label(a + i, x), label(c + i, y), x, y))
        else:
            x, y = "\n\n".join(first[a:b]), "\n\n".join(second[c:d])
            sections.append(AlignedSection(label(a, x), label(c, y), x, y))
    return tuple(sections)


def compare_pages(older: ReadablePage, newer: ReadablePage) -> tuple[Change, ...]:
    """Report every changed range, without a quadratic character-level diff."""
    if not same_source_url(older.url, newer.url):
        raise ValueError("Choose two versions of the same source.")
    if max(len(older.text), len(newer.text)) > MAX_READABLE_CHARS:
        raise ValueError("Page text exceeds the readable extraction limit.")
    changes = [
        Change(label, old, new)
        for label, old, new in (("Title", older.title, newer.title), ("Byline", older.byline, newer.byline))
        if old != new
    ]
    if older.text != newer.text:
        group, left, right, codes = _alignment(older.text, newer.text)
        for tag, a, b, c, d in codes:
            if tag == "equal":
                continue
            if group == 1 and b - a == d - c:
                changes.extend(
                    Change(f"Paragraph {c + i + 1}", left[a + i], right[c + i])
                    for i in range(b - a) if left[a + i] != right[c + i]
                )
                continue
            before, after = "\n\n".join(left[a:b]), "\n\n".join(right[c:d])
            first = (a if tag == "delete" else c) * group + 1
            last = first + (before if tag == "delete" else after).count("\n\n")
            label = f"paragraph {first}" if first == last else f"paragraphs {first}–{last}"
            changes.append(Change("Former " + label if tag == "delete" else label.capitalize(), before, after))
    return tuple(changes)


def quote_changes(older: ReadablePage, newer: ReadablePage, items: list[QuoteItem]) -> str:
    """Describe changed presence, without inferring why a passage changed."""
    if not same_source_url(older.url, newer.url):
        raise ValueError("Choose two versions of the same source.")
    checks = [(quote, anchor) for _, quote, anchor in items[:MAX_QUOTE_CHECKS]]
    if not checks:
        return ""
    old_results = check_quotes(older.text, checks)
    new_results = check_quotes(newer.text, checks)
    rows = []
    for (title, quote, _), old, new in zip(items[:MAX_QUOTE_CHECKS], old_results, new_results, strict=True):
        if old.status != new.status:
            preview = " ".join(quote.split())
            if len(preview) > 160:
                preview = preview[:159] + "…"
            rows.append(f"{old.status.upper()} → {new.status.upper()}   {title}\n“{preview}”")
    scope = f"{len(checks)} saved quotes checked" if len(checks) != 1 else "1 saved quote checked"
    if len(items) > MAX_QUOTE_CHECKS:
        scope = f"First {MAX_QUOTE_CHECKS} of {len(items)} saved quotes checked"
    return "\n\n".join([f"{scope} · {len(rows)} changed status", *rows])
