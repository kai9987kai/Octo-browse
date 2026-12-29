"""Installed only in the isolated application world of a generated Reader tab."""

INSTALL = """
(() => {
    if (globalThis.__octoReader) return;
    const root = document.documentElement;
    const paragraphs = Array.from(document.querySelectorAll('article > p'));
    if (!paragraphs.length) return;
    let index = 0, guiding = false, pinnedY = null, frame = 0;

    function atReadingLine() {
        if (pinnedY !== null && Math.abs(scrollY - pinnedY) < 2) return index;
        pinnedY = null;
        if (scrollY <= 0) return 0;
        if (scrollY + innerHeight >= root.scrollHeight - 1) return paragraphs.length - 1;
        // The number of paragraphs can reach 40,000. Only probe logarithmically.
        let lo = 0, hi = paragraphs.length - 1;
        while (lo < hi) {
            const mid = (lo + hi) >> 1;
            if (paragraphs[mid].getBoundingClientRect().bottom < innerHeight * .33) lo = mid + 1;
            else hi = mid;
        }
        return lo;
    }
    function paint(n) {
        if (index !== n) paragraphs[index].classList.remove('current');
        index = n;
        paragraphs[n].classList.toggle('current', guiding);
    }
    function update() {
        frame = 0;
        if (guiding) paint(atReadingLine());
    }
    function schedule() {
        if (guiding && !frame) frame = requestAnimationFrame(update);
    }
    document.addEventListener('scroll', schedule, {passive:true});
    addEventListener('resize', schedule, {passive:true});
    document.addEventListener('click', event => {
        if (!guiding || !getSelection().isCollapsed) return;
        const n = paragraphs.indexOf(event.target);
        if (n >= 0) {
            paint(n);
            pinnedY = scrollY;
        }
    });
    globalThis.__octoReader = {
        style(values) {
            const n = atReadingLine();
            const old = paragraphs[n].getBoundingClientRect();
            const offset = scrollY > 0 ? old.top / old.height : null;
            for (const key of ['paper', 'font', 'width', 'spacing']) root.dataset[key] = values[key];
            root.style.setProperty('--size', values.size + 'px');
            if (offset !== null) {
                const rect = paragraphs[n].getBoundingClientRect();
                scrollBy({top:rect.top - offset * rect.height, behavior:'instant'});
            }
            paint(n);
            pinnedY = scrollY;
        },
        guide(on) {
            guiding = on;
            paint(atReadingLine());
        },
        move(delta, target, match) {
            const n = Math.max(0, Math.min(paragraphs.length - 1, target ?? (atReadingLine() + delta)));
            paint(n);
            let top = paragraphs[n].getBoundingClientRect().top;
            const node = paragraphs[n].firstChild;
            if (match && node?.nodeType === Node.TEXT_NODE &&
                    match[0] >= 0 && match[0] < match[1] && match[1] <= node.length) {
                const range = document.createRange();
                range.setStart(node, match[0]);
                range.setEnd(node, match[1]);
                const selection = getSelection();
                selection.removeAllRanges();
                selection.addRange(range);
                top = range.getBoundingClientRect().top;
            }
            scrollBy({top:top - Math.min(innerHeight * .24, 120), behavior:'instant'});
            pinnedY = scrollY;
        },
        position() {
            const distance = root.scrollHeight - innerHeight;
            return [atReadingLine(), distance > 1 ? Math.round(100 * scrollY / distance) : -1];
        },
        selection() {
            const s = getSelection();
            if (!s.rangeCount || s.isCollapsed) return [];
            const range = s.getRangeAt(0);
            function boundary(node, offset) {
                const p = (node.nodeType === Node.TEXT_NODE ? node.parentElement : node)?.closest?.('article > p');
                if (!p) return [-1, -1];
                const prefix = document.createRange();
                prefix.selectNodeContents(p);
                prefix.setEnd(node, offset);
                return [paragraphs.indexOf(p), Array.from(prefix.toString()).length];
            }
            return [...boundary(range.startContainer, range.startOffset),
                    ...boundary(range.endContainer, range.endOffset)];
        }
    };
})();
"""
