"""Explicit top-frame capture for the foreground tab. The page never receives a query."""

from __future__ import annotations

import json
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote, urlsplit

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWebEngineCore import QWebEnginePage

from octobrowse.cortex.budget import MAX_DOM_NODES
from octobrowse.cortex.sources import Document, Kind, Passage, check_plain, safe_address
from octobrowse.readability import MAX_READABLE_CHARS, MAX_READABLE_TITLE_CHARS
from ..highlights import WORLD, LiveSource, research_url

if TYPE_CHECKING:
    from main import OctoBrowse

_RESTRICTED = re.compile(
    r"\b(?:sign[ _-]?in|log[ _-]?in|checkout|check out|enter passcode|one.time (?:code|password)|"
    r"verify (?:your )?(?:identity|account)|billing details|payment|credit card|bank transfer|"
    r"auth|oauth2?|authentication|reset password|two.factor|passkey|my account)\b", re.I
)


def _article(live: LiveSource) -> str:
    """Refuse common sensitive routes before accessing even the isolated top-frame reader."""
    safe_address(live.address)
    title = live.view.title() or "Untitled article"
    check_plain(title, MAX_READABLE_TITLE_CHARS)
    route = unquote(unquote(urlsplit(live.address).query)).replace("+", " ")
    if _RESTRICTED.search(title) or _RESTRICTED.search(route):
        raise ValueError("Choose a public web article outside account or payment pages.")
    return title


# The isolated world holds node references, a one-bit invalidation flag and
# integer offsets only. No overlay, event dispatch or injected page markup.
_CAPTURE = r"""
(() => {
    const tag = TAG, cap = CAP, maxVisits = VISITS;
    const denied = 'input[type="password" i],[autocomplete*="cc-" i],[autocomplete*="password" i],'
       + '[autocomplete*="one-time-code" i],[autocomplete~="username" i],input[name*="password" i],'
       + 'input[name*="cardnumber" i],input[name*="card-number" i],input[name*="card_number" i],'
       + 'form[action*="checkout" i],form[action*="login" i],form[action*="signin" i],'
       + 'form[action*="payment" i],form[action*="authorize" i],form[action*="purchase" i],'
       + 'input[name*="passcode" i],input[name*="securitycode" i],input[name*="cvv" i],'
       + 'input[name*="cvc" i],input[name*="otp" i],input[autocomplete~="webauthn" i],'
       + 'iframe[src*="stripe" i],iframe[src*="payment" i],iframe[src*="login" i],'
       + 'iframe[src*="checkout" i],iframe[src*="signin" i],iframe[src*="captcha" i],'
       + 'iframe[title*="payment" i],iframe[title*="card number" i],iframe[title*="sign in" i],'
       + '[data-stripe],[data-payment],[data-authentication],[data-credential],'
       + 'form[id*="login" i],form[id*="checkout" i],form[action*="oauth" i],'
       + '[aria-label*="password" i],[aria-label*="security code" i],[aria-label*="card number" i],'
       + '[aria-label*="one-time code" i],input[placeholder*="password" i],input[placeholder*="card number" i],'
       + 'input[id*="password" i],input[id*="cardnumber" i],input[id*="passcode" i],input[name*="passkey" i]';
    const doc = document;
    if (!doc.body || doc.body.isContentEditable || doc.designMode === 'on' || doc.querySelector(denied)) return null;
    const root = doc.querySelector('article,main,[role~="main" i]') || doc.body;
    // A role may have whitespace and fallback tokens. Exclude the whole
    // control subtree, including light-DOM text outside a native form.
    const controls = ['form','button','switch','listbox','option','checkbox','radio','radiogroup',
        'textbox','searchbox','combobox','spinbutton','slider','scrollbar','tab','tablist','treeitem',
        'menu','menuitem','menuitemradio','menuitemcheckbox','dialog','alertdialog']
        .map(role => '[role~="' + role + '" i]').join(',');
    const excluded = 'script,style,noscript,template,svg,canvas,object,embed,iframe,form,fieldset,button,'
      + 'input,textarea,select,option,label,output,datalist,[hidden],[inert],[aria-hidden~="true" i],'
      + 'summary,details:not([open]),[contenteditable],dialog,[aria-modal~="true" i],[aria-autocomplete],'
      + '[aria-pressed],[aria-checked],[aria-valuenow],[aria-valuetext],'
      + 'nav,footer,aside,[data-private],[data-sensitive],' + controls;
    const walk = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let count = 0, scanned = 0, text = '', last = null, offset = 0, clipped = false;
    const parts = [], visibility = new WeakMap();
    const deadline = performance.now() + 350;
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
        if (++count > maxVisits || scanned >= cap * 4 || offset >= cap ||
            (count % 64 === 0 && performance.now() > deadline)) { clipped = true; break; }
        const el = node.parentElement;
        if (!el || el.isContentEditable || el.closest(excluded)) continue;
        if (!el.getClientRects().length) continue;
        let visible = true, depth = 0;
        for (let e = el; e; e = e.parentElement) {
            if (++depth > 40) {visible = false; break;}
            if (visibility.has(e)) {visible = visibility.get(e); break;}
            const css = getComputedStyle(e);
            if (css.visibility !== 'visible' || css.opacity === '0' || css.display === 'none' ||
                css.contentVisibility === 'hidden' || css.fontSize === '0px') {visible = false; break;}
        }
        if (depth <= 40) visibility.set(el,visible);
        if (!visible) continue;
        const raw = node.data.slice(0, cap * 4 - scanned);
        scanned += raw.length;
        const line = raw.replace(/\s+/gu,' ').trim();
        if (!line) continue;
        const block = el.closest('p,li,pre,h1,h2,h3,h4,h5,h6,tr,blockquote,figcaption,div,section,article') || el;
        const sep = offset ? (last === block ? ' ' : '\n') : '';
        if (cap - offset <= sep.length) {clipped = true; break;}
        const chars = Array.from(line);
        const take = Math.min(cap - offset - sep.length, chars.length);
        text += sep + chars.slice(0,take).join('');
        parts.push([offset + sep.length, block]);
        offset += sep.length + take;
        last = block;
        if (take < chars.length || node.data.length > raw.length) {clipped = true; break;}
    }
    if (!text) return null;
    globalThis.__octoLab?.dispose();
    const address = location.href, body = doc.body, title = doc.title;
    let dirty = false;
    const watch = new MutationObserver(() => {dirty = true; watch.disconnect();});
    watch.observe(doc.documentElement, {subtree:true, childList:true, characterData:true, attributes:true,
        attributeFilter:['class','style','hidden','aria-hidden','type','autocomplete','contenteditable',
            'role','open','aria-modal','aria-autocomplete','aria-pressed','aria-checked','aria-valuenow','aria-valuetext',
            'data-private','data-sensitive','inert','src','name','action',
            'aria-label','title','id','placeholder','data-stripe','data-payment','data-authentication','data-credential']});
    // The observer covers the restricted selectors. Do not rescan a whole article on every timer tick.
    const valid = () => !dirty && !watch.takeRecords().length && doc.body === body &&
        root.isConnected && location.href === address && doc.title === title && doc.designMode !== 'on';
    globalThis.__octoLab = {
        tag,
        current: () => {if (!valid()) dirty = true; return !dirty;},
        jump: n => {
            if (!globalThis.__octoLab.current() || n < 0 || n >= offset) return false;
            const target = parts.slice().reverse().find(pair => pair[0] <= n);
            if (!target || !target[1].isConnected) return false;
            target[1].scrollIntoView({block:'center', behavior:'instant'});
            return true;
        },
        dispose: () => {dirty = true; watch.disconnect(); parts.length = 0; delete globalThis.__octoLab;}
    };
    return {text, clipped, tag};
})()
""".replace("VISITS", str(MAX_DOM_NODES)).replace("CAP", str(MAX_READABLE_CHARS))


def _script(token: str, operation: str) -> str:
    return f"Boolean(globalThis.__octoLab?.tag === {json.dumps(token)} && globalThis.__octoLab.{operation})"


def _dispose(live: LiveSource, tag: str) -> None:
    try:
        if live.page.lifecycleState() == QWebEnginePage.LifecycleState.Active and live.view.page() is live.page:
            live.page.runJavaScript(_script(tag, "dispose()"), WORLD)
    except RuntimeError:
        pass


@dataclass(frozen=True, slots=True)
class Binding:
    live: LiveSource
    tag: str
    key: str

    def valid(self, browser: OctoBrowse) -> bool:
        v, page = self.live.view, self.live.page
        try:
            return (not browser.shutting_down and browser.tabs.indexOf(v) >= 0 and v.page() is page
                    and v.property("private") is False and not v.property("loading") and bool(v.property("load_ok"))
                    and v.property("document_generation") == self.live.generation
                    and page.lifecycleState() == QWebEnginePage.LifecycleState.Active
                    and page.profile() is browser.profile_for_tab(False)
                    and research_url(v.url()) == self.live.address)
        except RuntimeError:
            return False


class Captures(QObject):
    """One capture in flight. Invalid sources cannot deliver a late result."""

    def __init__(self, browser: OctoBrowse, parent: QObject, invalidate: Callable[[str], None]) -> None:
        super().__init__(parent)
        self.browser = browser
        self.invalidate = invalidate
        self.links: dict[str, Binding] = {}
        self.pending: Binding | None = None
        self.polling: dict[str, float] = {}
        self.listeners: dict[str, Callable[..., None]] = {}
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.expired)
        self.failure: Callable[[Document | None], None] | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(700)
        self.timer.timeout.connect(self.audit)

    def cancel(self) -> None:
        self.timeout.stop()
        self.failure = None
        if self.pending:
            _dispose(self.pending.live, self.pending.tag)
            self.pending = None

    def expired(self) -> None:
        notify = self.failure
        self.cancel()
        if notify:
            notify(None)

    def discard(self, key: str) -> None:
        link = self.links.pop(key, None)
        if link:
            self.polling.pop(link.tag, None)
            slot = self.listeners.pop(link.tag, None)
            if slot:
                for name in ("loadStarted", "urlChanged", "renderProcessTerminated"):
                    try:
                        getattr(link.live.view, name).disconnect(slot)
                    except (RuntimeError, TypeError):
                        pass
            _dispose(link.live, link.tag)
        if not self.links:
            self.timer.stop()

    def clear(self) -> None:
        self.cancel()
        for key in tuple(self.links):
            self.discard(key)
        self.polling.clear()

    def invalid(self, link: Binding) -> None:
        if self.links.get(link.key) is link:
            self.discard(link.key)
            self.invalidate(link.key)

    def audit(self) -> None:
        for link in tuple(self.links.values()):
            if not link.valid(self.browser) or self.polling.get(link.tag, float("inf")) < time.monotonic():
                self.invalid(link)
            elif link.tag not in self.polling:
                self.polling[link.tag] = time.monotonic() + 5

                def done(current: Any, binding: Binding = link) -> None:
                    self.polling.pop(binding.tag, None)
                    if current is not True:
                        self.invalid(binding)

                link.live.page.runJavaScript(_script(link.tag, "current()"), WORLD, done)

    def request(self, owner: str, callback: Callable[[Document | None], None]) -> None:
        live = LiveSource.active(self.browser)
        if not live or live.page.lifecycleState() != QWebEnginePage.LifecycleState.Active:
            raise ValueError("Choose a loaded, awake standard web article.")
        title = _article(live)
        self.cancel()
        key = next((k for k, b in self.links.items() if b.live.view is live.view), secrets.token_hex(8))
        if key in self.links:
            self.invalid(self.links[key])
        link = Binding(live, secrets.token_hex(12), key)
        self.pending = link

        def received(data: Any) -> None:
            if self.pending is not link:
                _dispose(live, link.tag)
                return
            self.pending = None
            self.timeout.stop()
            self.failure = None
            if (not link.valid(self.browser) or live != LiveSource.active(self.browser) or not isinstance(data, dict)
                    or data.get("tag") != link.tag or not isinstance(data.get("text"), str)):
                _dispose(live, link.tag)
                callback(None)
                return
            try:
                if _article(live) != title:
                    raise ValueError("Article changed.")
                doc = Document(owner, key, Kind.LIVE, live.generation, title,
                               live.address, data["text"], time.time(), clipped=bool(data.get("clipped")))
            except ValueError:
                _dispose(live, link.tag)
                callback(None)
                return
            self.links[key] = link

            def navigated(*_args: Any) -> None:
                self.invalid(link)

            self.listeners[link.tag] = navigated
            for name in ("loadStarted", "urlChanged", "renderProcessTerminated"):
                getattr(live.view, name).connect(navigated)
            self.timer.start()
            callback(doc)

        self.failure = callback
        self.timeout.start(12_000)
        live.page.runJavaScript(_CAPTURE.replace("TAG", json.dumps(link.tag)), WORLD, received)

    def jump(self, part: Passage) -> bool:
        link = self.links.get(part.source.key)
        if not link or not link.valid(self.browser) or part.source.generation != link.live.generation:
            return False
        self.browser.tabs.setCurrentIndex(self.browser.tabs.indexOf(link.live.view))
        if LiveSource.active(self.browser) != link.live:
            return False
        link.live.page.runJavaScript(_script(link.tag, f"jump({int(part.start)})"), WORLD,
                                     lambda ok: self.invalid(link) if ok is not True else None)
        return True

    def check_all(self, then: Callable[[bool], None]) -> None:
        links = tuple(self.links.values())
        pending = {b.tag for b in links}
        if not pending:
            then(True)
            return

        def checked(b: Binding, ok: Any) -> None:
            if b.tag not in pending:
                return
            if ok is not True or self.links.get(b.key) is not b or not b.valid(self.browser):
                pending.clear()
                self.invalid(b)
                then(False)
                return
            pending.remove(b.tag)
            if not pending:
                then(True)

        for link in links:
            if not link.valid(self.browser):
                checked(link, False)
                return
            link.live.page.runJavaScript(_script(link.tag, "current()"), WORLD,
                                         lambda ok, b=link: checked(b, ok))
