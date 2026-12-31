"""Compose a temporary list from explicit inputs and review every lasting action."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from octobrowse.campaign_tags import has_tags, preview
from octobrowse.ferry_lesson import FERRY, PIER, SHUTTLE
from octobrowse.link_basket import Basket, Receipt
from octobrowse.workspace_review import build_review
from octobrowse.workspaces import MAX_WORKSPACE_TABS, normalize_workspaces

from .basket_actions import PasteDialog, ReviewDialog, large
from .basket_list import BasketList, line
from .basket_review import Review, encoded, normalized, open_selected, review, save_new
from .reflow import fit_row, fit_scroll
from .saved import STORAGE_ERRORS
from .trail_review import picker
from .trail_tools import TrailWindow, single, standard, tooltip, wrap
from .widgets import button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse

_ERRORS = (*STORAGE_ERRORS, RuntimeError)


class BasketDialog(TrailWindow):
    def __init__(self, browser: OctoBrowse, identifier: str = "", *, example: bool = False) -> None:
        super().__init__(browser, "Link Basket", 1120, 732)
        self.example = example
        self.opened = 0
        self.saved = ""
        self.head = line()
        self.head.addWidget(label("Link Basket", "PaletteTitle"))
        self.head.addStretch()
        self.demo = button("Try the ferry list", self.lesson)
        self.demo.setVisible(not example)
        self.head.addWidget(self.demo)
        self.refresh = button("Refresh", self.reload)
        self.refresh.setToolTip("Recheck this window and the number of saved editions without visiting any site.")
        self.head.addWidget(self.refresh)
        self.content.addLayout(self.head)
        self.intro = wrap(
            "Fictional example   ·   One repeated address and two saved sources. "
            "Select With saved copies, then Number Trails. The example cannot open sites or save workspaces."
            if example else
            "Add web addresses for review. Only standard tabs count. Queries and fragments stay distinct. "
            "The basket lasts until you close it. Check links for private tokens before sharing."
        )
        self.content.addWidget(self.intro)
        self.inputs = line()
        self.add = line()
        self.paste = button("Paste links…", self.paste_links, "Primary")
        self.tabs = button("Add open tabs", lambda: self.collect("Open tabs"))
        self.archive = button("Add saved pages", lambda: self.collect("Saved Pages"))
        for control in (self.paste, self.tabs, self.archive):
            self.add.addWidget(control)
            control.setVisible(not example)
        self.inputs.addLayout(self.add)
        self.combine = line()
        self.spaces = picker("Existing workspace to add", 14)
        self.combine.addWidget(self.spaces, 1)
        self.workspace = button("Add workspace", lambda: self.collect("Workspace"))
        self.combine.addWidget(self.workspace)
        self.inputs.addLayout(self.combine, 1)
        self.content.addLayout(self.inputs)
        self.list = BasketList()
        if example:
            self.list.empty.setText("Use Undo to bring the fictional ferry list back.")
        self.content.addWidget(self.list, 1)
        self.actions = line()
        self.local = line()
        self.numbers = button("Number Trails…", self.trace)
        self.reader = button("Offline reader…", self.reader_export)
        self.reader.setToolTip("Review and export an offline HTML reader from the checked saved sources.")
        self.local.addWidget(self.numbers)
        self.local.addWidget(self.reader)
        self.actions.addLayout(self.local)
        self.actions.addStretch()
        self.out = line()
        self.tags = button("Review tags…", self.review_tags)
        self.tags.setToolTip("Preview optional removal of recognized campaign fields from checked links.")
        self.out.addWidget(self.tags)
        self.copy = button("Copy links", self.copy_links)
        self.copy.setToolTip("Copy all checked addresses, including full query strings and fragments.")
        self.save = button("Save new workspace…", lambda: self.confirm(True))
        self.out.addWidget(self.copy)
        self.out.addWidget(self.save)
        self.actions.addLayout(self.out)
        self.content.addLayout(self.actions)
        self.go = button("Open missing…", lambda: self.confirm(False), "Primary")
        self.bar.insertWidget(1, self.go)
        for control in (self.reader, self.save, self.go):
            control.setVisible(not example)
        self.list.changed.connect(self.sync)
        shortcut(self, "Ctrl+Z", self.list.undo.click)
        shortcut(self, "Ctrl+Y", self.list.redo.click)
        self.fill_workspaces(identifier)
        # Start empty, without reading the current window's URL list or the saved library.
        self.list.before = Review(None, {}, {})
        self.list.render()
        if example:
            self.collect("Ferry example")
        elif identifier:
            if self.spaces.currentData() == identifier:
                self.collect("Workspace")
            else:
                self.status.setText("The selected workspace is unavailable.")

    @property
    def basket(self) -> Basket:
        return self.list.basket

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "go"):
            self.fit()

    def fit(self) -> None:
        width = self.width() - 66
        for box in (self.head, self.add, self.combine, self.local, self.out):
            fit_row(box, width)
        fit_row(self.inputs, width, minimum=800)
        fit_row(self.actions, width, minimum=700)
        self.list.fit(width)
        fit_scroll(self.scroll, self.list)

    def fill_workspaces(self, identifier: str = "") -> None:
        self.spaces.clear()
        if not self.example:
            for entry in reversed(self.browser.workspaces):
                self.spaces.addItem(single(entry["name"]), entry["id"])
                self.spaces.setItemData(self.spaces.count() - 1, tooltip(entry["name"]), Qt.ItemDataRole.ToolTipRole)
        for control in (self.spaces, self.workspace):
            control.setVisible(bool(self.spaces.count()))
        if identifier:
            self.spaces.setCurrentIndex(self.spaces.findData(identifier))

    def modal(self, dialog) -> bool:
        self.browser.tabs.currentChanged.connect(dialog.reject)
        self.finished.connect(dialog.reject)
        try:
            return bool(dialog.exec()) and self.guard()
        finally:
            dialog.deleteLater()

    def lesson(self) -> None:
        if not self.example and self.guard():
            show_basket(self.browser, example=True)

    def reload(self) -> None:
        if not self.guard():
            return
        try:
            self.list.before = review(self.browser, example=self.example)
            self.fill_workspaces(self.spaces.currentData())
            self.list.render()
            self.status.setText("Checked the current window and Saved Pages. No links opened.")
        except _ERRORS as exc:
            self.status.setText(single(str(exc), 180))

    def paste_links(self) -> None:
        if self.example or not self.guard():
            return
        initial = self.basket
        dialog = PasteDialog(self, initial)
        if self.modal(dialog) and initial == self.basket:
            try:
                before = review(self.browser)
                if dialog.receipt:
                    self.apply_batch(dialog.basket, dialog.receipt, before)
                elif dialog.batch:
                    self.assemble(dialog.batch, "Pasted", before)
            except _ERRORS as exc:
                self.status.setText(single(str(exc), 180))

    def apply_batch(self, basket: Basket, receipt: Receipt, before: Review) -> None:
        self.list.before = before
        self.list.update_list(basket)
        self.status.setText(receipt.describe())
        if basket.links:
            self.list.table.setFocus()

    def assemble(self, addresses: tuple[str, ...], origin: str, before: Review) -> None:
        initial = self.basket

        def compute(check):
            return initial.collect(addresses, origin, normalized, check=check)

        def loaded(result):
            if initial is self.basket and self.guard():
                self.apply_batch(*result, before)

        if large(addresses):
            self.work("Reviewing addresses…", compute, loaded)
        else:
            loaded(compute(None))

    def collect(self, origin: str) -> None:
        if not self.guard() or self.example != (origin == "Ferry example"):
            return
        try:
            before = review(self.browser, example=self.example)
            if origin == "Ferry example":
                addresses = (FERRY, SHUTTLE, FERRY, PIER)
            elif origin == "Open tabs":
                addresses = tuple(tab.address for tab in before.window.observed)
            elif origin == "Saved Pages":
                catalog = self.browser.saved_pages.version_catalog()
                addresses = tuple(hit.url for hit in catalog)
            elif origin == "Workspace":
                record = self.browser.workspace_by_id(self.spaces.currentData())
                if not record or normalize_workspaces([record]) != [record]:
                    raise ValueError("Workspace unavailable. Refresh the list.")
                addresses = tuple(entry["url"] for entry in record["tabs"])
            else:
                return
            self.assemble(addresses, origin, before)
        except _ERRORS as exc:
            self.status.setText(single(str(exc), 180))

    def sync(self) -> None:
        before = self.list.before
        count = len(self.basket.checked)
        saved = sum(bool(before.match(row).copies) for row in self.basket.checked)
        self.copy.setEnabled(count > 0)
        self.tags.setVisible(not self.example and has_tags(self.basket))
        self.save.setEnabled(not self.example and 0 < count <= MAX_WORKSPACE_TABS)
        self.numbers.setEnabled(saved > 0)
        self.reader.setEnabled(not self.example and 0 < count <= MAX_WORKSPACE_TABS and saved > 0)
        for control in (self.numbers, self.copy):
            control.setVisible(bool(self.basket.links))
        for control in (self.reader, self.save, self.go):
            control.setVisible(bool(self.basket.links) and not self.example)
        try:
            targets = before.plan(self.basket)
            self.go.setEnabled(True)
            self.go.setText(f"Open missing ({len(targets)})…")
            self.go.setToolTip("Review the missing destinations before opening any tabs.")
        except ValueError as exc:
            self.go.setText("Open missing…")
            self.go.setEnabled(False)
            self.go.setToolTip(tooltip(str(exc)))
        message = "Review all checked destinations before saving or opening."
        if self.example:
            message = "Fictional list. All actions stay offline."
        elif not self.basket.links:
            message = "The basket is empty. No other tabs or saved lists have changed."
        elif count > MAX_WORKSPACE_TABS:
            message = f"For a workspace or offline reader, check at most {MAX_WORKSPACE_TABS} addresses."
        self.status.setText(message)
        # Adding the first batch and checking a tagged link reveal extra actions.
        self.fit()

    def copy_links(self) -> None:
        if self.guard() and self.basket.urls:
            QApplication.clipboard().setText("\n".join(encoded(address) for address in self.basket.urls))
            self.status.setText("Copied checked addresses, including query strings and fragments.")

    def review_tags(self) -> None:
        if self.example or self.job or not self.guard():
            return
        before = self.basket

        def compute(check):
            return preview(before, check=check, normalize=normalized)

        def loaded(proposals):
            if before is self.basket and proposals and self.guard():
                self.edit_tags(before, proposals)

        if large(before.urls):
            self.work("Preparing tag review…", compute, loaded)
        else:
            loaded(compute(None))

    def edit_tags(self, before, proposals) -> None:
        from .campaign_review import TagDialog

        dialog = TagDialog(self, before, proposals)
        if not self.modal(dialog) or self.basket != before:
            return
        revision = dialog.revision
        if revision and revision.edited:
            try:
                self.list.before = review(self.browser)
                self.list.update_list(revision.after)
                self.status.setText(f"Removed {revision.removed} campaign fields from the basket. Undo is available.")
            except _ERRORS as exc:
                self.status.setText(single(str(exc), 180))

    def trace(self) -> None:
        from .number_trails import show_numbers

        if self.guard() and self.basket.urls and self.numbers.isEnabled():
            if show_numbers(self.browser, urls=self.basket.urls, example=self.example):
                self.accept()

    def reader_export(self) -> None:
        from .reader_export import ReaderExportDialog

        if self.example or not self.guard() or not self.reader.isEnabled():
            return
        try:
            browser = self.browser
            data = self.basket.workspace("Link Basket")
            plan = build_review(data, browser.notes, browser.saved_pages.version_catalog())
            if not any(item.versions for item in plan.sources):
                raise ValueError("No saved copies left in this selection. Refresh the basket.")

            class Reader(ReaderExportDialog):
                def _chapter(self, row):
                    if not standard(browser):
                        raise ValueError("Use a standard tab.")
                    return super()._chapter(row)

            dialog = Reader(self, browser.saved_pages, plan, browser.notes)
            # All of these sources were explicitly checked in the basket.
            # The user can still change versions or remove individual chapters.
            dialog._select_all(True)
            if self.modal(dialog):
                self.status.setText("Saved the reviewed offline reader.")
        except _ERRORS as exc:
            self.status.setText(single(str(exc), 180))

    def confirm(self, save: bool) -> None:
        if self.example or self.job or not self.guard() or not self.basket.urls:
            return
        basket = self.basket
        before = self.list.before
        try:
            links = basket.urls if save else before.plan(basket)
            dialog = ReviewDialog(self, links, save=save)
            if not self.modal(dialog):
                return
            if self.basket != basket or before is not self.list.before:
                raise ValueError("The basket changed. Review and confirm again.")
            if save:
                entry = save_new(self.browser, basket, dialog.name.text())
                self.saved = entry["id"]
                self.fill_workspaces(self.saved)
                self.status.setText(f"Saved {len(links)} links in “{entry['name']}”. No sites opened.")
            else:
                self.opened = open_selected(self.browser, basket, before, links)
                self.browser.set_status(f"Opened {self.opened} missing tabs in the background.")
                self.accept()
        except _ERRORS as exc:
            self.status.setText(single(str(exc), 180))


def show_basket(browser: OctoBrowse, identifier: str = "", *, example: bool = False) -> bool:
    if not standard(browser) or browser.tabs.page_fullscreen:
        browser.set_status("Use a standard tab outside page fullscreen for Link Basket.")
        return False
    dialog = BasketDialog(browser, identifier, example=example)
    try:
        return bool(dialog.exec())
    finally:
        dialog.deleteLater()
