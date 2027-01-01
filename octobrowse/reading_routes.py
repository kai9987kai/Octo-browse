"""Count and preview shortest sets of saved editions around the reader's explicit choices."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .reading_plan import ReadingPlan
from .saved_pages import MAX_COPIES


@dataclass(frozen=True, slots=True)
class Routes:
    """The preview is one optimum. Counts include all ties before choosing this preview."""

    preview: ReadingPlan
    total: int
    through: tuple[int, ...]

    def label(self, v: int) -> str:
        if type(v) is not int or not 0 <= v < len(self.through):
            raise ValueError("Choose a save in the plan.")
        if self.through[v] == self.total:
            return "Every shortest plan"
        return "Some shortest plans" if self.through[v] else "One extra visit"

    def text(self) -> str:
        """Local edition numbers only, in the order of the current interval."""
        lines = [self.preview.text(), "", f"Shortest plans with these choices   ·   {self.total:,}"]
        for v, count in enumerate(self.through):
            lines.append(f"v{v + 1}   ·   {self.label(v)}   ·   {count:,} of {self.total:,}")
        return "\n".join(lines)


def _limits(plan: ReadingPlan) -> list[int]:
    """Furthest possible successor for each visit. A step must not skip an entire requirement."""
    end = plan.versions - 1
    limits = [end] * plan.versions
    if len(plan.rules) > end - 1:
        raise ValueError("Too many requirements.")
    for rule in plan.rules:
        if not 0 < rule.first <= rule.last < end:
            raise ValueError("Invalid reading interval.")
        previous = rule.first - 1
        limits[previous] = min(limits[previous], rule.last)
    for visit in plan.included:
        limits[visit - 1] = visit
    # Every deadline whose start is after i also applies at i-1.
    for i in range(end - 1, 0, -1):
        limits[i - 1] = min(limits[i - 1], limits[i])
    return limits


def routes(current: ReadingPlan, include: tuple[int, ...]) -> Routes:
    """Find the fewest visits including all requested saves. No enumeration of complete plans.

    Versions are vertices in a directed acyclic graph. An edge i -> j is legal precisely when
    i < j <= limits[i]. Count shortest prefixes and suffixes independently. For display, prefer
    to retain the most existing stops, then the latest first difference. Memory is linear.
    At the library limit of 250 saves each pass visits at most 31,125 edges.
    """
    n = current.versions
    if type(n) is not int or not 2 <= n <= MAX_COPIES:
        raise ValueError("Choose a valid interval.")
    constrained = current.including(include)
    limits = _limits(constrained)
    left, right = [n] * n, [n] * n
    prefixes, suffixes = [0] * n, [0] * n
    left[0] = right[-1] = 0
    prefixes[0] = suffixes[-1] = 1
    for i in range(n - 1):
        distance = left[i] + 1
        for j in range(i + 1, limits[i] + 1):
            if distance < left[j]:
                left[j], prefixes[j] = distance, prefixes[i]
            elif distance == left[j]:
                prefixes[j] += prefixes[i]

    old = set(current.stops)
    common = [0] * n
    successor = [0] * n
    for i in range(n - 2, -1, -1):
        for j in range(i + 1, limits[i] + 1):
            distance = right[j] + 1
            if distance > right[i]:
                continue
            if distance < right[i]:
                right[i], suffixes[i] = distance, 0
                successor[i] = j
            suffixes[i] += suffixes[j]
            # Later j wins a tie. This decision never changes a path count.
            if common[j] >= common[successor[i]]:
                successor[i] = j
        common[i] = common[successor[i]] + int(i in old)

    through = tuple(prefixes[i] * suffixes[i] if left[i] + right[i] == left[-1] else 0 for i in range(n))
    stops = [0]
    while stops[-1] < n - 1:
        stops.append(successor[stops[-1]])
    if len(stops) != len(constrained.stops) or left[-1] + 1 != len(stops) or prefixes[-1] != suffixes[0]:
        raise ValueError("Could not verify these choices.")
    return Routes(replace(constrained, stops=tuple(stops)), prefixes[-1], through)
