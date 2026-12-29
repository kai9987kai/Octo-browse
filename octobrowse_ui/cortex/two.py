"""An explicit local recheck of two questions. Nothing navigates or changes the original analysis."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QVBoxLayout, QWidget

from octobrowse.cortex.inspection import offers
from octobrowse.cortex.ranking import Result
from octobrowse.cortex_distinct import DistinctPlan, GroupedMatch
from octobrowse.cortex_pair import PairPlan, PairRequest, questions
from ..widgets import button
from .compare import reading
from .views import note

if TYPE_CHECKING:
    from .next_evidence import InspectionPanel

TWO = "Two questions"


class PairReview(QWidget):
    """Only this panel owns a plan. Its reference to the result ends on a change of mode or analysis."""

    def __init__(self, panel: InspectionPanel) -> None:
        super().__init__(panel)
        self.panel = panel
        self.pending: PairRequest | None = None
        self.plan: PairPlan | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.parts = reading("Two questions to check separately")
        self.parts.setUndoRedoEnabled(False)
        self.parts.setMaximumHeight(88)
        self.summary = note("", "LabGroup")
        self.run = button("Check separately", self.activate, "Primary")
        self.run.setToolTip("Compare these questions with the current passages using deterministic Cortex order")
        layout.addWidget(self.parts, 1)
        layout.addWidget(self.summary)
        layout.addWidget(self.run)

    def stop(self) -> None:
        lab = self.panel.lab
        task, self.pending = self.pending, None
        if task is not None:
            if lab.queue.pending is task or (lab.queue.active and lab.queue.active.request is task):
                lab.queue.cancel()
            lab.busy(False)

    def discard(self) -> None:
        self.stop()
        self.plan = None
        self.parts.clear()
        self.summary.clear()
        self.hide()

    def activate(self) -> None:
        panel, lab = self.panel, self.panel.lab
        if self.pending:
            self.stop()
            panel.render()
            return
        result = lab.result
        if (panel.mode.currentText() != TWO or not result or self.plan or lab.explore.cancel.isEnabled()
                or not result.current(lab.serial, lab.selection) or not lab.check_saved()
                or len(panel.trail.visited) >= panel.trail.limit):
            return
        try:
            questions(result.request.query)
        except ValueError:
            lab.tabs.setCurrentWidget(lab.explore)
            lab.explore.query.setFocus()
            return
        self.pending = PairRequest(lab.serial, result)
        lab.busy(True)
        lab.queue.submit(self.pending)
        panel.render()

    def deliver(self, task: PairRequest, plan: PairPlan | None) -> None:
        panel, lab = self.panel, self.panel.lab
        if self.pending is not task:
            return

        def present(valid: bool) -> None:
            if self.pending is not task:
                return
            self.pending = None
            lab.busy(False)
            if (not lab.enabled or not lab.standard() or panel.mode.currentText() != TWO
                    or task.result is not lab.result or not task.result.current(lab.serial, lab.selection)
                    or not lab.check_saved()):
                self.discard()
                return
            if valid and plan is not None and plan.request is task:
                self.plan = plan
            panel.render()
            if not self.plan:
                panel.why.setText("Separate checks could not finish. Review the sources or try again.")

        lab.captures.check_all(present)

    def render(self, result: Result) -> None:
        panel, lab = self.panel, self.panel.lab
        self.show()
        panel.go.hide()
        panel.question.setText("A word match can appear even when the article you need is missing. Read the context.")
        self.run.setText("Check separately")
        self.run.setEnabled(self.pending is not None or not lab.explore.cancel.isEnabled())
        self.run.setVisible(self.plan is None)
        self.summary.clear()
        try:
            a, b = questions(result.request.query)
        except ValueError:
            self.parts.hide()
            panel.target.setText("Ask two questions in Explore")
            panel.why.setText("End both with a question mark, or put || between them. "
                              "Use up to 32 distinct search terms in total.")
            self.run.setText("Edit in Explore")
            return
        self.parts.show()
        text = f"A   {a}\nB   {b}"
        if self.parts.toPlainText() != text:
            self.parts.setPlainText(text)
        if self.plan:
            self.summary.setText(f"A   {self.count(len(self.plan.a))}     ·     B   {self.count(len(self.plan.b))}")
            self.show_groups(result, self.plan)
        if len(panel.trail.visited) >= panel.trail.limit:
            self.run.setVisible(self.pending is not None)
            panel.target.setText("Budget reached")
            panel.why.setText("Review your excerpts, raise the limit or undo an inspection.")
            return
        if self.pending:
            panel.target.setText("Checking each question…")
            panel.why.setText("Your original results and inspection trail stay in place.")
            self.run.setText("Stop check")
            return
        if not self.plan:
            panel.target.setText("Check these two parts?")
            panel.why.setText("Use the same passages and remaining steps. Each part gets its own "
                              "Cortex ranking, without PICO or preferences.")
            return
        plan = self.plan
        choice = plan.next_match(result, panel.trail)
        if not choice:
            panel.target.setText("No further distinct match" if plan.a or plan.b else "Insufficient evidence")
            panel.why.setText("Review the original results in Explore, refine the questions or add a source.")
            return
        side, match = choice
        candidate = next(o for o in offers(result.graph, result.ranked, panel.trail) if o.index == match.index)
        panel.show_offer(candidate)
        panel.why.setText(f"Question {side}   ·   Cortex #{match.rank}   ·   {match.hits} of {match.total} terms")
        panel.go.setText(f"Inspect next for {side}")
        panel.go.show()

    def show_groups(self, result: Result, plan: PairPlan) -> None:
        """Keep skipped matches reachable, even when the combined question lacked support."""
        graph, visited = result.graph, self.panel.trail.visited
        first = {graph.groups[i]: i for i in reversed(visited)}
        matched = {m.index for m in (*plan.a, *plan.b)} - set(visited)
        positions = {row.part.identifier: i for i, row in enumerate(graph.rows)}
        grouped = []
        for rank, row in enumerate(result.ranked, 1):
            index = positions[row.part.identifier]
            group = graph.groups[index]
            if index in matched and group in first:
                grouped.append(GroupedMatch(first[group], index, rank))
        self.panel.show_groups(DistinctPlan(grouped=tuple(grouped)))

    @staticmethod
    def count(n: int) -> str:
        if not n:
            return "no match"
        return "1 match" if n == 1 else f"{n} matches"
