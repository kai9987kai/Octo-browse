"""Round-trip a synthetic profile and both backup formats with a separate trusted v4.1 tree."""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://tide.example.test/reading?day=fri"
EARLY = "The tide gauge read 14 cm on Friday."
CURRENT = "The tide gauge read 19 cm on Friday."
NAME = "Marée · 潮位"
ORIGINAL = "Original annotation"
OTHER = "Independently edited in 4.1"


def seed(folder: Path, password: str) -> None:
    from main import BrowserSettings, IsolatedSettingsStore
    from octobrowse.boards import Board, ResearchBoards
    from octobrowse.cortex.feedback import Cue, Reward, Vote
    from octobrowse.cortex.storage import Store, workspace_key
    from octobrowse.evidence import capture_quote_anchor
    from octobrowse.page_archive import write_backup
    from octobrowse.readability import ReadablePage
    from octobrowse.reader import ReaderStyle
    from octobrowse.research import make_research_note
    from octobrowse.research_archive import ResearchLibrary, write_research
    from octobrowse.saved_pages import SavedPages
    from octobrowse.session import make_session_snapshot
    from octobrowse.workspaces import make_workspace

    assert not any(folder.iterdir())
    written = "Field notes\n\n" + EARLY
    anchor = capture_quote_anchor(written, EARLY, offset=written.index(EARLY))
    note = make_research_note(SOURCE, NAME, EARLY, ORIGINAL, "selection", 120, "first", anchors=[anchor.to_dict()])
    board = Board(NAME).add([note["id"]])
    boards = ResearchBoards((board,))
    tabs = [{"url": SOURCE, "title": NAME, "pinned": True, "split": {"partner": 1, "layout": "rows", "share": 448}},
            {"url": SOURCE, "title": "Other pane"}]
    workspace = make_workspace(NAME, tabs, 1, now=121)
    workspace["id"] = "migration-water"
    settings = BrowserSettings(theme="blue", boards=boards, pinned_commands=("Cortex Research Lab",),
                               reader_style=ReaderStyle("sepia", "mono", "wide", "loose", 22))
    IsolatedSettingsStore(folder).save(settings, [SOURCE], [note], ["Visit once"], make_session_snapshot(tabs, 1),
                                       [SOURCE], {}, {}, [], {}, [workspace])
    write_research(ResearchLibrary((note,), boards), folder / "legacy.octoresearch", password)
    with SavedPages(folder / "saved-pages.sqlite") as store:
        for stamp, text in [(190, written), (150, CURRENT)]:
            store.save(ReadablePage(text, NAME, SOURCE), private=False, now=stamp)
        write_backup(store, folder / "legacy.octopages")
    prefs = Store(folder)
    state = prefs.read()
    prefs.replace(state, state.update(workspace_key(workspace["id"]), Reward(Cue.NUMBER, Vote.HELPFUL, 2)))


def use_42(folder: Path, phase: str, password: str, local, pages):
    from octobrowse.trail_pack import plan
    from octobrowse.trail_transfer import prepare, preview, read_pair, write_pair

    if phase == "send":
        files = read_pair(folder / "legacy.octoresearch", folder / "legacy.octopages", password)
        assert files.library == local
        data = prepare(local.boards.current, local, files.pages)
        assert data.scan.tracks[0].category == "earlier"
        assert plan(data.scan).selected == (0,)
        pair = data.select({"first"}, {0})
        write_pair(pair, folder, password)
        return local
    incoming = read_pair(folder / "edit.octoresearch", folder / "edit.octopagesx", password)
    review = preview(local, pages.snapshot(), incoming)
    if phase == "merge":
        assert review.new_notes == review.additions == len(review.research.conflicts) == 1
        assert review.after.boards.boards[1].name == NAME + " (2)"
        original = pages.snapshot()
        receipt = review.restore_pages(pages)
        assert pages.latest(SOURCE) == original[-1] and pages.undo_restore(receipt) == 1
        assert pages.snapshot() == original
        reapplied = review.restore_pages(pages)
        assert receipt.inserted == (3,) and reapplied.inserted == (4,)
    else:
        assert review.identical
    return review.after


def legacy_edit(folder: Path, password: str, local) -> None:
    from octobrowse.page_archive import plan_restore, read_backup, write_backup
    from octobrowse.readability import ReadablePage
    from octobrowse.research_archive import ResearchLibrary, read_research, write_research
    from octobrowse.saved_pages import SavedPages

    directory, = folder.glob("OctoBrowse Transfer *")
    library = read_research(directory / "Board.octoresearch", password)
    incoming = read_backup(directory / "Sources.octopagesx", password=password)
    assert library == local and len(incoming) == 1 and incoming[0].page.text.endswith(EARLY)
    changed = dict(library.notes[0], body=OTHER, updated_at=800.0)
    write_research(ResearchLibrary((changed,), library.boards), folder / "edit.octoresearch", password)
    with SavedPages(enable_fts=False) as scratch:
        plan = plan_restore((), incoming)
        scratch.restore((), plan.order({s.key for s in plan.sources}))
        scratch.save(ReadablePage("The revised reading is 17 cm.", NAME, SOURCE), private=False, now=420)
        write_backup(scratch, folder / "edit.octopagesx", password=password)


def inspect(folder: Path, phase: str, password: str) -> dict:
    from main import IsolatedSettingsStore
    from octobrowse.research_archive import ResearchLibrary
    from octobrowse.saved_pages import SavedPages
    from octobrowse.version import __version__

    assert __version__ == ("4.1" if phase in {"seed", "legacy-edit", "rollback"} else "4.2")
    if phase == "seed":
        seed(folder, password)
    store = IsolatedSettingsStore(folder)
    before = store.path.read_bytes()
    settings, history, *rest = store.load()
    assert not history and settings.pinned_commands == ("Cortex Research Lab",)
    assert settings.theme == "blue" and settings.reader_style.size == 22
    assert rest[3]["active_index"] == 1 and rest[3]["tabs"][0]["pinned"]
    assert rest[-1][0]["tabs"] == rest[3]["tabs"] and rest[3]["tabs"][0]["split"]["share"] == 448
    local = ResearchLibrary(tuple(rest[1]), settings.boards)
    assert local.notes[0]["body"] == ORIGINAL and local.notes[0]["anchors"][0]["exact"] == EARLY
    if phase == "legacy-edit":
        legacy_edit(folder, password, local)
    with SavedPages(folder / "saved-pages.sqlite") as saved:
        if phase in {"send", "merge", "return"}:
            local = use_42(folder, phase, password, local, saved)
        rows = saved.snapshot()
        assert saved.latest(SOURCE).id == 2 and saved.latest(SOURCE).page.text == CURRENT
        merged = phase in {"merge", "rollback", "return"}
        assert [p.id for p in rows] == ([1, 4, 2] if merged else [1, 2])
        if merged:
            assert len(local.notes) == len(local.boards.boards) == 2
            assert local.notes[1]["body"] == OTHER and local.boards.boards[1].cards[0].note_id == local.notes[1]["id"]
    rest[1], settings.boards = list(local.notes), local.boards
    store.save(settings, *rest)
    current = store.path.read_bytes()
    assert password.encode() not in current
    if phase != "merge":
        assert current == before
    prefs = (folder / "cortex-preferences-v1.json").read_bytes()
    return {"phase": phase, "version": __version__, "settings_sha256": hashlib.sha256(current).hexdigest(),
            "preferences_sha256": hashlib.sha256(prefs).hexdigest(), "copies": len(rows),
            "boards": len(local.boards.boards), "notes": len(local.notes), "current_version": 2}


def run(old: Path) -> list[dict]:
    from tests.upgrade_cortex_smoke import child

    if old == ROOT or sys.flags.optimize:
        raise ValueError("Use a separate, trusted v4.1 tree and an unoptimized interpreter.")
    with tempfile.TemporaryDirectory(prefix="octo-upgrade41-") as folder:
        password = secrets.token_urlsafe(24)
        results = []
        for phase in ("seed", "send", "legacy-edit", "merge", "rollback", "return"):
            tree = old if phase in {"seed", "legacy-edit", "rollback"} else ROOT
            entry = child(tree, [str(Path(__file__).resolve()), "--child"], [str(tree), folder, phase, password])
            results.append(entry)
        assert len({r["preferences_sha256"] for r in results}) == 1
        for subset in (results[:3], results[3:]):
            assert len({r["settings_sha256"] for r in subset}) == 1
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v41", type=Path, nargs="?")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        root, directory, step, secret = json.load(sys.stdin)
        profile = Path(directory).resolve(strict=True)
        if (profile.parent != Path(tempfile.gettempdir()).resolve() or not profile.name.startswith("octo-upgrade41-")
                or step not in {"seed", "send", "legacy-edit", "merge", "rollback", "return"}):
            raise ValueError("A disposable profile is required.")
        sys.path.insert(0, root)
        print(json.dumps(inspect(profile, step, secret)))
    elif args.v41:
        sys.path.insert(0, str(ROOT))
        print(json.dumps(run(args.v41.resolve(strict=True)), indent=2))
    else:
        parser.error("Supply the path of a trusted v4.1 source tree.")
