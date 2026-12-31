"""Exercise reviewed destinations and tag edits against independent, deterministic lists. No web view is created."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from PyQt6.QtCore import QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.campaign_tags import preview, revise  # noqa: E402
from octobrowse.link_basket import Basket, Edits  # noqa: E402
from octobrowse_ui.basket_review import normalized, open_selected, review  # noqa: E402

SITE = "https://guide.example.test/"
LINKS = (
    SITE, SITE + "?", SITE + "#", SITE + "?#", SITE + "#a", SITE + "#A", SITE + "?q=2",
    SITE + "?q=2#", SITE + "?q=2#b", "http://guide.example.test/", "https://guide.example.test:8443/",
    SITE + "a", SITE + "A", SITE + "left?x=2&y=3", SITE + "left?y=3&x=2",
)
# Explicit equivalences. Each group contributes at most one missing destination.
OPEN = (
    (0, "https://GUIDE.example.test:443"), (1, "https://guide.example.test?"), (2, "https://guide.example.test#"),
    (4, SITE + "#a"), (7, SITE + "?q=2#"), (9, "http://GUIDE.example.test:80"), (14, LINKS[14]),
)
REJECT = ("about:blank", "file:///local", "javascript:void(0)", "https://octobrowse.local/",
          "http://u:p@example.test/", "https://site.test:91000/", "https://site.test/bad%")
PRIVATE_URL = LINKS[5]


class Tab:
    def __init__(self, profile, address, sleeping=False, private=False):
        self.address = address
        self.private = private
        self.generation = 1
        state = QWebEnginePage.LifecycleState
        self.web = SimpleNamespace(profile=lambda: profile, lifecycleState=lambda: state.Frozen if sleeping
                                   else state.Active)

    def property(self, name):
        return {"private": self.private, "document_generation": self.generation}.get(name)

    def page(self):
        if self.private:
            raise ValueError("Unexpected private page read.")
        return self.web

    def url(self):
        if self.private:
            raise ValueError("Unexpected private address read.")
        return QUrl(self.address)


def fixture(present):
    profile = SimpleNamespace(isOffTheRecord=lambda: False)
    tabs = [Tab(profile, "about:blank"), Tab(None, PRIVATE_URL, private=True)]
    tabs.extend(Tab(profile, url, sleeping=i % 2 == 0) for i, url in present)
    loaded = []

    def record(url, title, private, *, activate):
        if private is not False or activate is not False:
            raise ValueError("An unexpected navigation was requested.")
        loaded.append(url.toString())

    browser = SimpleNamespace(
        shutting_down=False, tabs=SimpleNamespace(count=lambda: len(tabs), widget=tabs.__getitem__,
                                                  page_fullscreen=False),
        profile_for_tab=lambda _: profile, current_browser=lambda: tabs[0], _add_web_tab=record,
        is_internal_url=lambda url: url == "about:blank", save_settings=lambda: True,
        saved_pages=SimpleNamespace(version_catalog=tuple),
    )
    return browser, loaded, tabs


def navigation():
    raw = (*LINKS, *REJECT, "https://GUIDE.example.test:443", "http://guide.example.test:80/", LINKS[5])
    basket, receipt = Basket().collect(raw, "Pasted", normalized)
    if basket.urls != LINKS or len(receipt.rejected) != len(REJECT) or receipt.duplicates != 3:
        raise ValueError("Unexpected ingestion result.")
    trace = hashlib.sha256()
    issued = stale = cases = 0
    for mask in range(1 << len(OPEN)):
        present = [pair for j, pair in enumerate(OPEN) if mask & (1 << j)]
        seen = {i for i, _ in present}
        for rule in ("all", "even", "odd"):
            selected = [i for i in range(len(LINKS)) if rule == "all" or (rule == "even") == (i % 2 == 0)]
            expected = tuple(LINKS[i] for i in selected if i not in seen)
            draft = basket.select(selected)
            browser, requests, tabs = fixture(present)
            plan = review(browser)
            if requests or plan.missing(draft) != expected:
                raise ValueError(f"Incorrect missing links in state {mask}, {rule}.")
            open_selected(browser, draft, plan, expected)
            if tuple(requests) != expected:
                raise ValueError("Different destinations or order.")
            trace.update(json.dumps([mask, rule, requests], separators=(",", ":")).encode() + b"\n")
            issued += len(requests)
            cases += 1
            # Nothing can be sent from the same plan once a participating tab has navigated.
            if present:
                tabs[-1].generation += 1
                requests.clear()
                try:
                    open_selected(browser, draft, plan, expected)
                except ValueError:
                    stale += 1
                else:
                    raise ValueError("Reused a stale confirmation.")
                if requests:
                    raise ValueError("Partial load with a stale confirmation.")
    return {"cases": cases, "recorded_targets": issued, "stale_rejected": stale, "duplicates": receipt.duplicates,
            "excluded": len(receipt.rejected), "trace_sha256": trace.hexdigest()}


def tag_cases():
    tags = ("utm_source=news", "utm_campaign=spring&utm_medium=post", "gclid=abc", "fbclid=a&fbclid=b")
    keep = ("", "q=two+words", "page=2&lang=es", "tag=one&tag=two&start=0", "q=a%26b%3Dc&view=")
    fragments = ("", "#", "#section", "#?utm_source=part")
    for tag, retained, frag, leading in product(tags, keep, fragments, (True, False)):
        parts = [tag, retained] if leading else [retained, tag]
        if not retained and not leading:
            continue  # Identical input when only the campaign field exists.
        raw = SITE + "?" + "&".join(p for p in parts if p) + frag
        expected = SITE + ("?" + retained if retained else "") + frag
        yield raw, expected, True, bool(retained)
    opaque = ("signature=123", "token=x", "expires=42", "auth=y", "unknown=2", "", "q=1;b=2", "q", "%71=2")
    for tag, other, frag in product(tags, opaque, fragments):
        raw = SITE + "?" + tag + "&" + other + frag
        yield raw, raw, False, True
    for other, frag in product(("q=utm_id", "UTM_SOURCE=x", "query=1", ""), fragments):
        raw = SITE + "?" + other + frag
        yield raw, raw, False, True


def campaign():
    trace = hashlib.sha256()
    arms = {name: Counter(exact=0, incorrect=0, missed_cleanups=0, retained_lost=0, ineligible_rewritten=0)
            for name in ("keep", "drop_query", "reviewed")}
    counts = Counter()
    for raw, expected, allowed, retained in tag_cases():
        original, _ = Basket().collect([raw], "Pasted")
        edits = Edits()
        edits.update(original)
        changes = preview(original)
        proposed = revise(original, [p.index for p in changes if not p.reason]).after
        if original != proposed:
            edits.update(proposed)
            edits.undo()
        if edits.current != original:
            raise ValueError("Undo did not restore the link.")
        counts["eligible" if allowed else "protected"] += 1
        head, marker, fragment = raw.partition("#")
        results = (raw, head.partition("?")[0] + marker + fragment, proposed.urls[0])
        trace.update(json.dumps([raw, expected, results], separators=(",", ":")).encode() + b"\n")
        for result, arm in zip(results, arms.values(), strict=True):
            arm["exact" if result == expected else "incorrect"] += 1
            arm["missed_cleanups"] += allowed and result == raw
            arm["ineligible_rewritten"] += not allowed and result != raw
            arm["retained_lost"] += (retained and result not in (raw, expected))
    return {"groups": counts, "arms": arms, "trace_sha256": trace.hexdigest()}


def study():
    checks = navigation()
    tags = campaign()
    return {"navigation": checks, "tags": tags, "met_targets": not tags["arms"]["reviewed"]["incorrect"]}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    options = cli.parse_args()
    result = study()
    if options.verify:
        if result != json.loads((ROOT / "docs/numbers/links.json").read_bytes()):
            raise SystemExit("Different link or tag comparison.")
        print("Confirmed exact targets, stale dismissal and conservative query edits.")
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
