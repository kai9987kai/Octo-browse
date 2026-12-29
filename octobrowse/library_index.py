"""Pure-Python SQLite index for OctoBrowse's unified library search."""

from __future__ import annotations

import os
import re
import sqlite3
import unicodedata
from bisect import insort
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .research import MAX_NOTE_CONTENT_CHARS


MAX_LIBRARY_RECORDS = 5_000
MAX_KIND_CHARS = 32
MAX_TITLE_CHARS = 500
MAX_URL_CHARS = 4_096
# A full quote and body plus the single space that separates them.
MAX_INDEXED_TEXT_CHARS = MAX_NOTE_CONTENT_CHARS + 1
MAX_SOURCE_ID_CHARS = 256
MAX_QUERY_CHARS = 256
MAX_QUERY_TERMS = 16
MAX_QUERY_TERM_CHARS = 64
MAX_SEARCH_RESULTS = 100
MAX_RESULT_SNIPPET_CHARS = 240

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_COMBINING = re.compile(r"[\u0300-\u036f]")
# Preserve the original strings for display. Only the search form folds Latin
# accents. Decomposed accents have the same treatment as precomposed letters.
_FOLD_MAP = {
    code: base
    for start, end in ((0xC0, 0x250), (0x1E00, 0x1F00))
    for code in range(start, end)
    if (base := _COMBINING.sub("", unicodedata.normalize("NFD", chr(code)))).isascii()
}
_FOLD_MAP.update(dict.fromkeys(range(0x300, 0x370), ""))
_FOLD_CHARS = re.compile("[" + "".join(map(chr, _FOLD_MAP)) + "]")


def fold_search_text(value: str) -> str:
    """Normalize search terms identically for SQLite, fallback scans and excerpts."""
    folded = value.casefold()
    if folded.isascii():
        return folded
    if len(folded) < 16:
        return folded.translate(_FOLD_MAP)
    # A single accented letter otherwise makes str.translate perform a map
    # lookup for every character in a long document. Replace just the distinct
    # marks present, with a bounded number of passes for diverse input.
    marks = set(_FOLD_CHARS.findall(folded))
    if len(marks) > 32 or len(marks) * 8 > len(folded):
        return folded.translate(_FOLD_MAP)
    for mark in marks:
        folded = folded.replace(mark, _FOLD_MAP[ord(mark)])
    return folded


@dataclass(frozen=True, slots=True)
class LibraryRecord:
    """Normalized record accepted by :class:`LibraryIndex`."""

    kind: str
    title: str
    url: str = ""
    snippet: str = ""
    source_id: str = ""

    @property
    def record_type(self) -> str:
        return self.kind


@dataclass(frozen=True, slots=True)
class LibrarySearchResult:
    """Typed result returned to the browser UI."""

    kind: str
    title: str
    url: str
    snippet: str
    source_id: str = ""

    @property
    def record_type(self) -> str:
        return self.kind


def _clean_text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    # Avoid splitting thousands of words in an already normalized note.
    if (
        len(value) >= 256 and value.isprintable() and "  " not in value
        and not value.startswith(" ") and not value.endswith(" ")
    ):
        return value[:limit]
    return " ".join(value.replace("\x00", " ").split())[:limit]


def _clean_source_id(value: Any) -> str:
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        return _clean_text(str(value), MAX_SOURCE_ID_CHARS)
    return ""


def _iter_values(values: Any) -> Iterable[Any]:
    if values is None or isinstance(values, (str, bytes, Mapping)):
        return ()
    try:
        return iter(values)
    except TypeError:
        return ()


def _record(
    kind: str,
    title: Any,
    *,
    url: Any = "",
    snippet: Any = "",
    source_id: Any = "",
) -> LibraryRecord | None:
    clean_kind = _clean_text(kind, MAX_KIND_CHARS)
    clean_url = _clean_text(url, MAX_URL_CHARS)
    clean_title = _clean_text(title, MAX_TITLE_CHARS) or clean_url[:MAX_TITLE_CHARS]
    if not clean_kind or not clean_title:
        return None
    return LibraryRecord(
        kind=clean_kind,
        title=clean_title,
        url=clean_url,
        snippet=_clean_text(snippet, MAX_INDEXED_TEXT_CHARS),
        source_id=_clean_source_id(source_id),
    )


def _mapping_record(value: Mapping[str, Any], fallback_kind: str = "") -> LibraryRecord | None:
    return _record(
        _clean_text(value.get("kind"), MAX_KIND_CHARS) or fallback_kind,
        value.get("title"),
        url=value.get("url"),
        snippet=value.get("snippet", value.get("text", "")),
        source_id=value.get(
            "source_id",
            value.get("workspace_id", value.get("tab_index", "")),
        ),
    )


def _normalize_record(value: Any) -> LibraryRecord | None:
    if isinstance(value, LibraryRecord):
        return _record(
            value.kind,
            value.title,
            url=value.url,
            snippet=value.snippet,
            source_id=value.source_id,
        )
    if isinstance(value, Mapping):
        return _mapping_record(value)
    return None


def build_library_records(
    *,
    tabs: Any = (),
    history: Any = (),
    bookmarks: Any = (),
    reading: Any = (),
    reading_list: Any = (),
    notes: Any = (),
    todos: Any = (),
    workspaces: Any = (),
) -> tuple[LibraryRecord, ...]:
    """Normalize all browser collections into a bounded record sequence."""
    records: list[LibraryRecord] = []

    def append(record: LibraryRecord | None) -> bool:
        if len(records) >= MAX_LIBRARY_RECORDS:
            return False
        if record is not None:
            records.append(record)
        return len(records) < MAX_LIBRARY_RECORDS

    for index, value in enumerate(_iter_values(tabs)):
        if len(records) >= MAX_LIBRARY_RECORDS:
            break
        if not isinstance(value, Mapping):
            continue
        append(
            _record(
                "Tab",
                value.get("title"),
                url=value.get("url"),
                source_id=value.get("tab_index", index),
            )
        )

    for value in _iter_values(history):
        if len(records) >= MAX_LIBRARY_RECORDS:
            break
        if not isinstance(value, Mapping):
            continue
        append(
            _record(
                "History",
                value.get("title"),
                url=value.get("url"),
                source_id=value.get("url"),
            )
        )

    for kind, values in (
        ("Bookmark", bookmarks),
        ("Reading", reading),
        ("Reading", reading_list),
    ):
        for value in _iter_values(values):
            if len(records) >= MAX_LIBRARY_RECORDS:
                break
            if isinstance(value, Mapping):
                append(_mapping_record(value, kind))
            else:
                append(_record(kind, value, url=value, source_id=value))

    for value in _iter_values(notes):
        if len(records) >= MAX_LIBRARY_RECORDS:
            break
        if not isinstance(value, Mapping):
            continue
        quote = _clean_text(value.get("quote", ""), MAX_INDEXED_TEXT_CHARS)
        body = _clean_text(
            value.get("body", value.get("note", value.get("text", ""))),
            MAX_INDEXED_TEXT_CHARS,
        )
        note = " ".join(part for part in (quote, body) if part)[
            :MAX_INDEXED_TEXT_CHARS
        ]
        title = value.get("title") or body or quote
        if not note or not title:
            continue
        append(
            _record(
                "Note",
                title,
                url=value.get("url"),
                snippet=note,
                source_id=value.get("id", value.get("url", "")),
            )
        )

    for value in _iter_values(todos):
        if len(records) >= MAX_LIBRARY_RECORDS:
            break
        if isinstance(value, Mapping):
            text = value.get("title", value.get("text", ""))
            append(
                _record(
                    "Task",
                    text,
                    snippet=text,
                    source_id=value.get("id", ""),
                )
            )
        else:
            append(_record("Task", value, snippet=value))

    for value in _iter_values(workspaces):
        if len(records) >= MAX_LIBRARY_RECORDS:
            break
        if not isinstance(value, Mapping):
            continue
        tab_parts: list[str] = []
        for tab in _iter_values(value.get("tabs")):
            if not isinstance(tab, Mapping):
                continue
            title = _clean_text(tab.get("title"), MAX_TITLE_CHARS)
            url = _clean_text(tab.get("url"), MAX_URL_CHARS)
            if title or url:
                tab_parts.append(" ".join(part for part in (title, url) if part))
            if sum(len(part) for part in tab_parts) >= MAX_INDEXED_TEXT_CHARS:
                break
        append(
            _record(
                "Workspace",
                value.get("name"),
                snippet=" | ".join(tab_parts),
                source_id=value.get("id", ""),
            )
        )
    return tuple(records)


def query_tokens(query: Any) -> tuple[str, tuple[str, ...]]:
    """Share bounded prefix terms across the metadata and saved text stores."""
    if not isinstance(query, str):
        return "", ()
    clean_query = fold_search_text(" ".join(query[:MAX_QUERY_CHARS].split()))
    tokens: list[str] = []
    seen: set[str] = set()
    for match in _WORD_RE.finditer(clean_query):
        token = match.group(0)[:MAX_QUERY_TERM_CHARS]
        if token and token not in seen:
            tokens.append(token)
            seen.add(token)
        if len(tokens) >= MAX_QUERY_TERMS:
            break
    return " ".join(tokens), tuple(tokens)


def fts_expression(tokens: tuple[str, ...]) -> str:
    # Tokens come from _WORD_RE, but quoting keeps this safe if that tokenizer
    # changes later. A trailing star asks FTS5 for word-prefix candidates.
    return " AND ".join(f'"{token.replace(chr(34), chr(34) * 2)}"*' for token in tokens)


def _candidate_phrase(value: str, first: str) -> str:
    text = fold_search_text(value)
    # Every title or URL rank requires the first term to occur in this field.
    return " ".join(_WORD_RE.findall(text)) if first in text else ""


def prefix_offset(text: str, term: str) -> int:
    """Find a word prefix in case-folded text using the same boundaries as _WORD_RE."""
    position = text.find(term)
    if position <= 0 or not text[position - 1].isalnum():
        return position
    # Avoid a Python loop over all occurrences in repetitive text.
    match = re.search(r"(?<![^\W_])" + re.escape(term), text)
    return match.start() if match else -1


def original_offset(text: str, folded: str, offset: int) -> int:
    """Map a folded character back to its source, including expansions and deletions."""
    if offset < 0 or text.isascii():
        return offset
    if offset >= len(folded):
        return len(text)
    if offset == 0 and fold_search_text(text[0]):
        return 0
    if len(text) == len(folded) and not _COMBINING.search(text):
        return offset
    start, end = 0, len(text)
    if end > 192:
        # Check the shorter side of a proportional estimate. The estimate
        # is only a starting point: count the exact folded units there.
        pivot = offset * end // len(folded)
        suffix = pivot > end // 2
        part = (text[pivot:] if suffix else text[:pivot]).casefold()
        units = len(part) - len(_COMBINING.findall(part))
        delta = offset - (len(folded) - units if suffix else units)
        if -64 <= delta < 64:
            # Most estimates land within a few characters. Walk backwards
            # when the target precedes the pivot, including zero-width marks.
            steps = range(pivot, min(pivot + 64, end)) if delta >= 0 else range(pivot - 1, max(pivot - 65, -1), -1)
            remaining = delta if delta >= 0 else -delta - 1
            for i in steps:
                remaining -= 1 if text[i].isascii() else len(fold_search_text(text[i]))
                if remaining < 0:
                    return i
        if delta >= 0:
            start, offset = pivot, delta
        else:
            end = pivot
    # Narrow the search in disjoint halves. Only combining marks change
    # length after casefold, so we can count units without replacing accents.
    while end - start > 96:
        middle = (start + end) // 2
        left = text[start:middle].casefold()
        size = len(left) - len(_COMBINING.findall(left))
        if offset < size:
            end = middle
        else:
            start = middle
            offset -= size
    for position, letter in enumerate(text[start:end], start):
        offset -= 1 if letter.isascii() else len(fold_search_text(letter))
        if offset < 0:
            return position
    return end


def _row_matches_tokens(row: sqlite3.Row, tokens: tuple[str, ...]) -> bool:
    text = fold_search_text(" ".join(row[field] for field in ("kind", "title", "url", "snippet", "source_id")))
    return all(prefix_offset(text, token) >= 0 for token in tokens)


def _match_quality(
    row: sqlite3.Row, query_phrase: str, tokens: tuple[str, ...]
) -> tuple[int, int]:
    title_phrase = _candidate_phrase(row["title"], tokens[0])
    if title_phrase == query_phrase:
        return 0, 0
    url_phrase = _candidate_phrase(row["url"], tokens[0])
    if url_phrase == query_phrase:
        return 0, 1
    if title_phrase.startswith(query_phrase):
        return 1, 0
    if url_phrase.startswith(query_phrase):
        return 1, 1

    # The normalized phrase contains single spaces between words. A literal
    # space before a token therefore tests exactly the former word prefixes.
    if title_phrase:
        title = " " + title_phrase
        if all(" " + term in title for term in tokens):
            return 2, 0
    if url_phrase:
        url = " " + url_phrase
        if all(" " + term in url for term in tokens):
            return 2, 1
    return 3, 0


def _best_rows(
    candidates: Iterable[sqlite3.Row], phrase: str, tokens: tuple[str, ...], limit: int,
) -> list[sqlite3.Row]:
    """Stream a complete search, retaining at most the requested display window."""
    best = []
    for row in candidates:
        quality = _match_quality(row, phrase, tokens)
        key = (quality, int(row["sort_order"]), int(row["id"]))
        if len(best) == limit and key >= best[-1][0]:
            continue
        # The first three ranks already prove every prefix in one field.
        # Body, source ID and cross-field hits still need the full check.
        if quality[0] == 3 and not _row_matches_tokens(row, tokens):
            continue
        if len(best) == limit:
            best.pop()
        insort(best, (key, row))  # id is unique, so ties never compare SQLite rows
    return [row for _, row in best]


def _display_snippet(text: str, tokens: tuple[str, ...]) -> str:
    # Rows are already normalized at insertion time.
    text = text[:MAX_INDEXED_TEXT_CHARS]
    if len(text) <= MAX_RESULT_SNIPPET_CHARS:
        return text
    lowered = fold_search_text(text)
    positions = [prefix_offset(lowered, token) for token in tokens]
    positions = [position for position in positions if position >= 0]
    center = original_offset(text, lowered, min(positions)) if positions else 0
    start = max(0, center - MAX_RESULT_SNIPPET_CHARS // 3)
    prefix = start > 0
    suffix = True
    marker_chars = (3 if prefix else 0) + (3 if suffix else 0)
    content_budget = max(1, MAX_RESULT_SNIPPET_CHARS - marker_chars)
    end = min(len(text), start + content_budget)
    if end == len(text):
        suffix = False
        marker_chars = 3 if prefix else 0
        content_budget = max(1, MAX_RESULT_SNIPPET_CHARS - marker_chars)
        start = max(0, len(text) - content_budget)
    excerpt = text[start:end].strip()
    return ("..." if prefix else "") + excerpt + ("..." if suffix else "")


class LibraryIndex:
    """Transactional SQLite search index with an automatic LIKE fallback."""

    def __init__(
        self,
        path: str | os.PathLike[str] = ":memory:",
        *,
        enable_fts: bool = True,
    ) -> None:
        self.path = path
        self._connection = sqlite3.connect(str(path))
        self._connection.row_factory = sqlite3.Row
        self._connection.create_function("octo_fold", 1, fold_search_text, deterministic=True)
        self._closed = False
        self._fts_enabled = False
        try:
            self._create_base_schema()
            if enable_fts:
                self._enable_fts()
        except Exception:
            self.close()
            raise

    @property
    def fts_enabled(self) -> bool:
        return self._fts_enabled

    def _create_base_schema(self) -> None:
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS library_records (
                id INTEGER PRIMARY KEY,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                snippet TEXT NOT NULL,
                source_id TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS library_records_sort "
            "ON library_records(sort_order)"
        )
        self._connection.execute("CREATE TABLE IF NOT EXISTS library_fts_ready (id INTEGER PRIMARY KEY)")
        self._connection.commit()

    def _enable_fts(self) -> None:
        try:
            with self._connection:
                self._connection.execute("BEGIN IMMEDIATE")
                exists = self._connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='library_records_fts'"
                ).fetchone()
                self._connection.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS library_records_fts
                    USING fts5(
                        kind,
                        title,
                        url,
                        snippet,
                        source_id,
                        tokenize = 'unicode61 remove_diacritics 2'
                    )
                    """
                )
                # Upgrade old indexes once. Fallback writes invalidate this
                # marker in the same transaction as the modified base rows.
                if not exists or not self._fts_current():
                    self._connection.execute("DELETE FROM library_records_fts")
                    self._connection.execute(
                        """
                        INSERT INTO library_records_fts(
                            rowid, kind, title, url, snippet, source_id
                        )
                        SELECT id, octo_fold(kind), octo_fold(title), octo_fold(url),
                               octo_fold(snippet), octo_fold(source_id)
                        FROM library_records
                        """
                    )
                    self._connection.execute("INSERT OR IGNORE INTO library_fts_ready VALUES (1)")
                self._connection.execute("SELECT rowid FROM library_records_fts LIMIT 0")
        except sqlite3.OperationalError:
            self._connection.rollback()
            self._fts_enabled = False
        else:
            self._fts_enabled = True

    def _fts_current(self) -> bool:
        return bool(self._connection.execute("SELECT 1 FROM library_fts_ready WHERE id=1").fetchone())

    def rebuild(
        self,
        records: Iterable[LibraryRecord | Mapping[str, Any]] | None = None,
        *,
        tabs: Any = (),
        history: Any = (),
        bookmarks: Any = (),
        reading: Any = (),
        reading_list: Any = (),
        notes: Any = (),
        todos: Any = (),
        workspaces: Any = (),
    ) -> int:
        """Atomically replace the index with bounded, normalized records."""
        normalized: list[LibraryRecord] = []
        if records is not None:
            for value in records:
                if len(normalized) >= MAX_LIBRARY_RECORDS:
                    break
                record = _normalize_record(value)
                if record is not None:
                    normalized.append(record)

        if len(normalized) < MAX_LIBRARY_RECORDS:
            source_records = build_library_records(
                tabs=tabs,
                history=history,
                bookmarks=bookmarks,
                reading=reading,
                reading_list=reading_list,
                notes=notes,
                todos=todos,
                workspaces=workspaces,
            )
            normalized.extend(
                source_records[: MAX_LIBRARY_RECORDS - len(normalized)]
            )

        rows = [
            (
                index + 1,
                record.kind,
                record.title,
                record.url,
                record.snippet,
                record.source_id,
                index,
            )
            for index, record in enumerate(normalized)
        ]
        if self._fts_enabled and not self._fts_current():
            self._enable_fts()
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            # Compare by stable position, including route IDs. An unchanged
            # library causes no database writes, even across browser restarts.
            pending = {row[0]: row for row in rows}
            removed = []
            for old in self._connection.execute(
                "SELECT id,kind,title,url,snippet,source_id,sort_order FROM library_records"
            ):
                if pending.get(old[0]) == tuple(old):
                    del pending[old[0]]
                else:
                    removed.append((old[0],))
            if not pending and not removed:
                return len(rows)
            if self._fts_enabled:
                self._connection.executemany("DELETE FROM library_records_fts WHERE rowid=?", removed)
            else:
                self._connection.execute("DELETE FROM library_fts_ready")
            self._connection.executemany("DELETE FROM library_records WHERE id=?", removed)
            self._connection.executemany(
                """
                INSERT INTO library_records(
                    id, kind, title, url, snippet, source_id, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                pending.values(),
            )
            if self._fts_enabled:
                self._connection.executemany(
                    """
                    INSERT INTO library_records_fts(
                        rowid, kind, title, url, snippet, source_id
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        (row[0], *(field if field.isascii() else fold_search_text(field) for field in row[1:6]))
                        for row in pending.values()
                    ),
                )
        return len(rows)

    def _recent_rows(self, kind: str, limit: int) -> list[sqlite3.Row]:
        return list(
            self._connection.execute(
                """
                SELECT id, kind, title, url, snippet, source_id, sort_order
                FROM library_records
                WHERE (? = '' OR kind = ?)
                ORDER BY sort_order, id
                LIMIT ?
                """,
                (kind, kind, limit),
            )
        )

    def _fts_rows(self, tokens: tuple[str, ...], kind: str) -> sqlite3.Cursor:
        return self._connection.execute(
            """
            SELECT r.id, r.kind, r.title, r.url, r.snippet,
                   r.source_id, r.sort_order
            FROM library_records_fts
            JOIN library_records AS r
              ON r.id = library_records_fts.rowid
            WHERE library_records_fts MATCH ?
              AND (? = '' OR r.kind = ?)
            """,
            (fts_expression(tokens), kind, kind),
        )

    def _like_rows(self, tokens: tuple[str, ...], kind: str) -> sqlite3.Cursor:
        clauses = ["(? = '' OR kind = ?)"]
        parameters = [kind, kind]
        for token in tokens:
            clauses.append(
                "("
                "octo_fold(kind) LIKE ? OR octo_fold(title) LIKE ? OR octo_fold(url) LIKE ? OR "
                "octo_fold(snippet) LIKE ? OR octo_fold(source_id) LIKE ?"
                ")"
            )
            pattern = f"%{token}%"
            parameters.extend([pattern] * 5)
        query = (
            "SELECT id, kind, title, url, snippet, source_id, sort_order "
            "FROM library_records WHERE "
            + " AND ".join(clauses)
        )
        return self._connection.execute(query, parameters)

    def search(self, query: Any, limit: int = 50, *, kind: str = "") -> tuple[LibrarySearchResult, ...]:
        """Return deterministic exact/prefix-ranked results without raw FTS syntax."""
        try:
            result_limit = int(limit)
        except (TypeError, ValueError, OverflowError):
            result_limit = 50
        if result_limit <= 0:
            return ()
        result_limit = min(result_limit, MAX_SEARCH_RESULTS)

        query_phrase, tokens = query_tokens(query)
        if not tokens:
            if isinstance(query, str) and query.strip():
                return ()
            rows = self._recent_rows(kind, result_limit)
        else:
            if self._fts_enabled and not self._fts_current():
                self._enable_fts()
            if self._fts_enabled:
                try:
                    rows = _best_rows(self._fts_rows(tokens, kind), query_phrase, tokens, result_limit)
                except sqlite3.OperationalError:
                    self._fts_enabled = False
            if not self._fts_enabled:
                rows = _best_rows(self._like_rows(tokens, kind), query_phrase, tokens, result_limit)

        return tuple(
            LibrarySearchResult(
                kind=str(row["kind"]),
                title=str(row["title"]),
                url=str(row["url"]),
                snippet=_display_snippet(str(row["snippet"]), tokens),
                source_id=str(row["source_id"]),
            )
            for row in rows
        )

    def close(self) -> None:
        if not self._closed:
            self._connection.close()
            self._closed = True

    def __enter__(self) -> LibraryIndex:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.close()


__all__ = [
    "LibraryIndex",
    "LibraryRecord",
    "LibrarySearchResult",
    "MAX_INDEXED_TEXT_CHARS",
    "MAX_LIBRARY_RECORDS",
    "MAX_QUERY_CHARS",
    "MAX_QUERY_TERMS",
    "MAX_RESULT_SNIPPET_CHARS",
    "MAX_SEARCH_RESULTS",
    "MAX_TITLE_CHARS",
    "MAX_URL_CHARS",
    "build_library_records",
    "fold_search_text",
    "fts_expression",
    "original_offset",
    "prefix_offset",
    "query_tokens",
]
