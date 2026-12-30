"""One 12-million-character collection through the 4.3 tools. No profile, network or Qt."""

from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples import backup_review  # noqa: E402
from octobrowse.boards import Board  # noqa: E402
from octobrowse.page_archive import read_backup, write_backup  # noqa: E402
from octobrowse.phrase_match import Phrases  # noqa: E402
from octobrowse.phrase_report import Report, citation  # noqa: E402
from octobrowse.phrase_timeline import scan_file  # noqa: E402
from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.research import make_research_note  # noqa: E402
from octobrowse.saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, SavedPage, SavedPages  # noqa: E402
from octobrowse.trails import trace  # noqa: E402
from octobrowse.transfer_review import omissions, review  # noqa: E402

URL = "https://tram.example.test/editions?private=fictional"
TITLE = "Schedule publication"
TIMES = ("23:40", "23:15")
SIZE = 48_000
QUERY = Phrases(*TIMES)


def fixture(number: int) -> SavedPage:
    start = f"Revision {number + 1}. The last tram. "
    footer = "Leaves Hafenstraße at " + TIMES[number % 2]
    fill = SIZE - len(start) - len(footer)
    text = start + ("route " * (fill // 6 + 1))[:fill] + footer
    return SavedPage(0, 1_800_000_000 - number, ReadablePage(text, TITLE, URL))


def exercise(root: Path) -> dict:
    assert MAX_COPIES == 250 and MAX_TOTAL_CHARS == MAX_COPIES * SIZE == 12_000_000
    path = root / "collection.sqlite"
    full, part = root / "all.octopages", root / "latest.octopages"
    with SavedPages(path, enable_fts=False) as store:
        receipt = store.restore((), tuple(map(fixture, range(MAX_COPIES))))
        result = scan_file(path, QUERY)
        assert result.characters == MAX_TOTAL_CHARS and result.copies == MAX_COPIES
        history, = result.sources
        assert history.positions("changes") == tuple(range(1, MAX_COPIES))
        assert history.positions("switch") == tuple(range(1, MAX_COPIES, 2))
        assert history.positions("returned") == tuple(range(2, MAX_COPIES, 2))
        for i, (version, copy) in enumerate(zip(history.editions, receipt.after, strict=True)):
            which = i % 2
            assert version.counts == (1 - which, which)
            span = version.locate(copy, QUERY, which)
            assert (span.start, span.end) == (SIZE - 5, SIZE)
            assert citation(version, copy, span).splitlines()[0] == TIMES[which]
        paper = Report.create(history, QUERY, identify=False)
        assert len(paper.rows) == MAX_COPIES
        for i, row in enumerate(paper.rows):
            assert row[0] == f"v{i + 1}" and row[2:4] == (str(1 - i % 2), str(i % 2))

        notes = [make_research_note(URL, TITLE, t, "", note_id=f"note{i}") for i, t in enumerate(TIMES)]
        tracks = trace(Board().add(n["id"] for n in notes), notes, receipt.after)
        assert tracks.checks == 500
        book = review(tracks, ())
        assert len(book.options) == MAX_COPIES + 1
        for limit, chosen in enumerate(book.options):
            assert chosen.added == tuple(range(MAX_COPIES - limit, MAX_COPIES))
            assert chosen.retained == max(0, 2 * (limit - 1))
            assert chosen.characters == SIZE * limit and chosen.latest == int(limit > 0)
            gaps = omissions(tracks, book.events, chosen.added)
            assert gaps.included == chosen.retained and gaps.total_changes == 498

        half = MAX_COPIES // 2
        chosen = book.for_limit(half)
        with SavedPages(root / "chosen.sqlite", enable_fts=False) as target:
            copies = tuple(replace(receipt.after[i], id=0) for i in chosen.added)
            partial = target.restore((), copies)
            assert write_backup(store, full) == MAX_COPIES and write_backup(target, part) == half
            assert target.undo_restore(partial) == half and not target.snapshot()
        assert store.undo_restore(receipt) == MAX_COPIES and not store.snapshot()

    sources = backup_review.compare(read_backup(full), read_backup(part), QUERY)
    assert backup_review.totals(sources) == (125, 125, 0, 125)
    source, = sources
    assert all(row.counts == (1 - i % 2, i % 2) for i, row in enumerate(source.left))
    assert [r.token for r in source.right] == [r.token for r in source.left[half:]]
    for output in (paper.text(), paper.html(), backup_review.render(sources), backup_review.summary(sources)):
        assert all(s not in output for s in (TITLE, "tram.example", "Hafenstraße", "fictional"))
    return dict(characters=result.characters, citations=result.copies, transitions=len(history.positions("changes")),
                status_changes=book.events.count(), limits=len(book.options), selected=half,
                selected_changes=chosen.retained, matching_in_order=source.ordered, undos=2)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    with tempfile.TemporaryDirectory(prefix="octo-full-timeline-") as scratch:
        print(json.dumps(exercise(Path(scratch)), indent=2))
