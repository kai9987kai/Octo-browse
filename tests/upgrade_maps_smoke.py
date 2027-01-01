"""Round-trip through a trusted 4.1–4.4 checkout. Only interact with disposable profiles."""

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
sys.path.insert(0, str(HERE.parent))
import upgrade_numbers_smoke as numbers  # noqa: E402

VERSIONS = (*numbers.VERSIONS, "4.4")
PREFIX = "octo-maps-upgrade-"
CURRENT = "4.5"


def round_trip(folder: Path, phase: str, password: str) -> dict:
    from octobrowse.page_archive import read_backup, write_backup
    from octobrowse.saved_pages import SavedPages

    plain = folder / "guide.octopages"
    protected = folder / "guide.octopagesx"
    folded = folder / "counts.html"
    reversed_pair = folder / "order.html"
    with SavedPages(folder / "saved-pages.sqlite") as store:
        if phase == "send":
            from octobrowse.ridge_lesson import guides

            for copy in guides():
                store.save(copy.page, private=False, now=copy.saved_at)
            write_backup(store, plain)
            write_backup(store, protected, password=password)
        current = store.snapshot()
        assert len(current) == 6
        versions = tuple((p.page, p.saved_at) for p in current)
        for archive in (read_backup(plain), read_backup(protected, password=password)):
            assert tuple((p.page, p.saved_at) for p in archive) == versions
        if phase not in numbers.timeline.OLD:
            from octobrowse.revision_map import scan_file
            from octobrowse.revision_report import Report
            from octobrowse.ridge_lesson import FOLD, GLASS, RIDGE, TURN, guides

            assert tuple((p.page, p.saved_at) for p in guides()) == versions
            chart = scan_file(store.path, RIDGE, tuple(p.id for p in current))
            rows = {track.text: i for i, track in enumerate(chart.tracks)}
            assert chart.tracks[rows[GLASS]].counts(6) == (1, 1, 0, 0, 1, 1)
            place = chart.locate(current[-1], rows[FOLD], 5, 2)
            assert current[-1].page.text[place.start:place.end] == FOLD
            proof = chart.tracks[rows[TURN]].endpoints
            assert proof and (proof.before, proof.after) == (0, 5)
            for file, report in ((folded, Report(chart, rows[FOLD])),
                                 (reversed_pair, Report(chart, rows[TURN], proof, identify=True))):
                if phase == "send":
                    with file.open("xb") as out:
                        out.write(report.html().encode())
                assert report.matches(file)
            assert RIDGE.encode() not in folded.read_bytes() and FOLD.encode() not in folded.read_bytes()
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (plain, protected, folded, reversed_pair)}


def inspect(tree: Path, folder: Path, phase: str, password: str, version: str):
    # The previous test loads the app from tree alone and checks the exact path and version.
    result = numbers.inspect(tree, folder, phase, password, version)
    if phase != "seed":
        profile = folder / "ridge"
        profile.mkdir(exist_ok=True)
        result["maps"] = round_trip(profile, phase, password)
    return result


def run(reference, version):
    sys.path.insert(0, str(ROOT))
    from tests.upgrade_cortex_smoke import child

    if reference == ROOT or not (reference / "main.py").is_file() or version not in VERSIONS:
        raise ValueError("Supply a separate trusted reference tree.")
    with tempfile.TemporaryDirectory(prefix=PREFIX) as folder:
        password = secrets.token_urlsafe(24)
        results = []
        for phase in numbers.timeline.PHASES:
            tree, expected = (reference, version) if phase in numbers.timeline.OLD else (ROOT, CURRENT)
            results.append(child(tree, [str(HERE), "--child"], [str(tree), folder, phase, password, expected]))
        assert len({item["preferences_sha256"] for item in results}) == 1
        for key in ("round_trip", "maps"):
            assert all(item[key] == results[1][key] for item in results[1:])
        for subset in (results[:3], results[3:]):
            assert len({item["settings_sha256"] for item in subset}) == 1
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, nargs="?")
    parser.add_argument("--version", choices=VERSIONS, default="4.4")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    if args.child:
        tree, directory, phase, password, version = json.load(sys.stdin)
        profile = Path(directory).resolve(strict=True)
        if (profile.parent != Path(tempfile.gettempdir()).resolve() or not profile.name.startswith(PREFIX)
                or phase not in numbers.timeline.PHASES or version not in (*VERSIONS, CURRENT)):
            raise ValueError("Use a disposable profile.")
        print(json.dumps(inspect(Path(tree).resolve(strict=True), profile, phase, password, version)))
    elif args.reference:
        print(json.dumps(run(args.reference.resolve(strict=True), args.version), indent=2))
    else:
        parser.error("Supply a trusted reference directory.")
