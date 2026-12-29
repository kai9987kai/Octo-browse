"""A local, explicit snapshot of selected board cards for sharing and printing."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from html import escape

from .boards import ROLES, Board, Note, web_key


def _literal(text: str) -> str:
    """Treat the content as text, including Markdown image and link syntax."""
    return re.sub(r"([\\`*_{}\[\]()#+.!|~\-])", r"\\\1", escape(text, quote=False))


@dataclass(frozen=True, slots=True)
class Excerpt:
    title: str
    role: str
    quote: str
    body: str
    source: int


@dataclass(frozen=True, slots=True)
class BoardDocument:
    name: str
    entries: tuple[Excerpt, ...]
    sources: tuple[str, ...]

    @classmethod
    def build(
        cls, board: Board, notes: Iterable[Note], selected: set[str], *, include_notes: bool = False
    ) -> BoardDocument:
        """Only selected citations and explicitly included commentary can leave the profile."""
        sources: dict[str, int] = {}
        entries = []
        for card, note in board.entries(notes):
            if card.note_id not in selected:
                continue
            quote = note["quote"]
            body = note["body"] if include_notes else ""
            if not (quote or body):
                continue
            url = note["url"]
            source = sources.setdefault(url, len(sources) + 1) if web_key(url) else 0
            title = note["title"] or "Research note"
            entries.append(Excerpt(title, card.role, quote, body, source))
        return cls(board.name, tuple(entries), tuple(sources))

    @property
    def summary(self) -> str:
        n, sources = len(self.entries), len(self.sources)
        return f"{n} card{'' if n == 1 else 's'}   ·   {sources} web source{'' if sources == 1 else 's'}"

    def markdown(self) -> str:
        lines = [f"# {_literal(self.name)}", "", self.summary, ""]
        for i, item in enumerate(self.entries, 1):
            ref = f"Source {item.source}" if item.source else "No web source"
            lines.extend([f"## {i}. {_literal(item.title)}", "", f"**{_literal(item.role)}** · {ref}", ""])
            if item.quote:
                lines.extend("> " + _literal(line) for line in item.quote.splitlines())
                lines.append("")
            if item.body:
                lines.extend(["**Notes**", "", _literal(item.body), ""])
        if self.sources:
            lines.extend(["## Sources", ""])
            for i, url in enumerate(self.sources, 1):
                lines.extend([f"Source {i}", "", f"    {url}", ""])
        return "\n".join(lines)

    def html(self) -> Iterator[str]:
        """Script-free standalone document. Internal links use generated numbers only."""
        yield (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            f'<title>{escape(self.name)}</title><style>{_STYLE}</style></head><body>'
            '<header id="top"><div><span>OctoBrowse &nbsp; / &nbsp; Research board</span>'
            f'<h1>{escape(self.name)}</h1><p>{self.summary}</p></div></header><main>'
        )
        for i, item in enumerate(self.entries, 1):
            ref = f'<a href="#source-{item.source}">Source {item.source}</a>' if item.source else "No web source"
            yield (
                f'<article class="role{ROLES.index(item.role)}"><div class="meta">'
                f'<span>{i:02} &nbsp; {escape(item.role)}</span>{ref}</div>'
                f'<h2 dir="auto">{escape(item.title)}</h2>'
            )
            if item.quote:
                yield f'<blockquote dir="auto">{escape(item.quote)}</blockquote>'
            if item.body:
                yield f'<aside><strong>Notes</strong><p dir="auto">{escape(item.body)}</p></aside>'
            yield "</article>"
        if self.sources:
            yield '<section><h2>Sources</h2><ol>'
            for i, url in enumerate(self.sources, 1):
                yield f'<li id="source-{i}"><bdi>{escape(url)}</bdi></li>'
            yield "</ol></section>"
        yield '<footer><a href="#top">Back to top</a></footer></main></body></html>'


_STYLE = """
:root {color-scheme:light dark; --paper:#f4f6fa; --card:#fff; --ink:#192542; --muted:#53617a;
  --line:#dce1eb; --link:#4248b2; --hit:#ecedff}
* {box-sizing:border-box}
body {margin:0; background:var(--paper); color:var(--ink); font:16px/1.55 system-ui,sans-serif; overflow-wrap:anywhere}
header {padding:3rem 0; background:#142449; color:white; border-bottom:5px solid #919aff}
header div, main {width:min(88%,800px); margin:auto}
header span,.meta span,strong {font-size:.78rem; letter-spacing:.11em; text-transform:uppercase; font-weight:700}
header span {color:#c1ceff}
h1 {font-size:clamp(2rem,5vw,3rem); letter-spacing:-.03em; line-height:1.1; margin:.6rem 0}
p {margin:0}
main {margin-block:2.25rem}
article,section {padding:clamp(1.1rem,4vw,2rem); margin-block:1.3rem; border:1px solid var(--line);
  background:var(--card); border-radius:.75rem}
article {border-left:5px solid var(--mark)}
.role0 {--mark:#e8b32e} .role1 {--mark:#8f81fb} .role2 {--mark:#31b891} .role3 {--mark:#f08285}
.meta {display:flex; justify-content:space-between; align-items:baseline; color:var(--muted); font-size:.9rem}
h2 {margin:.4rem 0; font-size:1.2rem; line-height:1.4}
blockquote {margin:1.2rem 0 .3rem; font:1.35rem/1.45 Georgia,serif; white-space:pre-wrap}
aside {border-top:1px solid var(--line); margin-top:1.2rem; padding-top:1rem; color:var(--muted)}
aside p {white-space:pre-wrap; margin-top:.3rem}
a {color:var(--link); text-underline-offset:.2em}
ol {padding-left:1.5rem} li {padding:.45rem; font-size:.92rem} li:target {background:var(--hit)}
@media (prefers-color-scheme:dark) { :root {--paper:#101521; --card:#181f30; --ink:#eff3fc;
  --muted:#b9c4dc; --line:#334158; --link:#aebaff; --hit:#2b3359} }
@media print {
  :root {--paper:white; --card:white; --ink:black; --muted:#333; --link:black; --line:#ccc}
  body {font-size:11pt} header, header span {color:black; background:white} header {padding:0 0 1rem}
  main, header div {width:100%} article,li {break-inside:avoid} footer {display:none}
}
"""
