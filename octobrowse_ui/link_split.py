"""Extend native link menus with an explicit same-profile split action."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QContextMenuEvent
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QMenu

from octobrowse.urls import INTERNAL_HTTPS_HOST

from .highlights import LiveSource

if TYPE_CHECKING:
    from main import OctoBrowse


def eligible_link(url: QUrl) -> bool:
    return bool(
        url.isValid() and url.scheme() in {"http", "https"} and url.host()
        and url.host().rstrip(".").lower() != INTERNAL_HTTPS_HOST and "@" not in url.authority()
    )


def add_beside_action(menu: QMenu, browser: OctoBrowse, url: QUrl) -> None:
    """Copy the URL while the request is valid. Never hold onto a menu request."""
    source = browser.current_browser()
    tabs = browser.tabs
    if not eligible_link(url) or source is None or tabs.partner(source) or tabs.page_fullscreen:
        return
    target = QUrl(url)
    generation = source.property("document_generation")
    address = source.url()
    private = bool(source.property("private"))
    profile = source.page().profile()

    def open_beside() -> None:
        if browser.shutting_down:
            return
        if (
            browser.current_browser() is not source or tabs.indexOf(source) < 0 or tabs.partner(source)
            or tabs.page_fullscreen or source.property("document_generation") != generation
            or source.url() != address or source.property("private") is not private
            or source.page().profile() is not profile or browser.profile_for_tab(private) is not profile
        ):
            browser.set_status("The source tab changed. Choose the link again.")
            return
        new = browser.add_tab(target, "New Tab", private=private)
        if tabs.split(source, new):
            tabs.focus_other()

    action = menu.addAction("Open Link in Private Split View" if private else "Open Link in Split View")
    action.triggered.connect(open_beside)


class BrowserView(QWebEngineView):
    """Use WebEngine's standard menu, including its selection and editing commands."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__()
        self.browser = browser

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        request = self.lastContextMenuRequest()
        url = request.linkUrl() if request else QUrl()
        active = self.browser.current_browser() is self and not self.browser.tabs.page_fullscreen
        split = active and eligible_link(url) and not self.browser.tabs.partner(self)
        selection = request.selectedText() if request and not request.isContentEditable() else ""
        source = LiveSource.active(self.browser) if active and selection.strip() else None
        if not split and not source:
            super().contextMenuEvent(event)
            return
        menu = self.createStandardContextMenu()
        if menu.parent() is None:
            # popup() is non-blocking. Retain the menu until it closes.
            menu.setParent(self, menu.windowFlags())
        menu.addSeparator()
        if split:
            add_beside_action(menu, self.browser, url)
        if source:
            def highlight() -> None:
                if source == LiveSource.active(self.browser) and source.page.selectedText() in ("", selection):
                    self.browser.highlight_to_board()
                else:
                    self.browser.set_status("The selection changed. Highlight the passage again.")

            menu.addAction("Highlight on Research Board\tCtrl+Alt+H", highlight)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())
        event.accept()
