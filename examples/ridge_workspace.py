"""Build a fictional pair of ordinary Saved Pages backups and trace the missing middle editions."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.backup_review import local  # noqa: E402
from examples.map_guide import fixtures  # noqa: E402
from examples.revision_map import sources  # noqa: E402
from octobrowse.page_archive import plan_restore, read_backup, write_backup  # noqa: E402
from octobrowse.revision_map import scan  # noqa: E402
from octobrowse.ridge_lesson import GLASS, RIDGE, TEMPORARY, guides  # noqa: E402
from octobrowse.saved_pages import SavedPages  # noqa: E402
from octobrowse.section_history import section  # noqa: E402

ENDS = "01-Ends.octopages"
ALL = "02-All-six.octopages"
HASHES = "SHA256SUMS.txt"


def require(value: bool, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify_merge(ends: Path, complete: Path) -> None:
    """Use only an in-memory test library. Establish which changes can be recovered."""
    chart = scan(sources(ends)[0])
    require(not chart.select("returned", GLASS) and not chart.select("all", TEMPORARY)
            and len(chart.select("order")) == 2, "Unexpected endpoint evidence.")
    with SavedPages() as library:
        library.restore((), read_backup(ends))
        old = library.snapshot()
        plan = plan_restore(old, read_backup(complete))
        receipt = library.restore(old, plan.order({item.key for item in plan.sources}))
        current = library.snapshot()
        require(tuple((x.page, x.saved_at) for x in current) == tuple((x.page, x.saved_at) for x in guides())
                and library.latest(RIDGE) == old[-1], "Unexpected order after restoring the middle editions.")
        chart = scan(current)
        row, = chart.select("returned", GLASS)
        require(chart.tracks[row].counts(6) == (1, 1, 0, 0, 1, 1) and len(chart.select("between", TEMPORARY)) == 1
                and section(chart, row, 0).different(0, 1) == 2, "Missing history or incorrect section.")
        require(library.undo_restore(receipt) == 4 and library.snapshot() == old, "Undo changed the initial pair.")


def material() -> dict[str, bytes]:
    result = {name: body.encode() for name, body in fixtures().items()}
    pages = guides()
    with tempfile.TemporaryDirectory(prefix="octo-ridge-") as folder:
        root = Path(folder).resolve()
        for name, selected in ((ENDS, (pages[0], pages[-1])), (ALL, pages)):
            with SavedPages() as library:
                for page in selected:
                    library.save(page.page, private=False, now=page.saved_at)
                write_backup(library, root / name)
            result[name] = (root / name).read_bytes()
        verify_merge(root / ENDS, root / ALL)
    result[HASHES] = "".join(f"{hashlib.sha256(blob).hexdigest().upper()}  {name}\n"
                             for name, blob in sorted(result.items())).encode("ascii")
    return result


def create(folder: Path) -> None:
    dest = folder.absolute()
    require(local(dest) and not dest.exists() and dest.resolve() == dest and dest.parent.is_dir()
            and dest.parent.resolve(strict=True) == dest.parent, "Choose a new folder inside a local directory.")
    files = material()
    dest.mkdir(exist_ok=False)
    for name, data in files.items():
        require(dest.resolve(strict=True) == dest and local(dest), "Output path changed.")
        with (dest / name).open("xb") as stream:
            stream.write(data)


def check() -> None:
    expected = material()
    with tempfile.TemporaryDirectory(prefix="octo-exercise-") as temp:
        target = Path(temp).resolve() / "Ridge Line · 六"
        create(target)
        try:
            create(target)
        except ValueError:
            pass
        else:
            raise ValueError("An existing directory was accepted.")
        require({p.name: p.read_bytes() for p in target.iterdir()} == expected, "The exercise is inconsistent.")
        verify_merge(target / ENDS, target / ALL)
    print(json.dumps({key: hashlib.sha256(data).hexdigest() for key, data in expected.items()}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="Build, restore, compare and undo in a temporary folder.")
    action.add_argument("--output", type=Path, help="Write two backups, one lesson, two reports and checksums.")
    args = parser.parse_args()
    if args.check:
        check()
    else:
        try:
            create(args.output)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print("Created the fictional workshop. Practice with the backups in a temporary profile.")
