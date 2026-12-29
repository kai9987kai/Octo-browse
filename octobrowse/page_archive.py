"""Portable Saved Pages backups and a non-destructive, reviewable merge.

The payload is UTF-8 JSON Lines. It contains a header, one complete copy per
line (oldest first) and the SHA-256 of those bytes including newlines. No
paths, SQL, plugins, settings, index data, cookies or local row IDs are read.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
from collections import defaultdict, deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import BinaryIO

from . import protected_backup
from .readability import ReadablePage
from .saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, SavedPage, SavedPages, source_key, validate_stored_page

FORMAT = "OctoBrowse Saved Pages"
VERSION = 1
SUFFIX = ".octopages"
MAX_LINE = 768 * 1024
MAX_BYTES = 64 * 1024 * 1024
_FIELDS = ("title", "url", "byline", "site_name", "language", "method", "text")
Check = Callable[[], None]


def _line(data: dict) -> bytes:
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")


def _unique(pairs: list[tuple[str, object]]) -> dict:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("The backup contains a repeated field.")
    return data


def _object(raw: bytes, fields: set[str]) -> dict:
    if not raw.endswith(b"\n") or len(raw) > MAX_LINE:
        raise ValueError("Missing, incomplete or oversized backup record.")
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError("A backup record is not valid UTF-8 JSON.") from exc
    if not isinstance(record, dict) or set(record) != fields:
        raise ValueError("Unexpected fields in the backup.")
    return record


def _read_copy(raw: bytes) -> SavedPage:
    values = _object(raw, {"saved_at", *_FIELDS})
    when = values.pop("saved_at")
    if type(when) not in (int, float) or not 0 <= when < 253402300800:
        raise ValueError("Invalid backup capture date.")
    if not all(isinstance(value, str) for value in values.values()):
        raise ValueError("The backup contains a non-text page field.")
    page = ReadablePage(**values)
    validate_stored_page(page)
    return SavedPage(0, float(when), page)


@contextmanager
def _payload(path: Path, password: str | None, check: Check | None) -> Iterator[BinaryIO]:
    limit = MAX_BYTES + (protected_backup.OVERHEAD if password is not None else 0)
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError("Choose a regular Saved Pages backup up to 64 MiB.")
    with path.open("rb") as stream:
        if password is None:
            if path.suffix.lower() == protected_backup.SUFFIX or stream.peek(16).startswith(protected_backup.MAGIC):
                raise ValueError("This backup requires a password.")
            yield stream
            return
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Backup exceeds the size limit.")
    # No plaintext on disk, and no parsing before authentication.
    with io.BytesIO(protected_backup.unlock(data, password, check)) as clear:
        del data
        yield clear


def read_backup(
    path: Path, *, check: Check | None = None, password: str | None = None
) -> tuple[SavedPage, ...]:
    """Decode a bounded, plain-data file. Never treat a backup as a database."""
    digest = hashlib.sha256()
    with _payload(path, password, check) as stream:
        raw = stream.readline(4097)
        header = _object(raw, {"format", "version", "copies", "characters"})
        if header["format"] != FORMAT or type(header["version"]) is not int or header["version"] != VERSION:
            raise ValueError("Unsupported Saved Pages backup format or version.")
        count, size = header["copies"], header["characters"]
        if type(count) is not int or not 1 <= count <= MAX_COPIES:
            raise ValueError("Invalid number of copies in the backup.")
        if type(size) is not int or not count <= size <= MAX_TOTAL_CHARS:
            raise ValueError("Invalid character count in the backup.")
        digest.update(raw)
        copies = []
        characters = 0
        for _ in range(count):
            if check:
                check()
            raw = stream.readline(MAX_LINE + 1)
            if stream.tell() > MAX_BYTES:
                raise ValueError("Backup exceeds the size limit.")
            digest.update(raw)
            item = _read_copy(raw)
            characters += len(item.page.text)
            if characters > size:
                raise ValueError("Backup text exceeds the declared character count.")
            copies.append(item)
        footer = _object(stream.readline(4097), {"sha256"})
        if characters != size or stream.read(1) or footer["sha256"] != digest.hexdigest():
            raise ValueError("The backup is incomplete, modified or damaged. Nothing was restored.")
    return tuple(copies)


def _records(copies: tuple[SavedPage, ...], check: Check | None) -> Iterator[bytes]:
    size = sum(len(item.page.text) for item in copies)
    digest = hashlib.sha256()
    header = _line({"format": FORMAT, "version": VERSION, "copies": len(copies), "characters": size})
    digest.update(header)
    yield header
    for item in copies:
        if check:
            check()
        raw = _line({"saved_at": item.saved_at, **{key: getattr(item.page, key) for key in _FIELDS}})
        digest.update(raw)
        yield raw
    yield _line({"sha256": digest.hexdigest()})


def write_backup(
    store: SavedPages, path: Path, *, check: Check | None = None, password: str | None = None
) -> int:
    """Verify a temporary sibling before replacing the user-selected file."""
    suffix = SUFFIX if password is None else protected_backup.SUFFIX
    if path.suffix.lower() != suffix or path.is_symlink():
        raise ValueError(f"Choose a regular file ending in {suffix}.")
    if path.exists() and store.path != ":memory:" and path.samefile(store.path):
        raise ValueError("Choose a file outside the live Saved Pages database.")
    copies = store.snapshot()
    if not copies:
        raise ValueError("There are no saved pages to back up.")
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".octopages-", delete=False)
    candidate = Path(temp.name)
    try:
        with temp:
            records = _records(copies, check)
            if password is None:
                temp.writelines(records)
            else:
                temp.write(protected_backup.seal(b"".join(records), password, check))
            temp.flush()
            os.fsync(temp.fileno())
        verified = read_backup(candidate, check=check, password=password)
        if verified != tuple(replace(copy, id=0) for copy in copies):
            raise ValueError("The backup failed its read-back check.")
        if check:
            check()
        os.replace(candidate, path)
    finally:
        candidate.unlink(missing_ok=True)
    return len(copies)


@dataclass(frozen=True, slots=True)
class SourcePlan:
    key: str
    versions: tuple[SavedPage, ...]
    current: SavedPage | None

    @property
    def missing(self) -> int:
        return sum(1 for item in self.versions if not item.id)

    @property
    def characters(self) -> int:
        return sum(len(item.page.text) for item in self.versions if not item.id)


@dataclass(frozen=True, slots=True)
class RestorePlan:
    local: tuple[SavedPage, ...]
    incoming: tuple[SavedPage, ...]
    sources: tuple[SourcePlan, ...]

    def order(self, selected: set[str], *, keep_current: bool = True) -> tuple[SavedPage, ...]:
        """Interleave missing versions before their next known match.

        A local clock may have moved backwards. Match complete records, never
        timestamps alone. Both local order and the relative order of incoming
        additions for each source survive. By default an existing source's
        current copy stays last even for additions after the last match.
        """
        indexes = {item.id: i for i, item in enumerate(self.local)}
        anchors = {
            source.key: indexes[source.current.id] for source in self.sources if keep_current and source.current
        }
        before: dict[int, list[SavedPage]] = defaultdict(list)
        for item in reversed(self.incoming):
            key = source_key(item.page.url)
            if key not in selected:
                continue
            position = anchors.get(key, len(self.local))
            if item.id:
                anchors[key] = min(position, indexes[item.id])
            else:
                before[position].append(item)
        ordered: list[SavedPage] = []
        for i, item in enumerate(self.local):
            ordered.extend(reversed(before[i]))
            ordered.append(item)
        ordered.extend(reversed(before[len(self.local)]))
        return tuple(ordered)


def plan_restore(local: tuple[SavedPage, ...], copies: tuple[SavedPage, ...]) -> RestorePlan:
    """Identify identical captures one-to-one. Reverted pages keep their history."""
    known: dict[tuple[float, ReadablePage], deque[int]] = defaultdict(deque)
    current: dict[str, SavedPage] = {}
    for item in local:
        known[item.saved_at, item.page].append(item.id)
        current[source_key(item.page.url)] = item
    grouped: dict[str, list[SavedPage]] = defaultdict(list)
    incoming = []
    for item in copies:
        ids = known[item.saved_at, item.page]
        matched = replace(item, id=ids.popleft() if ids else 0)
        incoming.append(matched)
        grouped[source_key(item.page.url)].append(matched)
    sources = tuple(SourcePlan(key, tuple(items), current.get(key)) for key, items in grouped.items())
    return RestorePlan(local, tuple(incoming), sources)
