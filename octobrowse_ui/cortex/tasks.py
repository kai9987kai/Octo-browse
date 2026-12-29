"""A per-window worker. Replacements coalesce to a single pending request."""

from __future__ import annotations

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from octobrowse.cortex.budget import Budget, Cancelled
from octobrowse.cortex.inference import Diagnostics, Probe, diagnose
from octobrowse.cortex.ranking import Request, Result
from octobrowse.cortex_pair import PairPlan, PairRequest
from octobrowse.cortex_positions import Comparison, Positions, compare
from octobrowse.cortex_rescore import plan_pair
from octobrowse.cortex_serving import analyze
from .advisor import Choice, Trial, choose

Task = Request | Probe | Trial | PairRequest | Comparison
Output = Result | Diagnostics | Choice | PairPlan | Positions | None


class Job(QThread):
    def __init__(self, parent: QObject, request: Task) -> None:
        super().__init__(parent)
        self.request = request
        self.budget = Budget.start()
        self.result: Output = None
        self.message = ""

    def run(self) -> None:
        try:
            if isinstance(self.request, Probe):
                self.result = diagnose(self.budget.check)
            elif isinstance(self.request, Trial):
                self.result = choose(self.request, self.budget.check)
            elif isinstance(self.request, PairRequest):
                self.result = plan_pair(self.request, self.budget.check)
            elif isinstance(self.request, Comparison):
                self.result = compare(self.request, self.budget.check)
            else:
                self.result = analyze(self.request, self.budget.check)
        except (Cancelled, ValueError) as exc:
            self.message = str(exc) if isinstance(exc, Cancelled) else "Use a specific question and readable sources."
        except Exception:
            # Never include page text, paths or a query in diagnostics.
            self.message = "Local analysis could not finish. Try Original order with fewer sources."


class Queue(QObject):
    delivered = pyqtSignal(object, object, str)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.active: Job | None = None
        self.pending: Task | None = None

    def submit(self, request: Task) -> None:
        if self.active:
            self.active.budget.stop.set()
            self.pending = request
            return
        self.active = Job(self, request)
        self.active.finished.connect(self.complete)
        self.active.start()

    def cancel(self) -> None:
        self.pending = None
        if self.active:
            self.active.budget.stop.set()

    def complete(self) -> None:
        job = self.active
        if job is None:
            return
        self.active = None
        pending, self.pending = self.pending, None
        job.deleteLater()
        if pending:
            self.submit(pending)
        elif not job.budget.stop.is_set():
            self.delivered.emit(job.request, job.result, job.message)
