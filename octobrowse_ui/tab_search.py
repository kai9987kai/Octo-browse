"""Find passages across already loaded web tabs without persisting an index."""

from __future__ import annotations

import html
import time
import weakref
from collections import Counter, deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6 import sip
from PyQt6.QtCore import QTimer, QUrl, Qt
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QSplitter,
    QTextEdit, QVBoxLayout, QWidget,
)

from octobrowse.passages import MAX_PHRASE, Matches, find_passages
from octobrowse.readability import ReadablePage
from octobrowse.session import MAX_SESSION_TABS

from .widgets import SearchField, ToolDialog, button, label, shortcut

if TYPE_CHECKING:
    from main import OctoBrowse

BATCH = MAX_SESSION_TABS
PARALLEL = 3
TIMEOUT = 3.0


@dataclass(frozen=True, slots=True, eq=False)
class Document:
    view: QWebEngineView
    page: QWebEnginePage
    address: str
    generation: int
    position: int

    @classmethod
    def capture(cls, view: QWebEngineView, position: int) -> Document:
        return cls(view, view.page(), view.url().toString(), view.property("document_generation"), position)

    def current(self, browser: OctoBrowse) -> bool:
        try:
            return (
                browser.tabs.indexOf(self.view) >= 0 and self.view.page() is self.page
                and self.view.url().toString() == self.address
                and self.view.property("document_generation") == self.generation
                and not skipped(browser, self.view)
            )
        except RuntimeError:
            return False


def skipped(browser: OctoBrowse, view: QWebEngineView) -> str:
    url = view.url()
    if (
        view.property("generated_page") or url.scheme() not in {"http", "https"}
        or url.userInfo() or not url.host() or browser.is_internal_url(url.toString())
    ):
        return "non-web or internal"
    if view.page().lifecycleState() != QWebEnginePage.LifecycleState.Active:
        return "sleeping"
    if view.property("loading") or not view.property("load_ok"):
        return "loading or unavailable"
    return ""


class TabSearch(ToolDialog):
    """One explicit scan per query. Never wake a renderer or change Find until a jump."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser, "Find Across Tabs", 920, 610)
        self.browser = browser
        self.source = browser.current_browser()
        self.partner = browser.tabs.partner(self.source)
        self.private = bool(self.source.property("private"))
        self.profile = self.source.page().profile()
        self.pending: dict[Document, float] = {}
        self.queue: deque[Document] = deque()
        self.more: deque[Document] = deque()
        self.matches: dict[Document, Matches] = {}
        self.reasons: Counter[str] = Counter()
        self.read = 0
        self.phrase = ""
        self.pump = QTimer(self)
        self.pump.setSingleShot(True)
        self.pump.timeout.connect(self._pump)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(label("Find across private tabs" if self.private else "Find across tabs", "PaletteTitle"))
        top.addStretch()
        self.count = label("")
        top.addWidget(self.count)
        layout.addLayout(top)
        self.results = QListWidget()
        self.results.setAccessibleName("Tabs with matching text")
        self.results.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.results.itemSelectionChanged.connect(self._preview)
        self.results.itemActivated.connect(lambda _item: self.open_match())
        self.search = SearchField(self.results, "Enter a word or phrase, then press Enter")
        self.search.setMaxLength(MAX_PHRASE)
        self.search.setText(self.source.property("find_text") or "")
        self.search.textChanged.connect(self.reset)
        self.search.returnPressed.connect(self._enter)
        self.case = QCheckBox("Match case")
        self.case.setChecked(bool(self.source.property("find_case")))
        self.case.toggled.connect(self.reset)
        self.pair_only = QCheckBox("This split only")
        self.pair_only.setVisible(self.partner is not None)
        self.pair_only.toggled.connect(self.reset)
        self.scan = button("Search", self.start, "Primary")
        self.stop = button("Stop", self.cancel)
        self.next_batch = button("More tabs", self._batch)
        bar = QHBoxLayout()
        bar.addWidget(self.search, 1)
        for widget in (self.case, self.pair_only, self.scan, self.stop, self.next_batch):
            bar.addWidget(widget)
        layout.addLayout(bar)
        panels = QSplitter(Qt.Orientation.Horizontal)
        panels.setChildrenCollapsible(False)
        panels.addWidget(self.results)
        right = QWidget()
        preview = QVBoxLayout(right)
        preview.setContentsMargins(12, 0, 0, 0)
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setObjectName("SourceUrl")
        self.address.setAccessibleName("Selected tab address")
        self.body = QTextEdit()
        self.body.setReadOnly(True)
        self.body.setObjectName("ReadingText")
        self.body.setAccessibleName("Matching passages")
        preview.addWidget(self.address)
        preview.addWidget(self.body, 1)
        panels.addWidget(right)
        panels.setSizes([315, 530])
        layout.addWidget(panels, 1)
        self.coverage = label("")
        self.coverage.setWordWrap(True)
        layout.addWidget(self.coverage)
        row = QHBoxLayout()
        self.hint = label("")
        self.hint.setWordWrap(True)
        row.addWidget(self.hint, 1)
        self.side = button("Open beside current", self.compare)
        self.open = button("Find in tab", self.open_match, "Primary")
        for widget in (button("Close", self.reject), self.side, self.open):
            row.addWidget(widget)
        layout.addLayout(row)
        shortcut(self, "Ctrl+L", self.search.setFocus)
        shortcut(self, "Ctrl+Return", self.compare)
        self.reset()
        self.search.setFocus()
        self.search.selectAll()

    def _enter(self) -> None:
        if self.matches and self.results.selectedItems():
            self.open_match()
        elif not self.pending and not self.queue:
            self.start()

    def _clear_jobs(self) -> None:
        self.pump.stop()
        self.queue.clear()
        self.pending.clear()
        self.more.clear()

    def done(self, result: int) -> None:
        self._clear_jobs()
        self.matches.clear()
        self.results.clear()
        self.body.clear()
        self.address.clear()
        super().done(result)

    def cancel(self) -> None:
        self.reasons["cancelled"] += len(self.queue) + len(self.pending) + len(self.more)
        self._clear_jobs()
        self._progress()

    def reset(self) -> None:
        self._clear_jobs()
        self.phrase = ""
        self.matches.clear()
        self.results.clear()
        self.reasons.clear()
        self.read = 0
        self._preview()
        self._progress()

    def _same_profile(self, view: QWebEngineView) -> bool:
        return view.property("private") is self.private and view.page().profile() is self.profile

    def start(self) -> None:
        self.reset()
        self.phrase = self.search.text().strip()
        if not self.phrase:
            return
        tabs = self.browser.tabs
        for i in range(tabs.count()):
            view = tabs.widget(i)
            if self.pair_only.isChecked() and view not in (self.source, self.partner):
                continue
            if not self._same_profile(view):
                continue
            reason = skipped(self.browser, view)
            if reason:
                self.reasons[reason] += 1
                continue
            doc = Document.capture(view, i)
            if view is self.source:
                self.more.appendleft(doc)
            else:
                self.more.append(doc)
        self._batch()

    def _batch(self) -> None:
        for _ in range(min(BATCH, len(self.more))):
            self.queue.append(self.more.popleft())
        self._pump()

    def _valid(self, doc: Document) -> bool:
        return doc.current(self.browser) and self._same_profile(doc.view)

    def _pump(self) -> None:
        if self.browser.shutting_down:
            self.reject()
            return
        now = time.monotonic()
        ref = weakref.ref(self)
        for doc, deadline in tuple(self.pending.items()):
            if deadline < now or not self._valid(doc):
                self.pending.pop(doc)
                self.reasons["changed or timed out"] += 1
        while self.queue and len(self.pending) < PARALLEL:
            doc = self.queue.popleft()
            if not self._valid(doc):
                self.reasons["changed or timed out"] += 1
                continue
            self.pending[doc] = time.monotonic() + TIMEOUT

            def accept(page: ReadablePage, doc=doc) -> None:
                dialog = ref()
                if dialog is not None and not sip.isdeleted(dialog) and doc in dialog.pending:
                    dialog._received(doc, page)

            self.browser.extract_readable_page(doc.view, accept)
        if self.pending:
            self.pump.start(100)
        self._progress()

    def _received(self, doc: Document, page: ReadablePage) -> None:
        deadline = self.pending.pop(doc)
        if deadline < time.monotonic() or not self._valid(doc):
            self.reasons["changed or timed out"] += 1
        elif not page.text:
            self.reasons["empty"] += 1
        else:
            self.read += 1
            hits = find_passages(page.text, self.phrase, case_sensitive=self.case.isChecked())
            if hits.count:
                self.matches[doc] = hits
                title = " ".join(page.title.split()) or doc.view.url().host()
                word = "match" if hits.count == 1 else "matches"
                item = QListWidgetItem(f"{title}\n{hits.count:,} {word}   ·   {doc.view.url().host()}")
                item.setData(Qt.ItemDataRole.UserRole, doc)
                item.setIcon(self.browser.tabs.tabIcon(self.browser.tabs.indexOf(doc.view)))
                index = sum(d.position < doc.position for d in self.matches)
                self.results.insertItem(index, item)
                if self.results.count() == 1:
                    self.results.setCurrentItem(item)
        self.pump.start(0)

    def _progress(self) -> None:
        active = bool(self.queue or self.pending)
        self.scan.setEnabled(not active and bool(self.search.text().strip()))
        self.scan.setText("Rescan" if self.phrase else "Search")
        self.stop.setVisible(active)
        self.next_batch.setVisible(bool(self.more) and not active)
        hits, tabs = sum(m.count for m in self.matches.values()), len(self.matches)
        scope = "This split" if self.pair_only.isChecked() else "This profile"
        self.count.setText(
            f"{hits:,} hit{'' if hits == 1 else 's'}  ·  {tabs} tab{'' if tabs == 1 else 's'}"
            if self.phrase else f"On device  ·  {scope}"
        )
        if not self.phrase:
            self.coverage.setText(
                "Search up to 120,000 characters of readable text per loaded web tab. "
                "Nothing is saved. Sleeping tabs stay asleep."
            )
        else:
            parts = [f"{self.read} checked"]
            if active:
                parts.append(f"{len(self.queue) + len(self.pending)} pending")
            if self.more:
                parts.append(f"{len(self.more)} remaining")
            parts.extend(f"{n} {reason}" for reason, n in self.reasons.items() if n)
            self.coverage.setText("   ·   ".join(parts))
        if not self.matches and self.phrase:
            self.body.setPlainText("Searching…" if active else "No matches in the readable text checked.")

    def _selected(self) -> list[Document]:
        return [item.data(Qt.ItemDataRole.UserRole) for item in self.results.selectedItems()
                if item.data(Qt.ItemDataRole.UserRole) in self.matches]

    def _preview(self) -> None:
        selected = self._selected()
        self.open.setEnabled(len(selected) == 1)
        views = [d.view for d in selected]
        if len(views) == 1:
            views.insert(0, self.source)
        tabs = self.browser.tabs
        together = len(views) == 2 and tabs.partner(views[0]) is views[1]
        self.side.setText("Find in both" if together and len(selected) == 2 else
                          "Compare tabs" if len(selected) == 2 else "Open beside current")
        self.side.setEnabled(len(views) == 2 and (together or tabs.can_pair(*views)) and not tabs.page_fullscreen)
        self.side.setVisible(not together or len(selected) == 2)
        self.address.clear()
        self.address.setVisible(len(selected) == 1)
        self.hint.setText("Ctrl+click two results to compare. Ctrl+Enter opens a split.")
        if not selected:
            self.body.setPlainText(
                "Find a passage without switching tabs.\n\n"
                "Enter a phrase and choose Search. Select a result to see the surrounding text or "
                "compare two matching tabs side by side."
            )
            return
        if len(selected) > 2:
            self.body.setPlainText("Select one tab to read, or two to compare.")
            return
        if together:
            self.hint.setText("Ctrl+Enter finds the phrase in both panes." if len(selected) == 2 else
                              "These tabs are already paired. Select both to search both panes.")
        elif len(selected) == 2 and not self.side.isEnabled():
            self.hint.setText("End existing splits before pairing these tabs.")
        colors = self.browser.colors
        blocks = []
        for doc in selected:
            hits = self.matches[doc]
            if len(selected) == 1:
                self.address.setText(doc.address)
                self.address.setCursorPosition(0)
            else:
                blocks.append("<h3>" + html.escape(QUrl(doc.address).host()) + "</h3>")
            number = len(hits.passages)
            blocks.append(
                f'<p style="color:{colors.subtle};font-size:12px">'
                f'{hits.count:,} {"match" if hits.count == 1 else "matches"}   ·   '
                f'{number} {"excerpt" if number == 1 else "excerpts"}</p>'
            )
            for passage in hits.passages:
                blocks.append(
                    f'<p>{html.escape(passage.before)}'
                    f'<span style="background:{colors.tint};color:{colors.accent};font-weight:600">'
                    f'{html.escape(passage.exact)}</span>{html.escape(passage.after)}</p>'
                )
        self.body.setHtml("".join(blocks))

    def _destination(self) -> list[tuple[QWebEngineView, str]]:
        chosen = self._selected()
        if any(not self._valid(d) for d in chosen):
            self.hint.setText("A matching tab changed or closed. Rescan before opening it.")
            return []
        found = [(d.view, self.matches[d].passages[0].exact) for d in chosen]
        return [(view, phrase if len(phrase) <= 2 * MAX_PHRASE else self.phrase) for view, phrase in found]

    def open_match(self) -> None:
        choice = self._destination()
        if len(choice) == 1:
            self._jump(choice)

    def compare(self) -> None:
        choice = self._destination()
        if not 1 <= len(choice) <= 2:
            return
        first = self.source if len(choice) == 1 else choice[0][0]
        second = choice[-1][0]
        tabs = self.browser.tabs
        if tabs.page_fullscreen or (tabs.partner(first) is not second and not tabs.split(first, second)):
            self.hint.setText("Choose two different, unpaired tabs in this profile.")
            return
        self._jump(choice)

    def _jump(self, choice: list[tuple[QWebEngineView, str]]) -> None:
        case = self.case.isChecked()
        self.accept()
        for view, phrase in choice:
            self.browser.find_toolbar.show_match(view, phrase, case)
        self.browser.tabs.setCurrentWidget(choice[0][0])
        choice[0][0].setFocus(Qt.FocusReason.ShortcutFocusReason)
