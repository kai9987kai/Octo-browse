"""Explicit, reversible query edits. Opaque values and fragments never go through a URL encoder."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from .link_basket import Basket, Destination, Entry, eligible

# Exact, lower-case, unescaped names only. An unfamiliar field makes
# the entire query ineligible, including possible signatures and keys.
TAGS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "utm_source_platform", "utm_creative_format", "utm_marketing_tactic",
    "fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid",
})
KEEP = frozenset({
    "q", "query", "search", "page", "p", "lang", "language", "locale", "sort", "order", "category",
    "tag", "id", "article", "item", "v", "t", "start", "end", "view", "edition", "date", "day",
})


@dataclass(frozen=True, slots=True)
class Proposal:
    index: int
    before: str
    target: Destination | None
    tags: tuple[str, ...]
    reason: str = ""

    @property
    def after(self) -> str:
        return self.target.address if self.target else self.before


@dataclass(frozen=True, slots=True)
class Revision:
    after: Basket
    edited: int
    removed: int
    grouped: int


def has_tags(basket: Basket) -> bool:
    """Visibility is cheap. Defer parsing and proposal validation until the user requests them."""
    for row in basket.checked:
        query = row.address.partition("#")[0].partition("?")[2]
        if query and any(part.partition("=")[0] in TAGS for part in query.split("&")):
            return True
    return False


def _propose(index: int, address: str) -> Proposal | None:
    main, fragment, tail = address.partition("#")
    path, marker, query = main.partition("?")
    if not marker or not query:
        return None
    parts = query.split("&")
    keys = [part.partition("=")[0] for part in parts]
    remove = tuple(key for key in keys if key in TAGS)
    if not remove:
        return None
    if (len(parts) > 64 or ";" in query or any("=" not in part for part in parts)
            or any(k not in TAGS and k not in KEEP for k in keys)):
        return Proposal(index, address, None, remove, "Unknown or ambiguous query. Kept intact.")
    stay = [part for key, part in zip(keys, parts, strict=True) if key in KEEP]
    after = path + ("?" + "&".join(stay) if stay else "") + fragment + tail
    if not eligible(after):
        return Proposal(index, address, None, remove, "Unsupported destination. Kept intact.")
    return Proposal(index, address, Destination(after), remove)


def preview(basket: Basket, *, check: Callable[[], None] | None = None,
            normalize: Callable[[str], str] = str) -> tuple[Proposal, ...]:
    """Never propose merging into an unchecked link, even if the same destination already exists."""
    protected = {row.target.navigation for row in basket.links if not row.checked}
    candidates = []
    for index, entry in enumerate(basket.links):
        if check:
            check()
        if not entry.checked:
            continue
        item = _propose(index, entry.address)
        if item:
            if item.target and item.target.navigation in protected:
                item = replace(item, target=None, reason="Would merge with an unchecked link. Kept intact.")
            elif item.target and normalize(item.after) != item.after:
                item = replace(item, target=None, reason="Different browser address. Kept intact.")
            candidates.append(item)
    return tuple(candidates)


def revise(basket: Basket, selected: Iterable[int]) -> Revision:
    """Recompute from the original list. Only selected, eligible rows may change."""
    return combine(basket, preview(basket), selected)


def combine(basket: Basket, proposals: tuple[Proposal, ...], selected: Iterable[int]) -> Revision:
    """Recalculate grouping for a change of selection in an already validated preview."""
    choices = set(selected)
    options = {p.index: p for p in proposals if not p.reason and p.target}
    if any(type(i) is not int or i not in options for i in choices):
        raise ValueError("Select eligible changes in the current list.")
    output: dict[tuple, Entry] = {}
    removed = 0
    for index, row in enumerate(basket.links):
        if index in choices:
            item = options[index]
            removed += len(item.tags)
            if row.address != item.before or not row.checked:
                raise ValueError("The addresses changed. Review again.")
            row = replace(row, target=item.target)
        key = row.target.navigation
        if key in output:
            first = output[key]
            if not first.checked or not row.checked:
                raise ValueError("An unchecked destination would change.")
            origins = tuple(dict.fromkeys(first.origins + row.origins))
            output[key] = replace(first, origins=origins, count=first.count + row.count)
        else:
            output[key] = row
    return Revision(Basket(tuple(output.values())), len(choices), removed, len(basket.links) - len(output))
