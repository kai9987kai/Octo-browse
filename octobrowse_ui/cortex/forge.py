"""PageForge uses two read-only Qt documents, independent of WebEngine and the saved-page reader."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QTextBlockFormat, QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QStackedWidget, QTextEdit, QVBoxLayout, QWidget,
)

from octobrowse.cortex.sources import Kind
from octobrowse.cortex.visual import MARGINS, SIZES, SPACING, Contrast, Presentation, Preview, Typeface
from ..widgets import button, label
from .views import ScrollPanel, line, note

if TYPE_CHECKING:
    from .lab import ResearchLab


def _text(name: str) -> QTextEdit:
    view = QTextEdit()
    view.setReadOnly(True)
    view.setAcceptRichText(False)
    view.setAcceptDrops(False)
    view.setUndoRedoEnabled(False)
    view.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByKeyboard |
                                 Qt.TextInteractionFlag.TextSelectableByMouse)
    view.setAccessibleName(name)
    view.setTabChangesFocus(True)
    view.setMinimumSize(76, 52)
    return view


def _choices(title: str, labels: list[str]) -> QComboBox:
    control = QComboBox()
    control.setAccessibleName(title)
    control.setToolTip(title)
    control.addItems(labels)
    return control


class ForgePanel(QStackedWidget):
    def __init__(self, lab: ResearchLab) -> None:
        super().__init__(lab)
        self.lab = lab
        self.preview: Preview | None = None
        self.host = None
        self.request = 0
        self.syncing = False
        intro = QWidget()
        body = QVBoxLayout(intro)
        body.setContentsMargins(25, 12, 25, 12)
        body.addStretch()
        body.addWidget(label("PAGEFORGE    /    OFFLINE COPY", "LabGroup"))
        body.addWidget(note("Try a different reading layout", "LabHeading"))
        body.addWidget(note(
            "Choose a captured source. Only the plain text is shown here. The page, its forms, links, saved versions "
            "and permissions stay untouched. A live article must still be in the active tab."
        ))
        choose = QHBoxLayout()
        self.pick = _choices("Source to preview", [])
        self.pick.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.pick.setMinimumContentsLength(12)
        self.start = button("Create preview", self.create, "Primary")
        choose.addWidget(self.pick, 1)
        choose.addWidget(self.start)
        body.addLayout(choose)
        self.help = note("Add a source in Explore to begin.")
        body.addWidget(self.help)
        body.addStretch()
        self.addWidget(ScrollPanel(self, intro))

        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(6)
        top = QHBoxLayout()
        self.title = note("", "LabTitle")
        top.addWidget(self.title, 1)
        self.back = button("Previous", lambda: self.page(-1))
        self.forward = button("Next", lambda: self.page(1))
        self.back.setAccessibleName("Previous section of the local copy")
        self.forward.setAccessibleName("Next section of the local copy")
        self.quit = button("End preview", self.close_copy)
        top.addWidget(self.back)
        top.addWidget(self.forward)
        top.addWidget(self.quit)
        layout.addLayout(top)
        columns = QHBoxLayout()
        self.before = _text("Before, plain text of local copy")
        self.after = _text("After, visual derivative of the same plain text")
        for caption, view in (("BEFORE    /    PLAIN TEXT", self.before),
                              ("AFTER    /    VISUAL DERIVATIVE", self.after)):
            column = QVBoxLayout()
            column.setSpacing(4)
            column.addWidget(label(caption, "LabGroup"))
            column.addWidget(view, 1)
            columns.addLayout(column, 1)
        layout.addLayout(columns, 1)
        options = QHBoxLayout()
        options.setSpacing(6)
        self.face = _choices("Reading typeface", [t.value for t in Typeface])
        self.size = _choices("Text size in pixels", [f"{px} px" for px in SIZES])
        self.space = _choices("Line spacing", [f"{s}% lines" for s in SPACING])
        self.margin = _choices("Column margin on both sides", [f"Inset {m}" for m in MARGINS])
        self.contrast = _choices("Reading contrast", [p.value for p in Contrast])
        self.focus = QCheckBox("Quote")
        self.focus.setAccessibleName("Highlight the selected quotation")
        self.focus.setToolTip("Highlight the quoted excerpt selected in Explore")
        for option in (self.face, self.size, self.space, self.margin, self.contrast):
            option.currentIndexChanged.connect(self.edit)
            options.addWidget(option, 1)
        self.focus.toggled.connect(self.edit)
        options.addWidget(self.focus)
        self.undo = button("Undo", self.revert)
        self.defaults = button("Defaults", self.reset)
        options.addWidget(self.undo)
        options.addWidget(self.defaults)
        layout.addLayout(options)
        self.addWidget(ScrollPanel(self, panel))
        self.start.setEnabled(False)

    def prepare(self) -> None:
        if self.lab.tabs.currentWidget() is not self or not self.lab.enabled or self.preview:
            return
        self.pick.clear()
        row = self.lab.current()
        initial = row.part.source if row else self.lab.explore.source()
        for i, doc in enumerate(self.lab.selection.documents):
            self.pick.addItem(f"{line(doc.title, 70)}   ·   {doc.revision}", doc.key)
            if doc == initial:
                self.pick.setCurrentIndex(i)
        self.start.setEnabled(self.pick.count() > 0)
        self.help.setText("Keyboard: Tab to a control, arrows to adjust, Space to activate." if self.pick.count()
                          else "Add a source or try the offline lesson in Explore to begin.")

    def clear(self) -> None:
        self.request += 1
        if self.host is not None:
            for name in ("loadStarted", "urlChanged", "renderProcessTerminated"):
                try:
                    getattr(self.host, name).disconnect(self.close_copy)
                except (AttributeError, RuntimeError, TypeError):
                    pass
        self.host = None
        self.preview = None
        self.before.clear()
        self.after.setExtraSelections([])
        self.after.clear()
        self.title.clear()
        self.pick.clear()
        self.setCurrentIndex(0)
        self.start.setEnabled(False)
        self.prepare()

    def close_copy(self) -> None:
        self.clear()
        if self.lab.enabled:
            self.lab.status.setText("Preview closed. The source and saved copies are unchanged.")

    def create(self) -> None:
        lab = self.lab
        if (not lab.enabled or not lab.standard() or not lab.check_saved() or self.preview
                or lab.tabs.currentWidget() is not self):
            return
        doc = next((d for d in lab.selection.documents if d.key == self.pick.currentData()), None)
        if not doc:
            self.prepare()
            return
        host = lab.browser.current_browser()
        serial = lab.serial
        generation = host.property("document_generation")
        self.request += 1
        request = self.request
        self.start.setEnabled(False)

        def ready(ok: bool) -> None:
            if request != self.request or not lab.enabled or not lab.standard() or lab.serial != serial:
                return
            self.start.setEnabled(True)
            if (not ok or lab.tabs.currentWidget() is not self or lab.browser.current_browser() is not host
                    or generation != host.property("document_generation") or not lab.check_saved()):
                return
            if doc.kind == Kind.LIVE:
                link = lab.captures.links.get(doc.key)
                if not link or not link.valid(lab.browser) or link.live.view is not host:
                    self.help.setText("Switch to the tab that supplied this article, then create a preview.")
                    return
            row = lab.current()
            anchor = row.part if row and row.part.matches(doc) else None
            try:
                self.preview = Preview.create(lab.selection, doc, anchor)
            except ValueError:
                self.help.setText("That source changed. Choose a current public article.")
                return
            self.host = host
            host.loadStarted.connect(self.close_copy)
            host.urlChanged.connect(self.close_copy)
            host.renderProcessTerminated.connect(self.close_copy)
            self.setCurrentIndex(1)
            self.render(reload=True)
            self.face.setFocus()
            lab.panel_status()

        lab.captures.check_all(ready)

    def edit(self) -> None:
        if not self.preview or self.syncing:
            return
        style = Presentation(Typeface(self.face.currentText()), SIZES[self.size.currentIndex()],
                             SPACING[self.space.currentIndex()], MARGINS[self.margin.currentIndex()],
                             Contrast(self.contrast.currentText()), self.focus.isChecked())
        self.preview = self.preview.change(style)
        self.render()

    def revert(self) -> None:
        if self.preview:
            self.preview = self.preview.undo()
            self.render()

    def reset(self) -> None:
        if self.preview:
            self.preview = self.preview.reset()
            self.render()

    def page(self, step: int) -> None:
        if self.preview:
            self.preview = self.preview.page(step)
            self.render(reload=True)

    def render(self, *, reload: bool = False) -> None:
        preview = self.preview
        if not preview:
            return
        style, doc = preview.style, preview.document
        self.syncing = True
        try:
            self.title.setText(f"{line(doc.title, 48)}   ·   {doc.revision}   ·   "
                               f"{preview.start + 1:,}–{preview.end:,} of {len(doc.text):,}")
            self.face.setCurrentText(style.face.value)
            self.size.setCurrentIndex(SIZES.index(style.size))
            self.space.setCurrentIndex(SPACING.index(style.spacing))
            self.margin.setCurrentIndex(MARGINS.index(style.margin))
            self.contrast.setCurrentText(style.contrast.value)
            self.focus.setEnabled(preview.anchor is not None)
            self.focus.setChecked(style.focus)
            self.back.setEnabled(preview.start > 0)
            self.forward.setEnabled(preview.end < len(doc.text))
            self.undo.setEnabled(bool(preview.undo_stack))
            self.defaults.setEnabled(style != Presentation())
        finally:
            self.syncing = False
        if reload:
            for view in self.before, self.after:
                view.setPlainText(preview.text)
        c = self.lab.browser.colors
        self.before.setStyleSheet(f"QTextEdit {{ color:{c.text}; background:{c.field}; "
                                  f"border:1px solid {c.line}; border-radius:6px; padding:7px; font-size:14px; }}")
        background, text, accent = style.colors
        # All style data comes from Presentation enums and fixed numeric sets.
        self.after.setStyleSheet(f"QTextEdit {{ background:{background}; color:{text}; border:1px solid {c.line}; "
                                 f"border-radius:6px; padding:7px; }}")
        font = QFont(style.face.value)
        font.setPixelSize(style.size)
        self.after.document().setDefaultFont(font)
        cursor = QTextCursor(self.after.document())
        cursor.select(QTextCursor.SelectionType.Document)
        fmt = QTextBlockFormat()
        fmt.setLineHeight(style.spacing, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        fmt.setLeftMargin(style.margin)
        fmt.setRightMargin(style.margin)
        cursor.setBlockFormat(fmt)
        self.after.setExtraSelections([])
        if preview.focus_range:
            start, end = preview.focus_range
            extra = QTextEdit.ExtraSelection()
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            extra.cursor = cursor
            extra.format.setForeground(QColor(text))
            extra.format.setBackground(QColor(accent))
            self.after.setExtraSelections([extra])
            if reload:
                for view in (self.before, self.after):
                    anchor = view.textCursor()
                    anchor.setPosition(start)
                    view.setTextCursor(anchor)
                    view.ensureCursorVisible()
