"""Unified search over metadata and independently managed offline copies."""

from __future__ import annotations

import html
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout

from .saved import STORAGE_ERRORS
from .widgets import SearchField, ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse


COLLECTIONS = (
    ("All collections", ""), ("Tabs", "Tab"), ("Saved pages", "Saved"), ("Notes", "Note"),
    ("Workspaces", "Workspace"), ("Bookmarks", "Bookmark"), ("Reading list", "Reading"),
    ("Tasks", "Task"), ("History", "History"),
    ("Research boards", "Board"),
)
DISPLAY_LIMIT = 60


class LibrarySearchDialog(ToolDialog):
    def __init__(self, parent: OctoBrowse) -> None:
        super().__init__(parent, "Library Search", 820, 610)
        self.browser = parent
        parent.rebuild_library_index()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(label("Search your library", "PaletteTitle"))
        header.addStretch()
        self.index_status = label("", "LibraryIndexStatus")
        header.addWidget(self.index_status)
        layout.addLayout(header)
        self.results = QListWidget()
        self.results.setAccessibleName("Library results")
        self.results.itemActivated.connect(lambda _item: self.open_selected())
        self.search = SearchField(self.results, "Search titles, URLs, notes and saved text")
        self.search.returnPressed.connect(self.open_selected)
        self.kind = QComboBox()
        self.kind.setAccessibleName("Collection")
        for title, value in COLLECTIONS:
            self.kind.addItem(title, value)
        fields = QHBoxLayout()
        fields.addWidget(self.search, 1)
        fields.addWidget(self.kind)
        layout.addLayout(fields)
        layout.addWidget(self.results, 1)
        footer = QHBoxLayout()
        self.hint = label("↑ ↓  Navigate    ·    Enter  Open    ·    Esc  Close")
        self.hint.setWordWrap(True)
        footer.addWidget(self.hint, 1)
        self.board = button("Add to board", self.toggle_card)
        self.board.hide()
        footer.addWidget(self.board)
        self.results.currentItemChanged.connect(self.card_actions)
        footer.addWidget(button("Cancel", self.reject))
        self.open_button = button("Open", self.open_selected, "Primary")
        footer.addWidget(self.open_button)
        layout.addLayout(footer)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(120)
        self.timer.timeout.connect(lambda: self.filter_entries(self.search.text()))
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.before_navigation.connect(self._flush)
        self.kind.currentIndexChanged.connect(lambda: self.filter_entries(self.search.text()))
        shortcut(self, "Ctrl+L", self.search.setFocus)
        self.filter_entries("")
        self.search.setFocus()

    def _entries(self, query: str, kind: str) -> tuple[list[dict[str, Any]], str]:
        regular = []
        if kind != "Saved":
            for result in self.browser.library_index.search(query, limit=DISPLAY_LIMIT + 1, kind=kind):
                regular.append({
                    "kind": result.kind, "title": result.title, "url": result.url,
                    "snippet": result.snippet, "source_id": result.source_id,
                })
        if kind not in ("", "Saved"):
            return regular, ""
        try:
            copies = self.browser.saved_pages.search(query, limit=DISPLAY_LIMIT + 1)
        except STORAGE_ERRORS:
            return regular, "Saved Pages is unavailable. Open Data > Saved Pages for details."
        saved = []
        for hit in copies:
            date = hit.date.strftime("%d %b %Y %H:%M UTC")
            saved.append({
                "kind": "Saved", "title": hit.title, "url": hit.url, "date": date,
                "snippet": hit.snippet, "copy_id": hit.id, "query": query,
            })
        if not regular:
            return saved, ""
        # Reserve room for both kinds of hit without equating two unrelated
        # relevance scores. Preserve the ranking within each result stream.
        merged = []
        for offset in range(0, len(regular), 3):
            merged.extend(regular[offset:offset + 3])
            if saved:
                merged.append(saved.pop(0))
        return merged + saved, ""

    def filter_entries(self, query: str) -> None:
        self.timer.stop()
        self.results.clear()
        kind = self.kind.currentData()
        matches, warning = self._entries(query, kind)
        for entry in matches[:DISPLAY_LIMIT]:
            item = QListWidgetItem(self.format_entry(entry))
            tooltip_parts = [part for part in (entry.get("url"), entry.get("snippet")) if part]
            if tooltip_parts:
                item.setToolTip("<p>" + "<br><br>".join(html.escape(part) for part in tooltip_parts) + "</p>")
            item.setData(Qt.ItemDataRole.UserRole, self.browser.library_entry_for_result(entry))
            self.results.addItem(item)
        if self.results.count():
            self.results.setCurrentRow(0)
        self.open_button.setEnabled(bool(matches))
        modes = set()
        if kind != "Saved":
            modes.add("FTS5" if self.browser.library_index.fts_enabled else "fallback")
            if self.browser.library_index.path == ":memory:":
                modes.add("session index")
        if any(hit["kind"] == "Saved" for hit in matches):
            modes.add("FTS5" if self.browser.saved_pages.fts_enabled else "fallback")
        count = self.results.count()
        count_text = f"First {count} results" if len(matches) > count else f"{count} result{'s' if count != 1 else ''}"
        self.index_status.setText("  ·  ".join([count_text, *sorted(modes)]))
        self.hint.setText(warning or (
            "↑ ↓  Navigate    ·    Enter  Open    ·    Esc  Close" if matches
            else "No matches. Try fewer words or another collection." if query.strip()
            else "No entries in this collection yet."
        ))

    @staticmethod
    def format_entry(entry: dict[str, Any]) -> str:
        title = " ".join(str(entry.get("title") or entry.get("url") or "Untitled").split())
        detail = str(entry.get("snippet") or entry.get("url") or "")
        kind = str(entry["kind"]).upper()
        if date := entry.get("date"):
            kind = f"SAVED  ·  {date}"
        result = f"{kind}     {title}"
        if detail and detail != title:
            result += "\n" + " ".join(detail.split())[:200]
        return result

    def _flush(self) -> None:
        if self.timer.isActive():
            self.filter_entries(self.search.text())

    def _note_id(self) -> str:
        item = self.results.currentItem()
        entry = item.data(Qt.ItemDataRole.UserRole) if item else None
        return str(entry.get("note_id") or "") if isinstance(entry, dict) else ""

    def card_actions(self) -> None:
        note_id = self._note_id()
        self.board.setVisible(bool(note_id))
        if note_id:
            board = self.browser.settings.boards.current
            linked = any(c.note_id == note_id for c in board.cards)
            self.board.setText("Show on board" if linked else "Add to board")
            self.board.setToolTip("Current board · " + html.escape(board.name))

    def toggle_card(self) -> None:
        self._flush()
        note_id = self._note_id()
        if not note_id or not self.browser.research_note_by_id(note_id):
            self.hint.setText("The note is no longer available.")
            return
        panel = self.browser.board_panel
        if any(c.note_id == note_id for c in panel.board.cards):
            self.accept()
            panel.reveal(note_id)
        elif panel.change(panel.library.update(panel.board.add([note_id])), note_id):
            self.card_actions()
            self.hint.setText(f"Added to {panel.board.name}. You can keep searching.")

    def open_selected(self) -> None:
        self._flush()
        item = self.results.currentItem()
        if not item:
            return
        entry = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(entry, dict):
            self.accept()
            self.browser.open_library_entry(entry)
