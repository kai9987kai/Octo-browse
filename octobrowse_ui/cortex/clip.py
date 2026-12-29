"""Explicit, source-checked transfer from an active Lab result to a normal research note."""

from __future__ import annotations

from typing import TYPE_CHECKING
from weakref import ref

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QCheckBox, QLineEdit, QPlainTextEdit

from octobrowse.cortex.sources import Kind, Passage, safe_address
from octobrowse.evidence import capture_quote_anchor
from octobrowse.readability import MAX_READABLE_TITLE_CHARS
from octobrowse.research import MAX_NOTE_BODY_CHARS, MAX_NOTE_TITLE_CHARS, MAX_RESEARCH_NOTES, make_research_note

from ..trail_tools import TrailWindow, plain, standard, wrap
from ..widgets import button, label
from .views import day, local_input

if TYPE_CHECKING:
    from .lab import ResearchLab

EXPIRED = "The selected source, result or board changed. Review it again before saving."


def _available(lab: ResearchLab, part: Passage) -> bool:
    row = lab.current()
    doc = part.source
    if (not lab.enabled or not row or row.part != part or not standard(lab.browser)
            or not lab.selection.resolves(part) or not lab.check_saved()):
        return False
    if doc.kind == Kind.SAVED:
        return True
    if doc.kind == Kind.LIVE:
        link = lab.captures.links.get(doc.key)
        try:
            return bool(link and link.valid(lab.browser) and link.live.generation == doc.generation
                        and safe_address(link.live.address) == doc.url)
        except (ValueError, RuntimeError):
            return False
    return False


class ClipDialog(TrailWindow):
    def __init__(self, lab: ResearchLab, part: Passage) -> None:
        super().__init__(lab.browser, "Save quote to board", 752, 748)
        self.lab, self.part, self.serial = lab, part, lab.serial
        self.board = self.browser.settings.boards.current
        self.pending: object | None = None
        self.reviewed: dict | None = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.expired)
        self.identifier = ""
        self.trace = False
        doc = part.source
        self.anchor = capture_quote_anchor(doc.text, part.quote, offset=part.start)
        self.content.addWidget(wrap("Save to " + self.board.name, "PaletteTitle"))
        self.content.addWidget(wrap(
            "This creates a persistent note and card. Your Lab question, scores, feedback and other sources "
            "stay out of the note. Saving a quote does not save the page."
        ))
        self.title = local_input()
        self.title.setAccessibleName("Title for the new card")
        # Qt counts UTF-16 units. Show every source character, then enforce
        # the note's code point limit in fields() before enabling Save.
        self.title.setMaxLength(2 * MAX_READABLE_TITLE_CHARS)
        self.title.setText(" ".join(doc.title.split()))
        self.content.addWidget(self.title)
        self.url = QLineEdit(doc.url)
        self.url.setReadOnly(True)
        self.url.setAccessibleName("Exact source address saved with the note")
        self.url.setCursorPosition(0)
        self.content.addWidget(self.url)
        self.quote = plain("Exact text to save")
        self.quote.setMinimumHeight(84)
        self.quote.setMaximumHeight(132)
        self.quote.setStyleSheet("QPlainTextEdit {font-size:15px;padding:6px;}")
        self.quote.setPlainText(part.quote)
        self.content.addWidget(self.quote, 1)
        self.nearby = QCheckBox("Include surrounding text")
        self.nearby.setToolTip("Include nearby words to identify the passage when it occurs more than once.")
        self.nearby.setEnabled(bool(self.anchor and (self.anchor.prefix or self.anchor.suffix)))
        self.content.addWidget(self.nearby)
        self.context = plain("Surrounding text to include")
        self.context.setFixedHeight(96)
        if self.anchor:
            self.context.setPlainText(f"Before    {self.anchor.prefix}\nAfter       {self.anchor.suffix}")
        self.content.addWidget(self.context)
        self.context.hide()
        self.nearby.toggled.connect(self.context.setVisible)
        self.attribution = QCheckBox("Include source details in the note")
        self.content.addWidget(self.attribution)
        when = f"Saved {day(doc.dated)}" if doc.kind == Kind.SAVED else f"Live capture {day(doc.captured)}"
        self.reference = (f"{when}    ·    Characters [{part.start}, {part.end})    ·    "
                          f"Source fingerprint {doc.fingerprint[:16]}")
        self.content.addWidget(wrap(self.reference, "ReviewTotals"))
        self.content.addWidget(label("Your comment (optional)"))
        self.comment = QPlainTextEdit()
        self.comment.setInputMethodHints(Qt.InputMethodHint.ImhSensitiveData | Qt.InputMethodHint.ImhNoPredictiveText)
        self.comment.setTabChangesFocus(True)
        self.comment.setAccessibleName("Optional note comment")
        self.comment.setMinimumHeight(64)
        self.comment.setMaximumHeight(116)
        self.content.addWidget(self.comment)
        self.save = button("Save", self.submit, "Primary")
        self.save_trace = button("Save and trace", lambda: self.submit(True))
        self.bar.insertWidget(1, self.save_trace)
        self.bar.insertWidget(2, self.save)
        self.comment.textChanged.connect(self.validate)
        self.title.textChanged.connect(self.validate)
        self.attribution.toggled.connect(self.validate)
        self.close_button.setText("Cancel")
        self.validate()

    def fields(self) -> dict:
        if self.comment.document().characterCount() > 2 * MAX_NOTE_BODY_CHARS + 1:
            raise ValueError("Shorten the comment. Nothing will be truncated.")
        body = self.comment.toPlainText().strip()
        if self.attribution.isChecked():
            body = (self.reference + "\n\n" + body).strip()
        part = self.part
        if not self.anchor or self.anchor.exact != part.quote or self.anchor.offset_hint != part.start:
            raise ValueError("This excerpt cannot be saved verbatim.")
        anchor = self.anchor.to_dict()
        if not self.nearby.isChecked():
            anchor.update(prefix="", suffix="")
        fields = dict(url=part.source.url, title=self.title.text().strip(), quote=part.quote,
                      body=body, kind="selection", anchors=[anchor])
        if not fields["title"]:
            raise ValueError("Give this card a title.")
        if len(fields["title"]) > MAX_NOTE_TITLE_CHARS:
            raise ValueError(f"Shorten the title to {MAX_NOTE_TITLE_CHARS} characters or fewer.")
        if any("\ud800" <= char <= "\udfff" for text in (fields["title"], body) for char in text):
            raise ValueError("Remove the incomplete character from the title or comment.")
        candidate = make_research_note(**fields)
        if any(candidate.get(key) != value for key, value in fields.items()):
            raise ValueError("Check title spacing and note length. Nothing will be truncated.")
        return fields

    def validate(self) -> None:
        try:
            self.fields()
        except ValueError as exc:
            message = str(exc)
        else:
            message = ""
        self.save.setEnabled(not message)
        self.save_trace.setEnabled(not message)
        self.status.setText(message or "Saved to this browser only. Check the address and text for private details.")

    def current(self) -> bool:
        return (not self._leaving and self.lab.clipping is self and self.lab.serial == self.serial
                and self.browser.settings.boards.current == self.board
                and len(self.browser.notes) < MAX_RESEARCH_NOTES and _available(self.lab, self.part))

    def submit(self, trace: bool = False) -> None:
        if self._leaving or self.pending or not self.save.isEnabled():
            return
        if not self.current():
            self.expired()
            return
        try:
            self.reviewed = self.fields()
        except ValueError:
            self.validate()
            return
        self.trace = trace
        self.status.setText("Checking the selected source again…")
        self.body.setEnabled(False)
        self.save.setEnabled(False)
        self.save_trace.setEnabled(False)
        self.pending = token = object()
        self.timer.start(5200)
        weak = ref(self)

        def checked(ok: bool) -> None:
            dialog = weak()
            if dialog is not None and dialog.pending is token:
                dialog.finish(ok)

        if self.part.source.kind == Kind.LIVE:
            self.lab.captures.check_all(checked)
        else:
            checked(True)

    def finish(self, ok: bool) -> None:
        self.timer.stop()
        self.pending = None
        if not ok or not self.current():
            self.expired()
            return
        try:
            fields = self.fields()
        except ValueError:
            self.expired()
            return
        if fields != self.reviewed:
            self.expired()
            return
        self.reviewed = None
        saved = self.browser.save_research_note(**fields, source_private=False, add_to_board=True)
        if saved is None:
            self.body.setEnabled(True)
            self.validate()
            self.status.setText("Could not save the note. Nothing was added.")
            return
        self.identifier = saved["id"]
        self.accept()

    def expired(self) -> None:
        self.lab.status.setText(EXPIRED if self.lab.enabled else "")
        self.reject()

    def done(self, result: int) -> None:
        self.pending = None
        self.reviewed = None
        self.timer.stop()
        super().done(result)


def save_quote(lab: ResearchLab) -> None:
    row = lab.current()
    if lab.clipping or not row or not _available(lab, row.part):
        return
    if len(lab.browser.notes) >= MAX_RESEARCH_NOTES:
        lab.status.setText("Research notes are full. Make room in Notes before saving a quote.")
        return
    lab.clipping = dialog = ClipDialog(lab, row.part)
    try:
        if dialog.exec() and dialog.identifier and lab.enabled and standard(lab.browser):
            lab.status.setText("Quote saved to " + dialog.board.name + ".")
            if dialog.trace:
                lab.browser.open_evidence_trails(note_id=dialog.identifier)
    finally:
        lab.clipping = None
        dialog.deleteLater()
