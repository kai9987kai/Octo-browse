"""Top-frame Page Map reader in Qt's isolated world. No selectors, text or URLs come from another page."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from octobrowse.cortex.budget import MAX_DOM_NODES
from octobrowse.landmarks import MAX_BLOCK_CHARS, MAX_BLOCKS, READ_LINE, Block, Layout, Outline, coordinate
from octobrowse.readability import MAX_READABLE_CHARS
from .article_guard import CONTROL_GUARD, FRAME_GUARD, WATCH_ATTRIBUTES

# A document owns one map. Hold nodes, not a second text or HTML copy.
# Recheck both the document and the measured layout before each movement.
_READ = r"""
(() => {
    "use strict";
    globalThis.__octoMap?.dispose();
    const tag = TAG, cap = CAP, maxNodes = NODES, maxBlocks = BLOCKS, maxChars = CHARS;
FRAME_GUARD
CONTROL_GUARD
    const root = doc.scrollingElement, body = doc.body, address = location.href;
    if (!root || doc !== top.document || !root.clientHeight) return null;
    const selector = 'h1,h2,h3,h4,h5,h6,[role~="heading" i],p,li,pre,blockquote,dt,dd,figcaption';
    const known = new WeakMap();
    const visible = el => {
        const visited = [];
        let ok = true;
        for (let e = el; e; e = e.parentElement) {
            if (known.has(e)) { ok = known.get(e); break; }
            if (visited.length >= 48) return false;
            visited.push(e);
            const s = getComputedStyle(e);
            if (e.isContentEditable || s.display === 'none' || s.visibility !== 'visible'
                    || s.opacity === '0' || s.fontSize === '0px' || s.contentVisibility === 'hidden'
                    || s.position === 'fixed' || s.position === 'sticky'
                    || (e !== root && e !== body && s.overflowY !== 'visible'
                        && e.scrollHeight > e.clientHeight + 1)) { ok = false; break; }
        }
        for (const e of visited) known.set(e, ok);
        return ok;
    };
    const walk = doc.createTreeWalker(body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    const rows = new Map(), deadline = performance.now() + 400;
    let visits = 0, scanned = 0, limited = false;
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
        if (++visits > maxNodes || (visits % 64 === 0 && performance.now() > deadline)) {
            limited = true; break;
        }
        if (n.nodeType !== Node.TEXT_NODE) continue;
        const el = n.parentElement;
        if (!el || el.closest(excluded) || !visible(el)) continue;
        const block = el.closest(selector);
        if (!block || !el.getClientRects().length) continue;
        if (n.length > maxChars || (scanned += n.length) > cap * 3) {
            rows.delete(block); limited = true; break;
        }
        const text = (rows.get(block) || '') + n.data;
        if (text.length > maxChars) { rows.delete(block); limited = true; break; }
        if (!rows.has(block) && rows.size >= maxBlocks) { limited = true; break; }
        rows.set(block, text);
    }
    const blocks = [], nodes = [];
    let used = 0;
    for (const [node, raw] of rows) {
        const value = raw.replace(/\s+/gu, ' ').trim();
        if (!value) continue;
        const r = node.getBoundingClientRect();
        if (!r.width || !r.height || r.right <= 0 || r.left >= root.scrollWidth) continue;
        if ((used += value.length) > cap) { limited = true; break; }
        const level = /^H[1-6]$/.test(node.tagName) ? +node.tagName[1]
            : node.matches('[role~="heading" i]') ? Math.min(6, Math.max(1, +node.ariaLevel || 2)) : 0;
        nodes.push(node);
        blocks.push([value, level]);
    }
    if (!nodes.length) return null;
    let stale = false, revision = 0, last = null, measured = 0;
    const dispose = () => {
        stale = true;
        watch.disconnect();
        nodes.length = 0;
        if (globalThis.__octoMap?.tag === tag) delete globalThis.__octoMap;
    };
    const watch = new MutationObserver(dispose);
    watch.observe(doc.documentElement, {subtree:true, childList:true, characterData:true, attributes:true,
        attributeFilter:WATCH_ATTRIBUTES});
    const valid = () => !stale && !watch.takeRecords().length && doc.body === body &&
        root === doc.scrollingElement && location.href === address && doc.designMode !== 'on';
    const measure = (idle = false) => {
        if (!valid()) {dispose(); return null;}
        const h = root.clientHeight, width = root.clientWidth, extent = Math.max(0, root.scrollHeight - h);
        const position = Math.max(0, Math.min(extent, root.scrollTop));
        // A stationary validity check needn't read every rectangle. Always take
        // fresh measurements on scroll, jumps and layout changes.
        if (idle && last && width === last.width && h === last.h && extent === last.extent
                && position === last.position && performance.now() - measured < 4000) return last;
        const tops = [];
        for (const el of nodes) {
            const rect = el.getBoundingClientRect();
            if (!el.isConnected || !rect.width || !rect.height) {dispose(); return null;}
            tops.push(Math.round((rect.top + root.scrollTop) * 8) / 8);
        }
        if (!last || last.h !== h || last.width !== width || last.extent !== extent
                || tops.some((v, i) => v !== last.tops[i])) ++revision;
        last = {h, extent, width, tops, revision, position};
        measured = performance.now();
        return last;
    };
    const sample = (previous, idle) => {
        const result = measure(idle);
        if (result && previous === revision) return {revision, position:result.position};
        return result;
    };
    const move = (expected, top, index) => {
        const now = measure();
        if (!now) return null;
        if (expected !== null && expected !== now.revision) return {resized:true};
        const target = index === null ? top : now.tops[index] - now.h * LINE;
        if (!Number.isFinite(target)) return null;
        root.scrollTo({top:Math.max(0, Math.min(now.extent, target)), left:root.scrollLeft, behavior:'instant'});
        const position = Math.max(0, Math.min(now.extent, root.scrollTop));
        return {before:now.position, landed:{revision, position}};
    };
    globalThis.__octoMap = {tag, dispose, measure:sample, move};
    const layout = measure();
    return layout && {tag, blocks, limited, layout};
})()
"""
_READ = (_READ.replace("FRAME_GUARD\n", FRAME_GUARD).replace("CONTROL_GUARD\n", CONTROL_GUARD)
         .replace("WATCH_ATTRIBUTES", WATCH_ATTRIBUTES).replace("CAP", str(MAX_READABLE_CHARS))
         .replace("NODES", str(MAX_DOM_NODES)).replace("BLOCKS", str(MAX_BLOCKS))
         .replace("CHARS", str(MAX_BLOCK_CHARS)).replace("LINE", str(READ_LINE)))


def _key(token: str) -> str:
    if not re.fullmatch("[a-f0-9]{32}", token):
        raise ValueError("Invalid map ID.")
    return json.dumps(token)


def capture(token: str) -> str:
    return _READ.replace("TAG", _key(token))


def _call(token: str, method: str) -> str:
    return f"globalThis.__octoMap?.tag === {_key(token)} ? globalThis.__octoMap.{method} : null"


def dispose(token: str) -> str:
    return _call(token, "dispose()")


def _revision(value: int) -> int:
    if type(value) is not int or not 1 <= value <= 2**31 - 1:
        raise ValueError("Invalid layout version.")
    return value


def measure(token: str, revision: int, *, idle: bool = False) -> str:
    return _call(token, f"measure({_revision(revision)}, {'true' if idle is True else 'false'})")


def move(token: str, *, revision: int | None = None, top: float = 0, row: int | None = None) -> str:
    if row is not None and (type(row) is not int or not 0 <= row < MAX_BLOCKS):
        raise ValueError("Invalid passage.")
    version = _revision(revision) if revision is not None else None
    args = json.dumps([version, coordinate(top), row], allow_nan=False)
    return _call(token, f"move(...{args})")


@dataclass(frozen=True, slots=True)
class Sample:
    layout: Layout
    top: float
    revision: int

    @classmethod
    def read(cls, data: object, count: int, previous: Sample | None = None) -> Sample:
        if not isinstance(data, dict):
            raise ValueError("The page changed.")
        revision = _revision(data.get("revision"))
        top = coordinate(data.get("position"))
        if previous and revision == previous.revision:
            layout = previous.layout
        else:
            points = data.get("tops")
            if not isinstance(points, list) or len(points) != count:
                raise ValueError("Page layout unavailable.")
            layout = Layout(coordinate(data.get("h")), coordinate(data.get("extent")), tuple(map(coordinate, points)))
        if not 0 <= top <= layout.extent:
            raise ValueError("Invalid scroll offset.")
        return cls(layout, top, revision)


def parse(token: str, data: object) -> tuple[Outline, Sample]:
    if not isinstance(data, dict) or not token or data.get("tag") != token:
        raise ValueError("No eligible text. Use a public article with visible headings or paragraphs.")
    rows = data.get("blocks")
    if (not isinstance(rows, list) or len(rows) > MAX_BLOCKS
            or any(not isinstance(r, list) or len(r) != 2 for r in rows)):
        raise ValueError("Invalid page outline.")
    outline = Outline(tuple(Block(*r) for r in rows), data.get("limited"))
    return outline, Sample.read(data.get("layout"), len(rows))
