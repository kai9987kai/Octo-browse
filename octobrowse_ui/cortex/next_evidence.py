"""An explicit, reversible inspection sequence over the same quoted candidates."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QProgressBar, QVBoxLayout, QWidget

from octobrowse.cortex.budget import MAX_INSPECTIONS
from octobrowse.cortex.inspection import DEFAULT_LIMIT, Offer, Policy, Trail, coverage, follow_up, offers, suggest
from octobrowse.cortex.sources import Passage
from octobrowse.cortex_distinct import DistinctPlan, distinct_rank
from ..widgets import button, label
from .advisor import TRIAL, Choice, Trial
from .compare import reading
from .two import TWO, PairReview
from .views import ScrollPanel, clear_list, line, list_view, note

if TYPE_CHECKING:
    from .lab import ResearchLab

DISTINCT = "Distinct rank"


class InspectionPanel(ScrollPanel):
    def __init__(self, lab: ResearchLab) -> None:
        super().__init__(lab)
        self.lab = lab
        self.offer: Offer | None = None
        self.trail = Trail()
        self.distinct = DistinctPlan()
        self.pending: Trial | None = None
        layout = QHBoxLayout(self.body)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(18)

        first = QVBoxLayout()
        options = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.setAccessibleName("Next evidence strategy")
        self.mode.addItems([p.value for p in Policy])
        self.mode.addItem(TRIAL)
        self.mode.addItem(DISTINCT)
        self.mode.addItem(TWO)
        self.mode.setToolTip("Distinct rank follows Explore order and skips inspected wording groups. "
                             "Two questions lets you check each part separately. "
                             "C1 uses PICO order for up to four inspections. Coverage first is the fallback.")
        self.mode.currentIndexChanged.connect(self.render)
        self.limit = QComboBox()
        self.limit.addItems([f"Limit  {n}" for n in range(1, MAX_INSPECTIONS + 1)])
        self.limit.setCurrentIndex(DEFAULT_LIMIT - 1)
        self.limit.setAccessibleName("Inspection budget")
        self.limit.currentIndexChanged.connect(self.resize_trail)
        options.addWidget(self.mode, 1)
        options.addWidget(self.limit)
        first.addLayout(options)
        status = QHBoxLayout()
        self.count = label("", "LabGroup")
        self.progress = QProgressBar()
        self.progress.setObjectName("Score")
        self.progress.setAccessibleName("Inspections used")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        status.addWidget(self.progress, 1)
        status.addWidget(self.count)
        first.addLayout(status)
        self.summary = note()
        first.addWidget(self.summary)
        self.log = list_view("Inspected passages")
        self.log.currentRowChanged.connect(self.display)
        first.addWidget(self.log, 1)
        self.group_bar = QWidget()
        grouped = QHBoxLayout(self.group_bar)
        grouped.setContentsMargins(0, 0, 0, 0)
        self.alternates = QComboBox()
        self.alternates.setAccessibleName("Ranked matches grouped with inspected excerpts")
        self.alternates.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.alternates.setMinimumContentsLength(8)
        self.review = button("Compare", self.review_group)
        self.review.setAccessibleName("Compare grouped passage with inspected excerpt")
        self.review.setToolTip("Open both quotations in Compare. Your inspection trail stays the same.")
        grouped.addWidget(self.alternates, 1)
        grouped.addWidget(self.review)
        first.addWidget(self.group_bar)
        undo = QHBoxLayout()
        self.back = button("Undo last", self.undo)
        self.clear = button("Start over", self.reset)
        undo.addWidget(self.back)
        undo.addWidget(self.clear)
        first.addLayout(undo)
        layout.addLayout(first, 3)

        center = QVBoxLayout()
        self.heading = label("NEXT INSPECTION", "LabGroup")
        center.addWidget(self.heading)
        self.two = PairReview(self)
        center.addWidget(self.two)
        self.target = note("", "LabTitle")
        self.why = note()
        self.go = button("Inspect next", self.inspect, "Primary")
        center.addWidget(self.target)
        center.addWidget(self.why)
        center.addWidget(self.go)
        center.addSpacing(5)
        center.addWidget(label("FOLLOW-UP CHECK", "LabGroup"))
        self.question = note()
        center.addWidget(self.question)
        center.addStretch()
        layout.addLayout(center, 3)

        last = QVBoxLayout()
        last.addWidget(label("QUESTION TERM COVERAGE", "LabGroup"))
        self.map = note()
        last.addWidget(self.map)
        self.source = note("", "LabTitle")
        self.quote = reading("Last inspected quotation")
        self.quote.setPlaceholderText("Inspect a passage to read its exact wording.")
        last.addWidget(self.source)
        last.addWidget(self.quote, 1)
        self.open = button("Open in Explore", self.reveal)
        last.addWidget(self.open)
        layout.addLayout(last, 4)
        self.render()

    def reset(self) -> None:
        self.trail = Trail((), self.limit.currentIndex() + 1)
        self.render()

    def resize_trail(self, index: int) -> None:
        limit = max(index + 1, len(self.trail.visited))
        if limit != index + 1:
            self.limit.setCurrentIndex(limit - 1)
            return
        self.trail = Trail(self.trail.visited, limit)
        self.render()

    def render(self) -> None:
        if self.pending:
            queue = self.lab.queue
            if queue.pending is self.pending or (queue.active and queue.active.request is self.pending):
                queue.cancel()
            self.pending = None
            self.lab.busy(False)
        result = self.lab.result
        paired = result is not None and self.mode.currentText() == TWO
        if not paired:
            self.two.discard()
        self.heading.setText("TWO QUESTIONS" if paired else "NEXT INSPECTION")
        self.go.setText("Inspect next")
        self.go.setVisible(not paired)
        self.offer = None
        self.distinct = DistinctPlan()
        self.alternates.clear()
        self.group_bar.hide()
        seen = self.trail.visited
        self.progress.setRange(0, self.trail.limit)
        self.progress.setValue(len(seen))
        self.progress.setFormat(f"{len(seen)} of {self.trail.limit}")
        self.count.setText(f"{len(seen)} of {self.trail.limit} inspected")
        self.progress.setAccessibleDescription(self.count.text())
        self.back.setEnabled(bool(seen))
        self.clear.setEnabled(bool(seen))
        self.go.setEnabled(False)
        if not result:
            self.target.setText("Start in Explore")
            self.why.setText("Add sources and analyze a question to build an inspection sequence.")
            self.map.clear()
            self.question.setText("Each choice stays here. No links open and no page receives your question.")
            self.summary.clear()
            clear_list(self.log, [])
            self.display()
            return
        graph = result.graph
        summary = coverage(graph, self.trail)
        total = len(graph.query_terms)
        self.map.setText(f"{len(summary.seen)} of {total} matched   ·   "
                         f"Missing: {line(', '.join(summary.missing), 94) or 'none'}. "
                         "Terms alone do not establish support.")
        source = "source" if summary.sources == 1 else "sources"
        excerpt = "excerpt" if summary.distinct == 1 else "excerpts"
        self.summary.setText(f"{summary.sources} {source} checked   ·   {summary.distinct} distinct {excerpt}")
        self.question.setText(follow_up(graph, self.trail))
        titles = [f"{n}.  {line(graph.rows[i].part.source.title, 37)}\n{line(graph.rows[i].part.quote, 46)}"
                  for n, i in enumerate(seen, 1)]
        clear_list(self.log, titles, len(titles) - 1)
        self.display()
        self.lab.panel_status()
        if paired:
            self.two.render(result)
            return
        distinct = self.mode.currentText() == DISTINCT
        if distinct:
            self.show_groups(distinct_rank(result, self.trail))
        if len(seen) >= self.trail.limit:
            self.target.setText("Budget reached")
            self.why.setText("Review the excerpts, raise the limit or undo an inspection.")
            return
        if distinct:
            rank = self.distinct.rank
            suggestion = self.distinct.offer
            self.show_offer(suggestion)
            if suggestion:
                reason = suggestion.reason
                if reason == "next passage in rank order":
                    reason = "next match with different wording" if seen else "highest ranked match"
                self.why.setText(f"Explore #{rank} · {reason}.")
            return
        if not result.insufficient and self.mode.currentText() == TRIAL:
            if not result.scores:
                self.fallback("C1 needs native PICO order in Explore.")
            elif len(seen) >= DEFAULT_LIMIT:
                self.fallback("C1 is limited to four inspections.")
            elif self.lab.explore.cancel.isEnabled():
                self.fallback("A check is running.")
            elif candidates := offers(graph, result.ranked, self.trail):
                self.pending = Trial(self.lab.serial, candidates)
                self.target.setText("Comparing excerpts…")
                self.why.setText("Experimental C1 uses local scores only. No link opens.")
                self.lab.busy(True)
                self.lab.queue.submit(self.pending)
            else:
                self.show_offer(None)
            return
        proposal = None if result.insufficient else suggest(graph, result.ranked, self.trail,
                                                           Policy(self.mode.currentText()))
        self.show_offer(proposal)

    def show_groups(self, plan: DistinctPlan) -> None:
        self.distinct = plan
        if plan.grouped and self.lab.result:
            self.summary.setText(self.summary.text() + f"   ·   {len(plan.grouped)} grouped")
            for match in plan.grouped:
                doc = self.lab.result.graph.rows[match.other].part.source
                self.alternates.addItem(f"#{match.rank}  {line(doc.title, 42)}")
            self.group_bar.show()

    def review_group(self) -> None:
        lab, plan = self.lab, self.distinct
        index = self.alternates.currentIndex()
        if not (lab.result and lab.standard() and lab.enabled and 0 <= index < len(plan.grouped)):
            return
        generation = lab.serial

        def display(ok: bool) -> None:
            result = lab.result
            if (not ok or not lab.enabled or not lab.standard() or lab.serial != generation
                    or not result or not result.current(generation, lab.selection)
                    or lab.tabs.currentWidget() is not self or self.distinct is not plan
                    or self.alternates.currentIndex() != index):
                return
            pair = plan.grouped[index]
            rows = result.graph.rows
            lab.compare.review_group(rows[pair.inspected].part, rows[pair.other].part)

        lab.captures.check_all(display)

    def deliver(self, task: Trial, choice: Choice | None) -> None:
        result = self.lab.result
        if not result or self.pending is not task or not result.current(self.lab.serial, self.lab.selection):
            return

        def present(current: bool) -> None:
            if self.pending is not task or self.lab.result is not result or not self.lab.standard():
                return
            self.pending = None
            self.lab.busy(False)
            if not current or not self.lab.check_saved():
                return
            if choice is None or choice.offer not in task.candidates:
                self.fallback("C1 unavailable.")
            elif not choice.offer.features[6] or not result.graph.rows[choice.offer.index].matched:
                self.fallback("C1 abstained on repeated or unmatched wording.")
            else:
                self.show_offer(choice.offer, f"C1 trial · strongest positive cue: {choice.cue}. ")

        self.lab.captures.check_all(present)

    def fallback(self, explanation: str) -> None:
        result = self.lab.result
        if result:
            self.show_offer(suggest(result.graph, result.ranked, self.trail), explanation + " Coverage first. ")

    def show_offer(self, offer: Offer | None, explanation: str = "") -> None:
        result = self.lab.result
        if not result:
            return
        self.offer = offer
        if not self.offer:
            self.target.setText("Insufficient evidence" if result.insufficient else "No further distinct match")
            self.why.setText(explanation + "Check the remaining passages in Explore or add a source.")
            return
        part = result.graph.rows[self.offer.index].part
        self.target.setText(line(part.source.title, 56))
        self.why.setText(explanation + self.offer.reason)
        self.go.setEnabled(True)

    def inspect(self) -> None:
        if self.offer and self.lab.result and self.lab.enabled and self.lab.standard() and self.lab.check_saved():
            self.trail = self.trail.visit(self.lab.result.graph, self.offer.index)
            self.render()

    def undo(self) -> None:
        self.trail = self.trail.undo()
        self.render()

    def current(self) -> Passage | None:
        index = self.log.currentRow()
        if self.lab.result and 0 <= index < len(self.trail.visited):
            return self.lab.result.graph.rows[self.trail.visited[index]].part
        return None

    def display(self) -> None:
        part = self.current()
        self.open.setEnabled(bool(part))
        self.quote.setPlainText(part.quote if part else "")
        self.source.setText(f"{line(part.source.title, 36)}  ·  {part.source.revision}" if part else "")

    def reveal(self) -> None:
        if part := self.current():
            self.lab.focus_row(part)
