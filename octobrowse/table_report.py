"""Render the current Table Lens result. A counts-only report has no field names or values."""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from .number_report import MAX_REPORT_BYTES, validate_path
from .tables import Table

INTRO = "Local snapshot · Check the original cells before drawing conclusions."


@dataclass(frozen=True, slots=True)
class Report:
    title: str
    counts: tuple[tuple[str, int], ...]
    tables: tuple[Table, ...] = field(repr=False)
    notes: tuple[str, ...] = field(repr=False)
    headers: tuple[str, ...] = field(repr=False)
    rows: tuple[tuple[str, ...], ...] = field(repr=False)

    def preview(self, details: bool) -> tuple[tuple[str, ...], tuple[str, ...], tuple[tuple[str, ...], ...]]:
        if type(details) is not bool or any(type(value) is not int or value < 0 for _, value in self.counts):
            raise ValueError("Invalid report options.")
        if not details:
            return ((INTRO, "Counts only. Table data, labels and fingerprints omitted."), ("Measure", "Count"),
                    tuple((name, str(count)) for name, count in self.counts))
        legend = tuple(f"Table {i + 1}  ·  {table.caption or 'Untitled'}  ·  SHA-256 {table.fingerprint}"
                       for i, table in enumerate(self.tables))
        return (INTRO, *legend, *self.notes), self.headers, self.rows

    def render(self, details: bool = False) -> str:
        notes, columns, rows = self.preview(details)
        output = [f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Table Lens · {escape(self.title)}</title><style>
body{{margin:auto;max-width:74em;padding:4%;font:16px/1.5 system-ui,sans-serif;color:#18353d;background:#fbfaf6}}
h1{{font:700 2.2rem Georgia,serif;margin:.3em 0}} strong{{letter-spacing:.09em;color:#12675d}}
div{{overflow:auto}}table{{border-collapse:collapse;width:100%;background:white;font-variant-numeric:tabular-nums}}
th,td{{text-align:start;border:1px solid #ccd8d9;padding:.5em .8em;min-width:5em;vertical-align:top}}
th{{background:#153e47;color:white}}tr:nth-child(even){{background:#eef5f4}}
p,td,th{{overflow-wrap:anywhere;unicode-bidi:plaintext}}p{{margin:.55em 0}}div{{margin:1.5em 0}}
@page{{size:landscape;margin:1cm}}@media print{{body{{padding:0;font-size:9pt}}div{{overflow:visible}}
th,td{{min-width:0;color:black;background:white;padding:.2em}}tr{{break-inside:avoid}}table{{table-layout:fixed}}}}
</style></head><body><strong>OCTOBROWSE &nbsp; / &nbsp; TABLE LENS</strong>
<h1>{escape(self.title)}</h1>"""]
        output.extend(f"<p>{escape(note)}</p>" for note in notes)
        output.append('<div tabindex="0" role="region" aria-label="Results"><table><thead><tr>')
        output.extend(f'<th scope="col">{escape(c)}</th>' for c in columns)
        output.append("</tr></thead><tbody>")
        size = sum(len(x.encode()) for x in output)
        for row in rows:
            if len(row) != len(columns):
                raise ValueError("Inconsistent report rows.")
            cells = "".join(f"<td>{escape(c)}</td>" for c in row)
            size += len(cells.encode()) + 9
            if size + 128 > MAX_REPORT_BYTES:
                raise ValueError("This report is too large. Narrow the results or save counts only.")
            output.append(f"<tr>{cells}</tr>")
        output.append("</tbody></table></div></body></html>\n")
        document = "".join(output)
        if len(document.encode()) > MAX_REPORT_BYTES:
            raise ValueError("This report is too large. Narrow the results or save counts only.")
        return document

    def matches(self, path: Path, details: bool = False) -> bool:
        """Compare bytes only. Never load an imported HTML page."""
        validate_path(path, existing=True)
        expected = self.render(details).encode()
        if path.stat().st_size != len(expected):
            return False
        with path.open("rb") as stream:
            return stream.read(len(expected) + 1) == expected
