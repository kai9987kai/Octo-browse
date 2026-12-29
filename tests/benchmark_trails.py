"""Synthetic transfer study. See docs/trails/PROTOCOL.md. No browsing data or network."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import sqlite3
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.board_review import MATCHES, citations, review  # noqa: E402
from octobrowse.boards import Board, web_key  # noqa: E402
from octobrowse.evidence import check_quote  # noqa: E402
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.research import make_research_note  # noqa: E402
from octobrowse.saved_pages import SavedPages  # noqa: E402
from octobrowse.trail_pack import coverage, plan  # noqa: E402
from octobrowse.trails import related_pages, trace  # noqa: E402
from tests.test_trails import brute_force  # noqa: E402

SEED = 42017
SIZE = 96
PROTOCOL = "8b0b5a7312ff6915ddce2349b49258e808c1e1b66cac27898e750f12de7bc8ed"
METHODS = ("all_related", "current", "last_strongest", "greedy", "compact")


def family(rng: random.Random, ordinal: int, store: SavedPages, spacing: str):
    url = f"https://study-{ordinal}.example.test/timetable"
    quotes = tuple(f"北 Line {i} • quai numéro {i + 2} departs at {17 + i % 6}:40."
                   for i in range(rng.randint(1, 12)))
    notes = [make_research_note(url, f"Station {i}", quote, "", "selection", 1000 + i, f"card-{i}")
             for i, quote in enumerate(quotes)]
    board = Board(f"Services {ordinal}").add(n["id"] for n in notes)
    for j in range(rng.randint(3, 10)):
        body = [f"Revision {j} — 🚋", "Line suspended.\n\n" * rng.randint(1, 80)]
        for text in quotes:
            # Equal among absent, same words with changed spaces, duplicate,
            # changed time, and two instances of the single exact-match outcome.
            outcome = rng.randrange(6)
            if outcome:
                body.append({1: text.replace(" ", spacing), 2: text + "\n" + text,
                             3: text.replace(":40", ":52")}.get(outcome, text))
        store.save(ReadablePage("\n\n".join(body), f"Bulletin {j}", url), private=False, now=1000 - j)
    store.save(ReadablePage(" ".join(quotes), "Unrelated", url + "?another"), private=False, now=1)
    return board, notes


def study(*, pilot: bool = False):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    protocol = (ROOT / "docs/trails/PROTOCOL.md").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(protocol).hexdigest() == PROTOCOL
    rng = random.Random(SEED)
    cases = []
    observed = Counter()
    for ordinal in range(SIZE):
        with SavedPages(enable_fts=bool(ordinal % 2)) as store:
            # Single line breaks in the pilot collapsed during Saved Pages
            # normalization. Keep the same draw and retain paragraph breaks.
            board, notes = family(rng, ordinal, store, "\n" if pilot else "\n\n")
            items = citations(board, notes)

            def recent(items=items):
                return list(review(items, store))

            def individual(items=items):
                # Mirror Quote History without event-loop delays or painting.
                rows = []
                for item in items:
                    history = []
                    for hit in reversed(store.revisions(item.url)):
                        saved = store.get(hit.id)
                        assert saved and web_key(saved.page.url) == web_key(item.url)
                        history.append(check_quote(saved.page.text, item.quote, item.anchor))
                    rows.append(history)
                return rows

            def together(board=board, notes=notes):
                return trace(board, notes, related_pages(store, board, notes))

            operations = [("last_two", recent), ("individual", individual), ("trails", together)]
            ordered = operations[ordinal % 3:] + operations[:ordinal % 3]
            timings = {}
            outputs = {}
            for name, run in ordered:
                start = time.perf_counter_ns()
                outputs[name] = run()
                timings[name] = time.perf_counter_ns() - start
            old, history, report = (outputs[name] for name, _ in operations)
            assert len(old) == len(history) == len(report.tracks) == len(items)
            assert not report.partial
            cells = 0
            for n, (item, row, track) in enumerate(zip(old, history, report.tracks, strict=True)):
                assert item.item == track.item
                assert len(row) == len(track.positions)
                assert item.current.status == row[-1].status and item.previous.status == row[-2].status
                for result, index in zip(row, track.positions, strict=True):
                    assert result == report.detail(n, index)
                    observed[result.status] += 1
                    if result.status in MATCHES:
                        text = report.pages[index].page.text
                        assert text[result.start:result.end] == result.matched_text
                    cells += 1
            start = time.perf_counter_ns()
            choice = plan(report)
            timings["choose"] = time.perf_counter_ns() - start
            assert choice.minimum and choice.selected == brute_force(report)
            sets = (report.related, report.latest, choice.last_matches, choice.greedy, choice.selected)
            samples = {}
            for name, selected in zip(METHODS, sets, strict=True):
                c = coverage(report, selected)
                samples[name] = {"located": c.located, "strongest": c.strongest,
                                 "copies": c.copies, "characters": c.characters}
            for other in ("last_strongest", "greedy", "all_related"):
                assert samples["compact"]["copies"] <= samples[other]["copies"]
                assert samples["compact"]["strongest"] == samples[other]["strongest"]
            assert all(page.page.url == notes[0]["url"] for page in report.pages)
            two = sum(f.current.status in MATCHES or f.previous.status in MATCHES for f in old)
            cases.append({"family": ordinal, "quotes": len(items), "cells": cells, "prepared": report.prepared,
                          "two": two, "samples": samples, "nanoseconds": timings})

    def latency(name):
        values = sorted(row["nanoseconds"][name] / 1_000_000 for row in cases)
        return {"p50": round(statistics.median(values), 4), "p95": round(values[(95 * len(values) - 1) // 100], 4)}

    def compare(name, metric):
        deltas = [r["samples"][name][metric] - r["samples"]["compact"][metric] for r in cases]
        return {"saving": sum(deltas), "wins": sum(x > 0 for x in deltas),
                "ties": deltas.count(0), "losses": sum(x < 0 for x in deltas)}

    assert pilot or all(observed[k] for k in ("exact", "normalized", "ambiguous", "missing"))
    summary = {
        "seed": SEED, "families": len(cases), "protocol_sha256": PROTOCOL,
        "pilot": pilot, "observations": dict(observed),
        "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        **{key: sum(row[key] for row in cases) for key in ("cells", "quotes", "prepared", "two")},
        "latency_ms": {name: latency(name) for name in timings},
        "totals": {name: {k: sum(r["samples"][name][k] for r in cases) for k in samples[name]} for name in METHODS},
        "paired": {name: {k: compare(name, k) for k in ("copies", "characters")} for name in METHODS[:-1]},
    }
    return {"summary": summary, "cases": cases}


def deterministic(data: dict) -> dict:
    """Check every case, independent of machine speed and Python/SQLite version."""
    return {
        "summary": {k: v for k, v in data["summary"].items() if k not in {"latency_ms", "python", "sqlite"}},
        "cases": [{k: v for k, v in item.items() if k != "nanoseconds"} for item in data["cases"]],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="Compare all 96 histories with the recorded study.")
    mode.add_argument("--pilot", action="store_true", help="Repeat the first, single-line-break control.")
    args = parser.parse_args()
    results = study(pilot=args.pilot)
    if args.verify:
        expected = json.loads((ROOT / "docs/trails/histories.json").read_bytes())
        if deterministic(results) != deterministic(expected):
            raise SystemExit("Evidence history results differ from the 4.2 study.")
        print("All 96 histories and selection controls agree with the recorded comparison.")
    else:
        print(json.dumps(results, ensure_ascii=False, indent=2))
