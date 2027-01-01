"""Explicit local table exchange. No URLs, filenames, page markup or browsing identifiers are stored."""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path

from .tables import MAX_COLUMNS, MAX_PACK, MAX_ROWS, MAX_SLOTS, MAX_TOTAL, Table

EXTENSION = ".octotable"


def validate(path: Path, *, existing: bool) -> None:
    if os.name == "nt":
        if path.drive.startswith("\\\\") or ":" in str(path)[len(path.drive):]:
            raise ValueError("Choose a local table file.")
        if os.path.isreserved(path) if hasattr(os.path, "isreserved") else path.is_reserved():
            raise ValueError("Choose an ordinary file.")
    allowed = (EXTENSION, ".csv", ".tsv") if existing else (EXTENSION,)
    if (path.suffix.lower() not in allowed or path.is_symlink() or path.resolve() != path.absolute()
            or ((existing or path.exists()) and not path.is_file())):
        raise ValueError("Choose an ordinary local table file with a supported extension.")


def pack(table: Table) -> str:
    content = {"format": "OctoBrowse Table 1", "sha256": table.fingerprint, "table": table.payload()}
    text = json.dumps(content, ensure_ascii=False, separators=(",", ":")) + "\n"
    if len(text.encode()) > MAX_PACK:
        raise ValueError("This snapshot exceeds the table file limit.")
    return text


def unpack(data: bytes) -> Table:
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_PACK:
        raise ValueError("Choose a table file of at most 1.5 MB.")
    try:
        obj = json.loads(data.decode("utf-8"))
        if not isinstance(obj, dict) or obj.get("format") != "OctoBrowse Table 1":
            raise ValueError
        table = Table.decode(obj.get("table"))
        if pack(table).encode() != data:
            raise ValueError
        return table
    except (ValueError, RecursionError, OverflowError) as exc:
        raise ValueError("The table file changed, is invalid or uses an unsupported version.") from exc


def delimited(data: bytes, separator: str, *, header: bool = True) -> Table:
    if (not isinstance(data, bytes) or not 0 < len(data) <= MAX_PACK or separator not in (",", "\t")
            or type(header) is not bool):
        raise ValueError("Choose a CSV or TSV file of at most 1.5 MB.")
    rows = []
    total = 0
    try:
        text = data.decode("utf-8-sig")
        # No record can contain more separators than this, even counting quoted ones.
        if text.count(separator) > MAX_TOTAL + MAX_SLOTS:
            raise ValueError("Too many fields in this table.")
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=separator, strict=True):
            if not row:
                continue
            total += sum(map(len, row))
            if (len(rows) >= MAX_ROWS or len(row) > MAX_COLUMNS or len(row) * (len(rows) + 1) > MAX_SLOTS
                    or total > MAX_TOTAL):
                raise ValueError("The file exceeds the table size limits.")
            rows.append(row)
    except (csv.Error, UnicodeError) as exc:
        raise ValueError("Choose UTF-8 text with standard CSV or TSV quoting.") from exc
    return Table.flat(rows, headers=int(header))


def read(path: Path, *, header: bool = True) -> Table:
    validate(path, existing=True)
    if path.stat().st_size > MAX_PACK:
        raise ValueError("Choose a file of at most 1.5 MB.")
    with path.open("rb") as stream:
        data = stream.read(MAX_PACK + 1)
    suffix = path.suffix.lower()
    if suffix == EXTENSION:
        return unpack(data)
    return delimited(data, "," if suffix == ".csv" else "\t", header=header)
