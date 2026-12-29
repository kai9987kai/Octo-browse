"""Short, offline readouts of docs/cortex/validation. Checked against receipts in the source suite."""

from __future__ import annotations

from PyQt6.QtWidgets import QGridLayout, QProgressBar, QVBoxLayout, QWidget

from ..widgets import label
from .views import note

# nDCG@10 in thousandths. Include all four predeclared panels, with Original always first.
PANELS = (
    ("Public confirmation", "SQuAD 1.1   ·   384 questions   /   48 articles", (823, 894, 874),
     "Cortex gained 0.072 over Original. Paired 95% interval +0.053 to +0.091. PICO trailed Cortex by 0.021."),
    ("Public test", "SQuAD 1.1   ·   512 questions   /   64 articles", (824, 866, 834),
     "Cortex gained 0.042 over Original. Paired 95% interval +0.028 to +0.055. Eight rejected questions scored zero."),
    ("Synthetic confirmation", "Fictional reports   ·   192 supported questions   /   64 families", (393, 514, 673),
     "PICO gained 0.159 over Cortex here. Its advantage did not carry over to the public article panels."),
    ("Synthetic test", "Fictional reports   ·   192 supported questions   /   64 families", (510, 632, 856),
     "PICO gained 0.224 over Cortex here. It was trained on separate families of fictional reports."),
)
MEASUREMENTS = """Frozen benchmarks    /    December 2026

Evidence checks
355,976 returned citations resolved to exact source versions and text offsets, including repeated checks across methods.
16 of 21 labeled differences flagged, 2 false alarms in 38 pairs. Check the quoted sources before deciding.

Inspection and feedback
In four inspections on the synthetic confirmation panel, the research selector found 1.80 distinct relevant facets \
versus 1.58 for greedy ranking. Removing its inspection state reached 1.88, with more repetition.
LANTERN recovered better after simulated changes but lost to simple decay on delayed, reordered and missing votes. \
No rule learns or adjusts results by default.

Reference machine    /    Windows x64 process on ARM64
64 passages after extraction. Native p95 with features was 12.1 ms on ordinary text and 43.9 ms at maximum length. \
Full analysis took 26.2 and 85.6 ms at p95, over 40 and 10 runs respectively.
Native and packed decisions matched on 53,992 examples. Float and packed decisions differed 118 times.

These are stored measurements. Run offline check to test this installation. For all panels, limits and failures \
see docs/cortex in the source archive."""


class Scorecard(QWidget):
    def __init__(self) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(2, 4, 2, 2)
        box.setSpacing(6)
        self.name = note("", "LabTitle")
        box.addWidget(self.name)
        box.addWidget(note("nDCG@10    /    0 to 1    /    higher ranks relevant passages earlier"))
        chart = QGridLayout()
        chart.setColumnStretch(1, 1)
        self.bars = []
        for i, method in enumerate(("Original", "Cortex", "PICO")):
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setAccessibleName(f"{method} nDCG at ten in thousandths")
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            bar.setObjectName("Score")
            value = label("", "LabTitle")
            chart.addWidget(label(method, "LabTitle"), i, 0)
            chart.addWidget(bar, i, 1)
            chart.addWidget(value, i, 2)
            self.bars.append((bar, value))
        box.addLayout(chart)
        self.note = note()
        box.addWidget(self.note)
        box.addStretch()

    def display(self, index: int) -> None:
        _, title, values, description = PANELS[index]
        self.name.setText(title)
        self.note.setText(description)
        for (bar, number), value in zip(self.bars, values, strict=True):
            bar.setValue(value)
            number.setText(f"{value / 1000:.3f}")
