"""A reversible local reading surface. Only the original text and fixed style choices enter Qt."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum

from .sources import Document, Passage, Selection, safe_address

CHAPTER = 8_000
HISTORY = 16
SIZES = (13, 15, 17, 19, 22, 25, 28)
SPACING = (100, 125, 150, 175, 200)
MARGINS = (0, 12, 24, 36)


class Typeface(str, Enum):
    BOOK = "Georgia"
    SANS = "Segoe UI"
    MONO = "Consolas"


class Contrast(str, Enum):
    PAPER = "Paper"
    BRIGHT = "High contrast"
    NIGHT = "Night"
    SOFT = "Mist"


@dataclass(frozen=True, slots=True)
class Presentation:
    face: Typeface = Typeface.BOOK
    size: int = 17
    spacing: int = 150
    margin: int = 12
    contrast: Contrast = Contrast.PAPER
    focus: bool = True

    def __post_init__(self) -> None:
        if (not isinstance(self.face, Typeface) or not isinstance(self.contrast, Contrast)
                or type(self.focus) is not bool
                or type(self.size) is not int or self.size not in SIZES
                or type(self.spacing) is not int or self.spacing not in SPACING
                or type(self.margin) is not int or self.margin not in MARGINS):
            raise ValueError("Choose one of the built-in reading styles.")

    @property
    def colors(self) -> tuple[str, str, str]:
        """Background, foreground and highlight. Never derive style tokens from a page."""
        return {
            Contrast.PAPER: ("#fcf5e4", "#312d23", "#ffdc84"),
            Contrast.BRIGHT: ("#ffffff", "#000000", "#fbe56a"),
            Contrast.NIGHT: ("#111a2b", "#f0f5ff", "#324f79"),
            Contrast.SOFT: ("#ecf6f2", "#132e27", "#ace4d3"),
        }[self.contrast]


@dataclass(frozen=True, slots=True, repr=False)
class Preview:
    document: Document
    anchor: Passage | None = None
    start: int = 0
    style: Presentation = field(default_factory=Presentation)
    undo_stack: tuple[Presentation, ...] = ()

    def __post_init__(self) -> None:
        if ((self.anchor is not None and not self.anchor.matches(self.document))
                or type(self.start) is not int or not 0 <= self.start < len(self.document.text)
                or not isinstance(self.style, Presentation) or not isinstance(self.undo_stack, tuple)
                or len(self.undo_stack) > HISTORY or not all(isinstance(s, Presentation) for s in self.undo_stack)):
            raise ValueError("Invalid preview binding.")

    @classmethod
    def create(cls, selection: Selection, doc: Document, anchor: Passage | None = None) -> Preview:
        if doc not in selection.documents or safe_address(doc.url) != doc.url:
            raise ValueError("Choose a current, readable source.")
        start = max(0, min(len(doc.text) - CHAPTER, anchor.start - CHAPTER // 3)) if anchor else 0
        return cls(doc, anchor, start)

    @property
    def end(self) -> int:
        return min(len(self.document.text), self.start + CHAPTER)

    @property
    def text(self) -> str:
        return self.document.text[self.start:self.end]

    @property
    def focus_range(self) -> tuple[int, int] | None:
        p = self.anchor
        if not self.style.focus or p is None or not self.start <= p.start < p.end <= self.end:
            return None
        # Qt positions are UTF-16 units and a CRLF is one paragraph break.
        def offset(pos: int) -> int:
            prefix = self.text[:pos - self.start].replace("\r\n", "\n")
            return len(prefix.encode("utf-16-le")) // 2
        return offset(p.start), offset(p.end)

    def page(self, step: int) -> Preview:
        if type(step) is not int or step not in (-1, 1):
            raise ValueError("Move one reading window at a time.")
        if (step > 0 and self.end == len(self.document.text)) or (step < 0 and not self.start):
            return self
        return replace(self, start=max(0, self.start + step * CHAPTER))

    def change(self, style: Presentation) -> Preview:
        if style == self.style:
            return self
        return replace(self, style=style, undo_stack=(*self.undo_stack, self.style)[-HISTORY:])

    def undo(self) -> Preview:
        return replace(self, style=self.undo_stack[-1], undo_stack=self.undo_stack[:-1]) if self.undo_stack else self

    def reset(self) -> Preview:
        return self.change(Presentation())
