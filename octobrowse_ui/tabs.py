"""A keyboard-first switcher scoped to the initiating browsing profile."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout

from .split import BrowserTabs
from .widgets import SearchField, ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse


@dataclass(frozen=True)
class TabChoice:
    title: str
    url: str
    flags: tuple[str, ...]
    view: QWebEngineView | None = None
    closed: dict[str, Any] | None = None


class TabSwitcher(ToolDialog):
    def __init__(self, browser: OctoBrowse, *, pairing: bool = False) -> None:
        super().__init__(browser, "Split View" if pairing else "Switch Tabs", 720, 540)
        self.browser = browser
        self.pairing = pairing
        self.source = current = browser.current_browser()
        self.private = bool(current and current.property("private"))
        self.choices: list[TabChoice] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = "Private tabs" if self.private else "Switch tabs"
        if pairing:
            title = "Split with a private tab" if self.private else "Split with another tab"
        header.addWidget(label(title, "PaletteTitle"))
        header.addStretch()
        self.count = label("")
        header.addWidget(self.count)
        layout.addLayout(header)
        if pairing:
            name = " ".join(str(current.property("raw_title") or "Current tab").split())
            source = label("Keep open   ·   " + name[:72])
            source.setWordWrap(True)
            layout.addWidget(source)
        self.results = QListWidget()
        self.results.setAccessibleName("Matching tabs")
        self.results.currentRowChanged.connect(self._sync)
        self.results.itemActivated.connect(lambda _item: self.activate())
        self.search = SearchField(self.results, "Search tab titles and addresses")
        self.search.textChanged.connect(self.refresh)
        self.search.returnPressed.connect(self.activate)
        self.filter = QComboBox()
        self.filter.setAccessibleName("Filter tabs")
        self.filter.addItems(["Open tabs", "Pinned", "Playing", "Muted", "Sleeping", "Duplicates"])
        if not self.private and not pairing:
            self.filter.addItem("Recently closed")
        if isinstance(browser.tabs, BrowserTabs) and not pairing:
            self.filter.addItem("Split")
        self.filter.currentIndexChanged.connect(self.refresh)
        fields = QHBoxLayout()
        fields.addWidget(self.search, 1)
        fields.addWidget(self.filter)
        layout.addLayout(fields)
        layout.addWidget(self.results, 1)
        self.hint = label("")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        actions = QHBoxLayout()
        self.pin = button("Pin", self.toggle_pin)
        self.pin.setMinimumWidth(78)
        self.pin.setToolTip("Toggle pin (Alt+P)")
        self.mute = button("Mute", self.toggle_mute)
        self.mute.setMinimumWidth(86)
        self.mute.setToolTip("Toggle mute (Alt+M)")
        actions.addWidget(self.pin)
        actions.addWidget(self.mute)
        self.split = button("Split view", self.pair)
        actions.addWidget(self.split)
        if pairing:
            create = button("New tab beside", self.create_partner)
            create.setToolTip("Open your homepage in a new tab in this profile")
            actions.addWidget(create)
        actions.addStretch()
        actions.addWidget(button("Cancel", self.reject))
        self.go = button("Switch", self.activate, "Primary")
        self.go.setMinimumWidth(86)
        actions.addWidget(self.go)
        layout.addLayout(actions)
        shortcut(self, "Alt+P", self.toggle_pin)
        shortcut(self, "Alt+M", self.toggle_mute)
        self.refresh()
        self.search.setFocus()

    def _choices(self) -> list[TabChoice]:
        if self.filter.currentText() == "Recently closed" and not self.private:
            return [
                TabChoice(entry["title"], entry["url"], ("Closed",), closed=entry)
                for entry in reversed(self.browser.closed_tabs)
            ]

        current = self.browser.current_browser()
        tabs = self.browser.tabs
        views = [
            view for i in range(tabs.count()) if (view := tabs.widget(i)) is not None
            and view.property("private") is self.private
        ]
        # The previous tab is the default destination. Real view references
        # stay valid through tab reordering and avoid URL-based ambiguity.
        views.sort(key=lambda view: (view is current, -float(view.property("last_active") or 0)))
        urls = {view: view.url().toString() for view in views}
        counts = Counter(url for url in urls.values() if not self.browser.is_internal_url(url))
        choices = []
        for view in views:
            page = view.page()
            flags = []
            if view is current:
                flags.append("Current")
            if view.property("pinned"):
                flags.append("Pinned")
            if page.isAudioMuted():
                flags.append("Muted")
            elif page.recentlyAudible():
                flags.append("Playing")
            if page.lifecycleState() == QWebEnginePage.LifecycleState.Discarded:
                flags.append("Sleeping")
            if counts[urls[view]] > 1:
                flags.append("Duplicate")
            if isinstance(tabs, BrowserTabs) and tabs.partner(view):
                flags.append("Split")
            if self.pairing and not tabs.can_pair(self.source, view):
                continue
            title = view.property("raw_title") or tabs.tabText(tabs.indexOf(view))
            url = urls[view]
            if view.property("internal_page"):
                url = f"octo:{view.property('internal_page')}"
            elif url.startswith("data:"):
                url = "Embedded content"
            choices.append(TabChoice(title, url, tuple(flags), view=view))
        return choices

    def refresh(self, *_args, keep: QWebEngineView | None = None) -> None:
        self.results.clear()
        self.choices.clear()
        category = self.filter.currentText()
        wanted = {"Open tabs": "", "Recently closed": "Closed", "Duplicates": "Duplicate"}.get(category, category)
        tokens = self.search.text().casefold().split()
        selected = 0
        for choice in self._choices():
            if wanted and wanted not in choice.flags:
                continue
            haystack = f"{choice.title} {choice.url}".casefold()
            if not all(token in haystack for token in tokens):
                continue
            if choice.view is keep and keep is not None:
                selected = len(self.choices)
            self.choices.append(choice)
            title = " ".join(choice.title.split())
            flags = "  ·  ".join(choice.flags)
            text = (flags + "     " if flags else "") + title + "\n" + choice.url[:300]
            item = QListWidgetItem(text)
            if choice.view is not None:
                index = self.browser.tabs.indexOf(choice.view)
                item.setIcon(self.browser.tabs.tabIcon(index))
            self.results.addItem(item)
        total = len(self.choices)
        self.count.setText(f"{total} tab{'s' if total != 1 else ''}")
        if total:
            self.results.setCurrentRow(selected)
        self._sync()

    def selected(self) -> TabChoice | None:
        index = self.results.currentRow()
        return self.choices[index] if 0 <= index < len(self.choices) else None

    def _sync(self) -> None:
        choice = self.selected()
        flags = choice.flags if choice else ()
        closed = self.filter.currentText() == "Recently closed"
        self.pin.setVisible(not closed)
        self.mute.setVisible(not closed)
        self.pin.setEnabled(bool(choice))
        self.mute.setEnabled(bool(choice))
        self.pin.setText("Unpin" if "Pinned" in flags else "Pin")
        self.mute.setText("Unmute" if "Muted" in flags else "Mute")
        tabs = self.browser.tabs
        self.split.setVisible(not self.pairing and not closed and isinstance(tabs, BrowserTabs))
        can_pair = choice and isinstance(tabs, BrowserTabs) and tabs.can_pair(self.source, choice.view)
        self.split.setEnabled(bool(can_pair))
        self.go.setText("Split view" if self.pairing else "Reopen" if closed else "Switch")
        self.go.setEnabled(bool(choice))
        if self.pairing and not choice and not self.search.text() and self.filter.currentIndex() == 0:
            self.hint.setText("Open another tab in this profile or end a previous split to free a tab.")
        elif not choice:
            self.hint.setText("No matching tabs. Try a different filter or search.")
        elif self.pairing:
            self.hint.setText("Enter  Pair tabs    ·    Ctrl+Shift+Space  Switch panes    ·    Ctrl+Shift+E  End split")
        elif closed:
            self.hint.setText("Only standard tabs closed in this session are kept here.")
        else:
            self.hint.setText("↑ ↓  Navigate    ·    Enter  Switch    ·    Alt+P  Pin    ·    Alt+M  Mute")

    def _target(self) -> QWebEngineView | None:
        choice = self.selected()
        view = choice.view if choice else None
        if view is None:
            return None
        try:
            if self.browser.tabs.indexOf(view) >= 0 and view.property("private") is self.private:
                return view
        except RuntimeError:
            pass
        self.refresh()
        return None

    def toggle_pin(self) -> None:
        if (view := self._target()) is not None:
            self.browser.toggle_tab_pin(view)
            self.refresh(keep=view)

    def toggle_mute(self) -> None:
        if (view := self._target()) is not None:
            self.browser.toggle_tab_mute(view)
            self.refresh(keep=view)

    def activate(self) -> None:
        if self.pairing:
            self.pair()
            return
        choice = self.selected()
        if choice is None:
            return
        if choice.closed is not None and not self.private:
            self.accept()
            self.browser.reopen_closed_tab(entry=choice.closed)
        elif (view := self._target()) is not None:
            self.accept()
            self.browser.tabs.setCurrentWidget(view)
            view.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def pair(self) -> None:
        view = self._target()
        tabs = self.browser.tabs
        if view is not None and tabs.currentWidget() is self.source and tabs.split(self.source, view):
            self.accept()
            self.source.setFocus(Qt.FocusReason.ShortcutFocusReason)
        else:
            self.hint.setText("The selected tabs changed. Close this picker and choose again.")

    def create_partner(self) -> None:
        tabs = self.browser.tabs
        if tabs.currentWidget() is not self.source or tabs.partner(self.source) or tabs.page_fullscreen:
            self.hint.setText("The active tab changed. Close this picker and choose again.")
            return
        self.accept()
        new = self.browser.add_tab(QUrl(self.browser.settings.homepage), "New Tab", private=self.private)
        if tabs.split(self.source, new):
            tabs.focus_other()
            self.browser.focus_address()
