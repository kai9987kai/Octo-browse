"""Create a repeatable source ZIP from a reviewed Git checkout, without profile or build data."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.version import __version__  # noqa: E402

ROOT_FILES = {".gitattributes", ".gitignore", "requirements.txt", "pyproject.toml", "LICENSE", "main.py", "alpha.py"}
EXTENSIONS = {
    ".github": {".yml", ".yaml"},
    "assets": {".ico", ".png", ".svg"},
    "docs": {".md", ".pdf", ".png", ".html", ".json"},
    "examples": {".py", ".html", ".json"},
    "octobrowse": {".py"},
    "octobrowse_ui": {".py"},
    "packaging": {".py", ".ps1", ".cmd", ".iss"},
    "tests": {".py"},
}
RESEARCH_FILES = {
    "research/cortex/fixtures.json", "research/cortex/lock.json", "research/cortex/requirements.txt",
    "research/cortex/weights/float.json", "research/cortex/weights/fit.json", "research/cortex/weights/selector.json",
    "docs/cortex/protocol.sha256", "native/cortex/README.md", "native/cortex/adapter.c", "native/cortex/build.py",
    "native/cortex/upstream/LICENSE", "native/cortex/upstream/pico_runtime.c", "native/cortex/upstream/pico_runtime.h",
}
RESEARCH_ASSETS = {
    "examples/harbor.html", "octobrowse/cortex/data/browser.pico", "octobrowse/cortex/data/golden.json",
    "native/cortex/upstream/LICENSE",
    "research/cortex/weights/selector.json",
}


def validate_path(root: Path, name: str) -> Path:
    entry = PurePosixPath(name)
    if (
        not entry.parts or entry.is_absolute() or entry.as_posix() != name or "\\" in name or ":" in name
        or ".." in entry.parts or "__pycache__" in entry.parts
        or any(p.startswith(".") and p not in {".github", ".gitignore", ".gitattributes"} for p in entry.parts)
        or any(p.startswith(".") for p in entry.parts[1:])
        or (len(entry.parts) > 1 and entry.parts[0] in {".gitignore", ".gitattributes"})
        or entry.name.lower() in {"settings.json", "octobrowse_settings.json", "credentials.json", "secrets.json"}
        or entry.name.lower() in {"train-v1.1.json", "dev-v1.1.json"}
        or entry.name.lower().startswith(("cortex-preferences-", "octobrowse-cortex-diagnostics-"))
    ):
        raise ValueError(f"Unsafe source path {name!r}")
    if len(entry.parts) == 1:
        allowed = name in ROOT_FILES or entry.suffix == ".md"
    elif name in RESEARCH_FILES or name in RESEARCH_ASSETS:
        allowed = True
    elif entry.parts[0] == "research":
        allowed = entry.suffix == ".py" and (name == "research/__init__.py" or name.startswith("research/cortex/"))
    else:
        allowed = entry.suffix in EXTENSIONS.get(entry.parts[0], set())
    path = root / entry
    resolved = path.resolve()
    if not allowed or not path.is_file() or resolved != path.absolute() or not resolved.is_relative_to(root):
        raise ValueError(f"Review unexpected source path {name!r} before packaging.")
    return path


def collect(root: Path, *, preview: bool) -> dict[str, Path]:
    options = ["--cached"]
    if preview:
        options.extend(("--others", "--exclude-standard"))
    elif subprocess.check_output(["git", "status", "--porcelain"], cwd=root):
        raise ValueError("The release checkout has changes. Use --preview for a reviewed local worktree.")
    raw = subprocess.check_output(["git", "ls-files", "-z", *options], cwd=root)
    names = sorted(raw.decode("utf-8").rstrip("\0").split("\0"))
    if len({name.casefold() for name in names}) != len(names) or not ROOT_FILES.issubset(names):
        raise ValueError("The source inventory is incomplete or ambiguous on Windows.")
    return {name: validate_path(root, name) for name in names}


def verify(files: dict[str, Path], source: Path, manifest: Path | None = None, *, checksum: bool = True) -> str:
    """Compare an existing ZIP with the selected checkout without modifying either."""
    prefix = f"OctoBrowse-{__version__}/"
    hashes = {}
    if manifest:
        report = json.loads(manifest.read_text(encoding="utf-8-sig"))
        hashes = report["application_inputs"]["application_input_sha256"]
        required = {
            name for name in files
            if name in {"main.py", "examples/__init__.py", "examples/field_reports.py", "examples/estuary.html"}
            or name in RESEARCH_ASSETS
            or name.startswith(("octobrowse/", "octobrowse_ui/", "assets/", "examples/mv3_hello/"))
        }
        if report["version"] != __version__ or set(hashes) != required:
            raise ValueError("Build version or application input list differs from the checkout.")
    with ZipFile(source) as archive:
        if archive.namelist() != [prefix + name for name in sorted(files)]:
            raise ValueError("Source archive inventory differs from the checkout.")
        for name, path in files.items():
            item = archive.getinfo(prefix + name)
            if item.file_size != path.stat().st_size or item.external_attr >> 16 != 0o100644:
                raise ValueError(f"Unexpected size or file type for {name}.")
            data = archive.read(item)
            if data != path.read_bytes():
                raise ValueError(f"Source ZIP differs from {name}.")
            if name in hashes and hashlib.sha256(data).hexdigest() != hashes[name]:
                raise ValueError(f"{name} differs from the verified application build.")
    digest = hashlib.sha256(source.read_bytes()).hexdigest().upper()
    if checksum and source.with_suffix(".zip.sha256").read_text("ascii").strip() != f"{digest}  {source.name}":
        raise ValueError("The source ZIP checksum file does not match.")
    return digest


def build(files: dict[str, Path], dest: Path, manifest: Path | None = None) -> str:
    prefix = f"OctoBrowse-{__version__}/"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        staged = Path(temp) / dest.name
        with ZipFile(staged, "w") as archive:
            for name, path in sorted(files.items()):
                item = ZipInfo(prefix + name, date_time=(1980, 1, 1, 0, 0, 0))
                item.create_system = 3
                item.external_attr = 0o100644 << 16
                archive.writestr(item, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
        digest = verify(files, staged, manifest, checksum=False)
        checksum = staged.with_suffix(".zip.sha256")
        checksum.write_text(f"{digest}  {dest.name}\n", encoding="ascii", newline="\n")
        os.replace(staged, dest)
        os.replace(checksum, dest.with_suffix(".zip.sha256"))
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Check the existing ZIP and checksum without writing.")
    parser.add_argument("--preview", action="store_true", help="Include reviewed, non-ignored working files.")
    parser.add_argument("--manifest", type=Path, help="Verify each application input against a Windows build manifest.")
    args = parser.parse_args()
    destination = ROOT / "release" / f"OctoBrowse-{__version__}-source.zip"
    paths = collect(ROOT, preview=args.preview)
    digest = (verify if args.verify else build)(paths, destination, args.manifest)
    print(f"{destination.name} | {len(paths)} files | {destination.stat().st_size} bytes | {digest}")
