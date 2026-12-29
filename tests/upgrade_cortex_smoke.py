"""Verify in-place 4.0 roundtrips and optional bidirectional UI transfers with a trusted reference tree.

No personal profile is used. Never point this script at untrusted executable code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://field.test/a"
TITLE = "岸辺 · Estuary 🌊"
SPLIT = {"partner": 1, "layout": "rows", "share": 435}
PINS = ("Compare Pane Text", "Research Boards")
PAGE = "Field notes.\n\nThe survey counted 42 nests on the east jetty.\n\nÉtude du marais 鸟"
SAVED = (PAGE, PAGE.replace("42", "37"), PAGE)


def seed(profile: Path, secret: str) -> None:
    from main import BrowserSettings, HistoryDatabase, IsolatedSettingsStore
    from octobrowse.library_index import LibraryIndex
    from octobrowse.page_archive import write_backup
    from octobrowse.readability import ReadablePage
    from octobrowse.reader import ReaderStyle
    from octobrowse.research_archive import write_research
    from octobrowse.saved_pages import SavedPages
    from octobrowse.session import make_session_snapshot
    from octobrowse.version import __version__
    from octobrowse.workspaces import make_workspace
    from tests.test_research_archive import example

    assert __version__ == "4.0" and not any(profile.iterdir())
    library = example()
    settings = BrowserSettings(
        theme="blue", search_engine="duckduckgo", homepage=URL, https_only=True, gpc_enabled=False,
        block_third_party_cookies=True, hibernation_minutes=18, compact_rail=True, board_highlights=False,
        reader_style=ReaderStyle("sepia", "mono", "wide", "loose", 23), pinned_commands=PINS, boards=library.boards,
    )
    tabs = [{"url": URL, "title": TITLE, "pinned": True, "split": SPLIT},
            {"url": URL, "title": "Same URL, other pane"}, {"url": URL + "#chart", "title": "Map"}]
    workspace = make_workspace(TITLE, tabs, 1, now=456)
    workspace["id"] = "migration-field-survey"
    store = IsolatedSettingsStore(profile)
    store.save(
        settings, [URL], list(library.notes), ["Visit again"], make_session_snapshot(tabs, 1),
        [URL + "#chart"], {"https://field.test": {"Geolocation": False}}, {"field.test": {"images": False}},
        [{"url": URL, "file": "paper.txt", "status": "complete", "time": 99.0}],
        {"Sample": {"permissions": [], "sha256": "1" * 64}}, [workspace],
    )
    assert write_research(library, profile / "boards.octoresearch", secret) == len(library.notes)
    history = HistoryDatabase(profile)
    history.record_visit(URL, 100.0)
    history.record_visit(URL, 110.0)
    history.set_title(URL, TITLE)
    with LibraryIndex(profile / "library.sqlite") as index:
        index.rebuild(notes=library.notes, history=history.load(), workspaces=[workspace])
    history.close()
    with SavedPages(profile / "saved-pages.sqlite") as pages:
        for stamp, text in zip((180, 90, 240), SAVED, strict=True):
            pages.save(ReadablePage(text, TITLE, URL), private=False, now=stamp)
        assert write_backup(pages, profile / "reports.octopages") == 3
        assert write_backup(pages, profile / "protected.octopagesx", password=secret) == 3


def inspect(profile: Path, phase: str, secret: str) -> dict:
    from main import HistoryDatabase, IsolatedSettingsStore
    from octobrowse.library_index import LibraryIndex
    from octobrowse.page_archive import plan_restore, read_backup, write_backup
    from octobrowse.reader import ReaderStyle
    from octobrowse.research_archive import ResearchLibrary, read_research
    from octobrowse.saved_pages import SavedPages
    from octobrowse.version import __version__

    assert not any(".cortex" in name for name in sys.modules)
    if phase == "seed":
        seed(profile, secret)
    store = IsolatedSettingsStore(profile)
    previous = store.path.read_bytes()
    settings, old_history, *rest = store.load()
    assert not old_history and not settings.python_automation_enabled and settings.https_only
    assert settings.reader_style == ReaderStyle("sepia", "mono", "wide", "loose", 23)
    assert settings.pinned_commands == PINS and settings.compact_rail and not settings.board_highlights
    notes, snapshot, workspaces = rest[1], rest[3], rest[-1]
    assert len(notes) == 3 and len(settings.boards.boards) == 2 and len(workspaces) == 1
    assert snapshot["tabs"][0]["split"] == SPLIT and snapshot["tabs"][0]["pinned"]
    assert workspaces[0]["tabs"] == snapshot["tabs"] and snapshot["active_index"] == 1
    assert notes[0]["anchors"][0]["exact"] == "Étude du marais 鸟"
    assert read_research(profile / "boards.octoresearch", secret) == ResearchLibrary(tuple(notes), settings.boards)
    history = HistoryDatabase(profile)
    visits = history.load()
    history.close()
    assert visits == [{"url": URL, "title": TITLE, "visits": 2, "last_visit": 110.0}]
    with LibraryIndex(profile / "library.sqlite") as index:
        before = index._connection.total_changes
        index.rebuild(notes=notes, history=visits, workspaces=workspaces)
        assert index._connection.total_changes == before
        assert index.search("marais", kind="Note")[0].source_id == notes[0]["id"]
    plain = profile / "reports.octopages"
    protected = profile / "protected.octopagesx"
    archive = read_backup(plain)
    assert read_backup(protected, password=secret) == archive
    with SavedPages(profile / "saved-pages.sqlite") as pages:
        rows = pages.snapshot()
        assert tuple(item.page.text for item in rows) == SAVED and [item.id for item in rows] == [1, 2, 3]
        assert [item.saved_at for item in rows] == [180, 90, 240]
        assert pages.latest(URL) == rows[-1] and pages.search("37 nests")[0].id == 2
        assert not plan_restore(rows, archive).sources[0].missing
        copy = profile / (phase + ".octopages")
        assert write_backup(pages, copy) == 3 and plain.read_bytes() == copy.read_bytes()
    with SavedPages(enable_fts=False) as scratch:
        plan = plan_restore((), archive)
        changes = scratch.restore((), plan.order({s.key for s in plan.sources}))
        assert tuple(item.page.text for item in scratch.snapshot()) == SAVED
        assert scratch.undo_restore(changes) == 3 and not scratch.snapshot()
    sidecar = profile / "cortex-preferences-v1.json"
    assert sidecar.exists() == (phase in {"rollback", "return"})
    if phase in {"enabled", "return"}:
        from octobrowse.cortex.feedback import Cue, Reward, Vote
        from octobrowse.cortex.ranking import Order, Request, analyze
        from octobrowse.cortex.sources import Document, Selection
        from octobrowse.cortex.storage import Store, workspace_key

        choice = Selection("upgrade", tuple(Document.saved("upgrade", item, 300) for item in rows))
        result = analyze(Request(1, choice, "How many nests did the survey count?", Order.SIMPLE))
        assert result.graph.differences and result.graph.repeated
        assert all(choice.resolves(r.part) for r in result.ranked)
        prefs = Store(profile)
        scope = workspace_key(workspaces[0]["id"])
        previous_state = prefs.read()
        if phase == "enabled":
            changed = previous_state.update(scope, Reward(Cue.NUMBER, Vote.HELPFUL, 3))
            prefs.replace(previous_state, changed)
            assert prefs.read() == changed
        else:
            assert previous_state.state(scope).count == 1
            prefs.reset()
            assert not sidecar.exists()
    else:
        assert not any(".cortex" in name for name in sys.modules)
    store.save(settings, *rest)
    assert previous == store.path.read_bytes() and secret.encode() not in previous
    return {"phase": phase, "version": __version__, "settings_fields": len(json.loads(previous)),
            "settings_sha256": hashlib.sha256(previous).hexdigest(),
            "archive_sha256": hashlib.sha256(plain.read_bytes()).hexdigest(),
            "sidecar": sidecar.is_file(), "boards": 2, "notes": len(notes), "saved": len(rows), "index_writes": 0,
            "workspace_split": snapshot["tabs"][0]["split"], "restore_undo": True}


def child(tree: Path, code: list[str], payload: list) -> dict:
    done = subprocess.run([sys.executable, "-I", "-B", *code], input=json.dumps(payload).encode("ascii"),
                          cwd=tree, capture_output=True, timeout=220)
    if done.returncode:
        raise RuntimeError(done.stderr[-1250:].decode("utf-8", "replace"))
    return json.loads(done.stdout.splitlines()[-1])


def transfer(source: Path, target: Path, pages_first: bool) -> dict:
    with tempfile.TemporaryDirectory(prefix="octo-transfer-") as tmp:
        password = secrets.token_urlsafe(24)
        expected = None
        for phase, tree in [("export", source), ("import", target), ("reopen", source)]:
            args = [str(tree / "tests/transfer_smoke.py"), "--child"]
            result = child(tree, args, [tmp, password, phase, pages_first])
            if expected is None:
                expected = result["data"]
            assert expected == result["data"]
        return {"pages_first": pages_first, "identity_after_export_import_and_reopen": expected}


def run(legacy: Path, ui: bool = False) -> dict:
    if sys.flags.optimize or ROOT == legacy:
        raise ValueError("Use an unoptimized interpreter and a separate trusted OctoBrowse 4.0 source tree.")
    phases = []
    with tempfile.TemporaryDirectory(prefix="octo-upgrade40-") as tmp:
        password = secrets.token_urlsafe(24)
        for phase in ("seed", "disabled", "enabled", "rollback", "return", "clean"):
            tree = legacy if phase in ("seed", "rollback", "clean") else ROOT
            result = child(tree, [str(Path(__file__).resolve()), "--child"], [str(tree), tmp, phase, password])
            phases.append(result)
        assert all(len({p[key] for p in phases}) == 1 for key in ("settings_sha256", "archive_sha256"))
        assert [p["sidecar"] for p in phases] == [False, False, True, True, False, False]
    report = {"roundtrip": phases}
    if ui:
        report["from_40"] = transfer(legacy, ROOT, True)
        report["to_40"] = transfer(ROOT, legacy, False)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("legacy", type=Path, nargs="?")
    cli.add_argument("--ui", action="store_true")
    cli.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    options = cli.parse_args()
    if options.child:
        source, directory, operation, key = json.load(sys.stdin)
        workspace = Path(directory).resolve(strict=True)
        if (workspace.parent != Path(tempfile.gettempdir()).resolve()
                or not workspace.name.startswith("octo-upgrade40-")):
            raise ValueError("An isolated profile is required.")
        if operation not in {"seed", "disabled", "enabled", "rollback", "return", "clean"}:
            raise ValueError("Invalid phase.")
        sys.path.insert(0, source)
        print(json.dumps(inspect(workspace, operation, key)))
    elif options.legacy:
        print(json.dumps(run(options.legacy.resolve(strict=True), options.ui), indent=2))
    else:
        cli.error("Provide a trusted 4.0 reference tree.")
