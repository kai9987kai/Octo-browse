"""Inspect aggregate types for reusable Qt children in the synthetic Lab window."""

from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

from PyQt6.QtCore import PYQT_VERSION_STR, QObject, Qt
from PyQt6.QtGui import QTextDocument
from PyQt6.QtWidgets import QApplication, QComboBox, QLabel, QLineEdit, QListWidget

from octobrowse_ui.cortex.lab import ResearchLab
from tests.test_cortex_ui import Window
from .cycles import MARK, drain, exercise, paired, ready

MARKERS = (MARK, "counted nesting pairs", "newsletter lists a correction", "harbor survey recorded",
           "harbor field register", "the tally includes", "who counted")


def classes(lab: ResearchLab) -> Counter:
    counts: Counter[str] = Counter()
    for item in lab.findChildren(QObject):
        names = []
        while item is not None and item is not lab:
            names.append(item.metaObject().className())
            item = item.parent()
        counts["/".join(reversed(names))] += 1
    return counts


def text_surfaces(lab: ResearchLab) -> int:
    """Read only disposable fixture controls. Do not include their values in diagnostics."""
    values = [field.text() for kind in (QLabel, QLineEdit) for field in lab.findChildren(kind)]
    values += [doc.toPlainText() for doc in lab.findChildren(QTextDocument)]
    values += [box.itemText(i) for box in lab.findChildren(QComboBox) for i in range(box.count())]
    values += [view.item(i).text() for view in lab.findChildren(QListWidget) for i in range(view.count())]
    if any(token in value.casefold() for value in values for token in MARKERS):
        raise AssertionError("A closed session retained a test marker.")
    return len(values)


def probe() -> dict:
    if sys.flags.optimize:
        raise RuntimeError("Enable assertions.")
    app = QApplication(["Qt child inventory"])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="octo-children-") as tmp:
        window = Window(Path(tmp))
        lab = ResearchLab(window)
        window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, lab)
        try:
            baseline = drain()
            assert not any(baseline.values())
            readings = []
            checks = []
            for i in range(12):
                for procedure in (exercise, paired):
                    procedure(lab, i)
                    assert drain() == baseline
                    assert not list(Path(tmp).rglob("*"))
                    readings.append(classes(lab))
                    checks.append(text_surfaces(lab))
            return {"platform": app.platformName(), "pyqt": PYQT_VERSION_STR,
                    "sequence": "12 pairs of original then two-question sessions. Counts after each drain.",
                    "counts": [sum(row.values()) for row in readings],
                    "text_surfaces_checked": checks, "markers": len(MARKERS), "residual_markers": 0,
                    "added_same_phase": dict(readings[2] - readings[0]),
                    "removed_same_phase": dict(readings[0] - readings[2]),
                    "later_original_type_counts_stable": all(row == readings[2] for row in readings[2::2]),
                    "paired_type_counts_stable": all(row == readings[1] for row in readings[1::2])}
        finally:
            window.shutting_down = True
            lab.shutdown()
            ready(lab)
            window.saved_pages.close()
            window.close()
            window.deleteLater()
            drain()


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2))
