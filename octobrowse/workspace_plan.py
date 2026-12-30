"""Occurrence-aware workspace plans. Existing tabs are evidence of presence, never targets."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

from .evidence import source_identity
from .urls import INTERNAL_HTTPS_HOST
from .workspaces import MAX_WORKSPACE_TABS, normalize_workspaces


def address_key(address: str) -> tuple | None:
    """Keep anchors and empty query/fragment delimiters distinct for navigation."""
    identity = source_identity(address)
    if identity is None:
        return None
    scheme, host, _, credentials, *_ = identity
    if scheme not in {"http", "https"} or credentials is not None or str(host).rstrip(".") == INTERNAL_HTTPS_HOST:
        return None
    return (*identity, "?" in address.partition("#")[0], "#" in address, urlsplit(address).fragment)


@dataclass(frozen=True, slots=True)
class Present:
    position: int
    address: str
    sleeping: bool = False


@dataclass(frozen=True, slots=True)
class Place:
    title: str
    address: str
    pinned: bool
    partner: int | None
    present: Present | None

    @property
    def missing(self) -> bool:
        return bool(self.address) and self.present is None


@dataclass(frozen=True, slots=True)
class Opening:
    indices: tuple[int, ...]
    extra: tuple[int, ...]
    pairs: int
    singles_from_pairs: int


@dataclass(frozen=True, slots=True)
class Plan:
    places: tuple[Place, ...]

    @property
    def missing(self) -> tuple[int, ...]:
        return tuple(i for i, entry in enumerate(self.places) if entry.missing)

    @property
    def present(self) -> int:
        return sum(entry.present is not None for entry in self.places)

    @property
    def unavailable(self) -> int:
        return sum(not entry.address for entry in self.places)

    def related(self, index: int, *, pair: bool) -> tuple[int, ...]:
        """Select missing occurrences in the highlighted split or web origin."""
        if type(index) is not int or not 0 <= index < len(self.places):
            return ()
        anchor = self.places[index]
        key = address_key(anchor.address)
        if key is None:
            return ()
        if pair:
            if anchor.partner is None:
                return ()
            return tuple(i for i in self.missing if i in (index, anchor.partner))
        # Scheme, hostname and effective port. Never match a sibling subdomain
        # or treat a different scheme or non-default port as the same site.
        return tuple(i for i in self.missing
                     if (other := address_key(self.places[i].address)) and other[:3] == key[:3])

    def choose(self, indices: Iterable[int], *, complete_pairs: bool = False) -> Opening:
        """Only a separate opt-in can create a fresh copy of an existing partner.

        An unchecked missing tab stays unchecked, even when it has a selected partner.
        """
        checked = set()
        for index in indices:
            if type(index) is not int:
                raise ValueError("Choose only missing web tabs from this workspace.")
            checked.add(index)
        if not checked.issubset(self.missing):
            raise ValueError("Choose only missing web tabs from this workspace.")
        extra = set()
        if complete_pairs:
            for i in checked:
                partner = self.places[i].partner
                if partner is not None and self.places[partner].present is not None:
                    extra.add(partner)
        opened = checked | extra
        paired = sum(self.places[i].partner in opened for i in opened)
        singles = sum(self.places[i].partner is not None for i in opened) - paired
        return Opening(tuple(sorted(opened)), tuple(sorted(extra)), paired // 2, singles)


def _reserve(keys: list, partners: dict[int, int], missing: Counter) -> frozenset[int]:
    """Reserve the largest feasible set of complete missing splits (at most 25).

    A split consumes one missing occurrence per end, two for a self-pair.
    If every remaining occurrence of one end fits, taking the edge can
    displace at most one other edge. Otherwise try both choices, pruning
    when the first one meets the upper bound. Consider later pairs first
    so earlier occurrences can still match already-open tabs.
    """
    def solve(pairs, room):
        viable = [(i, j) for i, j in pairs if room[keys[i]] and room[keys[j]] > int(keys[i] == keys[j])]
        if not viable:
            return ()
        uses = Counter(keys[i] for pair in viable for i in pair)
        excess = sum(max(0, n - room[key]) for key, n in uses.items())
        if not excess:
            return tuple(viable)
        # Omitting one pair frees at most two oversubscribed positions.
        maximum = len(viable) - (excess + 1) // 2
        free = next((p for p in viable if any(uses[keys[k]] <= room[keys[k]] for k in p)), None)
        edge = free or viable[0]
        viable.remove(edge)
        rest = room.copy()
        for i in edge:
            rest[keys[i]] -= 1
        take = (edge,) + solve(viable, rest)
        if free or len(take) >= maximum:
            return take
        return max(take, solve(viable, room), key=len)

    edges = sorted(((i, j) for i, j in partners.items() if i < j), reverse=True)
    return frozenset(i for edge in solve(edges, missing) for i in edge)


def plan(workspace: dict, opened: Iterable[Present], *, excluded: frozenset[int] = frozenset()) -> Plan:
    """Match each eligible occurrence once and maximize complete new splits at that count."""
    records = normalize_workspaces([workspace])
    if not records or records[0]["tabs"] != workspace.get("tabs") or len(workspace["tabs"]) > MAX_WORKSPACE_TABS:
        raise ValueError("The saved tab list changed. Reopen Research Workspaces.")
    tabs = records[0]["tabs"]
    catalog: dict[tuple, deque[Present]] = defaultdict(deque)
    seen: set[int] = set()
    for tab in opened:
        if type(tab.position) is not int or tab.position < 0 or tab.position in seen:
            raise ValueError("Duplicate or invalid tab positions.")
        seen.add(tab.position)
        if (key := address_key(tab.address)) is not None:
            catalog[key].append(tab)
    partners: dict[int, int] = {}
    for i, tab in enumerate(tabs):
        if layout := tab.get("split"):
            j = layout["partner"]
            partners[i], partners[j] = j, i
    keys = [None if i in excluded else address_key(t["url"]) for i, t in enumerate(tabs)]
    counts = Counter(key for key in keys if key)
    required = Counter({key: max(0, count - len(catalog[key])) for key, count in counts.items()})
    reserved = _reserve(keys, partners, required)
    places = {}
    for i in sorted(range(len(tabs)), key=lambda number: number in partners):
        info, key = tabs[i], keys[i]
        queue = catalog[key] if key and i not in reserved else None
        # Do not display even a title or a user-info component for a rejected address.
        places[i] = Place(info["title"] if key else "", info["url"] if key else "", info["pinned"],
                          partners.get(i), queue.popleft() if queue else None)
    return Plan(tuple(places[i] for i in range(len(tabs))))
