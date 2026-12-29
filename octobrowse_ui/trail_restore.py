"""Review an additive merge first. Keep independent, guarded receipts for each store."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QComboBox, QHBoxLayout

from octobrowse.saved_pages import RestoreReceipt, SavedPages
from octobrowse.trail_transfer import Preview

from .research_backup import commit_research
from .trail_select import note_text
from .trail_tools import TrailWindow, plain, single, snapshot, wrap
from .widgets import button

if TYPE_CHECKING:
    from main import OctoBrowse


def _report(state: Preview) -> str:
    """List each actual insertion, duplicate and conflicting edit before applying anything."""
    group = state.research.groups[0]
    summary = [f"{'Already here' if group.existing else 'Add board'}   /   {group.board.name}"]
    if group.name != group.board.name:
        summary.append("Renamed on import. Your existing board will stay as it is.")
    summary.append("\nNOTES")
    added = {note["id"] for note in state.research.additions}
    conflicts = state.research.conflicts
    notes = {n["id"]: n for n in state.after.notes}
    for key in group.identifiers:
        note = notes[key]
        action = "Add" if key in added else "Keep"
        name = single(note["title"] or note["quote"] or note["body"], 120)
        suffix = "   ·   Both edits retained" if key in conflicts else ""
        summary.append(f"{action}    {name}{suffix}")
    summary.append("\nSAVED COPIES   /   Oldest first within each source")
    for item in state.ordered:
        if not item.id:
            summary.append(f"Add    {item.timestamp}   ·   {item.page.title}\n          {item.page.url}")
    if not state.additions:
        summary.append("All selected copies are already in Saved Pages.")
    return "\n".join(summary)


class ReviewDialog(TrailWindow):
    def __init__(self, browser: OctoBrowse, state: Preview) -> None:
        super().__init__(browser, "Review guided transfer", 846, 672)
        self.state = state
        self.receipt: RestoreReceipt | None = None
        self.applied = False
        self.changed = False
        self.heading = wrap("Review the additions", "PaletteTitle")
        self.content.addWidget(self.heading)
        summary = state.merged_coverage
        old = state.local_coverage.located
        self.totals = wrap(
            f"{state.new_notes} new notes    ·    {state.additions} new saved copies    ·    "
            f"Quotes located    {old} → {summary.located} of {summary.quotes}"
            + ("    ·    Partial scan" if state.incomplete else ""), "ReviewTotals",
        )
        self.content.addWidget(self.totals)
        self.content.addWidget(wrap(
            "Your current versions stay current. Both edits of a conflicting note are kept. "
            "Copies and research are saved separately. You can undo each step here until you close this review."
        ))
        self.edits = QComboBox()
        self.edits.setAccessibleName("Choose a differing edit")
        self.edits.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.edits.setMinimumContentsLength(12)
        for i, (key, note) in enumerate(state.research.conflicts.items(), 1):
            self.edits.addItem(f'{i}   ·   {single(note["title"] or note["body"] or note["quote"])}', key)
        self.edits.currentIndexChanged.connect(self.show_edit)
        self.edits.hide()
        self.content.addWidget(self.edits)
        self.report = plain("Planned additions and existing notes")
        self.report.setMinimumHeight(145)
        self.report.setPlainText(_report(state))
        self.content.addWidget(self.report, 1)
        choices = QHBoxLayout()
        self.changes = button("View differing edits", self.show_edits)
        self.changes.setVisible(bool(state.research.conflicts))
        choices.addWidget(self.changes)
        choices.addStretch()
        self.undo = button("Undo", self.rollback)
        self.apply = button("Add", self.advance, "Primary")
        choices.addWidget(self.undo)
        choices.addWidget(self.apply)
        self.content.addLayout(choices)
        self._showing_edits = False
        self.update_step()

    def show_edits(self) -> None:
        self._showing_edits = not self._showing_edits
        self.changes.setText("View summary" if self._showing_edits else "View differing edits")
        self.edits.setVisible(self._showing_edits)
        if self._showing_edits:
            self.show_edit()
        else:
            self.report.setPlainText(_report(self.state))

    def show_edit(self) -> None:
        key = self.edits.currentData()
        if key in self.state.research.conflicts:
            local = self.state.research.conflicts[key]
            other = next(n for n in self.state.after.notes if n["id"] == key)
            self.report.setPlainText(f"LOCAL EDIT\n\n{note_text(local, raw=True)}\n\n"
                                     f"OTHER EDIT\n\n{note_text(other, raw=True)}")

    def update_step(self) -> None:
        state = self.state
        needs_board = state.after != state.research.local
        need_copies = bool(state.additions and not self.receipt)
        self.undo.setVisible(bool(self.receipt or self.applied))
        self.undo.setText("Undo research" if self.applied else "Undo saved copies")
        self.apply.setVisible(need_copies or (needs_board and not self.applied))
        if state.identical:
            self.heading.setText("Already in your library")
            self.status.setText("No changes needed.")
        elif need_copies:
            self.heading.setText("Review the additions")
            self.apply.setText("Add saved copies")
            self.status.setText("The board will need a separate confirmation." if needs_board
                                else "The board is already here. Only saved copies would be added.")
        elif needs_board and not self.applied:
            self.heading.setText("Add the board and its notes")
            self.apply.setText("Add research")
            self.status.setText("Copies added. Closing now keeps only the copies." if self.receipt
                                else "The selected copies already exist. Your original notes will stay in place.")
        else:
            self.heading.setText("Transfer complete")
            self.status.setText("The additions are saved. Undo here before closing this review.")

    def advance(self) -> None:
        if self.job or not self.guard() or self.applied or self.state.identical:
            return
        state = self.state
        if snapshot(self.browser) != state.research.local:
            self.status.setText("Your notes or boards changed. Return to the selection and preview again.")
            return
        path = self.browser.saved_pages.path
        if path == ":memory:":
            self.status.setText("A local Saved Pages database is required to restore copies.")
            return
        if state.additions and not self.receipt:
            def add(_check):
                with SavedPages(path) as store:
                    return state.restore_pages(store)

            self.work("Adding only the reviewed copies…", add, self.added, cancellable=False)
        elif state.after != state.research.local:
            expected = self.receipt.after if self.receipt else state.before

            def confirm(check):
                with SavedPages(path) as store:
                    if store.snapshot() != expected:
                        raise ValueError("Saved Pages changed. Return to the selection and preview again.")
                check()

            self.work("Rechecking saved versions…", confirm, self.commit, cancellable=False)

    def added(self, receipt: RestoreReceipt) -> None:
        self.receipt = receipt
        self.changed = True
        self.browser.refresh_current_dashboard()
        self.update_step()

    def commit(self, _result=None, *, undo: bool = False) -> None:
        state = self.state
        original, after = state.research.local, state.after
        before, target = (after, original) if undo else (original, after)
        error = commit_research(self.browser, before, target)
        if error:
            self.status.setText(error + (" The copies remain saved." if self.receipt else ""))
            return
        self.applied = not undo
        self.changed = True
        self.update_step()
        if undo:
            self.status.setText("Research restored to its previous state."
                                + (" You can now undo the saved copies." if self.receipt else ""))

    def rollback(self) -> None:
        if self.job or not self.guard():
            return
        if self.applied:
            self.commit(undo=True)
        elif self.receipt:
            receipt = self.receipt
            path = self.browser.saved_pages.path

            def remove(_check):
                with SavedPages(path) as store:
                    return store.undo_restore(receipt)

            self.work("Removing only the added copies…", remove, self.removed, cancellable=False)

    def removed(self, count: int) -> None:
        self.receipt = None
        self.browser.refresh_current_dashboard()
        self.update_step()
        self.status.setText(f"Undid this transfer. Removed {count} added copies.")
