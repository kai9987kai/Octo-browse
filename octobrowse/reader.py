"""Text-only Reader View, with a conservative limit on Qt's encoded data URL."""

from __future__ import annotations

import html
import re
from collections import Counter
from dataclasses import asdict, dataclass

from .readability import ReadablePage

MAX_READER_HTML_ENCODED_BYTES = 1_900_000
MIN_SIZE, MAX_SIZE = 14, 36
PAPERS = {"auto": "Match browser", "light": "Light", "sepia": "Sepia", "night": "Night", "black": "High contrast"}
FONTS = {"serif": "Serif", "sans": "Sans serif", "mono": "Monospace"}
WIDTHS = {"medium": "Standard", "narrow": "Narrow", "wide": "Wide"}
SPACING = {"normal": "Standard", "tight": "Compact", "loose": "Relaxed"}


@dataclass(frozen=True, slots=True)
class ReaderStyle:
    paper: str = "auto"
    font: str = "serif"
    width: str = "medium"
    spacing: str = "normal"
    size: int = 19

    @classmethod
    def load(cls, data: object) -> ReaderStyle:
        if not isinstance(data, dict):
            return cls()
        size = data.get("size")

        def choice(key: str, options: dict[str, str]) -> str:
            value = data.get(key)
            return value if isinstance(value, str) and value in options else next(iter(options))

        return cls(
            choice("paper", PAPERS), choice("font", FONTS), choice("width", WIDTHS), choice("spacing", SPACING),
            size if type(size) is int and MIN_SIZE <= size <= MAX_SIZE else cls().size,
        )

    def resolved(self, dark: bool) -> dict[str, str | int]:
        values = asdict(self.load(asdict(self)))
        if values["paper"] == "auto":
            values["paper"] = "night" if dark else "light"
        return values


@dataclass(frozen=True, slots=True)
class ReaderDocument:
    html: str
    passages: tuple[str, ...]
    words: int
    shortened: bool


def keywords(text: str, limit: int = 8) -> list[str]:
    stop_words = {
        "about", "after", "again", "also", "because", "before", "between", "could", "every",
        "from", "have", "into", "more", "most", "other", "over", "page", "some", "such",
        "than", "that", "their", "there", "these", "this", "through", "when", "where", "which",
        "with", "would", "your",
    }
    words = (token.strip(".,:;!?()[]{}\"'") for token in text.split())
    counts = Counter(word.lower() for word in words if 3 < len(word) <= 64 and word.lower() not in stop_words)
    return [word for word, _count in counts.most_common(limit)]


_CSS = """
:root {
  --page:#fbfbf8; --ink:#191e2a; --quiet:#525e70; --accent:#4946ba; --mark:#eaeafd;
  --sans:"Segoe UI",Arial,sans-serif; color-scheme:light;
}
[data-paper=sepia] {--page:#faf0d8; --ink:#372b21; --quiet:#675440; --accent:#8e4824; --mark:#f3dfb1}
[data-paper=night] {
  --page:#131b29; --ink:#e5eaf4; --quiet:#adbcd0; --accent:#9ac7ff; --mark:#223757; color-scheme:dark
}
[data-paper=black] {
  --page:black; --ink:white; --quiet:white; --accent:#ffe266; --mark:#262626; color-scheme:dark
}
body {margin:0; color:var(--ink); background:var(--page); overflow-wrap:anywhere}
/* An unshown Qt tab initially has no viewport. Avoid one line per character. */
@media (width:0px) {body {min-width:780px}}
article {
  margin:auto; padding:clamp(24px,5vw,48px) clamp(22px,5vw,52px) 20vh; max-width:780px;
  font:var(--size,19px)/1.72 Georgia,Cambria,serif;
}
[data-font=sans] article {font-family:var(--sans)}
[data-font=mono] article {font-family:Consolas,"Liberation Mono",monospace}
[data-width=narrow] article {max-width:560px}
[data-width=wide] article {max-width:1040px}
[data-spacing=tight] article {line-height:1.45}
[data-spacing=loose] article {line-height:2.05}
header {font:14px/1.6 var(--sans); color:var(--quiet); margin-bottom:1.9em}
header::before {content:""; display:block; width:40px; height:4px;
  border-radius:4px; background:var(--accent); margin-bottom:16px}
h1 {font:700 clamp(27px,4vw,40px)/1.18 var(--sans); color:var(--ink); margin:0 0 .34em; letter-spacing:-.02em}
.origin {color:var(--accent); font-weight:600; margin-bottom:8px}
.keywords {margin-top:5px}
p {margin:0 0 1.12em; unicode-bidi:plaintext}
p.current {background:var(--mark); box-shadow:0 0 0 8px var(--mark); border-radius:4px; position:relative}
p.current::before {content:""; position:absolute; left:-17px; width:4px; height:100%;
  border-radius:4px; background:var(--accent)}
@media print {
  :root {--page:white; --ink:black; --quiet:#333; --accent:black}
  article {padding:0}
  p.current {background:none; box-shadow:none}
  p.current::before {display:none}
}
"""


def render_reader(
    page: ReadablePage, text: str, style: ReaderStyle, *, dark: bool, saved: str = "",
) -> ReaderDocument:
    """Render only literal text. Never embed a page's markup, scripts or fonts."""
    options = style.resolved(dark)
    attributes = " ".join(f'data-{k}="{v}"' for k, v in options.items() if k != "size")
    language = page.language if re.fullmatch(r"[A-Za-z0-9-]{1,32}", page.language) else ""
    address = re.sub(r"^(https?://)[^/?#]*@", r"\1", page.url, flags=re.IGNORECASE)
    prefix = f"""<!doctype html>
<html lang="{language}" {attributes} style="--size:{options['size']}px">
<head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(page.title) + ' · Reader' if page.title else 'Reader View'}</title><style>{_CSS}</style></head>
<body><article><header>
<h1 dir="auto">{html.escape(page.title or 'Reader View')}</h1>
<div class="origin">{html.escape(address)}</div>"""

    def render(content: str, shortened: bool) -> ReaderDocument:
        words = len(content.split())
        minutes = max(1, round(words / 220)) if words else 0
        parts = tuple(p for p in content.split("\n\n") if p.strip())
        body = "\n".join(f"<p>{html.escape(p)}</p>" for p in parts)
        details = [
            saved, page.byline, page.site_name, f"{words} words", f"about {minutes} min",
            "display safely shortened" if shortened else "",
        ]
        metadata = " · ".join(html.escape(d) for d in details if d)
        terms = html.escape(", ".join(keywords(content)))
        topics = f'<div class="keywords" dir="auto">{terms}</div>' if terms else ""
        markup = f"{prefix}<div>{metadata}</div>{topics}</header>{body}</article></body></html>"
        return ReaderDocument(markup, parts, words, shortened)

    def fits(candidate: ReaderDocument) -> bool:
        return len(candidate.html.encode("utf-8")) * 3 <= MAX_READER_HTML_ENCODED_BYTES

    document = render(text, False)
    if fits(document):
        return document
    low, high = 0, len(text)
    document = render("", True)
    if not fits(document):
        raise ValueError("Reader metadata exceeds the display limit.")
    while low <= high:
        middle = (low + high) // 2
        candidate = render(text[:middle].rstrip(), True)
        if fits(candidate):
            document = candidate
            low = middle + 1
        else:
            high = middle - 1
    return document
