"""Synthetic reading material and checks for an explicitly isolated research tour."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QTimer, QUrl
from PyQt6.QtWebEngineCore import QWebEngineSettings

from examples.field_reports import article
from octobrowse.boards import ROLES
from octobrowse.readability import ReadablePage
from octobrowse.version import __version__

from .widgets import label

if TYPE_CHECKING:
    from main import OctoBrowse


INLET = "https://journal.example.test/north-inlet"
LAGOON = "https://lagoon.example.test/survey"
COUNT = "the team counted 86 sandpipers beside the sandbar."
TIMING = "Most birds arrived in the hour before low tide."
METHOD = "We marked the waterline every fifteen minutes."
WEST = "At low tide, the survey team counted 57 sandpipers near the salt marsh."
REPORT = (Path(__file__).resolve().parents[1] / "examples" / "estuary.html").read_text(encoding="utf-8")


def start(browser: OctoBrowse):
    """Load synthetic reports with real version history and linked notes."""
    if getattr(browser.store, "isolated", False) is not True or browser.notes or browser.saved_pages.usage().copies:
        raise ValueError("The research demo requires an empty temporary profile.")
    browser.setWindowTitle(f"OctoBrowse {__version__}  ·  Temporary demo  ·  Profile discarded on close")
    badge = label("Temporary demo", "PrivateBadge")
    badge.setToolTip("The browser profile is temporary. Downloads and exported files are kept.")
    browser.statusBar().insertPermanentWidget(0, badge)
    views = []
    for url, content in ((LAGOON, article(True)), (INLET, REPORT)):
        view = browser.add_tab(QUrl("about:blank"), "Field journal", private=False)
        views.append(view)
        view.setProperty("sample_source", url)
        view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)
        view.setHtml(content, QUrl(url))
    for i, quote in enumerate((COUNT.replace("86", "76"), COUNT.replace("86 ", "86\n\n"), COUNT)):
        # The most recent saved copy is missing a passage still visible in the live report.
        method = METHOD if i < 2 else "We used the same markers as last spring."
        page = ReadablePage(
            "Marsh at first light\n\nWe reached the inlet just before sunrise. As the tide fell, " + quote +
            " The flock moved in short bursts along the edge of the water.\n\nFollowing the tide\n\n" +
            TIMING + " A second observer counted from the footbridge.\n\n" + method,
            "Marsh at first light", INLET,
        )
        browser.saved_pages.save(page, private=False, now=1772614800 + i * 86400)
    browser.saved_pages.save(ReadablePage(WEST, "West lagoon", LAGOON), private=False, now=1772787600)
    library = browser.settings.boards.rename("Spring migration")
    board = library.current
    for role, (url, title, quote, body) in zip(ROLES, (
        (INLET, "North Inlet count", COUNT, "Compare this count with the west lagoon survey."),
        (INLET, "When do the birds arrive?", TIMING, "Do the two sites peak at the same tide?"),
        (LAGOON, "Compare the west lagoon", WEST, "Plot both counts against the tide table."),
        (INLET, "Repeat the survey", METHOD, "Bring a second set of measuring stakes."),
    ), strict=True):
        note = browser.save_research_note(url=url, title=title, quote=quote, body=body, kind="selection")
        if not note:
            raise ValueError("A sample research note could not be created.")
        board = board.add([note["id"]], role)
    browser.settings.boards = library.update(board)
    browser.save_settings()
    browser.open_panel(browser.board_panel)
    # A background renderer may be ready later than the active tab. Wait for
    # both local addresses before a card can request navigation to a source.
    def ready() -> None:
        if browser.shutting_down:
            return
        present = [browser.tabs.widget(i) for i in range(browser.tabs.count())]
        browser.board_panel.setEnabled(all(
            v not in present or v.property("sample_ready") or not v.property("sample_source") for v in views
        ))
        if browser.board_panel.isEnabled():
            for v in views:
                if v in present:
                    v.loadFinished.disconnect(ready)

    for v in views:
        v.loadFinished.connect(ready)
    ready()
    return views[1]


class DemoProbe(QObject):
    """Validate both frozen and source builds, without relying on the test package."""

    def __init__(self, browser: OctoBrowse) -> None:
        super().__init__(browser)
        self.browser = browser
        self.passed = False
        self.deadline = time.monotonic() + 30
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(100)

    def check(self) -> None:
        window = self.browser
        if window.shutting_down:
            self.timer.stop()
            return
        panel = window.board_panel
        if panel.isEnabled() and "3 of 3" in panel.message.text():
            folder = window.store.directory.resolve()
            self.passed = (
                Path(window.profile.persistentStoragePath()).resolve().is_relative_to(folder)
                and Path(window.profile.cachePath()).resolve().is_relative_to(folder)
                and not window.openai_api_key and not window.settings.weather_api_key
                and not window.settings.news_api_key
                and window.current_browser().url() == QUrl(INLET) and window.security_badge.text() == "Sample"
                and len(window.notes) == panel.cards.count() == window.saved_pages.usage().copies == 4
                and window.tabs.count() == 3
            )
        elif time.monotonic() < self.deadline:
            return
        self.timer.stop()
        if sys.stdout is not None:
            print("Research demo passed." if self.passed else "Research demo failed.", flush=True)
        QTimer.singleShot(0, window.close)
