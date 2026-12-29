"""Original fictional source material for the offline Lab."""

from __future__ import annotations

from .sources import Document, Kind, Selection, SourceType

QUESTION = "How many nests did the harbor survey record in May?"
REPORT_A = """On the east jetty, volunteers counted nesting pairs at sunrise.

The harbor survey recorded 42 nests in May 2026. The tally includes the outer rocks.

A second visit is planned after the spring tide. The original field sheets are held at the station."""
REPORT_B = """The harbor survey recorded 37 nests in May 2026. The paper reports the jetty total only.

The newsletter lists a correction for a different site upriver. It does not give a map of the harbor survey.

The editor invites readers to check which boundaries the count used before comparing totals."""
FOLLOW_UP = "Check the original tally sheet and whether both counts include the outer rocks."


def tutorial(owner: str) -> Selection:
    entries = (
        ("station", "Harbor field register", REPORT_A, 1_780_272_000.0, SourceType.PRIMARY),
        ("journal", "The jetty newsletter", REPORT_B, 1_780_358_400.0, SourceType.SECONDARY),
        ("relay", "Regional bulletin · reprint", REPORT_B, 1_780_444_800.0, SourceType.SECONDARY),
    )
    return Selection(owner, tuple(
        Document(owner, key, Kind.EXAMPLE, i, title, f"https://{key}.example.test/harbor", text,
                 1_780_531_200.0, dated, label)
        for i, (key, title, text, dated, label) in enumerate(entries, 1)
    ))
