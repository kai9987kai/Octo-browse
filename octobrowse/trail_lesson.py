"""Original, offline night-tram bulletin. All statements, people and locations are fictional."""

from __future__ import annotations

from .boards import Board, ResearchBoards
from .readability import ReadablePage
from .research import make_research_note
from .research_archive import ResearchLibrary
from .saved_pages import SavedPage

NIGHT = "https://night-line.example.test/weekend"
STATION = "https://station.example.test/platforms"
NOTICES = "https://notices.example.test/routes"
DEPARTURE = "The last tram leaves Alder Square at 23:40."
TICKETS = "Day tickets stay valid until midnight."
BIKES = "Bicycles travel free after 21:00."
RAMP = "The low-floor entrance is on platform 2."
BRIDGE = "Footbridge work starts on Friday."
RAIN = "The covered walkway is open all night."
TITLE = "The last tram home"


def lesson() -> tuple[ResearchLibrary, tuple[SavedPage, ...]]:
    """A correction, a return, a repeated sentence and a source with no saved copy."""
    records = (
        (NIGHT, "Last departure", DEPARTURE, "Check the revised time before we set out.", "Evidence"),
        (NIGHT, "Late tickets", TICKETS, "A line that disappeared and came back.", "Evidence"),
        (NIGHT, "Bike carriage", BIKES, "Bring a folding bike?", "Question"),
        (STATION, "Low-floor access", RAMP, "Which platform?", "Evidence"),
        (STATION, "Footbridge", BRIDGE, "Repeated in two notices. Find the right paragraph.", "Follow-up"),
        (NOTICES, "Covered route", RAIN, "No offline copy for this claim.", "Follow-up"),
    )
    board = Board(TITLE)
    notes = []
    for i, (url, title, quote, body, role) in enumerate(records):
        note = make_research_note(url, title, quote, body, "selection", 1_800_000_000 + i, f"night-{i}")
        board = board.add([note["id"]], role)
        notes.append(note)
    times = (
        (NIGHT, "Friday service", [DEPARTURE, TICKETS, BIKES]),
        (NIGHT, "Revised timetable", [DEPARTURE.replace("23:40", "23:15"), BIKES]),
        (STATION, "Refurbishment", [RAMP, BRIDGE]),
        (NIGHT, "Engineering update", [DEPARTURE.replace("23:40", "23:15"), "Bus 9 runs until 02:00."]),
        (STATION, "East concourse", [RAMP.replace("is on", "is\non"), BRIDGE, "Service notice", BRIDGE]),
        (NIGHT, "Weekend schedule", [DEPARTURE.replace("23:40", "23:15"), TICKETS]),
    )
    pages = tuple(
        SavedPage(i + 1, 1_800_000_000 + 86_400 * i,
                  ReadablePage("\n\n".join([title, *text]), title, url, method="article"))
        for i, (url, title, text) in enumerate(times)
    )
    return ResearchLibrary(tuple(notes), ResearchBoards((board,))), pages
