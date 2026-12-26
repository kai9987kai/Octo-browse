"""Verify an in-place upgrade of *synthetic* data from a trusted 3.7 checkout.

The only argument is the trusted old source directory. The child interpreter
imports it to write fresh data under a temporary directory. Neither launch
path instantiates a normal browser profile or reads a user's settings.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://migration.example.test/field?year=2026"
QUOTE = "The river flooded."
TITLE = "Straße · field report"


def seed(folder: Path) -> None:
    from main import BrowserSettings, HistoryDatabase, IsolatedSettingsStore
    from octobrowse.evidence import capture_quote_anchor
    from octobrowse.library_index import LibraryIndex
    from octobrowse.research import make_research_note
    from octobrowse.session import make_session_snapshot
    from octobrowse.version import __version__
    from octobrowse.workspaces import make_workspace

    assert __version__ == "3.7", __version__
    settings = BrowserSettings(
        theme="dark", search_engine="duckduckgo", homepage=URL, https_only=True, gpc_enabled=False,
        block_third_party_cookies=True, hibernation_minutes=18,
    )
    anchor = capture_quote_anchor(f"In June. {QUOTE} Birds returned in July.", QUOTE)
    note = make_research_note(URL, TITLE, QUOTE, "Review in spring.", now=120, anchors=[anchor.to_dict()])
    tabs = [
        {"url": URL, "title": TITLE, "pinned": True},
        {"url": URL + "#notes", "title": "Evidence", "pinned": False},
        {"url": URL, "title": "Revisit", "pinned": False},
    ]
    workspace = make_workspace("Field work", tabs, 2, now=250)
    store = IsolatedSettingsStore(folder)
    store.save(
        settings, [URL], [note], ["Review counts"], make_session_snapshot(tabs, 2),
        [URL + "#new"], {"https://migration.example.test": {"Geolocation": False}},
        {"migration.example.test": {"images": False}},
        [{"url": URL, "file": "synthetic.txt", "status": "complete", "time": 200.0}],
        {"Example": {"permissions": [], "sha256": "0" * 64}}, [workspace],
    )
    history = HistoryDatabase(folder)
    history.record_visit(URL, 100.0)
    history.record_visit(URL, 200.0)
    history.set_title(URL, TITLE)
    with LibraryIndex(folder / "library.sqlite") as index:
        index.rebuild(notes=[note], history=history.load(), workspaces=[workspace])
        assert index.search("flooded")[0].source_id == note["id"]
    history.close()


def inventory(directory: Path) -> dict[str, set[str]]:
    """Compare feature entries and the labels registered by the original class."""
    tree = ast.parse((directory / "main.py").read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "OctoBrowse")
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "feature_catalog")
    catalog = ast.literal_eval(next(node.value for node in ast.walk(method) if isinstance(node, ast.Return)))
    items = {"features": {item for group in catalog.values() for item in group}, "menus": set(), "commands": set()}
    for node in ast.walk(cls):
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if name.endswith("._add_menu_action"):
                items["menus"].add(ast.unparse(node.args[1]))
            elif name == "BrowserCommand":
                items["commands"].add(ast.unparse(node.args[0]))
    return items


def verify(folder: Path) -> dict:
    from main import HistoryDatabase, IsolatedSettingsStore
    from octobrowse.library_index import LibraryIndex
    from octobrowse.readability import ReadablePage
    from octobrowse.saved_pages import SavedPages

    store = IsolatedSettingsStore(folder)
    previous = json.loads(store.path.read_text(encoding="utf-8"))
    settings, _history, *collections = store.load()
    assert not settings.compact_rail
    assert settings.theme == "dark" and settings.homepage == URL
    notes, session, workspaces = collections[1], collections[3], collections[-1]
    assert notes[0]["anchors"][0]["exact"] == QUOTE
    assert session["active_index"] == 2 and len(session["tabs"]) == 3 and session["tabs"][0]["pinned"]
    assert [tab["url"] for tab in session["tabs"]] == [URL, URL + "#notes", URL]
    assert workspaces[0]["tabs"] == session["tabs"]
    history = HistoryDatabase(folder)
    visits = history.load()
    assert visits == [{"url": URL, "title": TITLE, "visits": 2, "last_visit": 200.0}]
    history.close()
    with LibraryIndex(folder / "library.sqlite") as index:
        assert index.search("strasse", kind="Note")[0].source_id == notes[0]["id"]
        before = index._connection.total_changes
        index.rebuild(notes=notes, history=visits, workspaces=workspaces)
        assert index._connection.total_changes == before
        assert index.search("flooded")[0].source_id == notes[0]["id"]
    assert not (folder / "saved-pages.sqlite").exists()
    with SavedPages(folder / "saved-pages.sqlite") as pages:
        assert pages.usage().copies == 0
        pages.save(ReadablePage("A later observation.", TITLE, URL), private=False)
    settings.compact_rail = True
    store.save(settings, *collections)
    current = json.loads(store.path.read_text(encoding="utf-8"))
    assert current.pop("compact_rail") is True
    assert current == previous, [k for k in set(current) | set(previous) if current.get(k) != previous.get(k)]
    assert store.load()[0].compact_rail
    return {
        "unchanged_legacy_settings_fields": len(previous),
        "session_tabs": len(session["tabs"]), "active_index": session["active_index"], "workspaces": len(workspaces),
        "anchored_notes": len(notes), "history_visits": visits[0]["visits"],
        "unchanged_index_refresh_writes": 0, "separate_saved_pages": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_source", type=Path)
    args = parser.parse_args()
    old = args.trusted_source.resolve(strict=True)
    before, after = inventory(old), inventory(ROOT)
    counts = {}
    for kind, labels in before.items():
        missing = sorted(labels - after[kind])
        if missing or not labels:
            raise AssertionError(f"Check {kind} for missing entries {missing}")
        counts[kind] = {"before": len(labels), "after": len(after[kind]), "missing": missing}
    with tempfile.TemporaryDirectory(prefix="octobrowse-upgrade-") as state:
        subprocess.run([
            sys.executable, "-I", "-c",
            "import runpy, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
            "runpy.run_path(sys.argv[2])['seed'](Path(sys.argv[3]))",
            str(old), str(Path(__file__).resolve()), state,
        ], check=True, timeout=45)
        sys.path.insert(0, str(ROOT))
        result = verify(Path(state))
    print(json.dumps({"baseline": "3.7", "label_inventory": counts, "profile": result}, indent=2))


if __name__ == "__main__":
    main()
