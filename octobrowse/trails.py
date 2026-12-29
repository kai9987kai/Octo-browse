"""Quote histories over an explicitly chosen board. Pure, bounded and offline.

A bit always denotes a position in the original Saved Pages snapshot, never a
timestamp or a database ID. This also works on backup copies before insertion.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .board_review import Citation, citations
from .boards import Board, Note, web_key
from .evidence import QuoteCheck, QuoteMatcher
from .quote_anchor import QuoteAnchor
from .research import MAX_NOTE_ANCHORS, MAX_RESEARCH_NOTES
from .saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, SavedPage, SavedPages, source_key

MAX_WORK = 192_000_000
MAX_CHECKS = 100_000
Check = Callable[[], None]
Progress = Callable[[int, int], None]
LABELS = {
    "exact": "Exact", "normalized": "Spacing changed", "ambiguous": "Repeated",
    "missing": "Not found", "unchecked": "Unchecked", "unquoted": "No quotation",
}
CATEGORIES = {
    "current": "In latest copy", "returned": "Returned", "earlier": "Earlier match",
    "repeated": "Repeated", "absent": "Not found", "unsaved": "No saved copy",
    "unquoted": "No quotation", "local": "No web source", "partial": "Partial scan",
}


@dataclass(frozen=True, slots=True)
class Track:
    item: Citation
    positions: tuple[int, ...]
    checked: int
    exact: int
    spacing: int
    repeated: int

    @property
    def matches(self) -> int:
        return self.exact | self.spacing

    @property
    def strongest(self) -> int:
        """Never substitute a spacing-only match when a verbatim match exists."""
        return self.exact or self.spacing

    @property
    def partial(self) -> bool:
        return bool(self.item.quote) and self.checked.bit_count() < len(self.positions)

    def status(self, index: int) -> str:
        if index not in self.positions:
            raise ValueError("Choose a saved version of this source.")
        if not self.item.quote:
            return "unquoted"
        bit = 1 << index
        if not self.checked & bit:
            return "unchecked"
        if self.exact & bit:
            return "exact"
        if self.spacing & bit:
            return "normalized"
        return "ambiguous" if self.repeated & bit else "missing"

    @property
    def category(self) -> str:
        if not self.item.url:
            return "local"
        if not self.item.quote:
            return "unquoted"
        if not self.positions:
            return "unsaved"
        if self.partial:
            return "partial"
        matches = self.matches
        if not matches:
            return "repeated" if self.repeated else "absent"
        if not (matches & (1 << self.positions[-1])):
            return "earlier"
        # A repetition marks uncertainty, not a disappearance.
        first = (matches & -matches).bit_length() - 1
        lost = self.checked & ~(matches | self.repeated)
        return "returned" if lost >> first else "current"


@dataclass(frozen=True, slots=True)
class Trails:
    tracks: tuple[Track, ...]
    pages: tuple[SavedPage, ...]
    sources: tuple[tuple[int, ...], ...]
    checks: int
    prepared: int
    work: int

    @property
    def partial(self) -> bool:
        return any(t.partial for t in self.tracks)

    @property
    def related(self) -> tuple[int, ...]:
        return tuple(sorted(i for group in self.sources for i in group))

    @property
    def latest(self) -> tuple[int, ...]:
        return tuple(sorted(group[-1] for group in self.sources))

    def match_counts(self) -> tuple[int, ...]:
        """Count only positive cells, bounded by the performed checks."""
        counts = [0] * len(self.pages)
        for track in self.tracks:
            bits = track.matches
            while bits:
                bit = bits & -bits
                counts[bit.bit_length() - 1] += 1
                bits ^= bit
        return tuple(counts)

    def detail(self, row: int, index: int) -> QuoteCheck:
        """Read the exact offsets on demand instead of retaining thousands of snippets."""
        if not 0 <= row < len(self.tracks):
            raise ValueError("Unknown quotation.")
        track = self.tracks[row]
        state = track.status(index)
        if state in ("unchecked", "unquoted"):
            return QuoteCheck(state, message=LABELS[state])
        item = track.item
        page = self.pages[index].page
        if web_key(item.url) != source_key(page.url):
            raise ValueError("The selected version belongs to a different source.")
        result = QuoteMatcher(page.text).check(item.quote, item.anchor)
        if result.status != state:
            raise ValueError("The saved copy changed. Scan again.")
        return result


@dataclass(slots=True)
class _Marks:
    checked: int = 0
    exact: int = 0
    spacing: int = 0
    repeated: int = 0

    def mark(self, bit: int, status: str) -> None:
        self.checked |= bit
        if status == "exact":
            self.exact |= bit
        elif status == "normalized":
            self.spacing |= bit
        elif status == "ambiguous":
            self.repeated |= bit
        elif status != "missing":
            raise ValueError("Invalid quotation for this review.")


def related_pages(
    store: SavedPages, board: Board, notes: Iterable[Note], check: Check | None = None,
) -> tuple[SavedPage, ...]:
    """Read bodies for this board only. Never wake a tab or follow a URL."""
    wanted = {web_key(note["url"]) for _, note in board.entries(notes)} - {""}
    if not wanted:
        return ()
    store.usage()  # open an existing connection before recording the change token
    token = store.revision_token()
    copies = []
    size = 0
    for hit in reversed(store.version_catalog()):
        if check:
            check()
        if web_key(hit.url) not in wanted:
            continue
        saved = store.get(hit.id)
        if (not saved or saved.id != hit.id or saved.saved_at != hit.saved_at
                or saved.page.url != hit.url or saved.page.title != hit.title):
            raise ValueError("A saved version changed. Scan again.")
        size += len(saved.page.text)
        if size > MAX_TOTAL_CHARS:
            raise ValueError("The selected sources exceed the Saved Pages limits.")
        copies.append(saved)
    if store.revision_token() != token:
        raise ValueError("Saved Pages changed. Scan again.")
    return tuple(copies)


def trace(
    board: Board, notes: Iterable[Note], pages: tuple[SavedPage, ...], *,
    check: Check | None = None, progress: Progress | None = None,
    work_limit: int = MAX_WORK, check_limit: int = MAX_CHECKS,
) -> Trails:
    """Scan each related page once, newest round first, sharing repeated checks.

    Each check spends the size of its text and quote. Unknown cells stay
    explicitly unobserved when either budget runs out. No guess can mark a hit.
    """
    if not (0 <= work_limit <= MAX_WORK and 0 <= check_limit <= MAX_CHECKS):
        raise ValueError("Invalid scan budget.")
    if (len(board.cards) > MAX_RESEARCH_NOTES or len(pages) > MAX_COPIES
            or sum(len(p.page.text) for p in pages) > MAX_TOTAL_CHARS):
        raise ValueError("Use a bounded board and Saved Pages snapshot.")
    if check:
        check()
    items = citations(board, notes)
    if len(items) > MAX_RESEARCH_NOTES * MAX_NOTE_ANCHORS:
        raise ValueError("Too many quotations for one board.")
    # Preserve unquoted web sources so a user may still choose a reference copy.
    by_key: dict[str, dict[tuple[str, QuoteAnchor | None], _Marks]] = defaultdict(dict)
    rows: list[tuple[Citation, str, _Marks]] = []
    for item in items:
        key = web_key(item.url)
        pairs = by_key[key]
        marks = _Marks()
        if key and item.quote.strip():
            marks = pairs.setdefault((item.quote, item.anchor), marks)
        rows.append((item, key, marks))
    groups: dict[str, list[int]] = defaultdict(list)
    for index, saved in enumerate(pages):
        key = source_key(saved.page.url)
        if key in by_key:
            groups[key].append(index)
    positions = {k: tuple(indices) for k, indices in groups.items()}
    order = sorted((depth, i, k) for k, indices in groups.items() if by_key[k]
                   for depth, i in enumerate(reversed(indices)))
    checks = prepared = work = 0
    for completed, (_, index, key) in enumerate(order, 1):
        if check:
            check()
        text = pages[index].page.text
        matcher = None
        for (quote, anchor), marks in by_key[key].items():
            cost = len(text) + len(quote)
            if checks >= check_limit or work + cost > work_limit:
                break
            if check:
                check()
            if matcher is None:
                matcher = QuoteMatcher(text)
                prepared += 1
            result = matcher.check(quote, anchor)
            marks.mark(1 << index, result.status)
            work += cost
            checks += 1
        if progress:
            progress(completed, len(order))
    tracks = tuple(Track(item, positions.get(key, ()), m.checked, m.exact, m.spacing, m.repeated)
                   for item, key, m in rows)
    return Trails(tracks, pages, tuple(positions.values()), checks, prepared, work)
