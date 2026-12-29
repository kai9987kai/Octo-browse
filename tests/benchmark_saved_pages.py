"""Exercise full plain and optional protected backups and compare searches with a trusted 3.8 checkout.

Each trial uses temporary databases. The optional checkout is imported as
Python code. Use only a locally verified source tree.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import platform
import secrets
import sqlite3
import statistics
import sys
import tempfile
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.page_archive import plan_restore, read_backup, write_backup
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, SavedPages


def capacity(root: Path, *, protected: bool = False) -> dict:
    elapsed = {}

    def measure(label, operation, *args):
        start = perf_counter()
        result = operation(*args)
        elapsed[label] = round(perf_counter() - start, 4)
        return result

    archive = root / "pages.octopages"
    with SavedPages(root / "original.sqlite") as original, SavedPages(root / "restore.sqlite") as fresh:
        def seed():
            for i in range(250):
                text = (f"Edition {i} | route{i:03} " + "Open water and seasonal migrations. " * 1400)[:47999] + "x"
                page = ReadablePage(text, f"Version {i}", f"https://site-{i % 50}.example.test/report")
                original.save(page, private=False, now=i)

        measure("seed", seed)
        usage = original.usage()
        assert (usage.copies, usage.sources, usage.characters) == (MAX_COPIES, 50, MAX_TOTAL_CHARS)
        measure("write_and_verify", write_backup, original, archive)
        pages = measure("read", read_backup, archive)
        extra = {}
        if protected:
            password = secrets.token_urlsafe(32)
            secure = root / "pages.octopagesx"
            measure("protected_write_and_verify", lambda: write_backup(original, secure, password=password))
            unlocked = measure("protected_read", lambda: read_backup(secure, password=password))
            assert unlocked == pages
            extra = {"protected_bytes": secure.stat().st_size, "protected_equals_plain": True}
            pages = unlocked
        plan = plan_restore(fresh.snapshot(), pages)
        order = plan.order({s.key for s in plan.sources})
        receipt = measure("restore", fresh.restore, plan.local, order)
        fresh.close()
        assert original.snapshot() == fresh.snapshot() and original.usage() == fresh.usage()
        assert all(len(fresh.revisions(f"https://site-{i}.example.test/report")) == 5 for i in range(50))
        assert len(fresh.search("route249")) == 1 and len(fresh.search("route")) == 250
        repeat = plan_restore(fresh.snapshot(), pages)
        additions = sum(s.missing for s in repeat.sources)
        assert additions == 0
        assert measure("undo", fresh.undo_restore, receipt) == 250
        assert fresh.usage().copies == 0 and not fresh.search("route")
        return {
            **extra,
            "seconds": elapsed, "copies": usage.copies, "sources": usage.sources, "characters": usage.characters,
            "archive_bytes": archive.stat().st_size, "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "exact_roundtrip_after_reopen": True, "repeat_additions": additions,
            "remaining_after_undo": fresh.usage().copies, "fts5": fresh.fts_enabled,
        }


def load_previous(root: Path):
    package = root.resolve(strict=True) / "octobrowse"
    name = "_trusted_38"
    spec = importlib.util.spec_from_file_location(name, package / "__init__.py")
    if spec is None or spec.loader is None:
        raise ValueError("Choose the root of a trusted 3.8 checkout.")
    sys.modules[name] = library = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(library)
    assert importlib.import_module(name + ".version").__version__ == "3.8"
    return importlib.import_module(name + ".saved_pages")


def compare_queries(directory: Path, previous, *, rounds: int, mixed: bool) -> dict:
    """Open the same unchanged rows with both versions. Time the query only."""
    database = directory / ("mixed.sqlite" if mixed else "plain.sqlite")
    prefix = "Café Straße · 東京 🌊 Cafe\u0301." if mixed else "Cafe Strasse in Tokyo."
    sentence = prefix + " Many shorebirds travel long distances to reach the waters edge. "
    text = sentence * 600 + "midpoint " + sentence * 600 + "sandpiper"
    report = {}
    with previous.SavedPages(database) as seed:
        for i in range(20):
            page = previous.ReadablePage(text, f"Report {i}", f"https://example.test/{i}")
            seed.save(page, private=False, now=i)
        report.update(copies=seed.usage().copies, characters=seed.usage().characters, paired_rounds=rounds)
    for indexed in (True, False):
        with previous.SavedPages(database, enable_fts=indexed) as old, SavedPages(database, enable_fts=indexed) as new:
            old.usage()
            new.usage()
            assert old.fts_enabled == new.fts_enabled
            if indexed and not old.fts_enabled:
                continue
            backend = report["fts5" if indexed else "fallback"] = {}
            for query in ("strasse cafe", "midpoint", "sand", "absent"):
                order = [("3.8", old), ("3.9", new)]
                samples = {label: [] for label, _ in order}
                reference = old.search(query)
                ids = [] if query == "absent" else list(range(20, 0, -1))
                assert [row.id for row in reference] == ids
                if query == "sand":
                    assert all("sandpiper" in row.snippet for row in reference)
                for i in range(rounds + 1):
                    order.reverse()
                    for label, store in order:
                        start = perf_counter()
                        results = store.search(query)
                        duration = (perf_counter() - start) * 1000
                        assert [(r.id, r.title, r.url, r.saved_at, r.snippet) for r in results] == [
                            (r.id, r.title, r.url, r.saved_at, r.snippet) for r in reference
                        ]
                        if i:
                            samples[label].append(round(duration, 3))
                backend[query] = {
                    "results": len(ids), "matched_all_fields": True,
                    "median_ms": {label: statistics.median(values) for label, values in samples.items()},
                    "samples_ms": samples,
                }
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use a regular Python interpreter with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_38_source", type=Path, nargs="?")
    parser.add_argument("--protected", action="store_true", help="Also round-trip the password-protected format.")
    args = parser.parse_args()
    result = {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version}
    with tempfile.TemporaryDirectory(prefix="octobrowse-backup-") as scratch:
        result["capacity"] = capacity(Path(scratch), protected=args.protected)
    if args.trusted_38_source:
        with tempfile.TemporaryDirectory(prefix="octobrowse-search-") as scratch:
            previous = load_previous(args.trusted_38_source)
            result["mixed_text"] = compare_queries(Path(scratch), previous, rounds=7, mixed=True)
            result["plain_text"] = compare_queries(Path(scratch), previous, rounds=7, mixed=False)
    print(json.dumps(result, indent=2))
