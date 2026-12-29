"""Opt-in numeric state. No profile migration, browser database or persistent receipt log."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from .budget import MAX_STATE
from .feedback import MAX_SCOPE, Cue, Preferences, Record, Reward, Vote

NAME = "cortex-preferences-v1.json"
VERSION = 1
MAX_SCOPES = 5
_LOCK = threading.RLock()


class StorageError(ValueError):
    """Stop persistence without replacing unrecognized, stale or damaged user data."""


def workspace_key(identifier: str) -> int:
    """Only the chosen local workspace ID participates. Names and tabs never enter storage."""
    if not isinstance(identifier, str) or not 0 < len(identifier) <= 256:
        raise StorageError("Invalid workspace identifier.")
    value = hashlib.sha256(b"cortex-v1\0" + identifier.encode("utf-8", "strict")).digest()
    return (int.from_bytes(value[:8], "big") & MAX_SCOPE) or 1


def _numbers(state: Preferences) -> list[list[int]]:
    return [[r.simple, r.adaptive, r.slow, r.votes] for r in state.counters]


@dataclass(frozen=True, slots=True)
class Ledger:
    """Zero is the profile-wide scope. Other keys belong to explicitly chosen workspaces."""

    entries: tuple[tuple[int, Preferences], ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.entries, tuple) or len(self.entries) > MAX_SCOPES:
            raise StorageError("Choose one of the existing scopes or reset a scope first.")
        last = -1
        for key, value in self.entries:
            if (type(key) is not int or not last < key <= MAX_SCOPE or not isinstance(value, Preferences)
                    or not value.count):
                raise StorageError("Invalid preference scope.")
            last = key

    def state(self, scope: int) -> Preferences:
        return dict(self.entries).get(scope, Preferences())

    def update(self, scope: int, reward: Reward) -> Ledger:
        if reward.vote == Vote.DISMISS:
            return self
        records = dict(self.entries)
        records[scope] = self.state(scope).update(reward.key, reward.vote, reward.lag)
        return Ledger(tuple(sorted(records.items())))

    def without(self, scope: int) -> Ledger:
        return Ledger(tuple(item for item in self.entries if item[0] != scope))

    def encode(self) -> bytes:
        obj = {"v": VERSION, "groups": [[key, _numbers(value)] for key, value in self.entries]}
        data = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode("ascii")
        if len(data) > MAX_STATE:
            raise StorageError("Preference size limit reached.")
        return data

    @classmethod
    def decode(cls, data: bytes) -> Ledger:
        if not data or len(data) > MAX_STATE:
            raise StorageError("Invalid preference size.")
        try:
            obj = json.loads(data.decode("ascii"))
            if set(obj) != {"v", "groups"} or obj["v"] != VERSION or len(obj["groups"]) > MAX_SCOPES:
                raise ValueError
            entries = []
            for key, values in obj["groups"]:
                if not isinstance(values, list) or len(values) != len(Cue):
                    raise ValueError
                if not all(isinstance(vector, list) and len(vector) == 4 for vector in values):
                    raise ValueError
                entries.append((key, Preferences(tuple(Record(*v) for v in values))))
            ledger = cls(tuple(entries))
            if data != ledger.encode():
                raise ValueError  # noncanonical, including repeated keys, booleans and truncated data
            return ledger
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            raise StorageError("Unrecognized or damaged preferences. The original file was left untouched.") from None


def _directory(directory: Path) -> Path:
    path = directory.absolute()
    if not path.is_dir() or path.resolve(strict=True) != path:
        raise StorageError("A local, non-redirected folder is required.")
    return path


def _safe_file(path: Path) -> bool:
    if path.is_symlink() or path.resolve() != path:
        raise StorageError("Refusing a redirected preference file.")
    if not path.exists():
        return False
    if not path.is_file() or path.stat().st_nlink != 1:
        raise StorageError("Refusing an unexpected preference file.")
    return True


class Store:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    @property
    def path(self) -> Path:
        return _directory(self.directory) / NAME

    def read(self) -> Ledger:
        path = self.path
        if not _safe_file(path):
            return Ledger()
        with path.open("rb") as stream:
            data = stream.read(MAX_STATE + 1)
        return Ledger.decode(data)

    @contextmanager
    def _writer(self) -> Iterator[Path]:
        """A window may write only when no other writer holds this profile's short lease."""
        with _LOCK:
            path = self.path
            lock = path.with_suffix(".lock")
            try:
                lease = lock.open("xb")
            except FileExistsError:
                raise StorageError("Another write is in progress. Reopen preferences to try again.") from None
            try:
                lease.close()
                _safe_file(path)
                yield path
            finally:
                lock.unlink(missing_ok=True)

    def replace(self, expected: Ledger, updated: Ledger) -> None:
        if expected == updated:
            return
        data = updated.encode()
        with self._writer() as path:
            if self.read() != expected:
                raise StorageError("Preferences changed in another window. Reopen learning before voting.")
            if not updated.entries:
                path.unlink(missing_ok=True)
                return
            temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".cortex-", delete=False)
            candidate = Path(temp.name)
            try:
                with temp:
                    temp.write(data)
                    temp.flush()
                    os.fsync(temp.fileno())
                os.replace(candidate, path)
            finally:
                candidate.unlink(missing_ok=True)

    def reset(self) -> None:
        """Explicitly delete just the named sidecar, including a corrupt v1 file."""
        if not _safe_file(self.path):
            return
        with self._writer() as path:
            path.unlink(missing_ok=True)


def diagnostics(state: Preferences) -> bytes:
    """Only aggregate numeric counts, without identifiers, text, timings or preference directions."""
    return json.dumps({"v": VERSION, "votes": state.count, "used_buckets": sum(r.votes > 0 for r in state.counters),
                       "different_buckets": sum(r.simple != r.adaptive for r in state.counters),
                       "max_magnitude": max(max(abs(r.simple), abs(r.adaptive)) for r in state.counters)},
                      separators=(",", ":")).encode("ascii")


def export_diagnostics(state: Preferences, directory: Path) -> Path:
    name = f"OctoBrowse-Cortex-diagnostics-{secrets.token_hex(5)}.json"
    destination = _directory(directory) / name
    with destination.open("xb") as stream:
        stream.write(diagnostics(state))
    return destination
