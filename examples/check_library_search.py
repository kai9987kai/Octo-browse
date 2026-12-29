"""Compare search results to a trusted local v4.1 checkout. Uses only synthetic, in-memory libraries."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import sqlite3
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[1]
BASE_SEARCH = "bcdc7daceec258e25a3674bc3f70449617c5cc3e1c2859cf26df23e31d8578ab"
SEED = 42027
WORDS = (
    "ann", "annotation", "field", "fieldnote", "water", "1415", "１４１５", "４٢", "15:40", "42.0",
    "Strasse", "Straße", "e\u0301cume", "écume", "ÉCUMES", "中文", "東京駅", "Лінія", "станция", "مرّة",
    "Kelvin", "ﬀ", "ﬁ", "münchen", "إيميل", "Σ", "ς", "ẞ", "ı", "İ", "ħ", "स्तर", "βήτα", "캘린더",
    "sz", "2027", "résumé", "naïve", "பாதை", "בית", "👣", "42", "café", "cafe", "ĺ" * 68,
)
SEPARATORS = ("", "_", "- ", "  ", "·", "\n", "–", "%", '"', " / ", ".", "\u0307", "&&", "\t", "\u200d", "'")
KINDS = ("Note", "Tab", "Bookmark", "Task")


def digest(data) -> str:
    return hashlib.sha256(json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()


def run(root: Path) -> dict:
    sys.path.insert(0, str(root))
    from octobrowse.library_index import LibraryIndex, LibraryRecord
    from octobrowse.version import __version__

    rng = random.Random(SEED)

    def field(size):
        return rng.choice(SEPARATORS).join(rng.choices(WORDS, k=rng.randrange(1, size + 1)))

    rows = [
        LibraryRecord(rng.choice(KINDS), field(6), "https://example.test/" + field(4),
                      ("shared river " * (80 if i % 19 == 0 else 1)) + field(9), f"record-{i}")
        for i in range(240)
    ]
    rows.append(LibraryRecord("Note", "river", "shared", "last title wins", "last"))
    cases = []
    for i in range(2500):
        if i % 13 == 0:
            query = rng.choice([None, 42, "", "   ", ".", "-?:", "x" * 5000, "\0", "shared", "river", "record"])
        elif i % 3:
            query = rng.choice(WORDS)
            query = query[:rng.randrange(1, len(query) + 1)]
        else:
            query = field(4)
        cases.append((query, rng.choice((1, 2, 4, 17, 50, 100, 110, 0, -1, "5", None)),
                      rng.choice(("", "", "", *KINDS, "unknown"))))
    result = {}
    for fts in (True, False):
        with LibraryIndex(":memory:", enable_fts=fts) as db:
            if fts != db.fts_enabled:
                raise RuntimeError("This comparison requires SQLite with FTS5 support.")
            for order, records in (("forward", rows), ("reverse", rows[::-1])):
                db.rebuild(records)
                answers = []
                for query, limit, kind in cases:
                    matches = db.search(query, limit=limit, kind=kind)
                    answers.append([(m.source_id, m.kind, m.title, m.url, m.snippet) for m in matches])
                if db.fts_enabled != fts:
                    raise RuntimeError("Search changed backends during the comparison.")
                result[("fts5" if fts else "like") + "/" + order] = {
                    "searches": len(cases), "nonempty": sum(map(bool, answers)),
                    "returned": sum(map(len, answers)), "ordered_output_sha256": digest(answers)
                }
    return {"version": __version__, "inputs_sha256": digest(cases), "records": len(rows), "groups": result}


def compare(older: Path) -> dict:
    if hashlib.sha256((older / "octobrowse/library_index.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest() \
            != BASE_SEARCH:
        raise ValueError("Expected the v4.1 library index.")
    reports = []
    for version, path in (("4.1", older), ("4.2", ROOT)):
        report = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-B", "-S", str(SCRIPT), str(path), "--worker"], cwd=path, timeout=240
        ))
        if report.pop("version") != version:
            raise ValueError("Wrong OctoBrowse version for this comparison.")
        reports.append(report)
    if reports[0] != reports[1]:
        raise ValueError(f"Results differed between the two versions. Summaries {reports}")
    return {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "seed": SEED,
            "versions": ["4.1", "4.2"], **reports[0]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_checkout", type=Path)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    tree = args.trusted_checkout.resolve(strict=True)
    print(json.dumps(run(tree) if args.worker else compare(tree), indent=2))
