"""Exercise the previous-window callback check with a live document poll in the queue.

Run from trusted source with the desktop dependencies. The fixture simulates a page.
The real dispatcher, two ranking dialogs and the capture validity checks are unchanged.
"""

from __future__ import annotations

import itertools
import json
import os
import platform
import sys
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSignalBlocker, qVersion  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

from octobrowse.version import __version__  # noqa: E402
from tests.test_cortex_positions import CompareRankingTests  # noqa: E402


class Ordering(CompareRankingTests):
    def sequence(self, order: tuple[int, ...], timer: bool) -> dict:
        captures = self.lab.captures
        self.assertEqual(captures.timer.interval(), 700)
        with QSignalBlocker(captures.timer):
            self.live()
            first = self.open()
            self.assertIsNotNone(first.pending)
            first.reject()
            self.assertEqual(len(self.tab.callbacks), 1)
        if timer:
            # Let the existing timer enqueue the middle callback while no comparison is open.
            deadline = monotonic() + 5
            while not captures.polling and monotonic() < deadline:
                QTest.qWait(10)
        else:
            captures.audit()
        self.assertEqual(len(captures.polling), 1)
        self.assertEqual(len(self.tab.callbacks), 2)
        second = self.open()
        self.assertEqual(len(self.tab.callbacks), 3)
        callbacks = self.tab.callbacks[:]
        self.tab.callbacks.clear()
        steps = []
        delivered = False
        # The stale view and the scheduled audit must never populate a new comparison.
        with QSignalBlocker(captures.timer):
            for i in order:
                callbacks[i](True)
                delivered |= i == 2
                self.assertIs(self.lab.rankings, second)
                self.assertEqual(second.positions is not None, delivered)
                self.assertEqual(second.pending is None, delivered)
                self.assertIsNone(first.positions)
                steps.append(delivered)
        self.assertFalse(captures.polling)
        return {"order": list(order), "timer": timer, "shown_after": steps}


def main() -> None:
    if not __debug__:
        raise SystemExit("Run without optimization.")
    records = []
    Ordering.setUpClass()
    for timer, orders in ((True, [(0, 1, 2)]), (False, itertools.permutations(range(3)))):
        for order in orders:
            case = Ordering()
            case.setUp()
            try:
                records.append(case.sequence(order, timer))
            finally:
                if not case.doCleanups():
                    raise RuntimeError("Fixture cleanup failed.")
    print(json.dumps(dict(version=__version__, python=platform.python_version(), qt=qVersion(), sequences=records)))


if __name__ == "__main__":
    main()
