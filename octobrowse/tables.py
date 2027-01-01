"""Bounded table snapshots. A display slot always has one original cell, even across spans."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .cortex.sources import check_plain, digest

MAX_ROWS = 512
MAX_COLUMNS = 32
MAX_SLOTS = 8192
MAX_CELL = 512
MAX_TOTAL = 120_000
MAX_HEAD = 5
MAX_CAPTION = 160
MAX_TABLES = 12
MAX_PACK = 1_500_000
SPACE = re.compile(r"\s+")
SENSITIVE = re.compile(
    r"\b(?:passw(?:or)?d|passcode|api[- _]?key|private[- _]?key|access[- _]?token|"
    r"session[- _]?(?:id|token)|credit[- _]?card|card[- _]?number|one[- ]time (?:code|password)|"
    r"account number|security code|recovery phrase|social security number|cvv|cvc)\b", re.I
)
Owner = tuple[int, int]


def literal(value: str, limit: int = MAX_CELL) -> str:
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise ValueError("A table field is missing or too long.")
    result = SPACE.sub(" ", value).strip()
    if result:
        check_plain(result, limit)
        if SENSITIVE.search(result):
            raise ValueError("A sensitive label was detected. Choose a public table.")
    return result


@dataclass(frozen=True, slots=True)
class Cell:
    text: str = field(repr=False)
    down: int = 1
    across: int = 1

    def __post_init__(self):
        if (type(self.down) is not int or not 1 <= self.down <= MAX_ROWS
                or type(self.across) is not int or not 1 <= self.across <= MAX_COLUMNS):
            raise ValueError("A table span is out of range.")
        object.__setattr__(self, "text", literal(self.text))


@dataclass(frozen=True, slots=True)
class Table:
    """Original rows and zero-based physical addresses, separate from the rectangular view.

    Physical addresses count header rows. Public data row parameters start at the first
    body row. No cell is clipped or invented to complete a malformed grid.
    """

    caption: str = field(repr=False)
    headers: int
    cells: tuple[tuple[Cell, ...], ...] = field(repr=False)
    owners: tuple[tuple[Owner, ...], ...] = field(init=False, repr=False)
    rows: tuple[tuple[str, ...], ...] = field(init=False, repr=False)
    headings: tuple[str, ...] = field(init=False, repr=False)
    fingerprint: str = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "caption", literal(self.caption, MAX_CAPTION))
        if (type(self.headers) is not int or not 0 <= self.headers <= MAX_HEAD or not isinstance(self.cells, tuple)
                or not self.headers < len(self.cells) <= MAX_ROWS):
            raise ValueError("Use a table with at least one data row and at most 512 rows including headers.")
        grid: list[dict[int, Owner]] = [{} for _ in self.cells]
        count = total = 0
        for r, source in enumerate(self.cells):
            if not isinstance(source, tuple) or len(source) > MAX_COLUMNS:
                raise ValueError("Expected up to 32 cells in a row.")
            x = 0
            for j, cell in enumerate(source):
                if type(cell) is not Cell:
                    raise ValueError("Invalid table cell.")
                count += cell.across * cell.down
                while x in grid[r]:
                    x += 1
                if count > MAX_SLOTS or x + cell.across > MAX_COLUMNS or r + cell.down > len(grid):
                    raise ValueError("The table exceeds the size limits or has a broken span.")
                if r < self.headers < r + cell.down:
                    raise ValueError("A cell spans both headings and data.")
                total += len(cell.text) * cell.across * cell.down
                if total > MAX_TOTAL:
                    raise ValueError("The expanded table has too much text.")
                for y in range(r, r + cell.down):
                    for col in range(x, x + cell.across):
                        if col in grid[y]:
                            raise ValueError("The table contains overlapping cells.")
                        grid[y][col] = (r, j)
                x += cell.across
        width = len(grid[0])
        if not width or any(row.keys() != set(range(width)) for row in grid):
            raise ValueError("The rows have unequal widths or missing cells.")
        owners = tuple(tuple(row[c] for c in range(width)) for row in grid)
        object.__setattr__(self, "owners", owners)
        rows = tuple(tuple(self.cells[i][j].text for i, j in line) for line in owners[self.headers:])
        object.__setattr__(self, "rows", rows)
        names = tuple(" / ".join(self.path(col)) or f"Column {col + 1}" for col in range(width))
        object.__setattr__(self, "headings", names)
        object.__setattr__(self, "fingerprint", digest("octotable-1", self.payload()))

    @property
    def width(self) -> int:
        return len(self.headings)

    def path(self, column: int) -> tuple[str, ...]:
        coordinates = dict.fromkeys(line[column] for line in self.owners[:self.headers])
        return tuple(s for i, j in coordinates if (s := self.cells[i][j].text))

    def position(self, row: int, column: int) -> Owner:
        if not 0 <= row < len(self.rows) or not 0 <= column < self.width:
            raise ValueError("Select a cell in this table.")
        return self.owners[self.headers + row][column]

    def cell(self, row: int, column: int) -> Cell:
        r, c = self.position(row, column)
        return self.cells[r][c]

    def address(self, row: int, column: int) -> str:
        r, c = self.position(row, column)
        return f"row {r + 1}, cell {c + 1}"

    def payload(self) -> dict:
        return {
            "caption": self.caption, "headers": self.headers,
            "cells": [[[c.text, c.down, c.across] for c in row] for row in self.cells],
        }

    @classmethod
    def decode(cls, data: object) -> Table:
        if (not isinstance(data, dict) or data.keys() != {"caption", "headers", "cells"}
                or not isinstance(data["cells"], list) or not 1 <= len(data["cells"]) <= MAX_ROWS):
            raise ValueError("Invalid table layout.")
        rows = []
        for row in data["cells"]:
            if not isinstance(row, list) or len(row) > MAX_COLUMNS:
                raise ValueError("Expected rows of up to 32 cells.")
            cells = []
            for cell in row:
                if not isinstance(cell, list) or len(cell) != 3:
                    raise ValueError("Invalid cell layout.")
                cells.append(Cell(*cell))
            rows.append(tuple(cells))
        return cls(data["caption"], data["headers"], tuple(rows))

    @classmethod
    def flat(cls, rows: list | tuple, headers: int = 1, caption: str = "") -> Table:
        if not isinstance(rows, (tuple, list)) or len(rows) > MAX_ROWS:
            raise ValueError("Choose up to 512 rows.")
        entries = []
        for row in rows:
            if not isinstance(row, (tuple, list)) or not 1 <= len(row) <= MAX_COLUMNS:
                raise ValueError("Choose between 1 and 32 columns.")
            entries.append(tuple(Cell(text) for text in row))
        return cls(caption, headers, tuple(entries))
