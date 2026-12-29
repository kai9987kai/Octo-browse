"""Replay the tram lesson through both encrypted backup formats and an empty library.

Run with the regular project dependencies. No Qt window, password input,
network request or user profile is needed. No downloaded archives are read.
"""

from __future__ import annotations

import json
import secrets
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.boards import ResearchBoards  # noqa: E402
from octobrowse.research_archive import ResearchLibrary  # noqa: E402
from octobrowse.saved_pages import SavedPages  # noqa: E402
from octobrowse.trail_changes import changes  # noqa: E402
from octobrowse.trail_lesson import lesson  # noqa: E402
from octobrowse.trail_pack import coverage, plan  # noqa: E402
from octobrowse.trail_transfer import NOTES, PAGES, Pair, prepare, preview, read_pair, write_pair  # noqa: E402
from octobrowse.trails import trace  # noqa: E402


def replay(pair: Pair, root: Path) -> dict:
    password = secrets.token_hex(21)
    files = write_pair(pair, root, password)
    incoming = read_pair(files / NOTES, files / PAGES, password)
    # Local SQLite identifiers must not travel. Compare every other field.
    assert tuple(replace(p, id=0) for p in pair.pages) == incoming.pages
    assert incoming.library == pair.library
    destination = ResearchLibrary((), ResearchBoards())
    with SavedPages(root / "lesson.sqlite") as store:
        review = preview(destination, store.snapshot(), incoming)
        undo = review.restore_pages(store)
        assert review.new_notes == 6
        imported = review.after
        rows = store.snapshot()
        assert [(p.saved_at, p.page) for p in rows] == [(p.saved_at, p.page) for p in pair.pages]
        scan = trace(imported.boards.current, imported.notes, rows)
        assert not scan.partial
        repeat = preview(imported, rows, incoming)
        assert repeat.identical
        assert store.undo_restore(undo) == len(rows)
        assert not store.snapshot()
        return dict(copies=len(rows), quotes=coverage(scan, scan.related).located, changes=changes(scan).count(),
                    unchanged_on_repeat=repeat.identical, undo_empty=True)


def compare():
    library, pages = lesson()
    prepared = prepare(library.boards.current, library, pages)
    ids = {n["id"] for n in library.notes}
    scan = prepared.scan
    presets = dict(match=plan(scan).selected, changes=changes(scan).retained, latest=scan.latest, all=scan.related)
    results = {}
    for name, positions in presets.items():
        with tempfile.TemporaryDirectory(prefix="octo-tram-", dir=Path(tempfile.gettempdir()).resolve()) as temp:
            results[name] = replay(prepared.select(ids, set(positions)), Path(temp))
    return results


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    measured = compare()
    if "--verify" in sys.argv:
        expected = json.loads((ROOT / "docs/trails/transfer-files.json").read_bytes())
        if measured != expected:
            raise SystemExit("Encrypted transfer results differ from the lesson.")
        print("All four transfers preserved their selected copies, repeated cleanly and undid the page import.")
    else:
        print(json.dumps(measured, indent=2))
