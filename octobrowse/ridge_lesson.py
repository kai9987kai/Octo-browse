"""Six fictional, original museum guides. The example never needs an account or a real page."""

from __future__ import annotations

from .readability import ReadablePage
from .saved_pages import SavedPage

RIDGE = "https://ridge.example.test/guide"
TITLE = "Ridge Line · Museum railway"
GLASS = "The glass carriage runs on Sundays. Look for a blue star on its door."
FOLD = "Take a folded paper ticket from the brass tray."
TURN = "The upper gallery displays signal flags from the first winter service."
VAULT = "A glass case holds a clock that lost a minute on every climb."
TEMPORARY = "The paper lanterns are here for the midsummer exhibition only."
GLASS_NOTICE = "The glass carriage is in the workshop this month."
PLAN = "A map of the ridge"
CAR = "The carriage shed"
GALLERY = "Inside the station"
SUMMIT = "At the summit"
CLOCK = "The clock room"
ATELIER = "The print room"
HEADING = "Field notes"
PROLOGUE = (
    "Two rails trace the slope above a miniature port. One carriage rises into the light as the other "
    "disappears behind a line of painted pines."
)
PRINT = "The old ticket press still uses the outline of a swallow to mark the return journey."
SUMMIT_TEXT = (
    "At the window, line up the white dots on the glass with the three peaks. The smallest peak "
    "is the only one with a weather vane."
)
NOTES = "Compare the stamped time on the ticket with the time drawn by the station artist."
ENLARGED = (
    "The large model is back in the map room. A hand-painted strip of cloud can be drawn across the hills. "
    "At each end of the strip a tiny boat marks a different tide."
)
HEADINGS = frozenset({PLAN, CAR, GALLERY, SUMMIT, CLOCK, ATELIER, HEADING})


def chapters(number: int) -> tuple[tuple[str, tuple[str, ...]], ...]:
    if type(number) is not int or not 1 <= number <= 6:
        raise ValueError("Choose a guide from 1 to 6.")
    glass = GLASS if number in (1, 2, 5, 6) else GLASS_NOTICE
    exhibits = (TURN, VAULT) if number <= 4 else (VAULT, TURN)
    return (
        (PLAN, (PROLOGUE, ENLARGED) if number >= 3 else (PROLOGUE,)),
        (CAR, (glass, "Journey time: 18 min" if number <= 4 else "Journey time: 15 min")),
        (HEADING, (FOLD,)),
        (GALLERY, exhibits + ((TEMPORARY,) if 2 <= number <= 4 else ())),
        (CLOCK, ("A dial cut from a single sheet of copper turns once for every twelve journeys.",)),
        (ATELIER, (PRINT, FOLD) if number in (2, 3, 6) else (PRINT,)),
        (HEADING, (NOTES,)),
        (SUMMIT, (SUMMIT_TEXT,)),
    )


def guides() -> tuple[SavedPage, ...]:
    def guide(i: int) -> SavedPage:
        body = "\n\n".join(part for heading, lines in chapters(i) for part in (heading, *lines))
        page = ReadablePage(body, TITLE, RIDGE, byline="Fictional field guide", language="en",
                            method="example:ridge")
        return SavedPage(i, 1_749_945_600 + (i - 1) * 604_800, page)

    return tuple(guide(i) for i in range(1, 7))
