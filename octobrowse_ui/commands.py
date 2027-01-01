"""Keyboard-first command palette and a shortcut reference from live Qt actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QRect, QSignalBlocker, QSize, Qt
from PyQt6.QtGui import QAction, QColor, QFont, QKeySequence, QPen
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QHBoxLayout, QListWidget, QListWidgetItem,
    QStyle, QStyledItemDelegate, QVBoxLayout,
)

from octobrowse.commands import MAX_PINS, CommandInfo, rank_commands

from .icons import icon
from .widgets import SearchField, ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import BrowserCommand, OctoBrowse

_SECTIONS = {
    "Navigation": (
        "Tab Journey", "Page Map",
        "Open dashboard", "Go home", "Back", "Forward", "Reload", "Focus address bar", "Find in page",
        "Find across tabs", "Zoom in", "Zoom out", "Fullscreen", "Copy current URL", "Copy markdown link",
    ),
    "Tabs": (
        "Match Pane Scrolling",
        "Switch tabs", "Next tab", "Previous tab", "Mute tab", "Pin tab", "Duplicate tab", "Restore saved tabs",
        "Private tab", "New tab", "Close tab", "Reopen closed tab", "Tab overview", "Toggle split view",
        "Focus other pane", "Compare pane text", "Hibernate background tabs",
    ),
    "Research": (
        "Revision Map",
        "Library search", "Research boards", "Cortex Research Lab", "Research backup", "Review research board",
        "Highlight on board",
        "Research workspaces", "Save tabs as workspace", "Add note", "Capture selection as note",
        "Check saved quotes", "Reader view", "Page insights", "Summarize page on device", "Summarize page",
        "Ask about page", "Read aloud",
    ),
    "Save & export": (
        "Save page text", "Saved pages", "Saved pages backup", "Save page as PDF", "Save page HTML",
        "Save verified offline snapshot", "Verify offline snapshot", "Save screenshot", "Add bookmark",
        "Add to reading list",
    ),
    "Privacy": (
        "Toggle ad block", "Update EasyList", "Load filter list", "Site info", "Privacy report",
        "Site permissions", "Site controls", "Clear browser data", "Browser identity", "Test browser identity online",
    ),
    "Panels": (
        "Toggle compact rail", "Show history", "Show notes", "Show todos", "Show news", "Show downloads",
        "Show reading list", "Show extensions", "Add task", "Show bookmarks",
    ),
    "Tools": (
        "Feature audit", "Keyboard shortcuts", "Settings", "View source", "Inspect MV3 extension package",
        "Plugin manager", "Run trusted extension", "Upscale page",
    ),
}
_GROUPS = {name: group for group, names in _SECTIONS.items() for name in names}
_ICONS = {
    "Navigation": "locate", "Tabs": "tabs", "Research": "boards", "Save & export": "saved",
    "Privacy": "shield", "Panels": "rail", "Tools": "settings", "Reader": "reading", "Find": "find",
}
_ACTION_ICONS = {
    "Tab Journey": "history", "Page Map": "reading", "Match Pane Scrolling": "split", "Revision Map": "compare",
    "Open dashboard": "dashboard", "Go home": "home", "Back": "back", "Forward": "forward", "Reload": "reload",
    "Library search": "library", "Highlight on board": "highlight", "Review research board": "audit",
    "Research backup": "export", "Saved pages backup": "export", "Capture selection as note": "notes",
    "Research workspaces": "workspaces", "Save tabs as workspace": "workspaces", "Reader view": "reading",
    "Add note": "notes", "Check saved quotes": "inspect", "Summarize page on device": "reading",
    "Summarize page": "globe", "Ask about page": "globe", "Find in page": "find", "Find across tabs": "find",
    "Switch tabs": "switch", "Toggle split view": "split", "Focus other pane": "swap", "Compare pane text": "compare",
    "Close tab": "close", "Pin tab": "pin", "New tab": "plus", "Private tab": "private",
    "Show bookmarks": "bookmarks", "Add bookmark": "star", "Show history": "history", "Show notes": "notes",
    "Show downloads": "downloads", "Show reading list": "reading", "Show news": "news", "Show todos": "tasks",
    "Feature audit": "audit", "View source": "code", "Keyboard shortcuts": "command", "Command palette": "command",
}
_DETAILS = {
    "Tab Journey": "Search this tab’s Back and Forward entries",
    "Page Map": "Jump to headings and pin passages while you read",
    "Match Pane Scrolling": "Align split panes at common paragraphs or your own pairs",
    "Revision Map": "Find returning passages and order changes across saved versions",
    "Open dashboard": "Visit your collections and recent pages",
    "Library search": "Search tabs, notes, boards and saved text",
    "Find across tabs": "Search readable passages in open tabs",
    "Review research board": "Check saved quotes for changes across versions",
    "Research boards": "Arrange highlights and notes beside a web page",
    "Cortex Research Lab": "Ask a question of selected articles and inspect the evidence offline",
    "Research backup": "Back up boards and notes with a password or restore selected groups",
    "Saved pages backup": "Create a plain or encrypted backup and review incoming versions",
    "Reader view": "Read with custom type, a paragraph guide and passage search",
    "Go home": "Open your homepage",
    "Back": "Return to the previous page in this tab",
    "Forward": "Move forward in this tab’s history",
    "Reload": "Refresh the current page",
    "Show history": "Find previously visited pages",
    "Show downloads": "Check downloads and open saved files",
    "Save screenshot": "Save a PNG of the visible page",
    "Duplicate tab": "Open the current address in another tab",
    "Copy current URL": "Copy the page address to the clipboard",
    "Copy markdown link": "Copy the title and address as a Markdown link",
    "Site info": "View the address, privacy state and zoom level",
    "Browser identity": "Inspect the browser details visible to websites",
    "Test browser identity online": "Open an external browser identification site",
    "Summarize page on device": "Extract quotes locally without an API key",
    "Summarize page": "Use OpenAI to summarize the current page",
    "Ask about page": "Ask OpenAI a question about this page",
    "Toggle ad block": "Turn request filtering on or off",
    "Privacy report": "Review blocked requests and trackers",
    "Site permissions": "Review permissions for camera, microphone and location",
    "Site controls": "Manage JavaScript and images for a site",
    "Inspect MV3 extension package": "Review a manifest and permissions without running the extension",
    "Update EasyList": "Download an updated filter list",
    "Load filter list": "Import ad blocking rules from a file",
    "Hibernate background tabs": "Free memory used by eligible inactive tabs",
    "Pin tab": "Toggle protection against automatic hibernation",
    "Show todos": "Open the tasks panel",
    "Plugin manager": "Review trusted local automation and permissions",
    "Run trusted extension": "Run local Python code with full access to your account",
    "Read aloud": "Read page text with the speech service",
    "Upscale page": "Preview a larger image of the page",
    "Settings": "Choose a homepage, search engine, privacy options and API keys",
}
_CONTEXT = {
    "F3": ("Next match", "Find"), "Shift+F3": ("Previous match", "Find"), "Esc": ("Close Find", "Find"),
    "Alt+Up": ("Previous passage", "Reader"), "Alt+Down": ("Next passage", "Reader"),
}
_DATA = Qt.ItemDataRole.UserRole
_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


def _actions(browser: OctoBrowse) -> dict[str, QAction]:
    """Only advertise browser-owned shortcuts. Exclude open tools and page actions."""
    owners = (browser, browser.reader_bar, browser.find_toolbar)
    return {
        sequence.toString(QKeySequence.SequenceFormat.PortableText): action
        for action in browser.findChildren(QAction) if action.parent() in owners
        for sequence in action.shortcuts() if not sequence.isEmpty()
    }


def _catalog(browser: OctoBrowse, commands: list[BrowserCommand], bindings: dict[str, QAction]) -> list[CommandInfo]:
    tips = {a.text().rstrip("….").casefold(): a.toolTip() for a in browser.actions()}
    items = []
    for command in commands:
        key = next((token for token in command.hint.split() if token in bindings), "")
        group = _GROUPS.get(command.label, "Tools")
        generic = f"Open the {command.label[5:]} panel" if command.label.startswith("Show ") else command.label
        detail = _DETAILS.get(command.label, tips.get(command.label.casefold(), generic))
        if key and detail == generic:
            detail = bindings[key].toolTip().removesuffix(f" ({key})")
        items.append(CommandInfo(command.label, command.hint, group, detail, key))
    return items


def _guide(items: list[CommandInfo], bindings: dict[str, QAction]) -> list[CommandInfo]:
    choices = {item.key: item for item in items if item.key}
    for key, action in bindings.items():
        if key in _CONTEXT:
            title, group = _CONTEXT[key]
            choices[key] = CommandInfo(title, group, group, f"While {group} is open", key)
        elif key == "Ctrl+K":
            choices[key] = CommandInfo("Command palette", "search commands", "Tools", "Find and pin actions", key)
        elif key.startswith("Ctrl+") and key[5:].isdigit():
            title = "Go to last tab" if key == "Ctrl+9" else f"Go to tab {key[5:]}"
            choices[key] = CommandInfo(title, action.text(), "Tabs", "Switch directly to a tab", key)
        elif key not in choices:
            choices[key] = CommandInfo(action.text(), "", "Tools", action.toolTip(), key)
    return sorted(choices.values(), key=lambda item: (item.group, item.label.casefold()))


@dataclass(frozen=True, slots=True)
class Display:
    entry: CommandInfo
    pinned: bool


class CommandDelegate(QStyledItemDelegate):
    """Keep shortcuts legible at narrow widths and let Qt expose full row text."""

    def __init__(self, parent, colors):
        super().__init__(parent)
        self.colors = colors

    def sizeHint(self, option, index):
        return QSize(0, 56)

    def paint(self, painter, option, index):
        row = index.data(_DATA + 1)
        if not isinstance(row, Display):
            return
        entry, p = row.entry, self.colors
        active = option.state & QStyle.StateFlag.State_Selected
        hovered = option.state & QStyle.StateFlag.State_MouseOver
        box = option.rect.adjusted(2, 1, -3, -2)
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(p.accent), 1) if active else Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p.tint if active else p.hover if hovered else p.panel))
        painter.drawRoundedRect(box, 8, 8)
        glyph = "pin" if row.pinned else _ACTION_ICONS.get(entry.label, _ICONS[entry.group])
        icon(glyph, p.accent if row.pinned or active else p.subtle).paint(
            painter, QRect(box.x() + 13, box.y() + 17, 19, 19)
        )
        font = QFont(option.font)
        font.setPixelSize(12)
        painter.setFont(font)
        available = box.width() - 54
        if entry.key:
            width = painter.fontMetrics().horizontalAdvance(entry.key) + 18
            key = QRect(box.right() - width - 12, box.y() + 14, width, 25)
            painter.setBrush(QColor(p.field))
            painter.setPen(QColor(p.line))
            painter.drawRoundedRect(key, 5, 5)
            painter.setPen(QColor(p.accent if active else p.text))
            painter.drawText(key, Qt.AlignmentFlag.AlignCenter, entry.key)
            available -= width + 10
        line = QRect(box.x() + 44, box.y() + 27, available, 20)
        painter.setPen(QColor(p.subtle))
        text = f"{entry.group}   ·   {entry.detail}"
        painter.drawText(line, _LEFT, painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, available))
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(p.accent if active else p.text))
        title = painter.fontMetrics().elidedText(entry.label, Qt.TextElideMode.ElideRight, available)
        painter.drawText(line.translated(0, -20), _LEFT, title)
        painter.restore()


class CommandPalette(ToolDialog):
    def __init__(self, parent: OctoBrowse, *, shortcuts: bool = False) -> None:
        super().__init__(parent, "Command Palette", 744, 614)
        self.browser = parent
        self.commands = parent.available_commands()
        self.bindings = _actions(parent)
        self.catalog = _catalog(parent, self.commands, self.bindings)
        self.guide = _guide(self.catalog, self.bindings)
        self.candidates = self.catalog
        self.suggesting = False
        labels = {entry.label for entry in self.catalog}
        self.pins = tuple(name for name in parent.settings.pinned_commands if name in labels)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 15, 18, 16)
        layout.setSpacing(10)
        header = QHBoxLayout()
        self.title = label("", "PaletteTitle")
        header.addWidget(self.title, 1)
        self.modes = QButtonGroup(self)
        for i, name in enumerate(("All", "Pinned", "Shortcuts")):
            control = button(name, lambda _checked=False, n=i: self.mode(n))
            control.setCheckable(True)
            self.modes.addButton(control, i)
            header.addWidget(control)
        layout.addLayout(header)
        filters = QHBoxLayout()
        self.results = QListWidget()
        self.search = SearchField(self.results, "Search commands, keywords or shortcuts")
        self.results.setAccessibleName("Matching commands")
        self.results.setObjectName("Commands")
        self.results.setUniformItemSizes(True)
        self.results.setMouseTracking(True)
        self.results.setItemDelegate(CommandDelegate(self.results, parent.colors))
        self.search.textChanged.connect(self.filter_commands)
        self.search.returnPressed.connect(self.run_selected)
        self.search.installEventFilter(self)
        self.results.installEventFilter(self)
        filters.addWidget(self.search, 1)
        self.category = QComboBox()
        self.category.setAccessibleName("Command category")
        self.category.currentIndexChanged.connect(lambda: self.filter_commands(self.search.text()))
        filters.addWidget(self.category)
        layout.addLayout(filters)
        self.results.itemActivated.connect(self.run_selected)
        self.results.currentRowChanged.connect(self.update_actions)
        layout.addWidget(self.results, 1)
        self.empty = label("", "EmptyState")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty, 1)
        bottom = QHBoxLayout()
        self.feedback = label("")
        self.feedback.setWordWrap(True)
        bottom.addWidget(self.feedback, 1)
        self.pin = button("Pin", self.toggle_pin)
        self.pin.setToolTip("Pin or unpin this command (Ctrl+D)")
        bottom.addWidget(self.pin)
        self.copy = button("Copy list", self.copy_list)
        self.copy.setToolTip("Copy just the visible shortcuts as plain text")
        bottom.addWidget(self.copy)
        bottom.addWidget(button("Close", self.reject))
        self.run = button("Run", self.run_selected, "Primary")
        bottom.addWidget(self.run)
        layout.addLayout(bottom)
        shortcut(self, "Ctrl+D", self.pin.click).setAutoRepeat(False)
        shortcut(self, "Ctrl+K", lambda: self.mode(0))
        shortcut(self, "F1", lambda: self.mode(2))
        self.mode(2 if shortcuts else 0)

    def eventFilter(self, obj, event) -> bool:
        # If the focused field accepts the shortcut override, Qt sends the
        # key directly to it instead of activating a window shortcut.
        if (event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_D
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier):
            if not event.isAutoRepeat():
                self.pin.click()
            return True
        return super().eventFilter(obj, event)

    @property
    def reference(self) -> bool:
        return self.modes.checkedId() == 2

    def mode(self, index: int) -> None:
        self.modes.button(index).setChecked(True)
        self.title.setText("Keyboard shortcuts" if self.reference else "Run a command")
        self.setWindowTitle("Keyboard Shortcuts" if self.reference else "Command Palette")
        self.candidates = self.guide if self.reference else self.catalog
        self.pin.setVisible(not self.reference)
        self.copy.setVisible(self.reference)
        with QSignalBlocker(self.category):
            self.category.clear()
            self.category.addItem("All categories")
            self.category.addItems(sorted({info.group for info in self.candidates}))
        with QSignalBlocker(self.search):
            self.search.clear()
        self.filter_commands("")
        self.search.setFocus()

    def filter_commands(self, query: str, keep: str = "") -> None:
        pinned_only = self.modes.checkedId() == 1
        group = self.category.currentText() if self.category.currentIndex() > 0 else ""
        available = [i for i, item in enumerate(self.candidates)
                     if (not group or item.group == group) and (not pinned_only or item.label in self.pins)]
        ranked, self.suggesting = rank_commands(
            [self.candidates[i] for i in available], query, () if self.reference else self.pins,
        )
        row = 0
        with QSignalBlocker(self.results):
            self.results.clear()
            for index in ranked:
                source = available[index]
                entry = self.candidates[source]
                pinned = entry.label in self.pins
                text = f"{entry.label}    {entry.key}    {entry.detail}"
                item = QListWidgetItem(("Pinned   ·   " if pinned else "") + text)
                item.setData(_DATA, source)
                item.setData(_DATA + 1, Display(entry, pinned))
                self.results.addItem(item)
                if entry.label == keep:
                    row = self.results.count() - 1
        self.results.setVisible(bool(ranked))
        self.empty.setVisible(not ranked)
        self.empty.setText(
            "No pins yet. In All, select a command and press Ctrl+D." if pinned_only and not self.pins
            else "No matches. Try another word or choose All categories."
        )
        if ranked:
            self.results.setCurrentRow(row)
            self.results.scrollToItem(self.results.currentItem())
        self.update_actions()

    def _private(self) -> bool:
        view = self.browser.current_browser()
        return bool(view and view.property("private"))

    def _allowed(self, entry: CommandInfo) -> bool:
        if not self.reference:
            return True
        if entry.key in _CONTEXT and self.bindings[entry.key].parent().isHidden():
            return False
        return entry.key != "F1" and self.bindings[entry.key].isEnabled()

    def update_actions(self) -> None:
        current = self.results.currentItem()
        entry = self.candidates[current.data(_DATA)] if current else None
        self.run.setText("Use suggestion" if self.suggesting else "Run")
        self.run.setEnabled(bool(entry and (self.suggesting or self._allowed(entry))))
        self.pin.setEnabled(bool(entry and not self.reference and not self.suggesting and not self._private()))
        self.pin.setText("Unpin" if entry and entry.label in self.pins else "Pin")
        self.copy.setEnabled(bool(entry and not self.suggesting))
        count = self.results.count()
        if self.suggesting:
            self.feedback.setText("Possible spelling match. Enter fills the search box.")
        elif self.reference:
            suffix = "   ·   Unavailable in this view" if entry and not self._allowed(entry) else ""
            self.feedback.setText(f"{count} shortcut{'' if count == 1 else 's'}{suffix}")
        else:
            hint = "Pin from a standard tab" if self._private() else "Ctrl+D to pin or unpin"
            self.feedback.setText(f"{count} command{'' if count == 1 else 's'}   ·   {hint}")

    def toggle_pin(self) -> None:
        if not self.pin.isEnabled() or self._private():
            return
        name = self.candidates[self.results.currentItem().data(_DATA)].label
        if name in self.pins:
            updated = tuple(p for p in self.pins if p != name)
        elif len(self.pins) < MAX_PINS:
            updated = (*self.pins, name)
        else:
            self.feedback.setText(f"Unpin a command first. You can pin up to {MAX_PINS}.")
            return
        original = self.browser.settings.pinned_commands
        self.browser.settings.pinned_commands = updated
        if self.browser.save_settings() is False:
            self.browser.settings.pinned_commands = original
            self.feedback.setText("Could not save pins. Your previous choices are unchanged.")
            return
        self.pins = updated
        self.filter_commands(self.search.text(), name)
        self.search.setFocus()

    def copy_list(self) -> None:
        if not self.reference or not self.copy.isEnabled():
            return
        lines = []
        for i in range(self.results.count()):
            entry = self.candidates[self.results.item(i).data(_DATA)]
            lines.append(f"{entry.key}\t{entry.label}\t{entry.group}")
        QApplication.clipboard().setText("\n".join(lines))
        self.feedback.setText("Copied the visible shortcuts.")

    def run_selected(self) -> None:
        item = self.results.currentItem()
        if not item:
            return
        index = item.data(_DATA)
        entry = self.candidates[index]
        if self.suggesting:
            self.search.setText(entry.label)
            self.search.setFocus()
            return
        if not self._allowed(entry):
            return
        if entry.key in {"F1", "Ctrl+K"}:
            self.mode(2 if entry.key == "F1" else 0)
            return
        self.accept()
        if self.reference:
            self.bindings[entry.key].trigger()
        else:
            self.commands[index].handler()
