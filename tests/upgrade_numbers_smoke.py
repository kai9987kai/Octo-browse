"""Check old-to-new transfer and a new-to-old-to-new workspace, profile, archive and number report."""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve()
VERSIONS = ("4.1", "4.2", "4.3")
sys.path.insert(0, str(HERE.parent))
import upgrade_timeline_smoke as timeline  # noqa: E402


def basket_round_trip(folder: Path, phase: str, secret: str) -> dict:
    """Keep a second, wholly synthetic 4.4-created profile separate from the historical edit fixture."""
    from main import BrowserSettings, IsolatedSettingsStore
    from octobrowse.page_archive import read_backup, write_backup
    from octobrowse.saved_pages import SavedPages
    from octobrowse.session import make_session_snapshot
    from octobrowse.workspaces import workspace_to_markdown

    archive = folder / "trip.octopagesx"
    report = folder / "time.html"
    settings = IsolatedSettingsStore(folder)
    if phase == "send":
        from octobrowse.ferry_lesson import FERRY, SHUTTLE, notices
        from octobrowse.link_basket import Basket

        basket, receipt = Basket().collect([FERRY, SHUTTLE, FERRY], "Pasted")
        assert receipt.duplicates == 1
        workspace = basket.workspace("Ferry · 潮", now=132)
        settings.save(BrowserSettings(), [], [], [], make_session_snapshot(workspace["tabs"], 1),
                      [], {}, {}, [], {}, [workspace])
        with SavedPages(folder / "saved-pages.sqlite") as store:
            for copy in notices():
                store.save(copy.page, private=False, now=copy.saved_at)
            write_backup(store, archive, password=secret)
    before = settings.path.read_bytes()
    prefs, history, *rest = settings.load()
    workspace, = rest[-1]
    assert not history and workspace["name"] == "Ferry · 潮" and workspace["tabs"] == rest[3]["tabs"]
    assert len(workspace["tabs"]) == 2 and rest[3]["active_index"] == 1
    assert not prefs.pinned_commands and secret.encode() not in before
    settings.save(prefs, *rest)
    assert settings.path.read_bytes() == before
    with SavedPages(folder / "saved-pages.sqlite") as store:
        pages = store.snapshot()
        restored = read_backup(archive, password=secret)
        assert len(pages) == len(restored) == 9
        assert [(p.saved_at, p.page) for p in pages] == [(p.saved_at, p.page) for p in restored]
        if phase not in timeline.OLD:
            from octobrowse.link_basket import Basket, pasted
            from octobrowse.measurements import parse
            from octobrowse.number_report import Report
            from octobrowse.number_series import Series
            from octobrowse.number_trails import scan

            urls = pasted(workspace_to_markdown(workspace), markdown=True)
            selection, _ = Basket().collect(urls, "Workspace")
            data = scan(SavedPages.read_sources(store.path, selection.urls), "Crossing time")
            assert data.copies == 9 and len(data.sources) == 2
            view = Series.select(data, data.sources[0], parse("75 min"))
            assert view.crossings() == (2,) and view.rows[0].trail.changes() == (2, 6)
            document = Report(view, identify=True)
            if phase == "send":
                with report.open("xb") as stream:
                    stream.write(document.html().encode("utf-8"))
            assert document.matches(report)
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (settings.path, archive, report)}


def inspect(tree: Path, profile: Path, phase: str, secret: str, version: str) -> dict:
    result = timeline.inspect(tree, profile, phase, secret, version)
    if phase != "seed":
        folder = profile / "second"
        folder.mkdir(exist_ok=True)
        result["round_trip"] = basket_round_trip(folder, phase, secret)
    return result


def run(reference: Path, version: str) -> list[dict]:
    sys.path.insert(0, str(ROOT))
    from tests.upgrade_cortex_smoke import child

    if reference == ROOT or not (reference / "main.py").is_file() or version not in VERSIONS:
        raise ValueError("Supply a separate trusted reference tree.")
    with tempfile.TemporaryDirectory(prefix="octo-number-upgrade-") as folder:
        password = secrets.token_urlsafe(24)
        results = []
        for phase in timeline.PHASES:
            tree = reference if phase in timeline.OLD else ROOT
            expected = version if phase in timeline.OLD else "4.4"
            results.append(child(tree, [str(HERE), "--child"], [str(tree), folder, phase, password, expected]))
        assert len({item["preferences_sha256"] for item in results}) == 1
        assert all(item["round_trip"] == results[1]["round_trip"] for item in results[1:])
        for subset in (results[:3], results[3:]):
            assert len({item["settings_sha256"] for item in subset}) == 1
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, nargs="?")
    parser.add_argument("--version", choices=VERSIONS, default="4.3")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    if args.child:
        tree, directory, phase, password, version = json.load(sys.stdin)
        profile = Path(directory).resolve(strict=True)
        if (profile.parent != Path(tempfile.gettempdir()).resolve()
                or not profile.name.startswith("octo-number-upgrade-")
                or phase not in timeline.PHASES or version not in (*VERSIONS, "4.4")):
            raise ValueError("Use a disposable profile.")
        print(json.dumps(inspect(Path(tree).resolve(strict=True), profile, phase, password, version)))
    elif args.reference:
        print(json.dumps(run(args.reference.resolve(strict=True), args.version), indent=2))
    else:
        parser.error("Supply a trusted reference directory.")
