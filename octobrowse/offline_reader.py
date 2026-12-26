"""Turn selected workspace copies into a script-free, portable HTML reader."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from html import escape

from .research import MAX_RESEARCH_NOTES, normalize_research_notes
from .saved_pages import SavedPage, source_key
from .workspaces import MAX_WORKSPACE_TABS


@dataclass(frozen=True, slots=True)
class ReaderNote:
    source: str
    title: str
    quote: str
    body: str


def group_notes(notes: object) -> dict[str, tuple[ReaderNote, ...]]:
    """Keep only printable note fields, grouped by the exact saved source."""
    result: dict[str, list[ReaderNote]] = defaultdict(list)
    for note in normalize_research_notes(notes, now=0):
        try:
            key = source_key(note["url"])
        except ValueError:
            continue
        result[key].append(ReaderNote(key, note["title"] or "Research note", note["quote"], note["body"]))
    return {key: tuple(values) for key, values in result.items()}


@dataclass(frozen=True, slots=True)
class Chapter:
    copy: SavedPage
    notes: tuple[ReaderNote, ...] = ()

    def __post_init__(self) -> None:
        key = source_key(self.copy.page.url)
        if any(note.source != key for note in self.notes):
            raise ValueError("A note belongs to a different source.")

    @property
    def details(self) -> str:
        return (
            f"Copy #{self.copy.id}  ·  {self.copy.timestamp}  ·  {self.copy.page.method}"
            f"  ·  {self.copy.page.reading_minutes} min read"
        )

    @property
    def body(self) -> str:
        # Many semantic article extracts start with the title as a separate
        # paragraph. Display it once in the heading, including in the preview.
        page = self.copy.page
        return page.text.removeprefix(page.title + "\n\n") if page.title else page.text

    def preview(self) -> str:
        page = self.copy.page
        lines = [page.title, page.byline, self.details, page.url, "\n" + self.body]
        if self.notes:
            lines.append("\nNotes for this source")
            for note in self.notes:
                lines.extend(("\n" + note.title, note.quote, note.body))
        return "\n".join(line for line in lines if line)


# Only literal text is interpolated. All links are internal, generated from
# ordinal numbers. The document has no dependency on a server or JavaScript.
_STYLE = """
:root { color-scheme: light dark; --paper: #fcfcfa; --ink: #14243b; --sub: #50647a;
  --rule: #dbe2ea; --accent: #3443ae; --tint: #eef1fc; --note: #f2f6f7; }
* { box-sizing: border-box; }
body { margin: 0; color: var(--ink); background: var(--paper); overflow-wrap: anywhere;
  font: 16px/1.55 system-ui, sans-serif; }
header { background: #152448; color: #fff; border-bottom: 4px solid #8c9ef7; }
.wrap { width: min(1120px, 90%); margin-inline: auto; }
header .wrap { padding-block: 2.5rem 2.2rem; }
.eyebrow { text-transform: uppercase; letter-spacing: .13em; font-size: .76rem; font-weight: 700; }
header .eyebrow { color: #bccaff; }
h1, h2, h3, p { margin: 0; }
h1 { margin: .55rem 0; font-size: clamp(2rem, 4vw, 3.1rem); line-height: 1.1; letter-spacing: -.03em; }
h2 { font: bold clamp(1.8rem, 3vw, 2.5rem)/1.14 Georgia, serif; margin: .65rem 0; }
h3 { font-size: 1.05rem; }
a { color: var(--accent); text-underline-offset: .2em; }
a:focus-visible { outline: 3px solid currentColor; outline-offset: 3px; }
.grid { display: grid; grid-template-columns: minmax(11rem, 1fr) minmax(0, 3fr); gap: 6%; }
.single .grid { display: block; }
.single .wrap { max-width: 790px; }
.single nav { display: none; }
nav { position: sticky; top: 0; align-self: start; max-height: 100vh; overflow: auto; padding-block: 2.25rem; }
nav ol { padding-left: 1.6rem; color: var(--sub); }
nav li { padding: .35rem .25rem; }
nav a { text-decoration: none; }
nav a:hover { text-decoration: underline; }
article { padding-block: 2.25rem; border-bottom: 1px solid var(--rule); }
article:last-child { border-bottom: 0; }
article .eyebrow { color: var(--accent); }
.meta, .url, .notice, .back { color: var(--sub); font-size: .9rem; }
.url { background: var(--tint); padding: .6rem .9rem; margin: 1rem 0 1.6rem; border-radius: .4rem; }
.prose { font: 1.21rem/1.73 Georgia, serif; max-width: 70ch; }
.prose, blockquote, .comment { white-space: pre-wrap; }
aside { margin-top: 2rem; padding: 1.4rem; border-left: 3px solid var(--accent); background: var(--note); }
.annotation { margin-top: 1.25rem; }
blockquote { margin: .65rem 0; padding-left: 1rem; border-left: 2px solid var(--rule);
  font: italic 1.1rem/1.6 Georgia, serif; }
.comment { margin-top: .5rem; }
.back { display: inline-block; margin-top: 1.5rem; }
footer { padding: 1.5rem 0 2.5rem; border-top: 1px solid var(--rule); }
@media (prefers-color-scheme: dark) {
  :root { --paper: #111929; --ink: #e8edfc; --sub: #bec9e1; --rule: #3a4d6d;
    --accent: #b4c0ff; --tint: #1c2943; --note: #192338; }
}
@media (max-width: 760px) {
  .grid { display: block; }
  nav { position: static; max-height: none; padding-block: 1.4rem .5rem; border-bottom: 1px solid var(--rule); }
  .prose { font-size: 1.12rem; }
}
@page { margin: 10mm; }
@media print {
  :root { color-scheme: light; --paper: white; --ink: black; --sub: #333; --rule: #999;
    --accent: #222; --tint: white; --note: white; }
  body { padding: 8mm 10mm; }
  .wrap, .single .wrap { width: 100%; max-width: none; }
  .grid { display: block; }
  nav { position: static; max-height: none; overflow: visible; padding-block: 12pt 0; }
  nav ol { margin-block: 5pt; }
  nav li { padding-block: 1pt; }
  header, header .eyebrow { color: black; background: white; border-color: #555; }
  header .wrap { padding-block: 0 10pt; }
  header { border-width: 1pt; }
  h1 { font-size: 22pt; margin-block: 5pt; }
  h2 { font-size: 18pt; margin-block: 5pt; }
  h3 { font-size: 11pt; }
  .back { display: none; }
  .prose { font-size: 11.5pt; line-height: 1.45; max-width: none; orphans: 3; widows: 3; }
  .url { padding: 0; margin: 3pt 0 12pt; }
  article { padding-block: 14pt; }
  aside { margin-top: 14pt; padding: 5pt 10pt; }
  aside, .annotation { break-inside: avoid; }
  .annotation { margin-top: 9pt; }
  blockquote { font-size: 11pt; margin-block: 5pt; }
  footer { padding-block: 8pt 0; }
  .meta, .url, .notice { font-size: 9pt; }
  article + article { break-before: page; }
  h2, h3, .meta, .url { break-after: avoid; }
}
"""


def _annotation(note: ReaderNote) -> str:
    quote = f'<blockquote dir="auto">{escape(note.quote)}</blockquote>' if note.quote else ""
    body = f'<p class="comment" dir="auto">{escape(note.body)}</p>' if note.body else ""
    return f'<section class="annotation"><h3 dir="auto">{escape(note.title)}</h3>{quote}{body}</section>'


def reader_html(name: str, chapters: Sequence[Chapter]) -> Iterator[str]:
    """Stream the selected text in order, with no ambient workspace metadata."""
    if not name.strip() or not 1 <= len(chapters) <= MAX_WORKSPACE_TABS:
        raise ValueError("Choose at least one saved source from a named workspace.")
    if len({source_key(chapter.copy.page.url) for chapter in chapters}) != len(chapters):
        raise ValueError("Choose only one version of each source.")
    count = len(chapters)
    notes = sum(len(chapter.notes) for chapter in chapters)
    if notes > MAX_RESEARCH_NOTES:
        raise ValueError("Too many notes for a workspace.")
    words = sum(chapter.copy.page.word_count for chapter in chapters)
    title = escape(name)
    yield f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
  content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · OctoBrowse</title>
<style>{_STYLE}</style></head>
<body class="{'single' if count == 1 else 'collection'}"><header id="top"><div class="wrap">
<p class="eyebrow">OctoBrowse · Offline reader</p>
<h1 dir="auto">{title}</h1>
<p>{count} saved source{'s' if count != 1 else ''} &nbsp;·&nbsp; {words:,} word{'s' if words != 1 else ''}
&nbsp;·&nbsp; {notes} note{'s' if notes != 1 else ''}</p>
</div></header>
<div class="wrap grid">
<nav id="contents" aria-label="Contents"><p class="eyebrow">Contents</p><ol>
"""
    for number, chapter in enumerate(chapters, 1):
        yield f'<li><a href="#source-{number}" dir="auto">{escape(chapter.copy.page.title)}</a></li>\n'
    yield "</ol></nav><main>\n"
    for number, chapter in enumerate(chapters, 1):
        page = chapter.copy.page
        yield f"""<article id="source-{number}">
<p class="eyebrow">Source {number} of {count}</p>
<h2 dir="auto">{escape(page.title)}</h2>
"""
        if page.byline:
            yield f'<p dir="auto">{escape(page.byline)}</p>\n'
        yield f"""<p class="meta">{escape(chapter.details)}</p>
<p class="url" dir="ltr">{escape(page.url)}</p>
<div class="prose" dir="auto">{escape(chapter.body)}</div>
"""
        if chapter.notes:
            yield (
                '<aside><h3>Notes for this source</h3>'
                '<p class="notice">These notes may refer to a different version.</p>\n'
            )
            for note in chapter.notes:
                yield _annotation(note) + "\n"
            yield "</aside>\n"
        if count == 1:
            yield '<a class="back" href="#top">Back to top</a></article>\n'
        else:
            yield '<a class="back" href="#contents">Back to contents</a></article>\n'
    yield """</main></div>
<footer class="wrap notice">Saved readable text may omit images, layout or passages.
Addresses are shown for reference. This file can be read and printed offline.</footer>
</body></html>
"""
