"""Original, fictional harbour notices. Never load any of the example addresses."""

from .readability import ReadablePage
from .saved_pages import SavedPage

FERRY = "https://crossing.example.test/cedar"
SHUTTLE = "https://shuttle.example.test/express"
PIER = "https://harbour.example.test/cedar"
FIELD = "Crossing time"
TITLE = "The island crossing"


def notices() -> tuple[SavedPage, ...]:
    """A unit rewrite, a reduction, two gaps, and two alternatives at another source."""
    data = (
        (FERRY, "The first timetable", "1.5 h", "£4.50", "18:00", "75%"),
        (FERRY, "A new timetable layout", "90 min", "£4.50", "18:00", "75%"),
        (SHUTTLE, "Express service", "50 min", "£7", "19:00", "20%"),
        (FERRY, "Shorter route", "75 min", "GBP 4.50", "18:15", "60%"),
        (FERRY, "Crews are checking the new route", "", "£5", "18:15", "45%"),
        (FERRY, "Two weekend sailings", "65 min\n\nEvening\n\nCrossing time: 80 min", "£5", "18:30", "55%"),
        (SHUTTLE, "Island Express", "1 h", "£6.50", "19:30", "50%"),
        (FERRY, "Service resumes", "60 minutes", "£5", "18:30", "60%"),
        (FERRY, "Cedar Ferry", "55 min", "£5.25", "18:45", "40%"),
    )
    papers = []
    for i, (url, title, duration, fare, sailing, capacity) in enumerate(data, 1):
        text = [title, "Route to Cedar Island. Fictional passenger bulletin."]
        if duration:
            text.append(f"{FIELD}: {duration}")
        text.extend([f"Adult fare: {fare}", f"Last departure: {sailing}", f"Seats available: {capacity}"])
        papers.append(SavedPage(i, 1_781_568_000 + 86400 * i,
                                ReadablePage("\n\n".join(text), title, url, method="article")))
    return tuple(papers)
