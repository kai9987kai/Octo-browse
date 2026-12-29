"""Bounded selection compared with the original materialize/filter/sort definition."""

from __future__ import annotations

import random
import re
import sqlite3
import unittest
from unittest.mock import patch

from octobrowse import library_index as lib


def reference_order(row, phrase, terms):
    def words(field):
        return re.findall(r"[^\W_]+", lib.fold_search_text(row[field]))

    title, url = words("title"), words("url")
    for quality, matches in enumerate((
        lambda parts: " ".join(parts) == phrase,
        lambda parts: " ".join(parts).startswith(phrase),
        lambda parts: all(any(part.startswith(term) for part in parts) for term in terms),
    )):
        for field, parts in enumerate((title, url)):
            if matches(parts):
                return quality, field
    return 3, 0


def reference(rows, query, limit):
    phrase, tokens = lib.query_tokens(query)

    def matches(row):
        folded = lib.fold_search_text(" ".join(row[k] for k in ("kind", "title", "url", "snippet", "source_id")))
        return all(re.search(r"(?<![^\W_])" + re.escape(term), folded) for term in tokens)

    top = sorted((row for row in rows if matches(row)),
                 key=lambda r: (reference_order(r, phrase, tokens), r["sort_order"], r["id"]))
    return tuple(lib.LibrarySearchResult(
        r["kind"], r["title"], r["url"], lib._display_snippet(r["snippet"], tokens), r["source_id"]
    ) for r in top[:limit])


def records(count):
    rng = random.Random(42021)
    vocab = "harbor cafe CAFÉ Straße caféine malaga 岩 東京 Málaga תו ﬀ İSTANBUL é ç ß report 42 ٤٢ î ő москва".split()
    vocab += ["\u0301", "e\u0301", "cafe\u0301", "東京駅", "Kelvin", "🏠", "a\u200db", ""]
    joins = [" ", "  ", "_", "–", "/", ".", ": ", "%", "+", "’", ""]

    def field(n):
        return rng.choice(joins).join(rng.choices(vocab, k=rng.randint(0, n)))

    for i in range(count):
        yield lib.LibraryRecord(
            ("Note", "Bookmark", "Tab")[i % 3], field(5) or f"Entry {i}", field(4),
            ("water " * 100 if i % 11 == 0 else "") + field(7), f"row:{i}"
        )


class SearchWindowTests(unittest.TestCase):
    def test_exact_order_against_full_sort_in_both_sqlite_modes(self):
        data = list(records(268))
        for enabled in (False, True):
            with lib.LibraryIndex(":memory:", enable_fts=enabled) as index:
                index.rebuild(data)
                # Stable results may not depend on SQLite's delivery order.
                index._connection.execute("UPDATE library_records SET sort_order=-(id % 17)")
                index._connection.execute("PRAGMA reverse_unordered_selects=ON")
                for i, query in enumerate((
                    "café", "ca", "CafE\u0301", "ss", "straß", "kel", "岩", "東京", "ROW", "моск",
                    "42", "٤٢", "off", "ff", "a_b", "ca – har", "malaga report", "row 2", "water",
                    "tab ca", "c c", "ç a", "é", "ת", "https", "absent", "İst", "café Note",
                    "café 東京", "😀water…/é", "ROW_" * 81, "a " * 300,
                )):
                    kind = "Note" if i % 5 == 2 else ""
                    limit = (1, 10, 50, 100)[i % 4]
                    terms = lib.query_tokens(query)[1]
                    source = index._fts_rows if index.fts_enabled else index._like_rows
                    expected = reference(list(source(terms, kind)), query, limit)
                    with self.subTest(fts=enabled, query=query):
                        self.assertEqual(index.search(query, limit, kind=kind), expected)

    def test_all_tie_levels_late_winners_and_token_boundaries(self):
        with lib.LibraryIndex(":memory:", enable_fts=False) as index:
            fields = [
                ("misfire", "misfire"), ("a", "b"), ("c", "fire_dry"),
                ("fire_dry", "c"), ("d", "dry-firefly"), ("dry/firefly", "d"),
                ("dry firefly", "dry+fire"), ("dry_fire", "dry-fire"), ("dry fire", "b"),
            ]
            index.rebuild([lib.LibraryRecord("Note", title, url, "misfire dry" if not i else "fire dry", str(i))
                           for i, (title, url) in enumerate(fields)])
            for limit in range(1, 11):
                got = index.search("dry fire", limit)
                self.assertEqual([r.source_id for r in got], list("78654321")[:limit])

    def test_quality_matches_word_oracle_with_punctuation_expansions_and_non_words(self):
        for row in records(350):
            fields = {"title": row.title, "url": row.url}
            for query in ("c", "ca", "ca a", "東京", "re", "strasse", "e e e", "i", "42", "café cafeine", "ff"):
                phrase, terms = lib.query_tokens(query)
                self.assertEqual(lib._match_quality(fields, phrase, terms), reference_order(fields, phrase, terms))

    def test_deferred_fts_failure_discards_partial_ranking_before_like_retry(self):
        def broken(*_):
            yield dict(kind="Note", title="field", snippet="", url="", source_id="partial", sort_order=0, id=100)
            raise sqlite3.OperationalError("fts5: read failure")

        with lib.LibraryIndex(":memory:") as index:
            index.rebuild([lib.LibraryRecord("Note", "Field notes", source_id="real")])
            with (patch.object(index, "_fts_enabled", True), patch.object(index, "_fts_current", return_value=True),
                  patch.object(index, "_fts_rows", broken)):
                self.assertEqual([r.source_id for r in index.search("field", 1)], ["real"])
                self.assertFalse(index.fts_enabled)

    def test_only_keeps_return_window_when_common_terms_match_the_body(self):
        with lib.LibraryIndex(":memory:", enable_fts=False) as index:
            index.rebuild([lib.LibraryRecord("Tab", f"Number {n}", "", "water " * 140) for n in range(300)])
            index._connection.execute("PRAGMA reverse_unordered_selects=OFF")
            changes = index._connection.total_changes
            with patch.object(lib, "_row_matches_tokens", wraps=lib._row_matches_tokens) as check:
                result = index.search("water", 4)
            self.assertEqual([r.title for r in result], [f"Number {i}" for i in range(4)])
            self.assertEqual(index._connection.total_changes, changes)
            self.assertEqual(check.call_count, 4)
