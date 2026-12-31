"""Explicit, local-only copies of readable text, separate from browsing history.

The authoritative rows and their optional external-content FTS5 index live in
one SQLite database. Rebuilding the metadata library cannot duplicate, erase
or truncate the saved text. Opening an empty collection does not create a file.
"""

from __future__ import annotations

import json
import math
import sqlite3
import time
import unicodedata
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .evidence import source_identity
from .library_index import (
    MAX_RESULT_SNIPPET_CHARS, fold_search_text, fts_expression, original_offset, prefix_offset, query_tokens,
)
from .readability import (
    MAX_READABLE_BYLINE_CHARS, MAX_READABLE_CHARS, MAX_READABLE_LANGUAGE_CHARS, MAX_READABLE_METHOD_CHARS,
    MAX_READABLE_SITE_CHARS, MAX_READABLE_TITLE_CHARS, ReadablePage, normalize_readable_page,
)
from .research import MAX_NOTE_URL_CHARS
from .urls import INTERNAL_HTTPS_HOST

MAX_COPIES = 250
MAX_TOTAL_CHARS = 12_000_000
_SCHEMA = 1


def _utc(timestamp: float) -> datetime:
    # Windows' C time functions cannot represent all dates up to year 9999.
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=int(timestamp))


@dataclass(frozen=True, slots=True)
class SavedPage:
    id: int
    saved_at: float
    page: ReadablePage

    @property
    def timestamp(self) -> str:
        return _utc(self.saved_at).strftime("%Y-%m-%d %H:%M:%S UTC")

    def export_text(self) -> str:
        """A self-contained plain-text export with the original source."""
        page = self.page
        return "\n".join(
            line for line in (
                page.title, page.byline, page.url, f"Copy #{self.id} saved {self.timestamp}",
                f"Readable text · {page.method} · {len(page.text):,} characters",
            ) if line
        ) + "\n\n" + page.text + "\n"


@dataclass(frozen=True, slots=True)
class PageHit:
    """List and search views carry only small excerpts, never the entire body."""

    id: int
    title: str
    url: str
    saved_at: float
    snippet: str
    position: int = 0

    @property
    def date(self) -> datetime:
        return _utc(self.saved_at)


@dataclass(frozen=True, slots=True)
class PageUsage:
    copies: int = 0
    sources: int = 0
    characters: int = 0


@dataclass(frozen=True, slots=True)
class RestoreReceipt:
    """Session-only guard for undoing exactly one reviewed restore."""

    inserted: tuple[int, ...]
    after: tuple[SavedPage, ...]


def source_key(url: str) -> str:
    """Require an unambiguous HTTP(S) source representable in a research note."""
    identity = source_identity(url)
    if identity is None or len(url) > MAX_NOTE_URL_CHARS:
        raise ValueError("Use a valid web address of at most 4,096 characters.")
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"https", "http"}
        or parsed.username is not None
        or (parsed.hostname or "").rstrip(".").lower() == INTERNAL_HTTPS_HOST
    ):
        raise ValueError("Only ordinary HTTP and HTTPS pages without embedded credentials can be saved.")
    try:
        url.encode("utf-8")
    except UnicodeError as exc:
        raise ValueError("The page address contains invalid characters.") from exc
    return json.dumps(identity, ensure_ascii=True, separators=(",", ":"))


def prepare_copy(page: ReadablePage, *, private: bool) -> ReadablePage:
    """Validate before preview and again before saving an ordinary capture."""
    if private is not False:
        raise ValueError("Private tabs cannot be saved to Saved Pages.")
    source_key(page.url)
    cleaned = normalize_readable_page(
        {
            "title": page.title, "text": page.text, "method": page.method,
            "byline": page.byline, "site_name": page.site_name, "language": page.language,
        },
        fallback_title=page.url, source_url=page.url,
    )
    if not cleaned.text:
        raise ValueError("There is no readable text to save.")
    for field in (cleaned.title, cleaned.text, cleaned.byline, cleaned.site_name, cleaned.language, cleaned.method):
        if "\x00" in field:
            raise ValueError("The page contains invalid characters.")
        try:
            field.encode("utf-8")
        except UnicodeError as exc:
            raise ValueError("The page contains invalid characters.") from exc
    return cleaned


def validate_stored_page(page: ReadablePage) -> None:
    """Check a complete stored record without normalizing a second time.

    Removing an invisible character between a letter and a combining mark
    can make a second NFKC pass change a real 3.8 capture. Metadata truncated
    at the field limit can also end in a space. Keep those bytes intact.
    """
    source_key(page.url)
    if page.excerpt or not page.title.strip() or not page.method.strip() or not page.text.strip():
        raise ValueError("Missing or unexpected saved page data.")
    for value, limit in (
        (page.title, MAX_READABLE_TITLE_CHARS), (page.byline, MAX_READABLE_BYLINE_CHARS),
        (page.site_name, MAX_READABLE_SITE_CHARS), (page.language, MAX_READABLE_LANGUAGE_CHARS),
        (page.method, MAX_READABLE_METHOD_CHARS),
    ):
        if len(value) > limit or "\x00" in value or any(c.isspace() and c != " " for c in value):
            raise ValueError("Invalid or oversized saved page data.")
        value.encode("utf-8")
    if len(page.text) > MAX_READABLE_CHARS:
        raise ValueError("Invalid or oversized saved page data.")
    page.text.encode("utf-8")
    if any(ch not in "\n\t" and unicodedata.category(ch) in {"Cc", "Cf"} for ch in set(page.text)):
        raise ValueError("Invalid control character in the saved text.")


def _excerpt(text: str, offset: int = 0) -> str:
    size = MAX_RESULT_SNIPPET_CHARS - 2
    start = max(0, min(offset - size // 3, len(text) - size))
    excerpt = " ".join(text[start:start + size].split())
    return ("…" if start else "") + excerpt + ("…" if start + size < len(text) else "")


def _hit(row: sqlite3.Row, offset: int = 0) -> PageHit:
    _validate_fields(row, ("title", "url", "excerpt"))
    return PageHit(
        row["id"], row["title"], row["url"], row["saved_at"],
        _excerpt(row["excerpt"] or "", offset), row["position"],
    )


def _validate_fields(row: sqlite3.Row, fields: tuple[str, ...]) -> None:
    stamp = row["saved_at"]
    if not isinstance(stamp, (float, int)) or not 0 <= stamp < 253402300800:
        raise ValueError("The saved date is invalid.")
    if not all(isinstance(row[key], str) for key in fields):
        raise ValueError("The saved page contains invalid fields.")


def _matching_hit(row: sqlite3.Row, terms: tuple[str, ...], *, indexed: bool) -> PageHit | None:
    # FTS5 snippet() scores every window in a document. That becomes very
    # expensive for common prefixes in long pages. Locate the first prefix
    # instead and retain only its bounded excerpt in the result list.
    _validate_fields(row, ("excerpt", "byline", "title", "url"))
    body = row["excerpt"]
    if len(body) > 1024:
        # Common multi-word searches often match in the opening sentences.
        # Prove every term before using this shortcut, including on fallback.
        opening = body[:512]
        folded_opening = fold_search_text(opening)
        first = min(prefix_offset(folded_opening, term) for term in terms)
        if first >= 0:
            return _hit(row, original_offset(opening, folded_opening, first))
    folded = fold_search_text(body)
    first = len(folded)
    for term in terms:
        offset = prefix_offset(folded, term)
        if offset >= 0:
            first = min(first, offset)
        elif not indexed:
            metadata = fold_search_text(" ".join((row["title"], row["url"], row["byline"])))
            if prefix_offset(metadata, term) < 0:
                return None
    if first == len(folded):
        first = 0
    return _hit(row, original_offset(body, folded, first))


class SavedPages:
    """A bounded store. No automatic captures, overwrites or silent eviction."""

    def __init__(self, path: str | Path = ":memory:", *, enable_fts: bool = True) -> None:
        self.path = str(path)
        self._enable_fts = enable_fts
        self._db: sqlite3.Connection | None = None
        self.fts_enabled = False

    def _connect(self, *, create: bool = False) -> sqlite3.Connection | None:
        if self._db is not None:
            return self._db
        if not create and not Path(self.path).exists():
            return None
        db = sqlite3.connect(self.path, timeout=0.4)
        db.row_factory = sqlite3.Row
        db.create_function("octo_fold", 1, fold_search_text, deterministic=True)
        try:
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, _SCHEMA):
                raise ValueError("This Saved Pages database needs a newer version of OctoBrowse.")
            db.execute("PRAGMA secure_delete=ON")
            db.executescript(f"""
                CREATE TABLE IF NOT EXISTS pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    saved_at REAL NOT NULL,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    byline TEXT NOT NULL,
                    site_name TEXT NOT NULL,
                    language TEXT NOT NULL,
                    method TEXT NOT NULL,
                    text TEXT NOT NULL,
                    characters INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS pages_source ON pages(source, id);
                CREATE TABLE IF NOT EXISTS page_order (id INTEGER PRIMARY KEY, position INTEGER NOT NULL);
                CREATE TEMP VIEW ordered_pages AS
                    SELECT p.*,COALESCE(o.position,p.id) AS position FROM pages p LEFT JOIN page_order o ON p.id=o.id;
                CREATE TABLE IF NOT EXISTS search_dirty (id INTEGER PRIMARY KEY);
                PRAGMA user_version={_SCHEMA};
            """)
            if self._enable_fts:
                self._setup_index(db)
        except Exception:
            db.close()
            raise
        self._db = db
        return db

    def _setup_index(self, db: sqlite3.Connection) -> None:
        # A Python build without FTS5 can still add and delete copies. Rebuild
        # once when FTS becomes available again, not on every browser startup.
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='page_search'").fetchone()
                # External content stays in the original spelling. Both
                # incremental writes and FTS rebuilds use the folded view.
                db.execute("""
                    CREATE VIEW IF NOT EXISTS searchable_pages AS
                    SELECT id,octo_fold(title) AS title,octo_fold(url) AS url,
                           octo_fold(byline) AS byline,octo_fold(text) AS text FROM pages
                """)
                db.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS page_search USING fts5(
                        title, url, byline, text, content='searchable_pages', content_rowid='id',
                        tokenize='unicode61 remove_diacritics 0'
                    )
                """)
                if not exists or db.execute("SELECT 1 FROM search_dirty").fetchone():
                    db.execute("INSERT INTO page_search(page_search) VALUES ('rebuild')")
                    db.execute("DELETE FROM search_dirty")
                db.execute("SELECT rowid FROM page_search LIMIT 0")
            self.fts_enabled = True
        except sqlite3.OperationalError:
            self.fts_enabled = False

    def _index_change(self, db: sqlite3.Connection, condition: str, args: tuple, *, deleting: bool) -> None:
        if not self.fts_enabled or db.execute("SELECT 1 FROM search_dirty").fetchone():
            db.execute("INSERT OR IGNORE INTO search_dirty VALUES (1)")
            return
        command = "page_search," if deleting else ""
        value = "'delete'," if deleting else ""
        db.execute(
            f"INSERT INTO page_search({command}rowid,title,url,byline,text) "
            f"SELECT {value}id,title,url,byline,text FROM searchable_pages WHERE {condition}",
            args,
        )

    def usage(self) -> PageUsage:
        db = self._connect()
        if db is None:
            return PageUsage()
        counts = db.execute("SELECT COUNT(*), COUNT(DISTINCT source), COALESCE(SUM(characters), 0) FROM pages")
        return PageUsage(*counts.fetchone())

    @staticmethod
    def _unpack(row: sqlite3.Row | None) -> SavedPage | None:
        if row is None:
            return None
        # Revalidate the destination on reads, before a UI can open a live tab.
        _validate_fields(row, ("url", "title", "site_name", "language", "byline", "method", "text"))
        if source_key(row["url"]) != row["source"]:
            raise ValueError("The saved source is invalid.")
        page = ReadablePage(
            text=row["text"], title=row["title"], url=row["url"], method=row["method"],
            byline=row["byline"], site_name=row["site_name"], language=row["language"],
        )
        if not 0 < len(page.text) <= MAX_READABLE_CHARS or len(page.text) != row["characters"]:
            raise ValueError("The stored text length is invalid.")
        return SavedPage(row["id"], row["saved_at"], page)

    def revision_token(self) -> tuple[int, int, int] | None:
        """A cheap process-local hint for readers tracking edits from any window."""
        db = self._db
        return (id(db), db.total_changes, db.execute("PRAGMA data_version").fetchone()[0]) if db else None

    def get(self, copy_id: int) -> SavedPage | None:
        db = self._connect()
        return self._unpack(db.execute("SELECT * FROM pages WHERE id=?", (copy_id,)).fetchone()) if db else None

    def latest(self, url: str) -> SavedPage | None:
        db = self._connect()
        if db is None:
            return None
        row = db.execute(
            """SELECT * FROM pages WHERE id=(
                   SELECT id FROM ordered_pages WHERE source=? ORDER BY position DESC LIMIT 1
               )""", (source_key(url),),
        )
        return self._unpack(row.fetchone())

    @staticmethod
    def _insert(db: sqlite3.Connection, page: ReadablePage, timestamp: float) -> int:
        cursor = db.execute(
            """INSERT INTO pages(source,saved_at,title,url,byline,site_name,language,method,text,characters)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (source_key(page.url), timestamp, page.title, page.url, page.byline, page.site_name,
             page.language, page.method, page.text, len(page.text)),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def save(self, page: ReadablePage, *, private: bool, now: float | None = None) -> tuple[SavedPage, bool]:
        """Return the saved copy and whether a new revision was written."""
        page = prepare_copy(page, private=private)
        timestamp = time.time() if now is None else float(now)
        if not math.isfinite(timestamp) or not 0 <= timestamp < 253402300800:
            raise ValueError("Invalid capture date.")
        db = self._connect(create=True)
        assert db is not None
        with db:
            # Serialize the read/compare/insert, even with a second window.
            db.execute("BEGIN IMMEDIATE")
            previous = self.latest(page.url)
            if previous and (previous.page.title, previous.page.byline, previous.page.text) == (
                page.title, page.byline, page.text
            ):
                return previous, False
            usage = self.usage()
            if usage.copies >= MAX_COPIES or usage.characters + len(page.text) > MAX_TOTAL_CHARS:
                raise ValueError("Saved Pages is full. Delete a saved copy before saving another.")
            copy_id = self._insert(db, page, timestamp)
            self._index_change(db, "id=?", (copy_id,), deleting=False)
        return SavedPage(copy_id, timestamp, page), True

    def snapshot(self) -> tuple[SavedPage, ...]:
        """All versions in logical order from one SQLite statement, oldest first."""
        db = self._connect()
        if db is None:
            return ()
        rows: list[tuple[int, SavedPage]] = []
        size = 0
        for row in db.execute("SELECT * FROM ordered_pages LIMIT ?", (MAX_COPIES + 1,)):
            copy = self._unpack(row)
            assert copy is not None
            size += len(copy.page.text)
            if len(rows) >= MAX_COPIES or size > MAX_TOTAL_CHARS:
                raise ValueError("Saved Pages exceeds the supported backup limits.")
            rows.append((row["position"], copy))
        return tuple(copy for _, copy in sorted(rows, key=lambda row: row[0]))

    @staticmethod
    def read_versions(path: str | Path, *, url: str = "") -> Iterator[SavedPage]:
        """Stream an existing collection in logical order on the calling thread.

        Sort only IDs. A single read transaction keeps the order and the bodies
        consistent, even during a restore. This connection never sets up FTS or
        creates a missing file. Close the iterator when stopping early.
        """
        yield from SavedPages.read_sources(path, (url,) if url else None)

    @staticmethod
    def read_sources(path: str | Path, urls: tuple[str, ...] | None) -> Iterator[SavedPage]:
        """Filter by source before unpacking any text. Only None selects the whole library."""
        if urls is not None:
            if not isinstance(urls, tuple) or len(urls) > MAX_COPIES:
                raise ValueError("Choose a bounded list of saved sources.")
            if not urls:
                return
        keys = tuple(dict.fromkeys(source_key(url) for url in urls or ()))
        if str(path) == ":memory:":
            raise ValueError("Use the owning connection for an in-memory collection.")
        file = Path(path).absolute()
        if not file.exists():
            return
        with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True, timeout=0.4)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, _SCHEMA):
                raise ValueError("This Saved Pages database needs a newer version of OctoBrowse.")
            ordered = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='page_order'").fetchone()
            query = ("SELECT p.id,COALESCE(o.position,p.id) AS pos FROM pages p "
                     "LEFT JOIN page_order o ON p.id=o.id" if ordered else "SELECT id,id AS pos FROM pages")
            if keys:
                query += " WHERE source IN (" + ",".join("?" for _ in keys) + ")"
            query += " ORDER BY pos LIMIT ?"
            args = (*keys, MAX_COPIES + 1)
            size = 0
            previous = None
            for count, (key, pos) in enumerate(db.execute(query, args), 1):
                if count > MAX_COPIES or type(pos) is not int or pos == previous:
                    raise ValueError("Invalid or oversized Saved Pages collection.")
                previous = pos
                copy = SavedPages._unpack(db.execute("SELECT * FROM pages WHERE id=?", (key,)).fetchone())
                if copy is None:
                    raise ValueError("A saved copy is unavailable.")
                size += len(copy.page.text)
                if size > MAX_TOTAL_CHARS:
                    raise ValueError("Saved Pages exceeds the supported text limit.")
                yield copy

    def restore(self, expected: tuple[SavedPage, ...], ordered: tuple[SavedPage, ...]) -> RestoreReceipt:
        """Insert only new (id=0) records, keeping every local ID and relative position."""
        if tuple(item for item in ordered if item.id) != expected:
            raise ValueError("Restore cannot remove, reorder or overwrite local versions.")
        if len(ordered) > MAX_COPIES or sum(len(item.page.text) for item in ordered) > MAX_TOTAL_CHARS:
            raise ValueError("Not enough space in Saved Pages. Select fewer sources.")
        for item in ordered:
            if item.id:
                continue
            if type(item.saved_at) not in (int, float) or not 0 <= item.saved_at < 253402300800:
                raise ValueError("Invalid capture date.")
            validate_stored_page(item.page)
        if ordered == expected:
            return RestoreReceipt((), expected)
        db = self._connect(create=True)
        assert db is not None
        with db:
            db.execute("BEGIN IMMEDIATE")
            if self.snapshot() != expected:
                raise ValueError("Saved Pages changed after preview. Review the backup again.")
            inserted = []
            after = []
            for item in ordered:
                if not item.id:
                    new_id = self._insert(db, item.page, item.saved_at)
                    inserted.append(new_id)
                    item = replace(item, id=new_id)
                after.append(item)
            # Only the order is dense. IDs remain immutable, so existing UI
            # selections stay valid. Subsequent AUTOINCREMENT saves sort last.
            db.execute("DELETE FROM page_order")
            db.executemany(
                "INSERT INTO page_order VALUES (?,?)", ((item.id, n) for n, item in enumerate(after, 1))
            )
            self._index_change(db, "id>=?", (inserted[0],), deleting=False)
        return RestoreReceipt(tuple(inserted), tuple(after))

    def undo_restore(self, receipt: RestoreReceipt) -> int:
        if not receipt.inserted:
            return 0
        placeholders = ",".join("?" for _ in receipt.inserted)
        return self._delete(f"id IN ({placeholders})", receipt.inserted, expected=receipt.after)

    def delete(self, copy_id: int) -> int:
        """Delete exactly one revision. AUTOINCREMENT prevents stale UI ID reuse."""
        return self._delete("id=?", (copy_id,))

    def clear(self) -> int:
        return self._delete("1", ())

    def _delete(self, condition: str, args: tuple, *, expected: tuple[SavedPage, ...] | None = None) -> int:
        db = self._connect()
        if db is None:
            return 0
        with db:
            db.execute("BEGIN IMMEDIATE")
            if expected is not None and self.snapshot() != expected:
                raise ValueError("Saved Pages changed after the restore. No copies were removed.")
            self._index_change(db, condition, args, deleting=True)
            db.execute(f"DELETE FROM page_order WHERE {condition}", args)
            return db.execute(f"DELETE FROM pages WHERE {condition}", args).rowcount

    def revisions(self, url: str) -> tuple[PageHit, ...]:
        db = self._connect()
        if db is None:
            return ()
        return tuple(_hit(row) for row in db.execute(
            """SELECT id,title,url,saved_at,position,'' AS excerpt FROM ordered_pages
               WHERE source=? ORDER BY position DESC LIMIT ?""",
            (source_key(url), MAX_COPIES),
        ))

    def version_catalog(self) -> tuple[PageHit, ...]:
        """List bounded metadata in stored version order, without reading any page text."""
        db = self._connect()
        if db is None:
            return ()
        return tuple(_hit(row) for row in db.execute(
            """SELECT id,title,url,saved_at,position,'' AS excerpt FROM ordered_pages
               ORDER BY position DESC LIMIT ?""", (MAX_COPIES,),
        ))

    def search(self, query: str = "", *, limit: int = MAX_COPIES) -> tuple[PageHit, ...]:
        """Search all revisions, including text past the library's snippet cap."""
        limit = max(0, min(MAX_COPIES, limit))
        _, terms = query_tokens(query)
        if not limit or (query.strip() and not terms):
            return ()
        db = self._connect()
        if db is None:
            return ()
        if not terms:
            rows = db.execute(
                """SELECT id,title,url,saved_at,position,substr(text,1,?) AS excerpt
                   FROM ordered_pages ORDER BY position DESC LIMIT ?""",
                (MAX_RESULT_SNIPPET_CHARS, limit),
            )
            return tuple(_hit(row) for row in rows)
        if self.fts_enabled and db.execute("SELECT 1 FROM search_dirty").fetchone():
            self._setup_index(db)
        if self.fts_enabled:
            try:
                # Rank only row IDs. Sorting 12 million characters with the
                # scores can spill full page bodies into SQLite temp files.
                ranked = db.execute(
                    """SELECT s.rowid FROM page_search s LEFT JOIN page_order o ON s.rowid=o.id
                       WHERE page_search MATCH ?
                       ORDER BY bm25(page_search,6,3,3,1),COALESCE(o.position,s.rowid) DESC LIMIT ?""",
                    (fts_expression(terms), limit),
                )
                ids = [row[0] for row in ranked]
                if not ids:
                    return ()
                variables = ",".join("?" for _ in ids)
                rows = db.execute(
                    f"""SELECT id,title,url,saved_at,position,byline,text AS excerpt FROM ordered_pages
                        WHERE id IN ({variables})""",
                    ids,
                )
                matches = {row["id"]: _matching_hit(row, terms, indexed=True) for row in rows}
                # A different window may have deleted a revision after ranking.
                return tuple(hit for key in ids if (hit := matches.get(key)) is not None)
            except sqlite3.OperationalError:
                self.fts_enabled = False
        # No raw query syntax, wildcards or unbounded regexes in fallback mode.
        hits = []
        # Sort IDs only. Avoid copying long bodies into SQLite's temporary sorter.
        rows = db.execute("""
            SELECT p.id,p.title,p.url,p.saved_at,o.position,p.byline,p.text AS excerpt
            FROM (SELECT id,position FROM ordered_pages ORDER BY position DESC LIMIT ?) o
            CROSS JOIN pages p ON p.id=o.id
        """, (MAX_COPIES,))
        for row in rows:
            if hit := _matching_hit(row, terms, indexed=False):
                hits.append(hit)
                if len(hits) >= limit:
                    break
        return tuple(hits)

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None
            self.fts_enabled = False

    def __enter__(self) -> SavedPages:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
