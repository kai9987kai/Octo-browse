"""Two independent literal searches with offsets in the original saved text."""

from __future__ import annotations

import re
from array import array
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .readability import MAX_READABLE_CHARS

MAX_PHRASE = 256
_SPACE = re.compile(r"\s+")
Check = Callable[[], None]


@dataclass(frozen=True, slots=True)
class Phrases:
    first: str
    second: str = ""
    match_case: bool = False
    flexible_space: bool = False

    def __post_init__(self) -> None:
        for value in (self.first, self.second):
            if not isinstance(value, str) or len(value) > MAX_PHRASE:
                raise ValueError(f"Use at most {MAX_PHRASE} characters per phrase.")
            if "\x00" in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
                raise ValueError("Invalid phrase text.")
        if not self.first.strip() or (self.second and not self.second.strip()):
            raise ValueError("Enter a phrase to find. The second phrase is optional.")
        if self.fold(self.first) == self.fold(self.second):
            raise ValueError("Enter two different phrases or leave B empty.")

    def fold(self, text: str) -> str:
        if self.flexible_space:
            text = _SPACE.sub(" ", text)
        return text if self.match_case else text.casefold()

    @property
    def needles(self) -> tuple[str, str]:
        return self.fold(self.first), self.fold(self.second)


@dataclass(frozen=True, slots=True)
class Span:
    start: int
    end: int


class TextIndex:
    """One page at a time. No per-hit objects or offset maps on the usual count path."""

    def __init__(self, text: str, query: Phrases, check: Check | None = None) -> None:
        if len(text) > MAX_READABLE_CHARS:
            raise ValueError("Saved text exceeds the page limit.")
        self._text = text
        self._query = query
        self._needles = query.needles
        spaced = _SPACE.sub(" ", text) if query.flexible_space else text
        self._search = spaced if query.match_case else spaced.casefold()
        self._expanded = len(self._search) != len(spaced)
        self._direct = not self._expanded and len(spaced) == len(text)
        self._map: array | None = None
        self._check = check

    def _boundaries(self) -> array:
        """A negative boundary lies inside one character's case expansion."""
        if self._map is None:
            offsets = array("i", [0])
            last_space = False
            for i, char in enumerate(self._text, 1):
                if self._check and not i % 4096:
                    self._check()
                space = self._query.flexible_space and char.isspace()
                if space and last_space:
                    offsets[-1] = i
                    continue
                last_space = space
                if self._expanded:
                    extra = len(char.casefold()) - 1
                    if extra:
                        offsets.extend([-1] * extra)
                offsets.append(i)
            self._map = offsets
        return self._map

    def _positions(self, needle: str) -> Iterator[tuple[int, int]]:
        start = self._search.find(needle)
        if start < 0:
            return
        offsets = None if self._direct else self._boundaries()
        inspected = 0
        while start >= 0:
            end = start + len(needle)
            if self._check and not inspected % 1024:
                self._check()
            inspected += 1
            if offsets is None:
                yield start, end
            elif offsets[start] >= 0 and offsets[end] >= 0:
                yield offsets[start], offsets[end]
            else:
                # Only advance one character after rejecting a partial expansion.
                # In "sß", "ss" starts at the second folded position.
                end = start + 1
            start = self._search.find(needle, end)

    def _count(self, needle: str) -> int:
        if not needle:
            return 0
        if not self._expanded:
            return self._search.count(needle)
        return sum(1 for _ in self._positions(needle))

    def counts(self) -> tuple[int, int]:
        return self._count(self._needles[0]), self._count(self._needles[1])

    def locate(self, which: int, occurrence: int = 1) -> Span:
        """Locate a one-based occurrence, without materializing every match."""
        if which not in (0, 1) or not self._needles[which] or occurrence < 1:
            raise ValueError("Choose an available phrase and occurrence.")
        for number, (start, end) in enumerate(self._positions(self._needles[which]), 1):
            if number == occurrence:
                return Span(start, end)
        raise ValueError("The occurrence is not present in this version.")
