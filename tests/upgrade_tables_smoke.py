"""Round-trip a temporary research profile through 4.1–4.5 and 4.6, including independent table files."""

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
import upgrade_maps_smoke as maps  # noqa: E402

VERSIONS = (*maps.VERSIONS, maps.CURRENT)
PREFIX = "octo-tables-"
CURRENT = "4.6"
PHASES = maps.numbers.timeline.PHASES
OLD = maps.numbers.timeline.OLD


def inspect(tree: Path, folder: Path, phase: str, password: str, version: str) -> dict:
    result = maps.inspect(tree, folder, phase, password, version)
    if phase == "seed":
        return result
    snapshots = (folder / "spring.octotable", folder / "summer.octotable")
    if phase not in OLD:
        from octobrowse.mix_check import compare_rates
        from octobrowse.post_lesson import rates
        from octobrowse.table_files import pack, read
        from octobrowse.table_match import align, common

        pair = rates()
        if phase == "send":
            for path, t in zip(snapshots, pair, strict=True):
                with path.open("xb") as stream:
                    stream.write(pack(t).encode())
        restored = tuple(read(path) for path in snapshots)
        assert restored == pair
        keys, hits, totals, duration = common(*restored)
        join = align(*restored, (keys,))
        assert compare_rates(join, hits, totals).reversal
        assert join.values(duration)[-1].delta.amount == 0
    result["tables"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in snapshots}
    return result


def run(reference: Path, version: str) -> list:
    sys.path.insert(0, str(ROOT))
    from tests.upgrade_cortex_smoke import child

    if reference == ROOT or not (reference / "main.py").is_file() or version not in VERSIONS:
        raise ValueError("Supply a separate trusted reference tree.")
    with tempfile.TemporaryDirectory(prefix=PREFIX) as folder:
        password = secrets.token_urlsafe(24)
        results = []
        for phase in PHASES:
            tree, expected = (reference, version) if phase in OLD else (ROOT, CURRENT)
            results.append(child(tree, [str(HERE), "--child"], [str(tree), folder, phase, password, expected]))
        assert len({item["preferences_sha256"] for item in results}) == 1
        for key in ("round_trip", "maps", "tables"):
            assert all(item[key] == results[1][key] for item in results[1:])
        for subset in (results[:3], results[3:]):
            assert len({item["settings_sha256"] for item in subset}) == 1
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, nargs="?")
    parser.add_argument("--version", choices=VERSIONS, default="4.5")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    if args.child:
        tree, directory, phase, password, version = json.load(sys.stdin)
        profile = Path(directory).resolve(strict=True)
        if (profile.parent != Path(tempfile.gettempdir()).resolve() or not profile.name.startswith(PREFIX)
                or phase not in PHASES or version not in (*VERSIONS, CURRENT)):
            raise ValueError("Use a disposable profile.")
        print(json.dumps(inspect(Path(tree).resolve(strict=True), profile, phase, password, version)))
    elif args.reference:
        print(json.dumps(run(args.reference.resolve(strict=True), args.version), indent=2))
    else:
        parser.error("Supply a trusted reference directory.")
