"""Check trusted local PyInstaller builds against the application source tree.

Use the build interpreter. Read code objects for equality without executing
frozen application code. Never use marshal to inspect an untrusted download.
"""

from __future__ import annotations

import hashlib
import io
import json
import marshal
import sys
from pathlib import Path
from types import CodeType
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("octobrowse", "octobrowse_ui")
DEFERRED = ("openai", "gtts", "speech_recognition", "requests", "cryptography.fernet", "keyring")
PROFILE_FILES = {".env", "octobrowse_settings.json", "settings.json", "library.sqlite", "history.sqlite",
                 "saved-pages.sqlite", "train-v1.1.json", "dev-v1.1.json"}
SELECTOR = "research/cortex/weights/selector.json"
CORTEX_ASSETS = ("examples/harbor.html", SELECTOR, "octobrowse/cortex/data/browser.pico",
                 "octobrowse/cortex/data/golden.json", "native/cortex/upstream/LICENSE")
NATIVE_PATH = "cortex_native/octo_pico.dll"


def profile_file(name: str) -> bool:
    filename = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return (
        filename in PROFILE_FILES
        or filename.endswith((".octopages", ".octopagesx", ".octoresearch", ".octotable"))
        or filename.startswith((".octopages-", ".octoresearch-", ".octotable-", ".cortex-", "cortex-preferences-",
                                "octobrowse-cortex-diagnostics-"))
    )


def verify_adapter(data: bytes) -> str:
    from octobrowse.cortex.pins import DLL_SHA256, DLL_SIZE

    digest = hashlib.sha256(data).hexdigest()
    if digest != DLL_SHA256 or len(data) != DLL_SIZE:
        raise ValueError("Unexpected PICO binary. Build from the pinned, reviewed sources.")
    return digest


def cortex_inputs() -> dict:
    """Verify source pins before PyInstaller can inspect a native file. Never load the library here."""
    from octobrowse.cortex.inference import checked_binary, library_path
    from octobrowse.cortex.model import installed
    from octobrowse.cortex.pins import GOLDEN_SHA256
    from octobrowse_ui.cortex.advisor import SHA256, coefficients
    from research.cortex.lock import verify
    from research.cortex.serving import check as check_worker

    lock = verify()
    check_worker()
    model = installed()
    coefficients()
    golden = ROOT / "octobrowse/cortex/data/golden.json"
    if hashlib.sha256(golden.read_bytes()).hexdigest() != GOLDEN_SHA256:
        raise ValueError("Cortex reference vector digest mismatch.")
    path = library_path()
    native = None
    if path.exists() or path.is_symlink():
        native = verify_adapter(checked_binary().read_bytes())
    return {"lock": lock, "model_bytes": len(model), "model_sha256": hashlib.sha256(model).hexdigest(),
            "golden_sha256": GOLDEN_SHA256, "selector_sha256": SHA256, "adapter_sha256": native}


def project_inputs() -> tuple[dict[str, Path], dict[str, Path]]:
    sources = {
        "main": ROOT / "main.py", "examples": ROOT / "examples/__init__.py",
        "examples.field_reports": ROOT / "examples/field_reports.py",
    }
    for package in PACKAGES:
        for path in sorted((ROOT / package).rglob("*.py")):
            relative = path.relative_to(ROOT).with_suffix("")
            module = ".".join(relative.parts).removesuffix(".__init__")
            sources[module] = path
    assets = {
        path.relative_to(ROOT).as_posix(): path
        for folder in ("assets", "examples/mv3_hello")
        for path in sorted((ROOT / folder).rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }
    assets["examples/estuary.html"] = ROOT / "examples/estuary.html"
    assets.update({name: ROOT / name for name in CORTEX_ASSETS})
    return sources, assets


def check_source(path: Path, frozen: CodeType) -> bool:
    # PyInstaller strips build-machine prefixes from co_filename. Compile
    # with the exact filename it selected, including for nested functions.
    if not isinstance(frozen, CodeType):
        return False
    return compile(path.read_bytes(), frozen.co_filename, "exec", dont_inherit=True, optimize=0) == frozen


def check_library_zip(portable: bytes, staged: Path) -> int:
    """Python's base library can be written in a different member order."""
    with ZipFile(io.BytesIO(portable)) as left, ZipFile(staged) as right:
        names = left.namelist()
        if len(set(names)) != len(names) or sorted(names) != sorted(right.namelist()):
            raise ValueError("Different or duplicate base_library.zip members.")
        for name in names:
            if left.read(name) != right.read(name):
                raise ValueError(f"Base library member differs: {name}")
        return len(names)


def compare_runtime(onedir: Path, portable: Path) -> dict[str, int]:
    """Verify the complete runtime without extracting another copy to disk."""
    from PyInstaller.archive.readers import CArchiveReader

    app = CArchiveReader(str(onedir))
    single = CArchiveReader(str(portable))
    internal = onedir.parent / "_internal"
    staged = {p.relative_to(internal).as_posix(): p for p in internal.rglob("*") if p.is_file()}
    payload = {k.replace("\\", "/"): k for k in single.toc if k not in app.toc}
    if set(payload) != set(staged) or len(payload) + len(app.toc) != len(single.toc):
        raise ValueError("Portable and folder runtime inventories differ.")
    for name in app.toc:
        if (name not in single.toc or app.toc[name][-1] != single.toc[name][-1]
                or app.extract(name) != single.extract(name)):
            raise ValueError(f"Embedded archive entry differs: {name}")
    total = 0
    library_members = 0
    for name, path in staged.items():
        key = payload[name]
        if single.toc[key][-1] not in {"b", "x", "Z"}:
            raise ValueError(f"Unexpected runtime entry type: {name}")
        total += path.stat().st_size
        if name == "base_library.zip":
            library_members = check_library_zip(single.extract(key), path)
            continue
        expected = hashlib.sha256(single.extract(key)).digest()
        actual = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                actual.update(chunk)
        if actual.digest() != expected:
            raise ValueError(f"Runtime file differs: {name}")
    return {
        "internal_files": len(staged), "internal_bytes": total,
        "base_library_members": library_members, "embedded_entries": len(app.toc),
    }


def check_build(executable: Path, sources: dict[str, Path], assets: dict[str, Path], *, standalone: bool) -> None:
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(executable))
    embedded = next(name for name in archive.toc if name.endswith(".pyz"))
    modules = archive.open_embedded_archive(embedded)
    files = {name.replace("\\", "/"): name for name in archive.toc}
    internal = executable.parent / "_internal"
    payload = set(files)
    if not standalone:
        payload.update(path.relative_to(internal).as_posix() for path in internal.rglob("*") if path.is_file())
    errors = []
    native = cortex_inputs()["adapter_sha256"]
    if bool(native) != (NATIVE_PATH in payload):
        errors.append("wrong optional PICO backend configuration")
    if NATIVE_PATH in payload:
        data = archive.extract(files[NATIVE_PATH]) if standalone else (internal / NATIVE_PATH).read_bytes()
        verify_adapter(data)
    for name in payload:
        if profile_file(name):
            errors.append(f"unexpected profile file {name}")
        if name.casefold().startswith(("research/", "cortex_native/")) and name not in {NATIVE_PATH, SELECTOR}:
            errors.append(f"unexpected research or native payload {name}")
    for module in modules.toc:
        if module.startswith(("research.cortex", "numpy.", "torch.")) or module in {"torch", "numpy"}:
            errors.append(f"unexpected research dependency {module}")
    for name in DEFERRED:
        if name not in modules.toc:
            errors.append(f"missing optional module {name}")
    for name, path in sources.items():
        if name == "main":
            code = marshal.loads(archive.extract(name))
        elif name in modules.toc:
            code = modules.extract(name)
        else:
            errors.append(f"missing {name}")
            continue
        if not check_source(path, code):
            errors.append(f"code differs from {path.relative_to(ROOT)}")
    for name, path in assets.items():
        if name not in payload:
            errors.append(f"missing {name}")
            continue
        data = archive.extract(files[name]) if standalone else (internal / name).read_bytes()
        if path.read_bytes() != data:
            errors.append(f"asset differs from {name}")
    if errors:
        raise ValueError(f"{executable.name} failed verification. " + ", ".join(sorted(errors)))


def main() -> None:
    if sys.argv[1:] == ["--cortex-inputs"]:
        print(json.dumps(cortex_inputs()))
        return
    if len(sys.argv) != 3:
        raise SystemExit("Usage: verify_frozen.py <onedir executable> <portable executable>")
    sources, assets = project_inputs()
    check_build(Path(sys.argv[1]), sources, assets, standalone=False)
    check_build(Path(sys.argv[2]), sources, assets, standalone=True)
    hashes = {
        path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (*sources.values(), *assets.values())
    }
    print(json.dumps({
        "python_sources": len(sources), "assets": len(assets), "deferred_imports": DEFERRED,
        "application_input_sha256": hashes,
        "cortex": cortex_inputs(),
        "runtime_comparison": compare_runtime(Path(sys.argv[1]), Path(sys.argv[2])),
    }, sort_keys=True))


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
