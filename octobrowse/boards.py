"""Ordered local collections of research-note references, independent of Qt."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from .research import MAX_NOTE_ID_CHARS, MAX_RESEARCH_NOTES
from .saved_pages import source_key

MAX_BOARDS = 32
MAX_NAME = 72
ROLES = ("Evidence", "Question", "Idea", "Follow-up")
DEFAULT_NAME = "My research"
Note = Mapping[str, Any]


def web_key(url: str) -> str:
    """Return a shared, credential-free HTTP(S) key, or no usable source."""
    try:
        return source_key(url)
    except ValueError:
        return ""


def _name(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    clean = " ".join(raw.split())
    if any(unicodedata.category(c) in {"Cc", "Cs"} for c in clean):
        return ""
    return unicodedata.normalize("NFC", clean)[:MAX_NAME].rstrip()


@dataclass(frozen=True, slots=True)
class Card:
    note_id: str
    role: str = ROLES[0]


@dataclass(frozen=True, slots=True)
class Board:
    name: str = DEFAULT_NAME
    cards: tuple[Card, ...] = ()

    def add(self, identifiers: Iterable[str], role: str = ROLES[0]) -> Board:
        if role not in ROLES:
            raise ValueError("Choose a known card type.")
        cards = list(self.cards)
        known = {card.note_id for card in cards}
        for identifier in identifiers:
            if not identifier or len(identifier) > MAX_NOTE_ID_CHARS or identifier in known:
                continue
            if len(cards) >= MAX_RESEARCH_NOTES:
                raise ValueError("This board is full.")
            cards.append(Card(identifier, role))
            known.add(identifier)
        return replace(self, cards=tuple(cards))

    def remove(self, identifier: str) -> Board:
        return replace(self, cards=tuple(card for card in self.cards if card.note_id != identifier))

    def classify(self, identifier: str, role: str) -> Board:
        if role not in ROLES:
            raise ValueError("Choose a known card type.")
        return replace(self, cards=tuple(
            Card(identifier, role) if card.note_id == identifier else card for card in self.cards
        ))

    def reorder(self, identifiers: Iterable[str]) -> Board:
        order = list(identifiers)
        known = {card.note_id: card for card in self.cards}
        if len(order) != len(known) or set(order) != known.keys():
            raise ValueError("Show every card before changing the order.")
        return replace(self, cards=tuple(known[identifier] for identifier in order))

    def entries(self, notes: Iterable[Note]) -> list[tuple[Card, Note]]:
        lookup = {note["id"]: note for note in notes}
        return [(card, lookup[card.note_id]) for card in self.cards if card.note_id in lookup]


@dataclass(frozen=True, slots=True)
class ResearchBoards:
    """The active board and its peers. All operations return a new state."""

    boards: tuple[Board, ...] = (Board(),)
    selected: int = 0

    @property
    def current(self) -> Board:
        return self.boards[self.selected]

    def select(self, index: int) -> ResearchBoards:
        if not 0 <= index < len(self.boards):
            raise ValueError("Select an existing board.")
        return replace(self, selected=index)

    def _checked_name(self, name: str, *, rename: bool = False) -> str:
        clean = _name(name)
        if not clean or len(" ".join(name.split())) > MAX_NAME:
            raise ValueError(f"Enter a board name of 1 to {MAX_NAME} characters.")
        for index, board in enumerate(self.boards):
            if (not rename or index != self.selected) and clean.casefold() == board.name.casefold():
                raise ValueError("There is already a board with this name.")
        return clean

    def create(self, name: str) -> ResearchBoards:
        if len(self.boards) >= MAX_BOARDS:
            raise ValueError(f"You can keep up to {MAX_BOARDS} boards.")
        return ResearchBoards((*self.boards, Board(self._checked_name(name))), len(self.boards))

    def rename(self, name: str) -> ResearchBoards:
        return self.update(replace(self.current, name=self._checked_name(name, rename=True)))

    def delete(self) -> ResearchBoards:
        rest = self.boards[:self.selected] + self.boards[self.selected + 1:]
        return ResearchBoards(rest, min(self.selected, len(rest) - 1)) if rest else ResearchBoards()

    def update(self, board: Board) -> ResearchBoards:
        return replace(self, boards=(*self.boards[:self.selected], board, *self.boards[self.selected + 1:]))

    def retain(self, notes: Iterable[Note]) -> ResearchBoards:
        known = {note["id"] for note in notes}
        return replace(self, boards=tuple(
            replace(b, cards=tuple(card for card in b.cards if card.note_id in known)) for b in self.boards
        ))

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1, "selected": self.selected,
            "boards": [
                {"name": b.name, "cards": [{"id": c.note_id, "role": c.role} for c in b.cards]} for b in self.boards
            ],
        }

    @classmethod
    def load(cls, data: Any, notes: Iterable[Note]) -> ResearchBoards:
        """Bound and de-duplicate untrusted settings. Never reconstruct a missing note."""
        if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
            return cls()
        values = data.get("boards")
        if not isinstance(values, list):
            return cls()
        known = {note["id"] for note in notes}
        boards: list[Board] = []
        names: set[str] = set()
        selected = 0
        for index, raw in enumerate(values[:MAX_BOARDS]):
            if not isinstance(raw, dict):
                continue
            name = _name(raw.get("name"))
            if not name or name.casefold() in names:
                continue
            names.add(name.casefold())
            seen: set[str] = set()
            cards: list[Card] = []
            values_for_board = raw.get("cards")
            if isinstance(values_for_board, list):
                for value in values_for_board[:MAX_RESEARCH_NOTES]:
                    if not isinstance(value, dict):
                        continue
                    identifier = value.get("id")
                    if not isinstance(identifier, str) or identifier in seen or identifier not in known:
                        continue
                    seen.add(identifier)
                    role = value.get("role")
                    cards.append(Card(identifier, role if role in ROLES else ROLES[0]))
            if type(data.get("selected")) is int and data["selected"] == index:
                selected = len(boards)
            boards.append(Board(name, tuple(cards)))
        return cls(tuple(boards), selected) if boards else cls()
