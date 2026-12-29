"""Optional pinned x64 adapter. No model or native code is loaded at import time."""

from __future__ import annotations

import ctypes
import hashlib
import json
import math
import os
import sys
import sysconfig
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from typing import Any

from .budget import MAX_CANDIDATES, Check, proceed
from .model import INPUTS, MODEL_FILE, OUTPUTS, Matrix, ModelError, Reference, check_input, installed, utility
from .pins import DLL_SHA256, DLL_SIZE, GOLDEN_SHA256, MODEL_SHA256

NATIVE = "PICO v1 · C99 ROM · experimental"
FALLBACK = "Deterministic Cortex · PICO unavailable"
BINARY = "octo_pico.dll"
MAX_BINARY = 2_000_000


def library_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "cortex_native" / BINARY  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[2] / "build" / "cortex_native" / BINARY


def checked_binary() -> Path:
    file = library_path()
    if (sys.platform != "win32" or sysconfig.get_platform() != "win-amd64" or not 0 < DLL_SIZE <= MAX_BINARY
            or not file.is_absolute() or file.resolve(strict=True) != file or not file.is_file()
            or file.stat().st_size != DLL_SIZE):
        raise ModelError("No compatible PICO adapter.")
    return file


@lru_cache(maxsize=1)
def _adapter() -> ctypes.CDLL:
    """Deny writes and replacement while hashing and loading from the one trusted location."""
    file = checked_binary()
    import msvcrt
    from ctypes import wintypes

    create = ctypes.WinDLL("kernel32", use_last_error=True).CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    handle = create(str(file), 0x80000000, 1, None, 3, 0x00200000, None)
    if handle in (None, ctypes.c_void_p(-1).value):
        raise ModelError("PICO adapter could not be opened.")
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(handle))
        raise
    with os.fdopen(fd, "rb") as stream:
        # Compare the locked descriptor to the canonical file immediately before LoadLibraryEx.
        if (hashlib.sha256(stream.read(DLL_SIZE + 1)).hexdigest() != DLL_SHA256
                or not os.path.samestat(os.fstat(fd), checked_binary().stat())):
            raise ModelError("Unexpected PICO adapter.")
        lib = ctypes.CDLL(str(file), winmode=0x800)  # Dependencies only in System32.
    lib.octo_pico_v1.argtypes = (ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_float),
                                ctypes.c_size_t, ctypes.POINTER(ctypes.c_float))
    lib.octo_pico_v1.restype = ctypes.c_int
    lib.octo_work_bytes_v1.argtypes = ()
    lib.octo_work_bytes_v1.restype = ctypes.c_size_t
    if not 0 < lib.octo_work_bytes_v1() <= 16_384:
        raise ModelError("Unexpected PICO adapter ABI.")
    return lib


@dataclass(frozen=True, slots=True)
class Prediction:
    logits: Matrix
    work_bytes: int


def predict(rows: Matrix, check: Check = proceed) -> Prediction:
    """Private feature rows only. The adapter independently verifies the pinned model."""
    if not 1 <= len(rows) <= MAX_CANDIDATES:
        raise ModelError("PICO batch size outside the local budget.")
    for row in rows:
        check()
        check_input(row)
    raw = installed()
    try:
        lib = _adapter()
        count = len(rows)
        observations = (ctypes.c_float * (INPUTS * count))(*(x for row in rows for x in row))
        results = (ctypes.c_float * (OUTPUTS * count))()
        check()
        if lib.octo_pico_v1(raw, len(raw), observations, count, results) != 0:
            raise ModelError("PICO declined the batch.")
        work = int(lib.octo_work_bytes_v1())
    except (OSError, ImportError, AttributeError, RuntimeError, ctypes.ArgumentError, TypeError, OverflowError):
        raise ModelError("PICO backend is unavailable.") from None
    check()
    logits = tuple(tuple(results[i:i + OUTPUTS]) for i in range(0, len(results), OUTPUTS))
    for values in logits:
        utility(values)
    return Prediction(logits, work)


@dataclass(frozen=True, slots=True)
class Probe:
    serial: int


@dataclass(frozen=True, slots=True)
class Diagnostics:
    checksum: str
    size: int
    count: int
    reference_ok: bool
    backend: str
    work_bytes: int
    milliseconds: float | None
    max_error: float | None

    @property
    def verified(self) -> bool:
        return bool(self.reference_ok and self.max_error is not None and self.max_error < 1e-4)


def _golden() -> tuple[Matrix, Matrix]:
    path = MODEL_FILE.with_name("golden.json")
    if path.resolve(strict=True) != path or not path.is_file():
        raise ModelError("Reference vectors missing.")
    with path.open("rb") as file:
        data = file.read(32769)
    if len(data) > 32768 or hashlib.sha256(data).hexdigest() != GOLDEN_SHA256:
        raise ModelError("Reference vector pin mismatch.")
    examples: list[dict[str, Any]] = json.loads(data)
    return (tuple(tuple(item["input"]) for item in examples),
            tuple(tuple(item["packed"]) for item in examples))


def _distance(left: Matrix, right: Matrix) -> float:
    if not left or len(left) != len(right):
        return math.inf
    delta = 0.0
    for a, b in zip(left, right, strict=True):
        if len(a) != OUTPUTS or len(b) != OUTPUTS or a.index(max(a)) != b.index(max(b)):
            return math.inf
        delta = max(delta, max(abs(x - y) for x, y in zip(a, b, strict=True)))
    return delta


def diagnose(check: Check = proceed) -> Diagnostics:
    """Worker-only, bundled vectors only. A failed probe never initiates a download."""
    check()
    try:
        model = installed()
        rows, expected = _golden()
        oracle = Reference.unpack(model)
        reference = tuple(oracle.predict(row) for row in rows)
        ok = _distance(reference, expected) < 1e-7
    except (OSError, RuntimeError, ValueError):
        return Diagnostics("", 0, 0, False, FALLBACK, 0, None, None)
    check()
    try:
        started = perf_counter()
        measured = predict(rows, check)
        elapsed = (perf_counter() - started) * 1000
        difference = _distance(measured.logits, expected)
        if ok and difference < 1e-4:
            return Diagnostics(MODEL_SHA256, len(model), len(rows), True, NATIVE,
                               measured.work_bytes, elapsed, difference)
    except ModelError:
        pass
    return Diagnostics(MODEL_SHA256, len(model), len(rows), ok, FALLBACK, 0, None, None)
