"""Bounded, non-editing quote highlights in WebEngine's isolated application world.

Text flows from the live page to the native matcher. Only numeric ranges,
color indices and a fresh, per-scan identifier flow back. No saved text,
note identifiers or board metadata are interpolated into these scripts.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineScript
from PyQt6.QtWebEngineWidgets import QWebEngineView

from octobrowse.boards import ROLES, Board, web_key
from octobrowse.evidence import MAX_QUOTE_CHECKS, QuoteCheck, capture_quote_anchor, check_quotes
from octobrowse.page_changes import source_quotes
from octobrowse.quote_anchor import QuoteAnchor
from octobrowse.readability import MAX_READABLE_CHARS
from octobrowse.research import MAX_NOTE_QUOTE_CHARS

if TYPE_CHECKING:
    from main import OctoBrowse

WORLD = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
COLORS = ("#ffdf82", "#cfc6ff", "#87e6c7", "#ffb6af")
CLEAR = "globalThis.__octoBoard?.dispose(); void 0"
CURRENT = "Boolean(globalThis.__octoBoard?.current())"


def research_url(url: QUrl) -> str:
    """Keep escaped spaces in source paths instead of treating them as separators."""
    value = url.toString()
    if any(char.isspace() for char in value):
        return url.toString(QUrl.ComponentFormattingOption.FullyEncoded)
    return value


@dataclass(frozen=True, slots=True)
class LiveSource:
    view: QWebEngineView
    page: QWebEnginePage
    address: str
    generation: int

    @classmethod
    def active(cls, browser: OctoBrowse) -> LiveSource | None:
        try:
            if browser.shutting_down:
                return None
            view = browser.current_browser()
            if view is None or browser.tabs.indexOf(view) < 0:
                return None
            if view.property("private") is not False or view.property("loading") or not view.property("load_ok"):
                return None
            address = research_url(view.url())
            if not web_key(address) or browser.is_internal_url(address) or view.property("generated_page"):
                return None
            page = view.page()
            if page.profile() is not browser.profile_for_tab(False):
                return None
            return cls(view, page, address, int(view.property("document_generation") or 0))
        except RuntimeError:  # tab already destroyed
            return None

    def clear(self) -> None:
        try:
            if self.view.page() is self.page and self.view.property("private") is False:
                self.page.runJavaScript(CLEAR, WORLD)
        except RuntimeError:
            pass


@dataclass(frozen=True, slots=True)
class Target:
    note_id: str
    color: int
    quote: str
    anchor: QuoteAnchor | None


def targets(board: Board, notes: list[dict], address: str, focus: str = "") -> list[Target]:
    """Inspect only the active source. A requested card takes priority at the limit."""
    key = web_key(address)
    if not key:
        return []
    result = []
    entries = board.entries(notes)
    if focus:
        entries.sort(key=lambda pair: pair[0].note_id != focus)
    for card, note in entries:
        if web_key(note["url"]) != key:
            continue
        for _, quote, anchor in source_quotes([note], address):
            result.append(Target(card.note_id, ROLES.index(card.role), quote, anchor))
            if len(result) > MAX_QUOTE_CHECKS:
                return result  # the caller indicates that additional quotes were omitted
    return result


def match(text: str, items: list[Target]) -> list[QuoteCheck]:
    return check_quotes(text, [(item.quote, item.anchor) for item in items[:MAX_QUOTE_CHECKS]])


def selection_anchor(value: Any, selected: str) -> QuoteAnchor | None:
    """Require the exact selected slice of our visible-text map, even for duplicates."""
    if not isinstance(value, dict) or len(selected) > MAX_NOTE_QUOTE_CHARS:
        return None
    text, start, end = value.get("text"), value.get("start"), value.get("end")
    if not isinstance(text, str) or len(text) > MAX_READABLE_CHARS:
        return None
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
        return None
    quote = text[start:end]
    # Qt can temporarily forget a selection repeated verbatim after reload.
    # In that case require verification by the isolated DOM range itself.
    if not selected and value.get("verified") is not True:
        return None
    if selected and " ".join(selected.split()) != quote:
        return None
    if not quote.strip() or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in quote):
        return None
    return capture_quote_anchor(text, quote, offset=start)


# DOM positions count UTF-16 units. Index by code point so emoji and other
# supplementary characters agree with Python. A collapsed gap never starts
# or ends a quote. Ignore editing surfaces and content outside the main frame.
_SCAN = r"""
(() => {
    const capture = CAPTURE, token = TOKEN, limit = LIMIT;
    const root = document.body;
    if (!root || root.isContentEditable) return null;
    const sel = capture && window.getSelection();
    if (capture && (!sel || sel.isCollapsed || sel.rangeCount !== 1)) return null;
    const selected = capture && sel.getRangeAt(0);
    const blocked = 'script,style,noscript,template,svg,canvas,iframe,object,form,input,textarea,button,select,'
        + 'option,[hidden],[inert],[aria-hidden="true"],[role="textbox"],[role="searchbox"]';
    const chars = [], nodes = [], offsets = new Uint32Array(limit);
    const blocks = new WeakSet();
    let gap = false, first = -1, last = -1, visits = 0, scanned = 0, clipped = false;
    const addText = n => {
        const value = n.data;
        const inside = selected && selected.intersectsNode(n);
        const lo = inside && n === selected.startContainer ? selected.startOffset : 0;
        const hi = inside && n === selected.endContainer ? selected.endOffset : value.length;
        for (let pos = 0; pos < value.length;) {
            if (++scanned > limit * 4) { clipped = true; break; }
            const cp = value.codePointAt(pos), ch = String.fromCodePoint(cp);
            const offset = pos;
            pos += ch.length;
            if (/[\s\u001c-\u001f\u0085]/u.test(ch)) { gap = chars.length > 0; continue; }
            if (chars.length + (gap ? 1 : 0) >= limit) { clipped = true; break; }
            if (gap) { chars.push(' '); nodes.push(null); gap = false; }
            if (inside && offset >= lo && pos <= hi) {
                if (first < 0) first = chars.length;
                last = chars.length + 1;
            }
            offsets[chars.length] = offset;
            chars.push(ch);
            nodes.push(n);
        }
    };
    let node = root.firstChild;
    while (node && !clipped) {
        if (++visits > 16000) { clipped = true; break; }
        if (node.nodeType === Node.TEXT_NODE) {
            addText(node);
        } else if (node.nodeType === Node.ELEMENT_NODE) {
            if (node.matches(blocked) || node.isContentEditable) {
                gap = chars.length > 0;
            } else {
                const style = getComputedStyle(node);
                if (style.display !== 'none' && style.visibility === 'visible' &&
                    style.contentVisibility !== 'hidden' && style.opacity !== '0') {
                    if (node.localName === 'br' || !['inline','contents','inline-block'].includes(style.display)) {
                        blocks.add(node);
                        gap = chars.length > 0;
                    }
                    if (node.firstChild) { node = node.firstChild; continue; }
                }
            }
        }
        while (node !== root && !node.nextSibling) {
            node = node.parentNode;
            if (blocks.has(node)) gap = chars.length > 0;
        }
        node = node === root ? null : node.nextSibling;
    }
    const text = chars.join('');
    if (capture) {
        if (first < 0 || last - first > MAX_SELECTION) return null;
        const visible = sel.toString();
        if (visible.length > MAX_SELECTION * 2 ||
            visible.trim().replace(/[\s\u001c-\u001f\u0085]+/gu, ' ') !== chars.slice(first, last).join('')) {
            return null;
        }
        return {text, start:first, end:last, clipped, verified:true};
    }
    globalThis.__octoBoard?.dispose();
    if (!globalThis.CSS?.highlights || !globalThis.Highlight || !document.adoptedStyleSheets) {
        return {unsupported:true};
    }
    const href = location.href;
    const owned = new Map();
    let sheet = null;
    const observer = new MutationObserver(() => state.dispose());
    const state = {
        token,
        current: () => location.href === href && root === document.body && globalThis.__octoBoard === state,
        dispose: () => {
            observer.disconnect();
            for (const [name, mark] of owned) {
                if (CSS.highlights.get(name) === mark) CSS.highlights.delete(name);
            }
            if (sheet) document.adoptedStyleSheets = document.adoptedStyleSheets.filter(s => s !== sheet);
            if (globalThis.__octoBoard === state) delete globalThis.__octoBoard;
        },
        paint: (ranges, colors) => {
            if (!state.current() || observer.takeRecords().length) { state.dispose(); return -1; }
            if (!ranges.length) { state.dispose(); return 0; }
            let css = '', focus = null;
            try {
                for (const [a,b,color,active] of ranges) {
                    const left = nodes[a], right = nodes[b-1];
                    if (!left?.isConnected || !right?.isConnected || a >= b || !colors[color]) {
                        state.dispose(); return -1;
                    }
                    const range = document.createRange();
                    range.setStart(left, offsets[a]);
                    const end = offsets[b-1];
                    range.setEnd(right, end + (right.data.codePointAt(end) > 65535 ? 2 : 1));
                    const name = 'octo-' + token + '-' + color + (active ? '-focus' : '');
                    if (!owned.has(name)) {
                        const group = new Highlight();
                        group.priority = active ? 2 : 1;
                        owned.set(name, group);
                        css += '::highlight(' + name + '){background-color:' + colors[color] + ';color:#171e33;'
                            + (active ? 'text-decoration:underline;' : '') + '}';
                    }
                    owned.get(name).add(range);
                    if (active && !focus) focus = range;
                }
                sheet = new CSSStyleSheet();
                sheet.replaceSync(css);
                document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
                for (const [name, mark] of owned) CSS.highlights.set(name, mark);
                if (focus) {
                    focus.startContainer.parentElement.scrollIntoView({block:'nearest', behavior:'instant'});
                    const rect = focus.getBoundingClientRect();
                    window.scrollBy({top:rect.top - innerHeight * .35, behavior:'instant'});
                }
                nodes.length = 0;
                return ranges.length;
            } catch (_) { state.dispose(); return -2; }
        }
    };
    globalThis.__octoBoard = state;
    observer.observe(root, {childList:true, subtree:true, characterData:true, attributes:true,
        attributeFilter:['hidden','inert','aria-hidden','contenteditable','style','class','role']});
    return {text, clipped};
})()
""".replace("LIMIT", str(MAX_READABLE_CHARS)).replace("MAX_SELECTION", str(MAX_NOTE_QUOTE_CHARS))

CAPTURE = _SCAN.replace("CAPTURE", "true").replace("TOKEN", '""')


def scan() -> tuple[str, str]:
    token = secrets.token_hex(12)
    return token, _SCAN.replace("CAPTURE", "false").replace("TOKEN", json.dumps(token))


def paint(token: str, items: list[Target], results: list[QuoteCheck], focus: str) -> str:
    positions = [
        [result.start, result.end, target.color, bool(focus and target.note_id == focus)]
        for target, result in zip(items, results, strict=False)
        if result.status in {"exact", "normalized"} and 0 <= result.start < result.end <= MAX_READABLE_CHARS
    ]
    return (
        f"globalThis.__octoBoard?.token === {json.dumps(token)} ? "
        f"globalThis.__octoBoard.paint({json.dumps(positions)}, {json.dumps(COLORS)}) : -1"
    )
