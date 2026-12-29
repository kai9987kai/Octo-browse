"""Authenticated notes and boards backup. Import is an additive, explicit merge."""

from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .boards import MAX_BOARDS, MAX_NAME, Board, ResearchBoards
from .protected_backup import OVERHEAD, RESEARCH_MAGIC, Check, seal, unlock
from .research import MAX_RESEARCH_NOTES, normalize_research_notes

SUFFIX = ".octoresearch"
MAX_BYTES = 256 * 1024 * 1024
MAX_LINE = 768 * 1024
_FORMAT = "OctoBrowse Research"
_ERROR = "The research backup is damaged or uses an unsupported format."
Note = dict[str, Any]


@dataclass(frozen=True, slots=True)
class ResearchLibrary:
    notes: tuple[Note, ...] = ()
    boards: ResearchBoards = ResearchBoards()

    @property
    def empty(self) -> bool:
        return not self.notes and self.boards == ResearchBoards()


def _line(data: object) -> bytes:
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            + "\n").encode("utf-8")


def _encode(library: ResearchLibrary, check: Check | None) -> bytes:
    if library.empty:
        raise ValueError("Create a board or save a note before making a research backup.")
    state = library.boards.to_dict()
    buffer = io.BytesIO()
    buffer.write(_line({
        "format": _FORMAT, "version": 1, "notes": len(library.notes),
        "boards": len(state["boards"]), "selected": state["selected"],
    }))
    for item in (*library.notes, *state["boards"]):
        if check:
            check()
        row = _line(item)
        if len(row) > MAX_LINE or buffer.tell() + len(row) > MAX_BYTES:
            raise ValueError("Research backup size limit exceeded.")
        buffer.write(row)
    return buffer.getvalue()


def _decode(data: bytes, check: Check | None) -> ResearchLibrary:
    """Parse one bounded record at a time. Reject any lossy normalization."""
    buffer = io.BytesIO(data)

    def take(limit: int = MAX_LINE) -> dict:
        if check:
            check()
        raw = buffer.readline(limit + 1)
        if len(raw) > limit or not raw.endswith(b"\n"):
            raise ValueError(_ERROR)
        try:
            record = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError) as exc:
            raise ValueError(_ERROR) from exc
        if not isinstance(record, dict):
            raise ValueError(_ERROR)
        return record

    header = take(1024)
    count, size, selected = (header.get(key) for key in ("notes", "boards", "selected"))
    if (header.get("format") != _FORMAT or header.get("version") != 1
            or type(count) is not int or not 0 <= count <= MAX_RESEARCH_NOTES
            or type(size) is not int or not 1 <= size <= MAX_BOARDS
            or type(selected) is not int or not 0 <= selected < size):
        raise ValueError(_ERROR)
    notes: list[Note] = []
    seen: set[str] = set()
    for _ in range(count):
        record = take()
        if not isinstance(record.get("id"), str) or record["id"] in seen:
            raise ValueError(_ERROR)
        normalized = normalize_research_notes([record], now=0)
        if not normalized or normalized[0]["id"] != record["id"]:
            raise ValueError(_ERROR)
        seen.add(record["id"])
        notes.append(normalized[0])
    boards = ResearchBoards.load({
        "version": 1, "selected": selected, "boards": [take() for _ in range(size)],
    }, notes)
    result = ResearchLibrary(tuple(notes), boards)
    # The canonical form also rejects extra fields, duplicate keys, booleans
    # masquerading as integers and dangling references. Nothing is truncated.
    if buffer.read(1) or result.empty or _encode(result, check) != data:
        raise ValueError(_ERROR)
    return result


def read_research(path: Path, password: str, check: Check | None = None) -> ResearchLibrary:
    limit = MAX_BYTES + OVERHEAD
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError("Choose a research backup up to 256 MiB.")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Research backup size limit exceeded.")
    payload = unlock(data, password, check, magic=RESEARCH_MAGIC)
    del data
    return _decode(payload, check)


def write_research(library: ResearchLibrary, path: Path, password: str, check: Check | None = None) -> int:
    """Verify every note, anchor and card from the ciphertext before replacing a file."""
    if path.suffix.lower() != SUFFIX or path.is_symlink():
        raise ValueError(f"Choose a regular file ending in {SUFFIX}.")
    encrypted = seal(_encode(library, check), password, check, magic=RESEARCH_MAGIC)
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".octoresearch-", delete=False)
    candidate = Path(temp.name)
    try:
        with temp:
            temp.write(encrypted)
            temp.flush()
            os.fsync(temp.fileno())
        del encrypted
        if read_research(candidate, password, check) != library:
            raise ValueError("The research backup failed its read-back check.")
        if check:
            check()
        os.replace(candidate, path)
    finally:
        candidate.unlink(missing_ok=True)
    return len(library.notes)


@dataclass(frozen=True, slots=True)
class Group:
    """A complete board or the notes that were never linked to any board."""
    name: str
    board: Board | None
    identifiers: tuple[str, ...]
    existing: bool


@dataclass(frozen=True, slots=True)
class ResearchPlan:
    local: ResearchLibrary
    incoming: ResearchLibrary
    groups: tuple[Group, ...]
    additions: tuple[Note, ...]
    conflicts: dict[str, Note]

    def merge(self, selected: set[int]) -> ResearchLibrary:
        """Only add missing items. A note on several boards is inserted once."""
        if not selected or not selected.issubset(range(len(self.groups))):
            raise ValueError("Select at least one group to restore.")
        choices = [g for i, g in enumerate(self.groups) if i in selected and not g.existing]
        ids = {key for g in choices for key in g.identifiers}
        notes = self.local.notes + tuple(note for note in self.additions if note["id"] in ids)
        if len(notes) > MAX_RESEARCH_NOTES:
            raise ValueError(f"Over the {MAX_RESEARCH_NOTES} note limit by {len(notes) - MAX_RESEARCH_NOTES}.")
        boards = self.local.boards
        added = tuple(g.board for g in choices if g.board is not None)
        if added and boards == ResearchBoards():
            # An untouched profile has a single, implicit empty board.
            active = self.groups[self.incoming.boards.selected].board
            boards = ResearchBoards(added, added.index(active) if active in added else 0)
        elif added:
            boards = ResearchBoards(boards.boards + added, boards.selected)
        if len(boards.boards) > MAX_BOARDS:
            raise ValueError(f"Over the {MAX_BOARDS} board limit by {len(boards.boards) - MAX_BOARDS}.")
        return ResearchLibrary(notes, boards)


def _resolve_board(board: Board, known: dict[str, Board], reserved: set[str]) -> tuple[Board, bool]:
    for n in range(1, MAX_BOARDS * 2 + 2):
        suffix = f" ({n})" if n > 1 else ""
        name = board.name[:MAX_NAME - len(suffix)].rstrip() + suffix
        key = name.casefold()
        if n > 1 and key in reserved:
            continue
        candidate = replace(board, name=name)
        if key not in known:
            known[key] = candidate
            return candidate, False
        if known[key].cards == board.cards:
            return known[key], True
    raise ValueError("Could not find a unique name for the restored board.")


def plan_research(local: ResearchLibrary, incoming: ResearchLibrary) -> ResearchPlan:
    """Plan once so preview, checkbox changes and commit use the same identities."""
    known = {note["id"]: note for note in local.notes}
    reserved = {note["id"] for note in incoming.notes}
    mapped: dict[str, str] = {}
    additions = []
    conflicts: dict[str, Note] = {}
    for note in incoming.notes:
        original = key = note["id"]
        if key in known and known[key] != note:
            # Keep both edits. Repeat restores find the same remapped note.
            digest = hashlib.sha256(_line(note)).hexdigest()[:32]
            for n in range(len(known) + len(reserved) + 1):
                key = f"import-{digest}-{n}"
                if key in reserved:
                    continue
                note = dict(note, id=key)
                if key not in known or known[key] == note:
                    break
            conflicts[key] = known[original]
        if key not in known:
            known[key] = note
            additions.append(note)
        mapped[original] = key
    # A default empty board carries no user data. Do not import it into a
    # customized collection when the backup contains only standalone notes.
    names = {b.name.casefold(): b for b in local.boards.boards} if local.boards != ResearchBoards() else {}
    reserved_names = {b.name.casefold() for b in incoming.boards.boards}
    groups = []
    linked: set[str] = set()
    for board in incoming.boards.boards:
        cards = tuple(replace(c, note_id=mapped[c.note_id]) for c in board.cards)
        if incoming.boards == ResearchBoards():
            target, existing = board, True
        else:
            target, existing = _resolve_board(replace(board, cards=cards), names, reserved_names)
        ids = tuple(c.note_id for c in cards)
        linked.update(ids)
        groups.append(Group(board.name, target, ids, existing))
    loose = tuple(key for key in mapped.values() if key not in linked)
    if loose:
        groups.append(Group("Notes outside boards", None, loose, not any(note["id"] in loose for note in additions)))
    return ResearchPlan(local, incoming, tuple(groups), tuple(additions), conflicts)
