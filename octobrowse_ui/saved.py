"""Review, read and compare saved text without loading any web content."""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING

from PyQt6.QtCore import QIODevice, QSaveFile, QTimer, QUrl, Qt
from PyQt6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor, QTextDocument
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QStackedWidget,
    QTextEdit, QVBoxLayout, QWidget,
)

from octobrowse.evidence import capture_quote_anchor
from octobrowse.library_index import fold_search_text, original_offset, prefix_offset, query_tokens
from octobrowse.page_changes import QuoteItem, compare_pages, quote_changes, source_quotes
from octobrowse.readability import MAX_READABLE_CHARS, ReadablePage
from octobrowse.research import MAX_NOTE_QUOTE_CHARS
from octobrowse.saved_pages import MAX_COPIES, MAX_TOTAL_CHARS, PageHit, SavedPage, source_key

from .widgets import SearchField, ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse


STORAGE_ERRORS = (ValueError, sqlite3.Error, OSError)


def _source_field(page: ReadablePage) -> QLineEdit:
    field = QLineEdit(page.url)
    field.setReadOnly(True)
    field.setCursorPosition(0)
    field.setObjectName("SourceUrl")
    field.setAccessibleName("Original source address")
    return field


def _reading_info(page: ReadablePage) -> str:
    info = f"{page.word_count:,} words   ·   {page.reading_minutes} min read   ·   {page.method}"
    if len(page.text) >= MAX_READABLE_CHARS:
        info += "   ·   Extraction limit reached"
    return info


def _date(hit: PageHit) -> str:
    return hit.date.strftime("%d %b %Y, %H:%M:%S UTC")


def _text_view() -> QPlainTextEdit:
    view = QPlainTextEdit()
    view.setReadOnly(True)
    view.setObjectName("ReadingText")
    view.setAccessibleName("Readable text")
    view.document().setDocumentMargin(16)
    return view


def _difference_text(
    older: SavedPage, newer: ReadablePage, items: list[QuoteItem], dark: bool,
    output: QTextEdit | None = None,
) -> QTextEdit:
    """Insert literal text only, including titles, notes and HTML-shaped quotes."""
    view = output or QTextEdit()
    view.clear()
    view.setObjectName("ReadingText")
    view.setReadOnly(True)
    view.setAccessibleName("Changes since the older version")
    view.document().setDocumentMargin(16)
    cursor = view.textCursor()
    base = QTextCharFormat()
    heading = QTextCharFormat()
    heading.setFontWeight(QFont.Weight.DemiBold)
    removed = QTextCharFormat()
    removed.setForeground(QColor("#fca5a5" if dark else "#a3293e"))
    added = QTextCharFormat()
    added.setForeground(QColor("#66e5ba" if dark else "#047457"))
    missing = QTextCharFormat(removed)
    missing.setBackground(QColor("#5a2a40" if dark else "#ffe0e4"))
    inserted = QTextCharFormat(added)
    inserted.setBackground(QColor("#104a40" if dark else "#cbf6e6"))
    for emphasis in (missing, inserted):
        emphasis.setFontWeight(QFont.Weight.Bold)
    changes = compare_pages(older.page, newer)
    if report := quote_changes(older.page, newer, items):
        cursor.insertText(report + "\n\n", heading)
    if not changes:
        cursor.insertText("The extracted title, byline and readable text match.", base)
    cursor.beginEditBlock()
    for change in changes:
        cursor.insertText(change.label + "\n", heading)
        before, after = change.highlights()
        for prefix, spans, normal, emphasis in (("−  ", before, removed, missing), ("+  ", after, added, inserted)):
            if spans and spans[0][0]:
                cursor.insertText(prefix, normal)
                for fragment, changed in spans:
                    cursor.insertText(fragment, emphasis if changed else normal)
                cursor.insertText("\n", base)
        cursor.insertText("\n", base)
    cursor.endEditBlock()
    view.moveCursor(QTextCursor.MoveOperation.Start)
    return view


def _compare(
    owner: QWidget, browser: OctoBrowse, older: SavedPage, newer: ReadablePage, newer_label: str,
) -> None:
    dialog = ToolDialog(owner, "Compare Versions", 840, 680)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(22, 18, 22, 18)
    layout.setSpacing(10)
    layout.addWidget(label("Changes to the readable text", "PaletteTitle"))
    layout.addWidget(_source_field(newer))
    timeline = QHBoxLayout()
    timeline.addWidget(label("Earlier"))
    picker = QComboBox()
    picker.setAccessibleName("Earlier version")
    try:
        versions = browser.saved_pages.revisions(newer.url)
    except STORAGE_ERRORS:
        versions = ()
    for idx, hit in enumerate(versions):
        if hit.id == older.id or picker.count():
            picker.addItem(f"Version {len(versions) - idx}   ·   {_date(hit)}", hit.id)
    if picker.count() > 1 and picker.currentData() == older.id:
        timeline.addWidget(picker)
    else:
        timeline.addWidget(label(f"#{older.id}   ·   {older.timestamp}"))
    timeline.addStretch()
    timeline.addWidget(label(f"Later    {newer_label}"))
    layout.addLayout(timeline)
    items = source_quotes(browser.notes, newer.url)
    output = _difference_text(older, newer, items, browser.dark_mode)
    output.setFocus()
    layout.addWidget(output, 1)
    help_text = label(
        "Only extracted passages are compared. Loading or extraction limits can affect what appears here."
    )
    help_text.setWordWrap(True)
    layout.addWidget(help_text)
    buttons = QHBoxLayout()

    def change_earlier() -> None:
        nonlocal older
        try:
            chosen = browser.saved_pages.get(picker.currentData())
            if chosen is None:
                raise ValueError("This earlier version has been deleted.")
            _difference_text(chosen, newer, items, browser.dark_mode, output)
            older = chosen
            copy.setEnabled(True)
        except STORAGE_ERRORS as exc:
            output.setPlainText(f"Could not compare versions.\n{exc}")
            copy.setEnabled(False)

    if picker.count() > 1:
        picker.currentIndexChanged.connect(change_earlier)
    copy = button("Copy changes", lambda: QApplication.clipboard().setText(
        f"{newer.url}\n#{older.id}   ·   {older.timestamp} → {newer_label}\n\n{output.toPlainText()}"
    ))
    buttons.addWidget(copy)
    buttons.addStretch()
    buttons.addWidget(button("Close", dialog.accept, "Primary"))
    layout.addLayout(buttons)
    dialog.exec()
    dialog.deleteLater()


class ReviewPageDialog(ToolDialog):
    """A capture is never committed by successful extraction alone."""

    def __init__(self, browser: OctoBrowse, page: ReadablePage, previous: SavedPage | None) -> None:
        super().__init__(browser, "Save Page Text", 780, 660)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)
        layout.addWidget(label("Save page text", "PaletteTitle"))
        title = label("  ·  ".join(filter(None, [page.title, page.byline])), "ReadingTitle")
        title.setWordWrap(True)
        title.setMaximumHeight(56)
        layout.addWidget(title)
        layout.addWidget(_source_field(page))
        layout.addWidget(label(_reading_info(page)))
        preview = _text_view()
        preview.setPlainText(page.text)
        layout.addWidget(preview, 1)
        self.unchanged = previous is not None and not compare_pages(previous.page, page)
        explanation = (
            f"This text is already saved from {previous.timestamp}." if self.unchanged and previous else
            "Save this readable text, address and article details in a searchable, unencrypted database on this "
            "device. Signed-in pages may include personal information. Delete copies in Saved Pages."
        )
        notice = label(explanation)
        notice.setWordWrap(True)
        layout.addWidget(notice)
        buttons = QHBoxLayout()
        if previous and not self.unchanged:
            buttons.addWidget(button(
                "Compare with last save",
                lambda: _compare(self, browser, previous, page, "Current extraction"),
            ))
        buttons.addStretch()
        buttons.addWidget(button("Cancel", self.reject))
        name = "View saved copy" if self.unchanged else "Save new version" if previous else "Save copy"
        buttons.addWidget(button(name, self.accept, "Primary"))
        layout.addLayout(buttons)


class SavedPagesDialog(ToolDialog):
    """Browse sources, then switch between their individual saved versions."""

    def __init__(self, browser: OctoBrowse, copy_id: int | None = None, query: str = "") -> None:
        super().__init__(browser, "Saved Pages", 1060, 720)
        self.browser = browser
        self.store = browser.saved_pages
        current = browser.current_browser()
        self.private = bool(current and current.property("private"))
        self.current: SavedPage | None = None
        self.changed = False
        self._select_id = copy_id
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(140)
        self._timer.timeout.connect(self.refresh)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(label("Saved Pages", "PaletteTitle"))
        header.addStretch()
        self.usage = label("")
        header.addWidget(self.usage)
        self.timeline = button("Phrase Timeline…", self.open_timeline)
        self.timeline.setVisible(not self.private)
        header.addWidget(self.timeline)
        self.clear_button = button("Clear all…", self.clear_all, "Danger")
        header.addWidget(self.clear_button)
        layout.addLayout(header)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 10, 0)
        self.results = QListWidget()
        self.results.setAccessibleName("Saved sources")
        self.search = SearchField(self.results, "Search titles, sites and page text")
        self.search.setText(query)
        self.search.textChanged.connect(lambda: self._timer.start())
        self.search.before_navigation.connect(self._flush)
        self.search.returnPressed.connect(self._open_match)
        left_layout.addWidget(self.search)
        self.match_count = label("")
        left_layout.addWidget(self.match_count)
        left_layout.addWidget(self.results, 1)
        self.numbers = button("Number Trails…", self.open_numbers)
        self.numbers.setVisible(not self.private)
        self.numbers.setToolTip("Trace a field across editions of the selected source.")
        left_layout.addWidget(self.numbers)
        self.revisions = button("Revision Map…", self.open_revisions)
        self.revisions.setVisible(not self.private)
        self.revisions.setToolTip("Follow paragraphs and changes in order across saved versions.")
        left_layout.addWidget(self.revisions)
        self.results.currentItemChanged.connect(self._select_source)
        self.splitter.addWidget(left)
        self.content = QStackedWidget()
        self.empty = label("", "EmptyState")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.content.addWidget(self.empty)
        self.reader = QWidget()
        self._build_reader()
        self.content.addWidget(self.reader)
        self.splitter.addWidget(self.content)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([300, 710])
        layout.addWidget(self.splitter, 1)
        footer = QHBoxLayout()
        self.status = label(
            "Saved copies are shared. Live sources open in a private tab." if self.private else
            "Stored locally. Opening a live source contacts the site."
        )
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        footer.addWidget(button("Backup and restore…", self.open_backups))
        footer.addWidget(button("Close", self.accept))
        layout.addLayout(footer)
        shortcut(self, "Ctrl+F", self._focus_find)
        shortcut(self, "Ctrl+L", self.search.setFocus)
        shortcut(self, "F3", self.find_next)
        shortcut(self, "Shift+F3", lambda: self.find_next(backward=True))
        self.refresh()
        self.search.setFocus()

    def open_timeline(self) -> None:
        from octobrowse_ui.phrase_timeline import show_timeline

        if self.private:
            return
        selected = self.text.textCursor().selectedText().replace("\u2029", "\n") if self.current else ""
        if show_timeline(self.browser, self.current, selected or self.search.text()):
            self.accept()

    def open_numbers(self) -> None:
        from octobrowse.measurements import fields
        from octobrowse_ui.number_trails import show_numbers

        if self.private:
            return
        selected = self.text.textCursor().selectedText().replace("\u2029", "\n") if self.current else ""
        item = next(fields(selected), None) if len(selected) <= MAX_READABLE_CHARS else None
        if show_numbers(self.browser, self.current, item.name if item else selected):
            self.accept()

    def open_revisions(self) -> None:
        from octobrowse_ui.revision_map import show_revisions

        if self.private:
            return
        selected = self.text.textCursor().selectedText().replace("\u2029", "\n") if self.current else ""
        if show_revisions(self.browser, self.current, selected):
            self.accept()

    def open_backups(self) -> None:
        if self.browser.open_page_backups():
            self.changed = True
            self.refresh()

    def _build_reader(self) -> None:
        layout = QVBoxLayout(self.reader)
        layout.setContentsMargins(10, 0, 0, 0)
        layout.setSpacing(8)
        self.title = label("", "ReadingTitle")
        self.title.setWordWrap(True)
        self.title.setMaximumHeight(60)
        layout.addWidget(self.title)
        self.url = _source_field(ReadablePage("", "", ""))
        layout.addWidget(self.url)
        self.info = label("")
        self.info.setWordWrap(True)
        self.info.setMaximumHeight(44)
        layout.addWidget(self.info)
        revision_row = QHBoxLayout()
        self.versions = QComboBox()
        self.versions.setAccessibleName("Saved version")
        self.versions.currentIndexChanged.connect(self._display_version)
        revision_row.addWidget(self.versions, 1)
        self.reader_button = button("Reader View", self.open_reader)
        self.reader_button.setToolTip("Open this version in a new Reader tab without fetching the page")
        revision_row.addWidget(self.reader_button)
        self.compare_button = button("Compare with previous", self.compare)
        revision_row.addWidget(self.compare_button)
        layout.addLayout(revision_row)
        self.text = _text_view()
        layout.addWidget(self.text, 1)
        find_row = QHBoxLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find in this copy   Ctrl+F")
        self.find.setAccessibleName("Find in this saved copy")
        self.find.setClearButtonEnabled(True)
        self.find.returnPressed.connect(self.find_next)
        self.find.textChanged.connect(self._reset_find)
        find_row.addWidget(self.find, 1)
        self.find_status = label("")
        find_row.addWidget(self.find_status)
        find_row.addWidget(button("Previous", lambda: self.find_next(backward=True)))
        find_row.addWidget(button("Next", self.find_next))
        layout.addLayout(find_row)
        actions = QHBoxLayout()
        self.note_button = button("Note selection", self.take_note)
        self.note_button.setToolTip("Select a passage above to create a source-linked research note")
        self.text.copyAvailable.connect(self.note_button.setEnabled)
        actions.addWidget(self.note_button)
        actions.addWidget(button("Check quotes", self.check_quotes))
        more = QPushButton("More")
        more.setAutoDefault(False)
        menu = QMenu(more)
        menu.addAction("Summarize on device", self.summarize)
        menu.addAction("Export text…", self.export)
        menu.addSeparator()
        menu.addAction("Delete this version…", self.delete_version)
        more.setMenu(menu)
        actions.addWidget(more)
        actions.addStretch()
        actions.addWidget(button("Open live source", self.open_live, "Primary"))
        layout.addLayout(actions)

    def _flush(self) -> None:
        if self._timer.isActive():
            self.refresh()

    def _open_match(self) -> None:
        self._flush()
        if self.current:
            self.text.setFocus()

    def _error(self, exc: Exception) -> None:
        self.current = None
        self.text.clear()
        self.content.setCurrentWidget(self.empty)
        self.empty.setText(f"Could not read Saved Pages.\n{exc}")
        self.clear_button.setEnabled(False)

    def refresh(self) -> None:
        self._timer.stop()
        self.current = None
        self.results.clear()
        self.text.clear()
        self.find.clear()
        self.match_count.clear()
        self.content.setCurrentWidget(self.empty)
        self.empty.setText("No saved text matched. Try fewer words.")
        try:
            usage = self.store.usage()
            self.usage.setText(
                f"{usage.copies} / {MAX_COPIES} copies   ·   "
                f"{usage.characters:,} / {MAX_TOTAL_CHARS:,} characters"
            )
            self.clear_button.setEnabled(bool(usage.copies))
            if not usage.copies:
                self.empty.setText(
                    "Read pages here without going online.\n\n"
                    "On a standard web page, press Ctrl+Alt+S to review and save its readable text."
                )
            hits = self.store.search(self.search.text())
            selected_row = 0 if self._select_id is None else -1
            requested = next((hit for hit in hits if hit.id == self._select_id), None)
            requested_key = source_key(requested.url) if requested else None
            self._select_id = None
            seen = set()
            for hit in hits:
                key = source_key(hit.url)
                if key in seen:
                    continue
                seen.add(key)
                if requested and key == requested_key:
                    selected_row = self.results.count()
                    hit = requested
                host = QUrl(hit.url).host()
                item = QListWidgetItem(f"{hit.title}\n{host}  ·  {_date(hit)[:11]}\n{hit.snippet}")
                item.setData(Qt.ItemDataRole.UserRole, hit.id)
                self.results.addItem(item)
            self.match_count.setText(
                f"{len(seen)} source{'s' if len(seen) != 1 else ''}  ·  "
                f"{len(hits)} version{'s' if len(hits) != 1 else ''}"
            )
            if selected_row < 0:
                self.empty.setText("That version is no longer in these results. Select a saved source to continue.")
            elif seen:
                self.results.setCurrentRow(selected_row)
        except STORAGE_ERRORS as exc:
            self._error(exc)

    def _select_source(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        try:
            copy_id = int(item.data(Qt.ItemDataRole.UserRole))
            selected = self.store.get(copy_id)
            if selected is None:
                raise ValueError("This version was removed. Refresh the search.")
            versions = self.store.revisions(selected.page.url)
            self.versions.blockSignals(True)
            try:
                self.versions.clear()
                for index, hit in enumerate(versions):
                    self.versions.addItem(f"Version {len(versions) - index}   ·   {_date(hit)}", hit.id)
                self.versions.setCurrentIndex(self.versions.findData(copy_id))
            finally:
                self.versions.blockSignals(False)
            self._display_version()
        except STORAGE_ERRORS as exc:
            self._error(exc)

    def _display_version(self) -> None:
        try:
            copy_id = self.versions.currentData()
            self.current = self.store.get(copy_id) if copy_id else None
            if self.current is None:
                raise ValueError("This version is no longer available.")
        except STORAGE_ERRORS as exc:
            self._error(exc)
            return
        page = self.current.page
        self.content.setCurrentWidget(self.reader)
        self.title.setText(page.title)
        self.url.setText(page.url)
        self.url.setCursorPosition(0)
        self.info.setText("   ·   ".join(filter(None, [_reading_info(page), page.byline])))
        previous = self.versions.count() - self.versions.currentIndex() - 1
        self.compare_button.setEnabled(previous > 0)
        self.compare_button.setText("Compare versions…" if previous > 1 else "Compare with previous")
        self.text.setPlainText(page.text)
        self.note_button.setEnabled(False)
        self.find.clear()
        # Jump to a matching passage when opened from either search surface.
        folded = fold_search_text(page.text)
        for term in query_tokens(self.search.text())[1]:
            start = prefix_offset(folded, term)
            if start < 0:
                continue
            left = original_offset(page.text, folded, start)
            right = original_offset(page.text, folded, start + len(term) - 1) + 1
            # Keep any decomposed accent attached to the final selected
            # letter, including when a prefix ends inside an expansion (ß).
            while right < len(page.text) and not fold_search_text(page.text[right]):
                right += 1
            self.find.setText(page.text[left:right])
            # QTextCursor positions count UTF-16 units, including surrogate pairs.
            cursor = self.text.textCursor()
            cursor.setPosition(len(page.text[:left].encode("utf-16-le")) // 2)
            cursor.setPosition(len(page.text[:right].encode("utf-16-le")) // 2, QTextCursor.MoveMode.KeepAnchor)
            self.text.setTextCursor(cursor)
            self.text.ensureCursorVisible()
            break

    def _focus_find(self) -> None:
        target = self.find if self.current else self.search
        target.setFocus()
        target.selectAll()

    def _reset_find(self) -> None:
        self.find_status.clear()
        self.text.moveCursor(QTextCursor.MoveOperation.Start)

    def find_next(self, _checked: bool = False, *, backward: bool = False) -> None:
        if not self.current or not self.find.text():
            return
        flags = QTextDocument.FindFlag.FindBackward if backward else QTextDocument.FindFlag(0)
        found = self.text.find(self.find.text(), flags)
        if not found:
            self.text.moveCursor(QTextCursor.MoveOperation.End if backward else QTextCursor.MoveOperation.Start)
            found = self.text.find(self.find.text(), flags)
            self.find_status.setText("Wrapped" if found else "No match")
        else:
            self.find_status.clear()

    def compare(self) -> None:
        previous_id = self.versions.itemData(self.versions.currentIndex() + 1)
        if self.current and previous_id:
            try:
                previous = self.store.get(previous_id)
                if previous:
                    _compare(
                        self, self.browser, previous, self.current.page,
                        f"#{self.current.id}   ·   {self.current.timestamp}",
                    )
            except STORAGE_ERRORS as exc:
                self._error(exc)

    def take_note(self) -> None:
        if not self.current:
            return
        cursor = self.text.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        quote = selected.strip()
        if not quote or len(quote) > MAX_NOTE_QUOTE_CHARS:
            self.status.setText("Select between 1 and 8,000 characters for a note.")
            return
        text = self.current.page.text
        preceding = text.encode("utf-16-le")[:cursor.selectionStart() * 2].decode("utf-16-le", errors="ignore")
        offset = len(preceding) + len(selected) - len(selected.lstrip())
        anchor = capture_quote_anchor(text, quote, offset=offset)
        self.browser.open_research_capture_dialog(
            None, quote=quote, saved_copy=self.current, anchors=[anchor.to_dict()] if anchor else None,
        )

    def check_quotes(self) -> None:
        if not self.current:
            return
        page = self.current.page
        items = source_quotes(self.browser.notes, page.url)
        if not items:
            self.status.setText("No saved quotes for this source. Select a passage to create a note.")
            return
        self.browser.show_quote_check_report(page, items, saved_at=self.current.timestamp)

    def summarize(self) -> None:
        if self.current:
            self.browser.show_local_summary(self.current.page, source_private=False, saved_copy=self.current)

    def open_reader(self) -> None:
        if self.current:
            copy = self.current
            self.accept()
            origin = f"Offline copy #{copy.id} saved {copy.timestamp}"
            self.browser.show_reader_tab(copy.page, private=self.private, saved=origin)

    def open_live(self) -> None:
        if self.current:
            self.accept()
            self.browser.add_tab(QUrl(self.current.page.url), self.current.page.title, private=self.private)

    def export(self) -> None:
        if not self.current:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Saved Text", "saved-page.txt", "Plain text (*.txt)")
        if not path:
            return
        data = self.current.export_text().encode("utf-8")
        output = QSaveFile(path)
        if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data) or not output.commit():
            QMessageBox.warning(self, "Export failed", output.errorString())
            return
        self.status.setText("Saved a plain-text copy with the original address and capture time.")

    def delete_version(self) -> None:
        if not self.current:
            return
        answer = QMessageBox.question(
            self, "Delete this version?",
            f"Delete the copy saved {self.current.timestamp}? Other versions and notes will stay.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            page = self.current.page
            self.store.delete(self.current.id)
            self.changed = True
            latest = self.store.latest(page.url)
            self._select_id = latest.id if latest and not self.search.text() else None
            self.refresh()
            self.status.setText("Saved version deleted.")
        except STORAGE_ERRORS as exc:
            self._error(exc)

    def clear_all(self) -> None:
        answer = QMessageBox.question(
            self, "Clear all saved pages?",
            "Delete every saved text version, including those outside this search? "
            "Notes, exported files, MHTML snapshots and browsing history will stay.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.store.clear()
                self.changed = True
                self.refresh()
                self.status.setText("All saved text versions deleted.")
            except STORAGE_ERRORS as exc:
                self._error(exc)
