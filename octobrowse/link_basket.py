"""Temporary, ordered HTTP(S) reading lists. This module has no browser or file access."""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from urllib.parse import unquote, urlsplit

from .research import MAX_NOTE_URL_CHARS
from .saved_pages import MAX_COPIES, source_key
from .urls import INTERNAL_HTTPS_HOST
from .workspace_plan import address_key
from .workspaces import MAX_WORKSPACE_TABS, make_workspace

MAX_INPUT = 256 * 1024
MAX_LINES = 500
MAX_LINKS = MAX_COPIES
MAX_UNDO = 16
KINDS = ("Pasted", "Open tabs", "Workspace", "Saved Pages", "Ferry example")


def _controls(value: str) -> bool:
    return any(unicodedata.category(c)[0] == "C" or c in "\u2028\u2029" for c in value)


def eligible(value: str) -> bool:
    """Conservative input grammar. The UI also validates Qt's interpretation before any action."""
    if (not isinstance(value, str) or not value or len(value) > MAX_NOTE_URL_CHARS
            or address_key(value) is None or any(c in value for c in '<>"`')):
        return False
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        decoded = unquote(value, errors="strict")
        if _controls(decoded) or "\\" in decoded or "%" in host or parsed.port == 0:
            return False
        if any(step in (".", "..") for step in unquote(parsed.path).split("/")):
            return False
        if ":" in host:
            return bool(ipaddress.IPv6Address(host)) and re.fullmatch(
                r"\[[0-9a-fA-F.:]+\](?::[0-9]+)?", parsed.netloc
            ) is not None
        ascii_host = host.encode("idna").decode("ascii").lower().removesuffix(".")
        if ascii_host == INTERNAL_HTTPS_HOST or len(ascii_host) > 253:
            return False
        # Avoid alternative numeric host spellings that browsers interpret as IPv4.
        labels = ascii_host.split(".")
        if re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]+)", labels[-1]):
            return str(ipaddress.IPv4Address(host)) == host
        return all(re.fullmatch("[a-z0-9-]+", part) and not part.startswith("-") and not part.endswith("-")
                   for part in labels)
    except (UnicodeError, ValueError):
        return False


def pasted(text: str, *, markdown: bool = False) -> tuple[str, ...]:
    """Never extract hidden URLs from arbitrary HTML, prose, or Markdown link text."""
    if not isinstance(text, str) or len(text) > MAX_INPUT:
        raise ValueError(f"Use at most {MAX_INPUT:,} characters per paste.")
    lines = text.replace("\r\n", "\n").split("\n")
    if len(lines) > MAX_LINES + 5:
        raise ValueError(f"Use at most {MAX_LINES} lines at a time.")
    if markdown:
        # Accept exactly the shape exported by workspace_to_markdown. Labels have no authority.
        count = re.fullmatch(r"Saved tabs: ([1-9][0-9]?)", lines[2]) if len(lines) >= 5 else None
        if not count or not lines[0].startswith("# ") or lines[1] or lines[3]:
            raise ValueError("Choose OctoBrowse workspace Markdown or paste plain addresses.")
        rows = lines[4:]
        if rows and not rows[-1]:
            rows.pop()
        if len(rows) != int(count[1]) or len(rows) > MAX_WORKSPACE_TABS:
            raise ValueError("The workspace Markdown tab count does not match.")
        result = []
        for line in rows:
            label, _, address = line.rpartition("](<")
            if not label.startswith("- [") or not address.endswith(">)") or "](<" in label:
                raise ValueError("Use a workspace Markdown list containing only ordinary web addresses.")
            result.append(address[:-2].replace("&amp;", "&"))
        return tuple(result)
    return tuple(line.strip(" \t") for line in lines if line.strip(" \t"))


@dataclass(frozen=True, slots=True)
class Destination:
    """Parsed once per link. Sharing with undo records avoids any process-wide URL cache."""

    address: str
    navigation: tuple = field(init=False)
    source: str = field(init=False)

    def __post_init__(self) -> None:
        navigation = address_key(self.address)
        if navigation is None:
            raise ValueError("Use an ordinary web address.")
        object.__setattr__(self, "navigation", navigation)
        object.__setattr__(self, "source", source_key(self.address))


@dataclass(frozen=True, slots=True)
class Entry:
    target: Destination
    origins: tuple[str, ...]
    count: int = 1
    checked: bool = True

    @property
    def address(self) -> str:
        return self.target.address

    @property
    def host(self) -> str:
        return urlsplit(self.address).hostname or ""

    @property
    def source(self) -> str:
        return self.target.source


@dataclass(frozen=True, slots=True)
class Receipt:
    added: int
    duplicates: int
    rejected: tuple[int, ...]

    def describe(self) -> str:
        noun = "duplicate" if self.duplicates == 1 else "duplicates"
        message = f"{self.added} added   ·   {self.duplicates} {noun} grouped   ·   {len(self.rejected)} skipped"
        if self.rejected:
            items = ", ".join(str(i) for i in self.rejected[:8])
            message += f" (entries {items}{'…' if len(self.rejected) > 8 else ''})"
        return message


@dataclass(frozen=True, slots=True)
class Basket:
    links: tuple[Entry, ...] = ()

    def collect(self, addresses: Iterable[str], origin: str,
                normalize: Callable[[str], str] = str, *,
                check: Callable[[], None] | None = None) -> tuple[Basket, Receipt]:
        """Group only exact navigation matches. Capacity errors leave the previous list intact."""
        if origin not in KINDS:
            raise ValueError("Choose an input type.")
        links = {row.target.navigation: row for row in self.links}
        skipped = []
        duplicates = 0
        for i, candidate in enumerate(addresses, 1):
            if check:
                check()
            if i > MAX_LINES:
                raise ValueError(f"Use at most {MAX_LINES} addresses per batch.")
            address = normalize(candidate) if eligible(candidate) else ""
            if not address or (address != candidate and not eligible(address)):
                skipped.append(i)
                continue
            target = Destination(address)
            key = target.navigation
            if key in links:
                old = links[key]
                origins = old.origins if origin in old.origins else (*old.origins, origin)
                links[key] = replace(old, count=old.count + 1, origins=origins)
                duplicates += 1
            elif len(links) >= MAX_LINKS:
                raise ValueError(f"Keep at most {MAX_LINKS} distinct links. This batch was left out.")
            else:
                links[key] = Entry(target, (origin,))
        receipt = Receipt(len(links) - len(self.links), duplicates, tuple(skipped))
        return Basket(tuple(links.values())), receipt

    @property
    def checked(self) -> tuple[Entry, ...]:
        return tuple(row for row in self.links if row.checked)

    @property
    def urls(self) -> tuple[str, ...]:
        return tuple(row.address for row in self.links if row.checked)

    def select(self, indices: Iterable[int]) -> Basket:
        chosen = set(indices)
        if any(type(i) is not int or not 0 <= i < len(self.links) for i in chosen):
            raise ValueError("Review the current list again.")
        return Basket(tuple(row if row.checked == (i in chosen) else replace(row, checked=i in chosen)
                            for i, row in enumerate(self.links)))

    def remove(self) -> Basket:
        return Basket(tuple(row for row in self.links if not row.checked))

    def move(self, index: int, offset: int) -> Basket:
        target = index + offset
        if offset not in (-1, 1) or not 0 <= target < len(self.links) or not 0 <= index < len(self.links):
            raise ValueError("Choose a valid position.")
        links = list(self.links)
        links.insert(target, links.pop(index))
        return Basket(tuple(links))

    def workspace(self, name: str, *, now: float | None = None) -> dict:
        clean = " ".join(name.split())
        if not clean or len(clean) > 80 or _controls(name):
            raise ValueError("Enter a workspace name of 1 to 80 characters.")
        links = self.checked
        if not 1 <= len(links) <= MAX_WORKSPACE_TABS:
            raise ValueError(f"Check between 1 and {MAX_WORKSPACE_TABS} addresses for a workspace.")
        if (any(not eligible(row.address) for row in links)
                or len({address_key(e.address) for e in links}) != len(links)):
            raise ValueError("Review the addresses again.")
        tabs = [{"url": row.address, "title": row.host} for row in links]
        return make_workspace(clean, tabs, now=now)


class Edits:
    """Bounded undo and redo for the current dialog. Nothing is persisted."""

    def __init__(self) -> None:
        self.current = Basket()
        self._undo: list[Basket] = []
        self._redo: list[Basket] = []

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def update(self, basket: Basket) -> None:
        if self.current != basket:
            self._undo = [*self._undo, self.current][-MAX_UNDO:]
            self._redo.clear()
            self.current = basket

    def undo(self) -> None:
        if self._undo:
            self._redo.append(self.current)
            self.current = self._undo.pop()

    def redo(self) -> None:
        if self._redo:
            self._undo.append(self.current)
            self.current = self._redo.pop()
