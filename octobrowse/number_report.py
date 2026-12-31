"""A deterministic, inert Number Trails document. Never load imported HTML to check it."""

from __future__ import annotations

import os
from dataclasses import dataclass
from html import escape
from pathlib import Path

from .number_series import Row, Series

MAX_REPORT_BYTES = 8 * 1024 * 1024


def validate_path(path: Path, *, existing: bool) -> None:
    if os.name == "nt":
        if path.drive.startswith("\\\\") or ":" in str(path)[len(path.drive):]:
            raise ValueError("Choose a local file.")
        if os.path.isreserved(path) if hasattr(os.path, "isreserved") else path.is_reserved():
            raise ValueError("Choose an ordinary file.")
    if (path.suffix.lower() not in (".html", ".htm") or path.is_symlink()
            or path.resolve() != path.absolute() or ((existing or path.exists()) and not path.is_file())):
        raise ValueError("Choose an ordinary local HTML file.")


def _chart(series: Series) -> str:
    plot = series.plot()
    if not plot:
        return "<p>No single, recognized values to plot.</p>"
    text = f"{plot.low.kind} · {plot.low.display()} to {plot.high.display()}"
    lines = [f'<p><strong>{escape(text)}</strong></p>',
             '<svg viewBox="0 0 960 155" role="img" aria-label="Readings in table order. '
             'The table provides exact values.">']
    for top in (12, 70, 128):
        lines.append(f'<path d="M14 {top} H946" stroke="#d2dedb"/>')
    if plot.limit is not None:
        top = 12 + plot.limit * 116 // 1000
        lines.append(f'<path d="M14 {top} H946" stroke="#994115" stroke-width="2" stroke-dasharray="6 5"/>')
    prior = None
    points = []
    for i, value in enumerate(plot.values):
        x = 480 if len(plot.values) == 1 else 14 + i * 932 // (len(plot.values) - 1)
        if value is None:
            prior = None
            points.append(f'<path d="M{x - 2} 143 h4" stroke="#64748b" stroke-width="3"/>')
            continue
        y = 12 + value * 116 // 1000
        if prior and not series.latest:
            lines.append(f'<path d="M{prior} L{x} {y}" stroke="#067965" stroke-width="3"/>')
        prior = f"{x} {y}"
        radius = 5 if len(series.rows) <= 64 else 2
        points.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="#056658"/>')
    lines.extend(points)
    lines.append('</svg><p class="key">Dots follow table order. A dash marks a gap in this unit family.</p>')
    return "".join(lines)


@dataclass(frozen=True, slots=True)
class Report:
    series: Series
    identify: bool = False
    example: bool = False

    def summary(self) -> tuple[str, ...]:
        lines = [
            "Fictional ferry example" if self.example else "Saved Pages",
            self.series.label,
            ("Latest edition per source. Changes compare each source with its own preceding edition."
             if self.series.latest else
             "One source in saved order. Changes compare adjacent saved editions only."),
            "Repeated, missing or unrecognized fields have no automatic value. Clock differences assume one day.",
        ]
        if self.series.limit:
            lines.append("Upper limit · " + self.series.limit.display())
            if not self.series.latest:
                count = len(self.series.crossings())
                noun = "crossing" if count == 1 else "crossings"
                lines.append(f"{count} {noun} between adjacent clear readings.")
        lines.append("Includes exact fields where available, offsets, titles, addresses and text hashes."
                     if self.identify else "Source details and original passages omitted.")
        return tuple(lines)

    def headings(self) -> tuple[str, ...]:
        result = ("Edition", "Saved (UTC)", "Observed", "Standard value", "Since previous")
        if self.series.limit:
            result += ("Limit",)
        if self.identify:
            result += ("Source and evidence",)
        return result

    def cells(self, row: Row) -> tuple[str, ...]:
        reading = row.reading
        edition = reading.edition
        value = reading.value
        cells = (self.series.heading(row), edition.stamp, reading.display, value.display() if value else "—",
                 row.compared.description)
        if self.series.limit:
            cells += (row.limit_status(self.series.limit),)
        if self.identify:
            info = [edition.title, edition.url]
            if field := reading.single:
                if field.literal:
                    info.append(field.literal)
                info.append(f"Unicode [{field.start}, {field.end})")
            info.append(f"SHA-256 {edition.text_sha256}")
            cells += ("\n".join(info),)
        return cells

    def text(self) -> str:
        rows = ["\n".join(self.summary()), "   ·   ".join(self.headings())]
        rows.extend("   ·   ".join(self.cells(row)) for row in self.series.rows)
        return "\n\n".join(rows)

    def html(self) -> str:
        intro, title, *lines = self.summary()
        parts = [_HEADER, f"<small>OCTOBROWSE &nbsp; / &nbsp; {escape(intro)}</small>", f"<h1>{escape(title)}</h1>"]
        parts.extend(f"<p>{escape(line)}</p>" for line in lines)
        parts += [_chart(self.series), '<div class="sheet" tabindex="0"><table><thead><tr>']
        parts.extend(f'<th scope="col">{escape(cell)}</th>' for cell in self.headings())
        parts.append("</tr></thead><tbody>")
        for row in self.series.rows:
            first, *cells = self.cells(row)
            parts.append(f'<tr><th scope="row">{escape(first)}</th>')
            parts.extend(f"<td>{escape(cell)}</td>" for cell in cells)
            parts.append("</tr>")
        parts.append("</tbody></table></div></main></body></html>")
        document = "".join(parts)
        if len(document.encode("utf-8")) > MAX_REPORT_BYTES:
            raise ValueError("The report is too large. Reduce the scope or omit source details.")
        return document

    def matches(self, path: Path) -> bool:
        """Check the selected disclosure level by regeneration. No parsing, network or scripts."""
        validate_path(path, existing=True)
        expected = self.html().encode("utf-8")
        if path.stat().st_size != len(expected):
            return False
        with path.open("rb") as stream:
            return stream.read(len(expected) + 1) == expected


_HEADER = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Number Trails · OctoBrowse</title><style>
body{background:#f2f5f3;color:#19313a;margin:0;font:16px/1.5 system-ui,sans-serif}
main{max-width:78rem;margin:auto;padding:clamp(1rem,4vw,4rem)}
small{letter-spacing:.13rem;color:#08634f;font-weight:700}h1{font-size:clamp(1.8rem,4vw,3rem);margin:.5rem 0}
h1,p,td,th{overflow-wrap:anywhere;unicode-bidi:plaintext}p{margin:.32rem 0}
svg{margin-top:.5rem;display:block;background:#fff;width:100%;border:1px solid #d2dedb;border-radius:.6rem}
.key{font-size:.9rem;color:#48605c}.sheet{margin-top:1.7rem;border-radius:.7rem;overflow:auto}
table{width:100%;background:white;border-collapse:collapse;text-align:left;font-variant-numeric:tabular-nums}
th,td{vertical-align:top;white-space:pre-wrap;padding:.75rem;border-bottom:1px solid #dce6e3;min-width:5.4rem}
thead{background:#d6ebe5;color:#18493d}tbody tr:nth-child(even){background:#f8fbfa}
@media print{body{background:white}main{padding:0}svg{max-height:3cm}.sheet{overflow:visible}
td,th{padding:.17rem;min-width:0;font-size:8pt}tr{break-inside:avoid}thead{display:table-header-group}}
</style></head><body><main>"""
