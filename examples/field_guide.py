"""Check the offline field guide and prepare a copy for a folder of companion HTML files."""

from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "docs/maps/START.html"
GROUPS = {
    "try": ("RIDGE", "STOPS", "ISLAND", "TIMELINE", "TRAM"),
    "report": ("RETURN", "ORDER", "CROSSING", "BETWEEN", "REPORT", "BACKUPS"),
    "study": ("PAUSES", "TRANSFERS"),
}
FOLDERS = {
    "maps": ("RIDGE", "STOPS", "RETURN", "ORDER", "PAUSES"),
    "numbers": ("ISLAND", "CROSSING", "BETWEEN"),
    "timeline": ("TIMELINE", "REPORT", "BACKUPS"),
    "trails": ("TRAM", "TRANSFERS"),
}
PAGES = {stem: HOME.parent.parent / group / f"{stem}.html" for group, names in FOLDERS.items() for stem in names}


class _Check(HTMLParser):
    """Validate the shipped navigation. This is not an HTML sanitizer."""

    def __init__(self):
        super().__init__()
        self.links = {key: [] for key in GROUPS}
        self.ids = set()
        self.icons = set()
        self.radios = []
        self.policy = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if (tag in ("script", "img", "iframe", "link", "form", "object", "embed", "base", "image", "audio", "video")
                or len(values) != len(attrs) or any(k.startswith("on") or k == "src" for k in values)):
            raise ValueError("Unexpected content in the offline guide.")
        if "id" in values:
            if values["id"] in self.ids:
                raise ValueError("Repeated identifier in the guide.")
            self.ids.add(values["id"])
        if "http-equiv" in values:
            if values["http-equiv"] != "Content-Security-Policy" or values["content"] != (
                "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
            ):
                raise ValueError("Unexpected policy.")
            self.policy = True
        if tag == "input":
            if values["type"] != "radio" or values["name"] != "group":
                raise ValueError("Unexpected input.")
            self.radios.append((values["id"], "checked" in values))
        elif tag == "a":
            self.links[values["class"]].append(values["href"])
        elif tag == "use":
            self.icons.add(values["href"])
        elif "href" in values:
            raise ValueError("Unexpected address.")


def _read(path: Path) -> bytes:
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 2 << 20:
        raise ValueError("Missing or redirected guide material.")
    return path.read_bytes()


def guide(*, portable: bool = False) -> bytes:
    text = _read(HOME).decode("utf-8")
    links = {}
    for name, path in PAGES.items():
        target = path.name if path.parent == HOME.parent else "../" + path.relative_to(ROOT / "docs").as_posix()
        if portable:
            text = text.replace(f'href="{target}"', f'href="{path.name}"')
        links[name] = path.name if portable else target
    check = _Check()
    check.feed(text)
    check.close()
    if (not check.policy or not check.icons <= {"#" + name for name in check.ids}
            or check.radios != [("all", True), *((key, False) for key in GROUPS)]
            or check.links != {key: [links[s] for s in group] for key, group in GROUPS.items()}):
        raise ValueError("The offline menu differs from the example list.")
    return text.encode("utf-8")


def manifest() -> dict[str, str]:
    """Older examples can have checkout-specific line endings. The copy check below is byte-exact."""
    def digest(blob):
        return hashlib.sha256(blob.replace(b"\r\n", b"\n")).hexdigest()

    return {name: digest(_read(path)) for name, path in PAGES.items()} | {
        "source": digest(guide()), "portable": digest(guide(portable=True)),
    }


def beside(directory: Path) -> Path:
    """Write only to a new file beside byte-identical examples."""
    root = directory.absolute()
    if root.resolve(strict=True) != root or not root.is_dir():
        raise ValueError("Choose a local directory of guide files.")
    for path in PAGES.values():
        if _read(path) != _read(root / path.name):
            raise ValueError("Check the 13 local examples before adding the field guide.")
    data = guide(portable=True)
    output = root / HOME.name
    with output.open("xb") as stream:
        stream.write(data)
    return output


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="Check both layouts without writing any files.")
    group.add_argument("--beside", type=Path, help="Add START.html to a folder containing all 13 companion pages.")
    args = cli.parse_args()
    if args.check:
        manifest()
        print("Five exercises, six reports and two studies. Both sets of paths checked.")
    else:
        beside(args.beside)
        print("Created the field guide beside the 13 existing examples.")
