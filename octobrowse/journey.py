"""A bounded view of one tab's native Back and Forward list. No persistence or navigation."""

from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

from .cortex.sources import check_plain, safe_address
from .link_basket import eligible
from .readability import MAX_READABLE_TITLE_CHARS

RADIUS = 50
MODES = {
    "all": "Both directions", "back": "Back only", "forward": "Forward only", "same": "Current origin",
    "away": "Other origins", "repeats": "Repeated addresses", "edges": "Origin changes",
}
STALE = "This tab changed. Open Tab Journey again to see its current history."


def window(size: int, current: int) -> range:
    if type(size) is not int or type(current) is not int or not 0 <= current < size:
        raise ValueError("No current history entry.")
    return range(max(0, current - RADIUS), min(size, current + RADIUS + 1))


@dataclass(frozen=True, slots=True)
class Stop:
    index: int
    address: str = field(repr=False)
    title: str = field(repr=False)
    visited_ms: int

    def __post_init__(self):
        if (type(self.index) is not int or self.index < 0 or type(self.visited_ms) is not int
                or not eligible(self.address)):
            raise ValueError("Unavailable stop.")
        safe_address(self.address)
        check_plain(self.title, MAX_READABLE_TITLE_CHARS)
        if any(unicodedata.category(c) in {"Cf", "Cc", "Zl", "Zp"} for c in self.title):
            raise ValueError("Unavailable title.")

    @property
    def origin(self) -> str:
        parsed = urlsplit(self.address)
        host = parsed.hostname
        if ":" in host:
            host = f"[{host}]"
        default = 443 if parsed.scheme == "https" else 80
        port = f":{parsed.port}" if parsed.port and parsed.port != default else ""
        return f"{parsed.scheme}://{host}{port}"

    def matches(self, words: tuple[str, ...]) -> bool:
        text = _fold(self.title + " " + self.address + " " + unquote(self.address))
        return all(w in text for w in words)


def _fold(text: str):
    return unicodedata.normalize("NFC", text).casefold()


@dataclass(frozen=True, slots=True)
class Journey:
    size: int
    current: int
    stops: tuple[Stop, ...]

    def __post_init__(self):
        scope = window(self.size, self.current)
        if (not isinstance(self.stops, tuple) or not 1 <= len(self.stops) <= len(scope)
                or not all(isinstance(s, Stop) and s.index in scope for s in self.stops)):
            raise ValueError("Invalid tab history.")
        indices = [s.index for s in self.stops]
        if self.current not in indices or indices != sorted(set(indices)):
            raise ValueError("Select a loaded public web page.")

    def at(self, index: int) -> Stop:
        if type(index) is int:
            for s in self.stops:
                if s.index == index:
                    return s
        raise ValueError(STALE)

    @property
    def scope(self) -> range:
        return window(self.size, self.current)

    def edge(self, index: int, direction: int, visible: tuple[int, ...] | None = None) -> int | None:
        if direction not in (-1, 1):
            raise ValueError("Choose Back or Forward.")
        origin = self.at(index).origin
        options = self.stops if direction > 0 else reversed(self.stops)
        for item in options:
            if ((item.index - index) * direction > 0 and item.origin != origin
                    and (visible is None or item.index in visible)):
                return item.index
        return None

    def occurrence(self, index: int) -> tuple[int, int]:
        address = self.at(index).address
        matching = [s.index for s in self.stops if s.address == address]
        return matching.index(index) + 1, len(matching)

    def results(self, query: str = "", mode: str = "all") -> tuple[int, ...]:
        """Retain actual browser offsets across hidden entries and filtered-out results."""
        if mode not in MODES or not isinstance(query, str) or len(query) > 180:
            raise ValueError("Use a shorter search or choose a listed filter.")
        words = tuple(_fold(query).split())
        origin = self.at(self.current).origin
        counts = Counter(s.address for s in self.stops)
        origins = {s.index: s.origin for s in self.stops}
        rows = []
        for s in self.stops:
            i = s.index
            toward = i + (1 if i < self.current else -1)
            if ((mode == "back" and i >= self.current) or (mode == "forward" and i <= self.current)
                    or (mode == "same" and origins[i] != origin) or (mode == "away" and origins[i] == origin)
                    or (mode == "repeats" and counts[s.address] <= 1)
                    or (mode == "edges" and
                        (i == self.current or toward not in origins or origins[i] == origins[toward]))):
                continue
            if not words or s.matches(words):
                rows.append(i)
        return tuple(rows)

    def choose(self, rows: tuple[int, ...], previous: int | None = None) -> int | None:
        if previous in rows:
            return previous
        return min(rows, key=lambda i: (abs(i - self.current), i), default=None)


def direction(index: int, current: int) -> str:
    if index == current:
        return "Here"
    return f"Back {current - index}" if index < current else f"Forward {index - current}"
