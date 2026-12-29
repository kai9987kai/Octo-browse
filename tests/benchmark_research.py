"""Verify full-capacity research transfers and repeated merges of synthetic profiles."""

from __future__ import annotations

import json
import platform
import random
import secrets
import sys
import tempfile
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.boards import MAX_BOARDS, ROLES, Board, ResearchBoards
from octobrowse.evidence import capture_quote_anchor
from octobrowse.research import MAX_NOTE_CONTENT_CHARS, MAX_RESEARCH_NOTES, make_research_note
from octobrowse.research_archive import SUFFIX, ResearchLibrary, plan_research, read_research, write_research


def note(number: int, *, large: bool = False):
    quote = f"Observations for station {number} at sunrise. 🌊"
    if large:
        quote = quote.ljust(8000, "a")
    body = "A field note." + "x" * (MAX_NOTE_CONTENT_CHARS - len(quote) - 13 if large else 0)
    anchor = capture_quote_anchor("East " + quote + " West", quote)
    assert anchor and anchor.exact == quote
    return make_research_note(
        f"https://field.example.test/{number}", f"Station {number}", quote, body, note_id=f"note-{number}",
        now=1800000000 + number, anchors=[anchor.to_dict()],
    )


def capacity(root: Path):
    notes = tuple(note(i, large=True) for i in range(MAX_RESEARCH_NOTES))
    keys = [entry["id"] for entry in notes]
    boards = tuple(
        Board(f"Notebook {i}").add(keys[i:] + keys[:i], ROLES[i % len(ROLES)]) for i in range(MAX_BOARDS)
    )
    original = ResearchLibrary(notes, ResearchBoards(boards, MAX_BOARDS - 1))
    characters = sum(len(item["quote"]) + len(item["body"]) for item in notes)
    assert characters == MAX_NOTE_CONTENT_CHARS * MAX_RESEARCH_NOTES
    filename = root / ("library" + SUFFIX)
    password = secrets.token_urlsafe(32)
    start = perf_counter()
    assert write_research(original, filename, password) == MAX_RESEARCH_NOTES
    written = perf_counter()
    other = read_research(filename, password)
    read = perf_counter()
    selection = set(range(MAX_BOARDS))
    plan = plan_research(ResearchLibrary(), other)
    assert plan.merge({0}).notes == original.notes
    restored = plan.merge(selection)
    assert restored == original
    again = plan_research(restored, other)
    assert not again.additions and all(group.existing for group in again.groups)
    assert again.merge(selection) == original
    merged = perf_counter()
    return {
        "notes": len(notes), "boards": len(boards), "card_references": sum(len(b.cards) for b in boards),
        "quote_and_body_characters": characters, "anchors": sum(len(item["anchors"]) for item in notes),
        "encrypted_bytes": filename.stat().st_size, "exact_round_trip": True, "repeat_additions": 0,
        "seconds": {"write_and_verify": round(written - start, 4), "read": round(read - written, 4),
                    "merge_and_repeat": round(merged - read, 4)},
    }


def merge_cases(count: int = 500):
    rng = random.Random(400)
    pool = [note(i) for i in range(25)]

    def profile():
        records = tuple(dict(n, body=rng.choice(("Spring", "Fall"))) for n in rng.sample(pool, rng.randrange(1, 26)))
        ids = [item["id"] for item in records]
        names = rng.sample(["Birds", "Birds (2)", "Marsh", "Marsh (2)", "Coast", "Inlet"], rng.randrange(1, 7))
        books = tuple(
            Board(name).add(rng.sample(ids, rng.randrange(len(ids) + 1)), rng.choice(ROLES)) for name in names
        )
        return ResearchLibrary(records, ResearchBoards(books, rng.randrange(len(books))))

    conflicts = 0
    for _ in range(count):
        local, incoming = profile(), profile()
        plan = plan_research(local, incoming)
        conflicts += len(plan.conflicts)
        selected = set(rng.sample(range(len(plan.groups)), rng.randrange(1, len(plan.groups) + 1)))
        merged = plan.merge(selected)
        assert merged.notes[:len(local.notes)] == local.notes and merged.boards.current == local.boards.current
        assert merged.boards.boards[:len(local.boards.boards)] == local.boards.boards
        assert merged.boards.retain(merged.notes) == merged.boards
        assert len({entry["id"] for entry in merged.notes}) == len(merged.notes)
        assert len({b.name.casefold() for b in merged.boards.boards}) == len(merged.boards.boards)
        assert plan_research(merged, incoming).merge(selected) == merged
    return {"cases": count, "seed": 400, "different_edits_encountered": conflicts, "repeat_changes": 0}


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled.")
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps({"python": platform.python_version(), "merges": merge_cases(),
                          "capacity": capacity(Path(temp))}, indent=2))
