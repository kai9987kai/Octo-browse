"""Check cleanup under real Windows file locks using only temporary synthetic files."""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.temporary import TemporaryProfile  # noqa: E402


def exercise(duration: float | None) -> dict:
    profile = TemporaryProfile(interactive=True)
    root = profile.directory
    nested = root / "cache"
    nested.mkdir()
    busy = nested / "in-use"
    for name in ("settings", "notes", "history", "offline"):
        (root / name).write_bytes(b"Synthetic test")
    with busy.open("xb") as handle:
        handle.write(b"Synthetic cache")
        handle.flush()
        try:
            busy.unlink()
        except PermissionError as error:
            if error.winerror != 32:
                raise
        else:
            raise RuntimeError("A sharing violation is required for this check.")
        timer = threading.Timer(duration, handle.close) if duration is not None else None
        if timer:
            timer.start()
        start = time.perf_counter()
        removed = profile.cleanup()
        elapsed = round(time.perf_counter() - start, 4)
        leftovers = [file for file in root.rglob("*") if file.is_file()]
        result = dict(hold_seconds=duration, cleanup_seconds=elapsed, removed=removed,
                      held_file_left=busy in leftovers, unrelated_left=len(set(leftovers) - {busy}))
        if timer:
            timer.join()
    result["clean_after_release"] = profile.cleanup() and not root.exists()
    return result


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("Use Windows to check sharing violations.")
    rows = [exercise(delay) for delay in (0.45, 2.1, None)]
    print(json.dumps(rows, indent=2, allow_nan=False))
    if any(r["removed"] != (r["hold_seconds"] is not None) or r["held_file_left"] == r["removed"]
           or r["unrelated_left"] or not r["clean_after_release"] for r in rows):
        raise SystemExit(1)
