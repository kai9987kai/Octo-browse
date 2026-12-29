"""One disposable profile per explicit temporary launch. No search for old profiles."""

from __future__ import annotations

import errno
import os
import shutil
import stat
import tempfile
import time
from pathlib import Path

# WebEngine can finish writing preferences and release LevelDB files just
# after the last QWebEngineProfile is deleted on Windows. The browser's
# event loop has already exited. Only a locked profile incurs the retries.
_DELAYS = (0.08 if os.name == "nt" else 0.0, 0.05, 0.1, 0.2, 0.4, 0.8)
# Only for an observed sharing violation, lock or non-empty directory.
# A persistent permissions failure should not extend the wait.
_BUSY_DELAYS = (0.8, 1.2, 1.6)


def _busy(error: OSError) -> bool:
    return (getattr(error, "winerror", None) in {32, 33, 145}
            or error.errno in {errno.EBUSY, errno.ENOTEMPTY})


def _remove_available(directory: Path) -> bool:
    # A busy cache file must not prevent removing unrelated notes or history.
    # Continue past individual failures, then explicitly check the root. A
    # surviving directory or an unreadable path never counts as success.
    shutil.rmtree(directory, ignore_errors=True)
    try:
        directory.lstat()
    except FileNotFoundError:
        return True
    return False


class TemporaryProfile:
    """Own the directory created here. Never follow a replacement or clean a sibling."""

    def __init__(self, *, interactive: bool = False):
        prefix = "octobrowse-temporary-" if interactive else "octobrowse-smoke-"
        parent = Path(tempfile.gettempdir()).resolve(strict=True)
        self._root = Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
        if self._root.parent != parent or not self._root.name.startswith(prefix):
            raise OSError("Unexpected temporary profile location.")
        self._initial = self._root.lstat()
        self._removed = False

    @property
    def directory(self) -> Path:
        return self._root

    def cleanup(self) -> bool:
        if self._removed:
            return True
        busy = sweep = False
        for attempt, delay in enumerate(_DELAYS + _BUSY_DELAYS):
            if not busy and attempt >= len(_DELAYS):
                break
            if delay:
                time.sleep(delay)
            try:
                current = self._root.lstat()
            except FileNotFoundError:
                self._removed = True
                return True
            except OSError as error:
                busy |= _busy(error)
                continue
            if (not stat.S_ISDIR(current.st_mode)
                    or getattr(current, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or not os.path.samestat(self._initial, current)):
                return False
            try:
                if sweep:
                    if not _remove_available(self._root):
                        continue
                else:
                    shutil.rmtree(self._root)
            except OSError as error:
                busy |= _busy(error)
                sweep |= busy or error.errno in {errno.EACCES, errno.EPERM}
                continue
            self._removed = True
            return True
        return False
