"""Read only ordinary visible top-frame tables. A cell jump must prove its original identity."""

from __future__ import annotations

import re
from dataclasses import dataclass

from octobrowse.cortex.budget import MAX_DOM_NODES
from octobrowse.tables import MAX_CAPTION, MAX_CELL, MAX_COLUMNS, MAX_ROWS, MAX_TABLES, MAX_TOTAL, Table

from .article_guard import CONTROL_GUARD, FRAME_GUARD

# Only local integer limits and a random capability enter this program. No cell text,
# file data, selector, URL or page-supplied script is interpolated into it.
_READER = r"""
(() => {
    "use strict";
    globalThis.__octoTables?.dispose();
    const key = "KEY", maxTables = LIMIT, cellChars = CELLCHARS, rowLimit = ROWLIMIT,
          colLimit = COLLIMIT, totalChars = TOTALCHARS, maxNodes = NODELIMIT;
    const safe = () => {
FRAME_GUARD
        return document.body && window.top === window;
    };
    if (!safe()) return null;
CONTROL_GUARD
    const list = document.getElementsByTagName('table');
    let visits, chars, deadline;
    const begin = () => {visits = chars = 0; deadline = performance.now() + 400;};
    const tick = () => {
        if (++visits > maxNodes || (visits % 32 === 0 && performance.now() > deadline)) throw 0;
    };
    const inspect = table => {
        if (!(table instanceof HTMLTableElement) || !document.body.contains(table)
            || table.closest(excluded) || table.parentElement?.closest('table')
            || table.matches('[role~="presentation" i],[role~="none" i]')) return null;
        const shown = el => {
            const s = getComputedStyle(el);
            return !el.isContentEditable && s.display !== 'none' && s.visibility === 'visible'
                && s.opacity !== '0' && s.fontSize !== '0px' && s.contentVisibility !== 'hidden'
                && s.clip === 'auto' && s.clipPath === 'none';
        };
        let depth = 0;
        for (let p = table; p; p = p.parentElement) {
            if (++depth > 48 || !shown(p)) return null;
        }
        const bounds = table.getBoundingClientRect();
        if (!bounds.height || !bounds.width || bounds.right + scrollX <= 0 || bounds.bottom + scrollY <= 0
            || bounds.left + scrollX >= document.documentElement.scrollWidth) return null;
        const walker = document.createTreeWalker(table, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            tick();
            if (node.nodeType === Node.TEXT_NODE) {
                if ((chars += node.length) > totalChars) throw 0;
            } else if (node.matches(excluded) || node.localName === 'table' || node.shadowRoot
                    || node.localName.includes('-') || !shown(node)) return null;
        }
        if (!table.rows.length || table.rows.length > rowLimit) return null;
        const caption = table.caption?.innerText || '';
        if (caption.length > CAPTIONLIMIT) return null;
        const rows = Array.from(table.rows).filter(row => row.parentElement !== table.tFoot);
        if (!rows.length) return null;
        let headers = table.tHead?.rows.length || 0;
        const cells = [], nodes = [];
        for (const [i,row] of rows.entries()) {
            if (row.cells.length > colLimit) return null;
            const block = [], original = [];
            let heading = row.cells.length > 0;
            for (const el of row.cells) {
                tick();
                const text = el.innerText;
                const box = el.getBoundingClientRect();
                if (!box.width || !box.height || text.length > cellChars || box.right + scrollX <= 0
                        || box.bottom + scrollY <= 0) return null;
                if (el.localName !== 'th' || /^(row|rowgroup)$/i.test(el.scope)) heading = false;
                const remaining = row.parentElement.rows.length - row.sectionRowIndex;
                const span = el.rowSpan || remaining;
                if (span < 1 || span > remaining) return null;
                block.push([text, span, el.colSpan]);
                original.push(el);
            }
            if (!i && !headers && heading && rows.length > 1) headers = 1;
            cells.push(block);
            nodes.push(original);
        }
        return {payload: {caption, headers, cells}, nodes, foot:table.tFoot?.rows.length || 0};
    };
    begin();
    const saved = new Map(), result = [];
    let skipped = 0, limited = false;
    for (let i = 0; i < maxTables; ++i) {
        const table = list.item(i);
        if (!table) break;
        let data;
        try { data = inspect(table); } catch { limited = true; break; }
        if (!data) {++skipped; continue;}
        result.push([i, data.payload, data.foot]);
        saved.set(i, {table, nodes:data.nodes, text:JSON.stringify(data.payload), foot:data.foot});
    }
    limited = limited || !!list.item(maxTables);
    const jump = (i, r, c) => {
        const prior = saved.get(i);
        if (!prior || !safe() || list.item(i) !== prior.table) return false;
        begin();
        try {
            const current = inspect(prior.table);
            if (!current || current.foot !== prior.foot || JSON.stringify(current.payload) !== prior.text
                    || current.nodes.some((row,y) => row.some((el,x) => prior.nodes[y]?.[x] !== el))) return false;
            const target = current.nodes[r]?.[c];
            if (!target || prior.nodes[r]?.[c] !== target) return false;
            target.scrollIntoView({block:'center', inline:'center', behavior:'instant'});
            return true;
        } catch { return false; }
    };
    if (result.length) {
        // Also release references when the document is frozen before Qt can call dispose.
        const dispose = () => {
            saved.clear();
            window.removeEventListener('pagehide', dispose, true);
            document.removeEventListener('freeze', dispose, true);
            if (globalThis.__octoTables?.key === key) delete globalThis.__octoTables;
        };
        globalThis.__octoTables = {key, jump, dispose};
        window.addEventListener('pagehide', dispose, true);
        document.addEventListener('freeze', dispose, true);
    }
    return [key, result, skipped, limited];
})()
"""


def _key(key: str) -> str:
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{32}", key):
        raise ValueError("Invalid table session.")
    return key


def capture(key: str) -> str:
    script = _READER.replace("FRAME_GUARD", FRAME_GUARD).replace("CONTROL_GUARD", CONTROL_GUARD)
    for name, value in (("KEY", _key(key)), ("CAPTIONLIMIT", MAX_CAPTION), ("CELLCHARS", MAX_CELL),
                        ("ROWLIMIT", MAX_ROWS), ("COLLIMIT", MAX_COLUMNS), ("TOTALCHARS", MAX_TOTAL),
                        ("NODELIMIT", MAX_DOM_NODES), ("LIMIT", MAX_TABLES)):
        script = script.replace(name, str(value))
    return script


def dispose(key: str) -> str:
    return f'if(globalThis.__octoTables?.key==="{_key(key)}") globalThis.__octoTables.dispose(); void 0'


def jump(key: str, index: int, row: int, cell: int) -> str:
    if any(type(i) is not int or not 0 <= i < n for i, n in (
            (index, MAX_TABLES), (row, MAX_ROWS), (cell, MAX_COLUMNS))):
        raise ValueError("Invalid position.")
    return f'globalThis.__octoTables?.key==="{_key(key)}" && globalThis.__octoTables.jump({index},{row},{cell})'


@dataclass(frozen=True, slots=True)
class Item:
    index: int
    table: Table
    footers: int


@dataclass(frozen=True, slots=True)
class Scan:
    items: tuple[Item, ...]
    skipped: int
    limited: bool


def parse(key: str, payload: object) -> Scan:
    if (not isinstance(payload, list) or len(payload) != 4 or payload[0] != _key(key)
            or not isinstance(payload[1], list) or type(payload[2]) is not int
            or not 0 <= payload[2] <= MAX_TABLES - len(payload[1]) or type(payload[3]) is not bool):
        raise ValueError("Choose a loaded public page without account, payment or password controls.")
    items, skipped, previous = [], payload[2], -1
    for row in payload[1]:
        if (not isinstance(row, list) or len(row) != 3 or type(row[0]) is not int
                or not previous < row[0] < MAX_TABLES or type(row[2]) is not int or not 0 <= row[2] < MAX_ROWS):
            raise ValueError("Invalid table response.")
        previous = row[0]
        try:
            items.append(Item(row[0], Table.decode(row[1]), row[2]))
        except ValueError:
            skipped += 1
    return Scan(tuple(items), skipped, payload[3])
