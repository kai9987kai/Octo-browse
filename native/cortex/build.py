"""Rebuild the pinned optional x64 backend with the isolated tools interpreter."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import os
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from octobrowse.cortex.model import installed  # noqa: E402
from octobrowse.cortex.pins import DLL_SHA256, MODEL_SHA256  # noqa: E402

UPSTREAM = {
    "pico_runtime.c": "6de7cef1d726cbec1dec1e3df045075b4c33aa94a0294ef11a707aa02cdcb879",
    "pico_runtime.h": "a236d2478b4de7686866f68a59071d887edb54e33a300cc0dc53d980a533e573",
    "LICENSE": "6ee2ac0e4064be3965da8485edace91a34d2165951c1c859cb49e35a53933ec1",
}


def digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def build(*, check: bool) -> None:
    if sysconfig.get_platform() != "win-amd64":
        raise SystemExit("Only the Windows x64 toolchain is pinned.")
    for name, expected in UPSTREAM.items():
        if digest(HERE / "upstream" / name) != expected:
            raise SystemExit(f"Upstream mismatch for {name}")
    if importlib.metadata.version("ziglang") != "0.17.1":
        raise SystemExit("Use ziglang 0.17.1 from research/cortex/requirements.txt")
    compiler = Path(sysconfig.get_path("purelib")) / "ziglang/zig.exe"
    raw = installed()
    output = ROOT / "build/cortex_native"
    if output.resolve() != output:
        raise SystemExit("Refusing redirected output.")
    output.mkdir(exist_ok=True, parents=True)
    env = dict(os.environ)
    env.setdefault("ZIG_GLOBAL_CACHE_DIR", str(ROOT / "build/cortex-compiler-cache"))
    with tempfile.TemporaryDirectory(prefix="compile-", dir=output) as folder:
        scratch = Path(folder)
        header = (f"#define OC_PIN_LENGTH {len(raw)}u\n"
                  "static const uint8_t OC_PIN[32] = {"
                  + ",".join(str(value) for value in bytes.fromhex(MODEL_SHA256)) + "};\n")
        (scratch / "browser_pin.h").write_bytes(header.encode("ascii"))
        name = "octo_pico.dll"
        command = [str(compiler), "cc", "-std=c99", "-target", "x86_64-windows-gnu", "-O2", "-ffp-contract=off",
                   "-fno-ident", "-s", "-shared", "-I", str(scratch), str(HERE / "adapter.c"),
                   str(HERE / "upstream/pico_runtime.c"), "-o", name]
        subprocess.run(command, cwd=scratch, env=env, check=True)
        binary = scratch / name
        current = digest(binary)
        print(f"Windows x64 · {binary.stat().st_size} bytes · {current}")
        if current != DLL_SHA256:
            raise SystemExit("Digest differs. No binary installed. Review the toolchain and adapter.")
        if not check:
            destination = output / name
            if destination.exists():
                if destination.resolve() != destination or digest(destination) != current:
                    raise SystemExit("Unexpected build output already exists. Left untouched.")
            else:
                with destination.open("xb") as stream:
                    stream.write(binary.read_bytes())
            print("Verified", destination.relative_to(ROOT))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true", help="Compare the build digest without installing any binary.")
    build(check=cli.parse_args().check)
