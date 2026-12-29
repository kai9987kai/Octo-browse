"""Window-bound explicit voting. State never enters SettingsStore or Saved Pages."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QMessageBox, QVBoxLayout,
)

from octobrowse.cortex.feedback import Adjustment, Cue, Receipt, ReceiptBook, Rule, Vote, cue
from octobrowse.cortex.ranking import Order
from octobrowse.cortex.storage import (
    MAX_SCOPES, Ledger, StorageError, Store, export_diagnostics, workspace_key,
)
from ..widgets import button, label
from .compare import reading
from .views import ScrollPanel, line, note

if TYPE_CHECKING:
    from .lab import ResearchLab


class LearningPanel(ScrollPanel):
    """Votes update both local rules for comparison. Applying either rule is a separate choice."""

    def __init__(self, lab: ResearchLab) -> None:
        super().__init__(lab)
        self.lab = lab
        self.store = Store(lab.browser.store.directory)
        self.session = Ledger()
        self.saved = Ledger()
        self.book = ReceiptBook()
        self.receipt: Receipt | None = None
        self.waiting = False
        self.epoch = 0
        self.sync = QTimer(self)
        self.sync.setInterval(2200)
        self.sync.timeout.connect(self.current_disk)
        layout = QHBoxLayout(self.body)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(16)
        settings = QVBoxLayout()
        settings.addWidget(label("EXPLICIT FEEDBACK", "LabGroup"))
        self.opt_in = QCheckBox("Learn from my votes")
        self.opt_in.setToolTip("Each vote updates simple decay and experimental LANTERN for comparison")
        self.opt_in.toggled.connect(self.consent)
        self.paused = QCheckBox("Pause learning")
        self.paused.setEnabled(False)
        self.paused.toggled.connect(self.consent)
        self.remember = QCheckBox("Use saved preferences")
        self.remember.setToolTip("Use a separate profile file. Only new explicit votes are saved.")
        self.remember.toggled.connect(self.change_persistence)
        self.scope = QComboBox()
        self.scope.setAccessibleName("Feedback scope")
        self.scope.addItem("This profile", 0)
        self.scope.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.scope.setMinimumContentsLength(10)
        self.scope.currentIndexChanged.connect(self.changed_scope)
        self.rule = QComboBox()
        self.rule.setAccessibleName("Adjustment for Cortex and PICO ordering")
        self.rule.addItems([r.value for r in Rule])
        self.rule.currentIndexChanged.connect(self.changed_rule)
        for w in (self.opt_in, self.paused, self.remember, self.scope, self.rule):
            settings.addWidget(w)
        self.notice = note()
        settings.addWidget(self.notice)
        settings.addStretch()
        layout.addLayout(settings, 3)

        feedback = QVBoxLayout()
        top = QHBoxLayout()
        self.heading = label("PASSAGE", "LabGroup")
        top.addWidget(self.heading)
        top.addStretch()
        self.previous = button("Previous", lambda: self.move(-1))
        self.next = button("Next", lambda: self.move(1))
        self.next.setAccessibleName("Next passage to review")
        self.previous.setAccessibleName("Previous passage to review")
        top.addWidget(self.previous)
        top.addWidget(self.next)
        feedback.addLayout(top)
        self.source = note("", "LabTitle")
        feedback.addWidget(self.source)
        self.passage = reading("Displayed suggestion for explicit feedback")
        self.passage.setPlaceholderText("Analyze a question in Explore, then select an excerpt to review.")
        feedback.addWidget(self.passage, 1)
        self.reason = note()
        feedback.addWidget(self.reason)
        controls = QHBoxLayout()
        self.up = button("Helpful", lambda: self.vote(Vote.HELPFUL), "Primary")
        self.down = button("Not helpful", lambda: self.vote(Vote.UNHELPFUL))
        self.dismiss = button("Dismiss", lambda: self.vote(Vote.DISMISS))
        self.dismiss.setToolTip("Close this receipt without changing any counters")
        for control in (self.up, self.down, self.dismiss):
            controls.addWidget(control)
        feedback.addLayout(controls)
        layout.addLayout(feedback, 4)

        state = QVBoxLayout()
        self.count = label("LOCAL STATE", "LabGroup")
        state.addWidget(self.count)
        self.stats = reading("Local preference counters and comparison")
        state.addWidget(self.stats, 1)
        self.export = button("Export aggregate counts", self.export_counts)
        self.export.setToolTip("Write numeric diagnostics only, with no source identifiers, page text or questions")
        state.addWidget(self.export)
        reset = QHBoxLayout()
        self.erase = button("Reset scope", self.reset_scope)
        self.erase_all = button("Reset all", self.reset_all)
        reset.addWidget(self.erase)
        reset.addWidget(self.erase_all)
        state.addLayout(reset)
        layout.addLayout(state, 3)
        self.refresh()

    @property
    def scope_id(self) -> int:
        return int(self.scope.currentData() or 0)

    @property
    def ledger(self) -> Ledger:
        return self.saved if self.remember.isChecked() else self.session

    def allowed(self) -> bool:
        return self.lab.enabled and self.lab.standard()

    def recording(self) -> bool:
        return self.allowed() and self.opt_in.isChecked() and not self.paused.isChecked()

    def begin(self) -> None:
        previous = self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem("This profile", 0)
        seen = {0}
        for workspace in self.lab.browser.workspaces:
            try:
                key = workspace_key(workspace["id"])
            except (KeyError, TypeError, ValueError):
                continue
            if key not in seen:
                self.scope.addItem("Workspace · " + line(workspace["name"], 45), key)
                seen.add(key)
        self.scope.blockSignals(previous)
        self.refresh()

    def end(self) -> None:
        self.sync.stop()
        self.session = self.saved = Ledger()
        for control in (self.opt_in, self.paused, self.remember):
            control.blockSignals(True)
            control.setChecked(False)
            control.blockSignals(False)
        self.paused.setEnabled(False)
        self.rule.blockSignals(True)
        self.rule.setCurrentIndex(0)
        self.rule.blockSignals(False)
        self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem("This profile", 0)
        self.scope.blockSignals(False)
        self.clear_suggestions()

    def clear_suggestions(self) -> None:
        self.epoch += 1
        self.waiting = False
        self.book.clear()
        self.receipt = None
        self.refresh()

    def clear_persistent_access(self) -> None:
        self.sync.stop()
        self.saved = Ledger()
        for control in (self.remember, self.opt_in, self.paused):
            control.blockSignals(True)
            control.setChecked(False)
            control.blockSignals(False)
        self.rule.blockSignals(True)
        self.rule.setCurrentIndex(0)
        self.rule.blockSignals(False)
        self.paused.setEnabled(False)
        self.clear_suggestions()
        self.lab.changed()
        self.lab.status.setText("Saved state unavailable or changed. Feedback stopped. Reopen it or use Reset all.")

    def current_disk(self) -> bool:
        if self.remember.isChecked():
            try:
                if self.saved != self.store.read():
                    raise StorageError("Stale preference snapshot.")
            except (OSError, RuntimeError, ValueError):
                self.clear_persistent_access()
                return False
        return True

    def adjustment(self, order: Order) -> Adjustment | None:
        rule = Rule(self.rule.currentText())
        if self.allowed() and rule != Rule.STATIC and order != Order.ORIGINAL:
            return Adjustment(self.ledger.state(self.scope_id), rule)
        return None

    def consent(self) -> None:
        self.epoch += 1
        self.waiting = False
        self.paused.setEnabled(self.opt_in.isChecked())
        if not self.opt_in.isChecked() and self.paused.isChecked():
            self.paused.setChecked(False)
        self.refresh()

    def change_persistence(self, enabled: bool) -> None:
        if not self.allowed():
            return
        self.sync.stop()
        try:
            self.saved = self.store.read() if enabled else Ledger()
        except (OSError, RuntimeError, ValueError):
            self.clear_persistent_access()
            return
        if enabled:
            self.sync.start()
        self.changed_scope()

    def changed_scope(self) -> None:
        self.clear_suggestions()
        self.changed_rule()

    def changed_rule(self) -> None:
        self.refresh()
        if self.allowed():
            if self.lab.result and self.lab.result.request.order != Order.ORIGINAL:
                self.lab.search()
            elif self.lab.queue.active and not self.lab.result:
                self.lab.cancel()

    def refresh(self) -> None:
        ledger = self.ledger
        state = ledger.state(self.scope_id)
        persistent = self.remember.isChecked()
        self.notice.setText(("New votes go to a separate numeric profile file." if persistent else
                             "Session only. Closing the Lab forgets these votes.")
                            + " Both rules update. Original stays unchanged.")
        noun = "vote" if state.count == 1 else "votes"
        self.count.setText(f"{'SAVED' if persistent else 'SESSION'}   /   {state.count:,} {noun}")
        lines = ["Simple   /   LANTERN    ·    −127 to +127"]
        for key in Cue:
            counter = state.counters[key]
            lines.append(f"{counter.simple:+d}  /  {counter.adaptive:+d}     {key.title} ({counter.votes})")
        lines.extend(("", f"{len(ledger.entries)} of {MAX_SCOPES} scopes in use. No automatic learning."))
        self.stats.setPlainText("\n".join(lines))
        self.erase.setEnabled(bool(state.count))
        self.export.setEnabled(bool(state.count))
        self.present()

    def present(self) -> None:
        row = self.lab.current()
        result = self.lab.result
        self.receipt = None
        index = self.lab.explore.hits.currentRow()
        self.previous.setEnabled(bool(result and index > 0))
        self.next.setEnabled(bool(result and index + 1 < len(result.ranked)))
        if not row or not result:
            self.heading.setText("PASSAGE")
            self.passage.clear()
            self.source.clear()
            self.reason.setText("Only explicit votes count. No click, scroll or visit history is used.")
        else:
            doc = row.part.source
            static = result.static.index(row) + 1
            self.heading.setText(f"STATIC #{static}   /   SHOWN #{index + 1}")
            self.passage.setPlainText(row.part.quote)
            self.source.setText(f"{line(doc.title, 38)}  ·  {doc.revision}")
            detail = "Enable voting to rate this excerpt."
            if self.paused.isChecked():
                detail = "Learning paused. No feedback will be accepted."
            elif result.insufficient or not row.matched:
                detail = "Insufficient match. No vote requested."
            elif self.recording() and self.lab.tabs.currentWidget() is self:
                self.receipt = self.book.issue(row, self.lab.serial, self.scope_id)
                if self.receipt:
                    detail = f"Suggestion {self.receipt.token[:10]}   ·   {cue(row).title}"
                else:
                    detail = "Already reviewed for this analysis."
            self.reason.setText(detail)
        for action in (self.up, self.down, self.dismiss):
            action.setEnabled(bool(self.receipt) and not self.waiting)

    def move(self, delta: int) -> None:
        hits = self.lab.explore.hits
        index = hits.currentRow() + delta
        if 0 <= index < hits.count():
            hits.setCurrentRow(index)

    def vote(self, vote: Vote) -> None:
        lab, row, receipt = self.lab, self.lab.current(), self.receipt
        if not self.recording() or not row or not receipt or self.waiting or not lab.check_saved():
            return
        epoch = self.epoch
        self.waiting = True
        self.present()

        def apply(ok: bool) -> None:
            if epoch != self.epoch or not self.recording():
                return
            self.waiting = False
            if (not ok or lab.tabs.currentWidget() is not self or lab.current() != row or not lab.check_saved()
                    or not self.current_disk()):
                self.present()
                return
            reward = self.book.redeem(receipt.token, vote, lab.serial, self.scope_id, lab.selection,
                                      row.part, enabled=self.recording(), private=not lab.standard())
            if reward is None:
                lab.status.setText("No current receipt. Analyze again to refresh the suggestion.")
            elif vote == Vote.DISMISS:
                lab.status.setText("Dismissed for this analysis. Counters unchanged.")
            else:
                try:
                    before = self.ledger
                    updated = before.update(self.scope_id, reward)
                    if self.remember.isChecked():
                        self.store.replace(before, updated)
                        self.saved = updated
                    else:
                        self.session = updated
                    lab.status.setText("Vote recorded. Reanalyze in Cortex or PICO order to apply your chosen rule.")
                except (OSError, RuntimeError, ValueError):
                    if len(self.ledger.entries) >= MAX_SCOPES and not self.ledger.state(self.scope_id).count:
                        lab.status.setText("Scope limit reached. Reset an existing scope before adding another.")
                    else:
                        self.clear_persistent_access()
                    return
            self.refresh()

        lab.captures.check_all(apply)

    def reset_scope(self) -> None:
        if not self.allowed() or not self.current_disk():
            return
        before = self.ledger
        updated = before.without(self.scope_id)
        if self.remember.isChecked():
            try:
                self.store.replace(before, updated)
                self.saved = updated
            except (OSError, RuntimeError, ValueError):
                self.clear_persistent_access()
                return
        else:
            self.session = updated
        self.changed_scope()
        self.lab.status.setText("This preference scope was cleared. Other browser data is unchanged.")

    def reset_all(self) -> None:
        if not self.allowed():
            return
        answer = QMessageBox.question(
            self, "Forget Cortex preferences?",
            "Delete saved Cortex preferences for this profile and clear this window’s session votes? "
            "This includes workspace scopes. Other browser data is unchanged.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes or not self.allowed():
            return
        try:
            self.store.reset()
        except (OSError, RuntimeError, ValueError):
            self.lab.status.setText("Could not delete the preference file. Check the profile directory.")
            return
        self.end()
        self.begin()
        self.changed_rule()
        self.lab.status.setText("Forgot saved preferences and this session’s votes. Learning is off.")

    def export_counts(self) -> None:
        if not self.allowed() or not self.current_disk():
            return
        directory = QFileDialog.getExistingDirectory(self, "Export Cortex aggregate counts")
        if not directory or not self.allowed() or not self.current_disk():
            return
        try:
            path = export_diagnostics(self.ledger.state(self.scope_id), Path(directory))
            self.lab.status.setText(f"Exported {path.name}. Only aggregate counts and magnitude are included.")
        except (OSError, RuntimeError, ValueError):
            self.lab.status.setText("Counts could not be exported. Choose a writable local folder.")
