"""Show the full original and proposed addresses before editing a temporary basket."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout

from octobrowse.campaign_tags import Proposal, combine
from octobrowse.link_basket import Basket

from .basket_review import encoded
from .reflow import fit_row
from .trail_tools import plain, single, tooltip, wrap
from .widgets import ToolDialog, button


class TagDialog(ToolDialog):
    def __init__(self, owner, basket: Basket, proposals: tuple[Proposal, ...]) -> None:
        super().__init__(owner, "Review campaign tags", 980, 576)
        self.basket = basket
        self.proposals = proposals
        self.revision = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.addWidget(wrap("Review campaign tags", "PaletteTitle"))
        layout.addWidget(wrap(
            "Only checked links with recognized campaign fields are shown. Check each edit you want. "
            "A different address may lead to different content. Other tracking or sensitive data can remain. "
            "No websites, tabs or saved lists will change."
        ))
        self.body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.list = QListWidget()
        self.list.setAccessibleName("Proposed edits. Check each one to include it.")
        self.list.setMinimumHeight(80)
        self.body.addWidget(self.list, 2)
        self.review = plain("Original address, proposed destination and removed fields")
        self.review.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.review.setMinimumHeight(100)
        self.body.addWidget(self.review, 3)
        layout.addLayout(self.body, 1)
        self.status = wrap("", "ReviewTotals")
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(button("Cancel", self.reject))
        self.apply = button("Apply to basket", self.accept, "Primary")
        buttons.addWidget(self.apply)
        layout.addLayout(buttons)
        for p in self.proposals:
            title = single(encoded(p.before), 58)
            item = QListWidgetItem(f"{p.index + 1}   ·   {title}")
            item.setToolTip(tooltip(encoded(p.before)))
            if p.reason:
                item.setText("Kept   ·   " + item.text())
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
            else:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.currentRowChanged.connect(self.inspect)
        self.list.itemChanged.connect(self.refresh)
        self.list.setCurrentRow(0)
        self.refresh()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "body"):
            fit_row(self.body, event.size().width() - 36, minimum=730)

    def inspect(self, index: int) -> None:
        if 0 <= index < len(self.proposals):
            proposal = self.proposals[index]
            reason = proposal.reason
            change = reason or ("PROPOSED\n" + encoded(proposal.after) + "\n\nREMOVE\n" + ", ".join(proposal.tags))
            self.review.setPlainText("ORIGINAL\n" + encoded(proposal.before) + "\n\n" + change)

    def refresh(self) -> None:
        indices = [p.index for i, p in enumerate(self.proposals)
                   if self.list.item(i).flags() & Qt.ItemFlag.ItemIsUserCheckable
                   and self.list.item(i).checkState() == Qt.CheckState.Checked]
        self.revision = combine(self.basket, self.proposals, indices)
        self.apply.setEnabled(bool(self.revision.edited))
        self.status.setText(
            f"Addresses to edit   {self.revision.edited}   ·   Tags to remove   {self.revision.removed}   ·   "
            f"Duplicates to group   {self.revision.grouped}   ·   Undo is available in the basket."
        )
