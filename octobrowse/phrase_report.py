"""Portable text and script-free HTML for a single phrase history."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from .phrase_match import Phrases, Span
from .phrase_timeline import Edition, History
from .saved_pages import SavedPage


def citation(version: Edition, page: SavedPage, span: Span) -> str:
    text = version.verify(page).page.text
    if not 0 <= span.start < span.end <= len(text):
        raise ValueError("The passage falls outside the saved text.")
    return (
        f"{text[span.start:span.end]}\n\n{version.title}\n{version.url}\n"
        f"Saved copy #{version.copy_id} · {version.stamp}\n"
        f"Unicode characters [{span.start}, {span.end}) · SHA-256 of saved text\n{version.text_sha256}"
    )


@dataclass(frozen=True, slots=True)
class Report:
    """One set of fields drives both the explicit preview and the document."""

    description: tuple[str, ...]
    headings: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]

    @classmethod
    def create(cls, history: History, query: Phrases, *, identify: bool, example: bool = False) -> Report:
        lines = ["Fictional tram example" if example else "One source in Saved Pages"]
        if identify:
            lines.append(history.latest.url)
        lines.append(f"A   {query.first}")
        if query.second:
            lines.append(f"B   {query.second}")
        lines.append(("Match case" if query.match_case else "Ignore case") + " · " +
                     ("Flexible spacing" if query.flexible_space else "Exact spacing"))
        lines.append("Non-overlapping occurrences in saved text, in version order. Zero means no match in this copy.")
        headings = ("Version", "Saved", "A") + (("B",) if query.second else ()) + ("Compared with previous",)
        if identify:
            headings += ("Copy", "Title", "Source address", "Text SHA-256")
        rows = []
        for i, version in enumerate(history.editions):
            a, b = version.counts
            row = (f"v{i + 1}", version.stamp, str(a)) + ((str(b),) if query.second else ()) + (history.describe(i),)
            if identify:
                row += (f"#{version.copy_id}", version.title, version.url, version.text_sha256)
            rows.append(row)
        return cls(tuple(lines), headings, tuple(rows))

    def text(self) -> str:
        return "\n".join(("Phrase Timeline", *self.description, "", "   /   ".join(self.headings),
                          *("   /   ".join(row) for row in self.rows)))

    def html(self) -> str:
        lines = [_HEADER, "<h1>Phrase Timeline</h1>"]
        lines.extend(f"<p>{escape(line)}</p>" for line in self.description)
        lines.append('<div class="paper"><table><thead><tr>')
        lines.extend(f'<th scope="col">{escape(name)}</th>' for name in self.headings)
        lines.append("</tr></thead><tbody>")
        for row in self.rows:
            lines.append(f'<tr><th scope="row">{escape(row[0])}</th>')
            lines.extend(f"<td>{escape(value)}</td>" for value in row[1:])
            lines.append("</tr>")
        lines.append("</tbody></table></div></main></body></html>")
        return "".join(lines)


_HEADER = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Phrase Timeline · OctoBrowse</title><style>
body{margin:0;background:#f5f6fc;color:#182339;font:16px/1.55 system-ui,sans-serif}
main{max-width:84rem;margin:auto;padding:clamp(1rem,4vw,4rem)}
h1{font-size:2rem;margin:.45rem 0 .85rem}
small{color:#4842af;letter-spacing:.12rem;font-weight:700}
p,td{white-space:pre-wrap;overflow-wrap:anywhere;unicode-bidi:plaintext}
p{margin:.35rem 0}.paper{overflow:auto;margin-top:1.7rem;border-radius:.7rem}
table{border-collapse:collapse;background:white;width:100%;font-size:.9rem;text-align:left}
td,th{padding:.8rem;vertical-align:top;border-bottom:1px solid #dfe2ec}thead{background:#e5e5fb}
tr:nth-child(even){background:#f8f9fc}
@media print{body{background:white}main{padding:0}.paper{overflow:visible}td,th{padding:.23rem;font-size:8pt}
tr{break-inside:avoid}thead{display:table-header-group}}
</style></head><body><main><small>OCTOBROWSE &nbsp; / &nbsp; SAVED PAGES</small>"""
