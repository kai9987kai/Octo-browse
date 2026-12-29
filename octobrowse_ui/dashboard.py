"""Responsive, script-free start page. Icons and chart are drawn locally."""

from __future__ import annotations

import html
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlsplit

from .chrome import Colors
from .icons import svg


@dataclass(frozen=True)
class Dashboard:
    history: Sequence[dict[str, Any]]
    bookmarks: Sequence[str]
    workspaces: int
    notes: int
    tasks: int
    reading: int
    saved: int | None
    tabs: int
    blocked: int
    downloads: int
    weather: str
    features: int
    version: str
    chromium: str
    open_web_tabs: int | None = None
    split_pairs: int = 0
    board: str = ""
    cards: int = 0


def _board(data: Dashboard) -> str:
    if not data.board:
        return ""
    name = html.escape(data.board)
    heading = "Research boards"
    if data.cards:
        detail = f'<bdi>{name}</bdi> · {data.cards} card{"" if data.cards == 1 else "s"}'
    else:
        detail = "Select text and press Ctrl+Alt+H."
    return f"""
    <a href="octo:boards" class="board">
      <svg viewBox="0 0 62 46" width="62" height="46" fill="none" aria-hidden="true">
        <rect x="2" y="9" width="29" height="33" rx="5" fill="#87e6c7" transform="rotate(-10 2 9)"/>
        <rect x="29" y="5" width="29" height="33" rx="5" fill="#c4bcff" transform="rotate(9 29 5)"/>
        <rect x="13" y="3" width="34" height="39" rx="6" fill="#ffdf82" stroke="#fff" stroke-width="2"/>
        <path d="M21 15h18m-18 6h13m-13 6h16" stroke="#795119" stroke-width="2" stroke-linecap="round"/>
      </svg>
      <div><strong>{heading}</strong><small>{detail}</small></div>
      <kbd>Ctrl+Alt+R</kbd>{svg("arrow")}
    </a>"""


def _links(entries: Sequence[Any], empty: str, icon: str) -> str:
    rows = []
    for entry in entries:
        url = str(entry.get("url", "") if isinstance(entry, dict) else entry).strip()
        if not url or len(url) > 8192:
            continue
        try:
            parts = urlsplit(url)
            host = parts.hostname or parts.scheme
        except ValueError:
            continue
        # Command links are authored below, never supplied by visited pages.
        if parts.scheme not in ("http", "https", "file", "ftp", "mailto"):
            continue
        title = str(entry.get("title") or "") if isinstance(entry, dict) else ""
        title = " ".join(title.split()) or url.removeprefix("https://").removeprefix("http://")
        rows.append(
            f'<a class="link" href="{html.escape(url, quote=True)}">'
            f'<i>{html.escape(host[:1].upper())}</i><span><strong dir="auto">{html.escape(title[:150])}</strong>'
            f'<small>{html.escape(host)}</small></span>{svg("arrow")}</a>'
        )
    if rows:
        return "".join(rows)
    return f'<div class="empty">{svg(icon)}<span>{empty}</span></div>'


# The route, compass and contour lines are generated from fixed geometry.
# No CDN, remote favicons, JavaScript, page HTML or network fonts are needed.
def _chart() -> str:
    contours = "".join(
        f'<path transform="translate({i * 4} {i * 8})" d="M-40 160C95 34 168 260 275 83S390 80 550-15"/>'
        for i in range(-12, 16)
    )
    ticks = "".join(
        f'<path d="M0 -82v{8 if i % 3 == 0 else 3}" transform="rotate({i * 10})"/>'
        for i in range(36)
    )
    return f"""<svg class="chart" viewBox="0 0 480 220" fill="none" aria-hidden="true">
      <g stroke="#a1cfff" opacity=".12">{contours}</g>
      <path d="M-5 184C83 96 151 205 208 131S225 22 311 47" stroke="#aaedfb"
            stroke-width="1.8" stroke-dasharray="4 6"/>
      <g fill="#a8f3ff"><circle cx="136" cy="158" r="4"/><circle cx="224" cy="107" r="4"/></g>
      <g transform="translate(341 111)">
        <circle r="100" fill="#16295d" opacity=".28"/>
        <g stroke="#addcff" opacity=".48"><circle r="91"/><circle r="60"/>
          <path d="M-105 0h210M0-105v210M-58-58 58 58M-58 58 58-58"/>{ticks}
        </g>
        <g transform="rotate(28)">
          <path fill="#fbd1bc" d="M0-68 14 0H0z"/><path fill="#fa8065" d="M0-68-14 0H0z"/>
          <path fill="#99e9fd" d="M0 68 14 0H0z"/><path fill="#47acdd" d="M0 68-14 0H0z"/>
          <circle r="12" fill="#ebf4ff"/><circle r="7" fill="#223371"/>
        </g>
      </g></svg>"""


def _stat(command: str, icon: str, title: str, value: int | None) -> str:
    number = f"{value:,}" if value is not None else "—"
    return (
        f'<a class="stat" href="octo:{command}">{svg(icon)}'
        f'<span>{title}</span><strong>{number}</strong></a>'
    )


def _tool(command: str, icon: str, title: str) -> str:
    return f'<a class="tool" href="octo:{command}">{svg(icon)}<span>{title}</span></a>'


def render_dashboard(data: Dashboard, colors: Colors, *, dark: bool) -> str:
    p = colors
    history = _links(
        list(reversed(data.history[-8:])),
        "Pages you visit in standard tabs will appear here.", "history",
    )
    bookmarks = _links(data.bookmarks[:10], "Press <kbd>Ctrl+D</kbd> on a page to keep it here.", "bookmarks")
    stats = "".join((
        _stat("workspaces", "workspaces", "Workspaces", data.workspaces),
        _stat("saved", "saved", "Saved pages", data.saved),
        _stat("notes", "notes", "Notes", data.notes),
        _stat("reading", "reading", "Reading list", data.reading),
        _stat("todos", "tasks", "Tasks", data.tasks),
    ))
    actions = ""
    if data.open_web_tabs is not None:
        count = data.open_web_tabs
        web_tabs = f"{count} web tab{'' if count == 1 else 's'}"
        pairs = f"{data.split_pairs} pair{'' if data.split_pairs == 1 else 's'}"
        actions = '<nav class="actions" aria-label="Tab and backup tools">' + "".join((
            _tool("switch", "switch", f"Switch tabs · {web_tabs}"),
            _tool("findtabs", "find", "Find across tabs"),
            _tool("split", "split", f"Split view · {pairs}" if data.split_pairs else "Split view"),
            _tool("backups", "saved", "Backup and restore"),
        )) + "</nav>"
    tools = "".join((
        _tool("tabs", "tabs", f"Tab overview · {data.tabs} saved"),
        _tool("downloads", "downloads", f"Downloads · {data.downloads}"),
        _tool("privacy", "shield", f"Privacy · {data.blocked:,} blocked"),
        _tool("identity", "globe", "Browser identity"),
        _tool("features", "audit", f"Feature audit · {data.features}"),
        _tool("extensions", "inspect", "MV3 inspector"),
        _tool("settings", "settings", "Settings"),
        _tool("commands", "command", "Commands · Ctrl+K"),
    ))
    shortcuts = "".join(
        f'<div>{name}<kbd>{key}</kbd></div>'
        for name, key in (
            ("Find in page", "Ctrl+F"), ("Bookmark", "Ctrl+D"), ("Downloads", "Ctrl+J"),
            ("Reopen tab", "Ctrl+Shift+T"), ("Save page text", "Ctrl+Alt+S"), ("Capture quote", "Ctrl+Alt+N"),
            ("Split view", "Ctrl+Shift+E"), ("Find across tabs", "Ctrl+Alt+F"), ("Page backup", "Ctrl+Alt+B"),
            ("Research boards", "Ctrl+Alt+R"), ("Highlight on board", "Ctrl+Alt+H"), ("Command palette", "Ctrl+K"),
        )
    )
    today = html.escape(date.today().strftime("%A, %d %B"))
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><title>OctoBrowse Dashboard</title>
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<style>
* {{ box-sizing:border-box }}
body {{ margin:0; background:{p.base}; color:{p.text}; font:14px/1.5 'Segoe UI',sans-serif;
       color-scheme:{'dark' if dark else 'light'} }}
main {{ max-width:1170px; margin:auto; padding:clamp(15px,3.2vw,38px) }}
h1,h2 {{ margin:0; font-weight:650; letter-spacing:-.03em }}
h1 {{ font-size:clamp(30px,4vw,42px); line-height:1.1; margin:4px 0 22px }}
h2 {{ font-size:18px }}
a {{ text-decoration:none; color:inherit }}
a:focus-visible {{ outline:3px solid #889cff; outline-offset:2px }}
svg {{ flex:none }}
header {{ border-radius:18px; background:linear-gradient(115deg,#101e48 1%,#283a87 60%,#346ca0);
          overflow:hidden; position:relative; color:white; padding:26px 34px }}
header small {{ font-size:13px; letter-spacing:.02em; color:#c5d9ff }}
.chart {{ position:absolute; right:0; top:50%; transform:translateY(-50%); height:115%; pointer-events:none }}
.hero {{ position:relative; max-width:min(64%,580px) }}
.search {{ display:flex; align-items:center; gap:12px; padding:12px 16px; background:#fff; color:#3a4867;
          box-shadow:0 3px 14px #08102d29; border-radius:10px; font-size:15px }}
.search:hover {{ color:#3639ac; background:#f1f6ff }}
.search span {{ flex:1 }}
kbd {{ display:inline-block; white-space:nowrap; font:12px 'Segoe UI',sans-serif; letter-spacing:.01em;
       color:{p.subtle}; background:{p.base}; border:1px solid {p.line}; padding:3px 6px; border-radius:5px }}
.search kbd {{ color:#485576; background:#f3f5fa; border-color:#e5e9f2 }}
.stats {{ display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:9px; margin-top:16px }}
.stat,.panel,.shortcuts {{ background:{p.panel}; border:1px solid {p.line}; border-radius:12px }}
.stat {{ display:flex; gap:9px; align-items:center; padding:15px 13px; font-size:13px; font-weight:500 }}
.stat span {{ flex:1 }}
.stat strong {{ font-size:17px; font-weight:600; font-variant-numeric:tabular-nums }}
.stat svg,.tool svg,.heading svg {{ color:{p.accent}; width:18px; height:18px }}
.stat:hover,.link:hover,.tool:hover {{ background:{p.tint}; color:{p.accent} }}
.columns {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; margin:16px 0 24px }}
.panel {{ padding:16px 18px 10px; min-width:0 }}
.heading {{ display:flex; gap:8px; align-items:center; padding:0 2px 10px; border-bottom:1px solid {p.line} }}
.heading h2 {{ flex:1 }}
.heading small {{ font-size:13px; color:{p.subtle}; font-weight:500; letter-spacing:0; margin-left:5px }}
.heading a {{ color:{p.accent}; font-size:13px; font-weight:500 }}
.heading a:hover {{ text-decoration:underline }}
.empty {{ min-height:106px; padding:20px; display:flex; gap:10px; justify-content:center; align-items:center;
          flex-direction:column; text-align:center; color:{p.subtle}; font-size:13px }}
.empty svg {{ width:24px; height:24px; opacity:.7 }}
.link {{ display:flex; align-items:center; gap:10px; margin:4px -6px; padding:7px 8px; border-radius:8px }}
.link i {{ font-style:normal; color:{p.accent}; background:{p.tint}; border-radius:8px;
           font-weight:600; text-align:center; flex:0 0 32px; line-height:32px }}
.link span {{ min-width:0; flex:1 }}
.link strong,.link small {{ display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }}
.link strong {{ font-weight:550 }}
.link small,.link svg {{ color:{p.subtle}; font-size:12px }}
.link svg {{ width:15px }}
.tools {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:4px 14px; margin:8px -9px 18px }}
.tool {{ display:flex; padding:9px; border-radius:8px; gap:9px; align-items:center; min-width:0; font-size:13px }}
.actions {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); margin:12px 0;
            background:{p.tint}; color:{p.accent}; border-radius:10px; padding:4px }}
.actions .tool {{ justify-content:center; font-weight:550 }}
.actions .tool:hover {{ background:{p.panel} }}
.board {{ display:flex; align-items:center; gap:12px; padding:11px 16px; border-radius:12px;
          border:1px solid {p.line}; background:{p.panel} }}
.board:hover {{ border-color:{p.accent} }}
.board div {{ flex:1; min-width:0 }}
.board strong {{ font-size:15px; font-weight:600 }}
.board small {{ display:block; color:{p.subtle}; font-size:13px; overflow:hidden;
                white-space:nowrap; text-overflow:ellipsis }}
.board svg:last-child {{ color:{p.accent} }}
@media(min-width:736px) {{
 .with-board {{ grid-template-rows:auto 1fr }}
 .with-board section:first-child {{ grid-row:span 2 }}
}}
@media(max-width:1050px) {{
 .board kbd {{ display:none }}
}}
.shortcuts {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); padding:14px 20px; gap:12px 30px }}
.shortcuts div {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between;
                  color:{p.subtle}; font-size:13px; gap:4px }}
footer {{ display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; margin:16px 0;
          font-size:12px; color:{p.subtle}; overflow-wrap:anywhere }}
@media(max-width:920px) {{
 .stat {{ flex-wrap:wrap; gap:6px; padding:10px }}
 .stat svg {{ display:none }}
 .tools {{ grid-template-columns:repeat(3,minmax(0,1fr)) }}
 .shortcuts {{ grid-template-columns:repeat(2,minmax(0,1fr)) }}
 .chart {{ right:-55px }}
}}
@media(max-width:735px) {{
 .board {{ padding:10px 12px; gap:10px }}
 .board small {{ white-space:normal; overflow-wrap:anywhere }}
 .chart {{ opacity:.56; right:-115px }}
 .hero {{ max-width:90% }}
 .search {{ font-size:14px }}
 .stats {{ grid-template-columns:repeat(auto-fit,minmax(120px,1fr)) }}
 .tools {{ grid-template-columns:repeat(2,minmax(0,1fr)) }}
 .actions {{ grid-template-columns:repeat(2,minmax(0,1fr)) }}
 .actions .tool {{ justify-content:start }}
 .columns {{ grid-template-columns:1fr }}
 header {{ padding:22px }}
}}
@media(max-width:540px) {{
 .board svg:first-child {{ width:42px }}
 .search kbd,.chart {{ display:none }}
 .hero {{ max-width:100% }}
 .shortcuts {{ grid-template-columns:1fr }}
}}
@media(max-width:380px) {{ .tools,.actions {{ grid-template-columns:1fr }} }}
</style></head>
<body><main>
<header>{_chart()}<div class="hero">
  <small>{today}</small><h1>OctoBrowse</h1>
  <a class="search" href="octo:library">{svg("find")}
    <span>Search tabs, notes and saved pages</span><kbd>Ctrl+Shift+F</kbd>
  </a>
</div></header>
<nav class="stats" aria-label="Collections">{stats}</nav>
{actions}
<div class="columns{' with-board' if data.board else ''}">
 <section class="panel">
   <div class="heading"><h2>Recent <small>{len(data.history):,}</small></h2><a href="octo:history">History →</a></div>
   {history}
 </section>
 {_board(data)}
 <section class="panel">
   <div class="heading"><h2>Bookmarks <small>{len(data.bookmarks):,}</small></h2>
     <a href="octo:bookmarks">View all →</a></div>
   {bookmarks}
 </section>
</div>
<h2>Browser tools</h2>
<nav class="tools" aria-label="Browser tools">{tools}</nav>
<section class="shortcuts" aria-label="Keyboard shortcuts">{shortcuts}</section>
<footer><span>OctoBrowse {html.escape(data.version)} &nbsp;·&nbsp; Chromium {html.escape(data.chromium)}</span>
<span>{html.escape(data.weather[:160])}</span></footer>
</main></body></html>"""
