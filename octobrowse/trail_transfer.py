"""Select, review and move a board using the two existing backup formats.

No new archive parser or password storage. A pair is staged and read back
before the containing directory becomes visible under its final name.
"""

from __future__ import annotations

import secrets
import tempfile
import time
from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path

from . import page_archive, protected_backup, research_archive
from .boards import Board, ResearchBoards, web_key
from .research_archive import ResearchLibrary, ResearchPlan, plan_research
from .saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, RestoreReceipt, SavedPage, SavedPages, source_key
from .trail_pack import Coverage, coverage
from .trails import Check, Trails, trace

NOTES = "Board.octoresearch"
PAGES = "Sources.octopagesx"


@dataclass(frozen=True, slots=True)
class Pair:
    library: ResearchLibrary
    pages: tuple[SavedPage, ...]


@dataclass(frozen=True, slots=True)
class Prepared:
    """Snapshot of a single board. No other board memberships are exported."""

    board: Board
    notes: tuple[dict, ...]
    scan: Trails

    def focus(self, ids: set[str]) -> Trails:
        """Reuse checks on card changes. Never expand the list of available sources."""
        subset = tuple(t for t in self.scan.tracks if t.item.note_id in ids)
        groups = {t.positions for t in subset}
        return replace(self.scan, tracks=subset, sources=tuple(g for g in self.scan.sources if g in groups))

    def select(self, ids: set[str], positions: set[int]) -> Pair:
        if not ids or not ids.issubset(n["id"] for n in self.notes):
            raise ValueError("Choose cards from the selected board.")
        if (not positions or any(type(i) is not int for i in positions)
                or not positions.issubset(self.focus(ids).related)):
            raise ValueError("Choose saved copies belonging to the selected cards.")
        cards = tuple(c for c in self.board.cards if c.note_id in ids)
        board = Board(self.board.name, cards)
        notes = tuple(deepcopy(n) for n in self.notes if n["id"] in ids)
        if len(cards) != len(ids) or len(notes) != len(ids):
            raise ValueError("The selected board no longer has all its notes.")
        library = ResearchLibrary(notes, ResearchBoards((board,)))
        pages = tuple(self.scan.pages[i] for i in sorted(positions))
        return Pair(library, pages)


def prepare(board: Board, library: ResearchLibrary, pages: tuple[SavedPage, ...],
            check: Check | None = None) -> Prepared:
    if board not in library.boards.boards:
        raise ValueError("Choose an existing research board.")
    ids = {c.note_id for c in board.cards}
    notes = tuple(deepcopy(n) for n in library.notes if n["id"] in ids)
    if len(ids) != len(notes) or len(ids) != len(board.cards) or ids != {n["id"] for n in notes}:
        raise ValueError("A card no longer has its note.")
    wanted = {web_key(n["url"]) for n in notes} - {""}
    related = tuple(p for p in pages if source_key(p.page.url) in wanted)
    return Prepared(board, notes, trace(board, notes, related, check=check))


def _validate(pair: Pair) -> None:
    lib = pair.library
    board = lib.boards.current
    ids = {c.note_id for c in board.cards}
    wanted = {web_key(n["url"]) for n in lib.notes} - {""}
    if (len(lib.boards.boards) != 1 or len(ids) != len(lib.notes)
            or ids != {n["id"] for n in lib.notes} or not pair.pages
            or any(source_key(p.page.url) not in wanted for p in pair.pages)):
        raise ValueError("A transfer needs one board and only related cards and sources.")


def _direct(path: Path) -> bool:
    try:
        return not path.is_symlink() and path.resolve(strict=True) == path
    except (OSError, RuntimeError):
        return False


def _folder(path: Path) -> Path:
    path = path.absolute()
    if not _direct(path) or not path.is_dir():
        raise ValueError("Choose a regular folder without redirects.")
    return path


def _publish_pair(stage: Path, target: Path, check: Check | None) -> None:
    """Keep the verified pair together if a Windows reader briefly prevents the rename."""
    # A reader of either encrypted file can deny a directory rename on Windows.
    # Only retry that final operation. Never recreate, merge or replace a destination.
    def identity():
        if (_folder(stage).parent.parent != _folder(target.parent)
                or {p.name for p in stage.iterdir()} != {NOTES, PAGES}):
            raise ValueError("The staged transfer changed.")
        paths = (stage, _file(stage / NOTES, (research_archive.SUFFIX,)),
                 _file(stage / PAGES, (protected_backup.SUFFIX,)))
        return tuple((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) for s in (p.stat() for p in paths))

    original = identity()
    delays = (.02, .04, .08, .16, .25)
    for attempt in range(len(delays) + 1):
        if attempt:
            time.sleep(delays[attempt - 1])
            if check:
                check()
            if identity() != original:
                raise ValueError("The staged transfer changed.")
        if target.exists() or target.is_symlink():
            raise FileExistsError("The transfer destination is already in use.")
        try:
            stage.rename(target)
            return
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == len(delays):
                raise


def write_pair(
    pair: Pair, parent: Path, password: str, check: Check | None = None,
) -> Path:
    """Only encrypted archives reach disk. Never overwrite another export."""
    _validate(pair)
    parent = _folder(parent)
    protected_backup.validate_password(password)
    target = parent / ("OctoBrowse Transfer " + secrets.token_hex(6))
    if target.exists() or target.is_symlink():
        raise FileExistsError("Choose a new transfer folder.")
    if check:
        check()
    with tempfile.TemporaryDirectory(prefix=".octoresearch-", dir=parent) as pending:
        stage = Path(pending) / "pair"
        stage.mkdir()
        # Restore into an isolated, non-indexed memory database. Avoid a
        # second pass through readability normalization on legacy captures.
        with SavedPages(enable_fts=False) as store:
            store.restore((), tuple(replace(p, id=0) for p in pair.pages))
            page_archive.write_backup(store, stage / PAGES, check=check, password=password)
        research_archive.write_research(pair.library, stage / NOTES, password, check)
        if check:
            check()
        _publish_pair(stage, target, check)
    return target


def _file(path: Path, suffixes: tuple[str, ...]) -> Path:
    path = path.absolute()
    if (path.suffix.lower() not in suffixes or not _direct(path) or not path.is_file()
            or path.stat().st_nlink != 1):
        raise ValueError("Select a regular, non-linked backup file of the expected type.")
    return path


def read_pair(
    notes: Path, pages: Path, password: str, page_password: str | None = None, check: Check | None = None,
) -> Pair:
    """Read the two explicitly selected files. Never execute instructions in either one."""
    research = _file(notes, (research_archive.SUFFIX,))
    archive = _file(pages, (protected_backup.SUFFIX, page_archive.SUFFIX))
    if check:
        check()
    library = research_archive.read_research(research, password, check)
    if not any(b.cards for b in library.boards.boards):
        raise ValueError("No board has cards. Use Research Backup to import standalone notes.")
    secret = None if archive.suffix.lower() == page_archive.SUFFIX else (
        password if page_password is None else page_password
    )
    copies = page_archive.read_backup(archive, password=secret, check=check)
    return Pair(library, copies)


@dataclass(frozen=True, slots=True)
class Preview:
    research: ResearchPlan
    after: ResearchLibrary
    before: tuple[SavedPage, ...]
    ordered: tuple[SavedPage, ...]
    local_coverage: Coverage
    merged_coverage: Coverage
    incomplete: bool

    @property
    def additions(self) -> int:
        return len(self.ordered) - len(self.before)

    @property
    def new_notes(self) -> int:
        return len(self.after.notes) - len(self.research.local.notes)

    @property
    def identical(self) -> bool:
        return not self.additions and self.after == self.research.local

    def restore_pages(self, store: SavedPages) -> RestoreReceipt:
        if not self.additions and store.snapshot() != self.before:
            raise ValueError("Saved Pages changed. Preview again.")
        return store.restore(self.before, self.ordered)


def preview(local: ResearchLibrary, copies: tuple[SavedPage, ...], pair: Pair, check: Check | None = None) -> Preview:
    """Keep current local copies, stable IDs, alternative edits and note order."""
    _validate(pair)
    if check:
        check()
    research = plan_research(local, pair.library)
    after = research.merge({0})
    archive = page_archive.plan_restore(copies, pair.pages)
    ordered = archive.order({source.key for source in archive.sources}, keep_current=True)
    if len(ordered) > MAX_COPIES or sum(len(p.page.text) for p in ordered) > MAX_TOTAL_CHARS:
        raise ValueError("Saved Pages would be full. Choose fewer versions.")
    lib = pair.library
    before_scan = trace(lib.boards.current, lib.notes, copies, check=check)
    merged = trace(lib.boards.current, lib.notes, ordered, check=check)
    return Preview(research, after, copies, ordered, coverage(before_scan, before_scan.related),
                   coverage(merged, merged.related), before_scan.partial or merged.partial)
