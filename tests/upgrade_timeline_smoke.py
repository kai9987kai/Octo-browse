"""Round-trip one disposable profile and two backup types through trusted 4.1 or 4.2 and 4.3 trees."""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASES = ("seed", "send", "legacy-edit", "merge", "rollback", "return")
OLD = {"seed", "legacy-edit", "rollback"}


def review(folder, library, pages, workspace, merged):
    from octobrowse.phrase_match import Phrases
    from octobrowse.phrase_timeline import scan_file
    from octobrowse.trail_transfer import prepare
    from octobrowse.transfer_review import omissions, review
    from octobrowse.workspace_plan import Present, plan

    entries = pages.snapshot()
    source = workspace["tabs"][0]["url"]
    query = Phrases("14 cm", "19 cm")
    result = scan_file(folder / "saved-pages.sqlite", query, url=source)
    history, = result.sources
    assert [item.copy_id for item in history.editions] == [p.id for p in entries]
    assert [item.counts for item in history.editions] == ([(1, 0), (0, 0), (0, 1)] if merged else [(1, 0), (0, 1)])
    for edition, copy in zip(history.editions, entries, strict=True):
        assert edition.verify(copy) == copy
        for i, count in enumerate(edition.counts):
            if count:
                span = edition.locate(copy, query, i)
                assert copy.page.text[span.start:span.end] == query.needles[i]
    data = prepare(library.boards.boards[0], library, entries)
    suggestions = review(data.scan, [0])
    full = suggestions.options[-1]
    chosen = suggestions.fixed.union(full.added)
    assert not omissions(data.scan, suggestions.events, chosen).missing
    assert suggestions.events.count() == full.retained == 1
    current = plan(workspace, [Present(0, source, sleeping=True)])
    assert current.missing == (1,) and current.choose([1], complete_pairs=True).pairs == 1
    assert pages.snapshot() == entries
    return dict(saved_order=[p.id for p in entries], changes=full.retained, missing_tabs=len(current.missing))


def inspect(tree: Path, folder: Path, phase: str, password: str, expected: str) -> dict:
    # Load the shared fixture helpers by file name. Only the selected tree provides application code.
    sys.path.insert(0, str(ROOT / "tests"))
    import upgrade_trails_smoke as fixture

    sys.path.insert(0, str(tree))
    import main
    from octobrowse.research_archive import ResearchLibrary
    from octobrowse.saved_pages import SavedPages
    from octobrowse.version import __version__

    assert Path(main.__file__).resolve().parent == tree and __version__ == expected
    if phase == "seed":
        fixture.seed(folder, password)
    store = main.IsolatedSettingsStore(folder)
    before = store.path.read_bytes()
    settings, history, *rest = store.load()
    assert not history and settings.pinned_commands == ("Cortex Research Lab",)
    assert settings.theme == "blue" and settings.reader_style.size == 22
    assert rest[3]["active_index"] == 1 and rest[3]["tabs"][0]["pinned"]
    workspace, = rest[-1]
    assert workspace["tabs"] == rest[3]["tabs"] and rest[3]["tabs"][0]["split"]["share"] == 448
    local = ResearchLibrary(tuple(rest[1]), settings.boards)
    assert local.notes[0]["body"] == fixture.ORIGINAL and local.notes[0]["anchors"][0]["exact"] == fixture.EARLY
    if phase == "legacy-edit":
        fixture.legacy_edit(folder, password, local)
    extra = {}
    with SavedPages(folder / "saved-pages.sqlite") as pages:
        if phase not in OLD:
            local = fixture.use_42(folder, phase, password, local, pages)
        merged = phase in {"merge", "rollback", "return"}
        rows = pages.snapshot()
        assert pages.latest(fixture.SOURCE).id == 2 and pages.latest(fixture.SOURCE).page.text == fixture.CURRENT
        assert [p.id for p in rows] == ([1, 4, 2] if merged else [1, 2])
        if merged:
            assert len(local.notes) == len(local.boards.boards) == 2
            assert local.notes[1]["body"] == fixture.OTHER
            assert local.boards.boards[1].cards[0].note_id == local.notes[1]["id"]
        if phase not in OLD:
            extra = review(folder, local, pages, workspace, merged)
    rest[1], settings.boards = list(local.notes), local.boards
    store.save(settings, *rest)
    current = store.path.read_bytes()
    assert password.encode() not in current
    if phase != "merge":
        assert current == before
    preferences = (folder / "cortex-preferences-v1.json").read_bytes()
    return dict(phase=phase, version=__version__, settings_sha256=hashlib.sha256(current).hexdigest(),
                preferences_sha256=hashlib.sha256(preferences).hexdigest(), copies=len(rows), current_version=2,
                notes=len(local.notes), boards=len(local.boards.boards), **extra)


def run(reference: Path, version: str) -> list[dict]:
    sys.path.insert(0, str(ROOT))
    from tests.upgrade_cortex_smoke import child

    if reference == ROOT or not (reference / "main.py").is_file() or version not in ("4.1", "4.2"):
        raise ValueError("Supply a separate, trusted 4.1 or 4.2 tree.")
    with tempfile.TemporaryDirectory(prefix="octo-timeline-upgrade-") as folder:
        password = secrets.token_urlsafe(24)
        results = []
        for phase in PHASES:
            tree = reference if phase in OLD else ROOT
            expected = version if phase in OLD else "4.3"
            results.append(child(tree, [str(Path(__file__).resolve()), "--child"],
                                 [str(tree), folder, phase, password, expected]))
        assert len({r["preferences_sha256"] for r in results}) == 1
        for subset in (results[:3], results[3:]):
            assert len({r["settings_sha256"] for r in subset}) == 1
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, nargs="?")
    parser.add_argument("--version", default="4.2", choices=["4.1", "4.2"])
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    if args.child:
        tree, directory, phase, secret, expected = json.load(sys.stdin)
        profile = Path(directory).resolve(strict=True)
        if (profile.parent != Path(tempfile.gettempdir()).resolve()
                or not profile.name.startswith("octo-timeline-upgrade-")
                or phase not in PHASES or expected not in ("4.1", "4.2", "4.3")):
            raise ValueError("Use a disposable profile.")
        print(json.dumps(inspect(Path(tree).resolve(strict=True), profile, phase, secret, expected)))
    elif args.reference:
        print(json.dumps(run(args.reference.resolve(strict=True), args.version), indent=2))
    else:
        parser.error("Supply a trusted reference directory.")
