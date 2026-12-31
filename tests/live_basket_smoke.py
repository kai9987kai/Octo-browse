"""Real Link Basket review, export and confirmed loopback loads in an active split."""

from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QStandardPaths, Qt, QUrl
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PyQt6.QtWidgets import QApplication, QFileDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octobrowse.ferry_lesson import FERRY, SHUTTLE, notices
from tests.live_trails_smoke import actions, command, window
from tests.live_workflow_smoke import inspect_modal, js, load, wait_until
from tests.live_workspace_plan import ARTICLE, PRIVATE, SECRET, LocalOnly, loopback

TITLE = "Link Basket"
PRIVATE_TAB = "https://unlisted.test/restricted"
REVIEW = "Open missing links"


def shot(dialog, name):
    if path := os.environ.get("OCTO_44_SHOTS"):
        QTest.qWait(110)
        assert dialog.grab().save(str(Path(path) / (name + ".png")))


def exercise(browser, host, requests, guard, root):
    before = actions(browser)
    tabs = browser.tabs
    reader = root / "itinerary.html"
    first_link = host + "/arrival"
    last_link = host + "/timetable?q=night#pier"
    tagged = host + "/timetable?q=night&utm_campaign=spring&gclid=demo#pier"

    def article(url, private=False):
        view = browser.add_tab(QUrl("about:blank"), "Fixture", private=private)
        wait_until(lambda: view.property("document_generation") and not view.property("loading"), "ready tab")
        load(view, ARTICLE, url)
        return view

    first, second = article(FERRY), article("https://map.example.test/route")
    asleep = article(SHUTTLE)
    other = article("https://weather.example.test/harbour")
    private = article(PRIVATE_TAB, True)
    js(private, f"document.querySelector('input').value='{PRIVATE}'")
    command(browser, TITLE)()
    assert QApplication.activeModalWidget() is None
    assert tabs.split(first, second)
    pair = tabs.active_pair
    first.setProperty("pinned", True)
    asleep.page().setLifecycleState(QWebEnginePage.LifecycleState.Frozen)
    wait_until(lambda: asleep.page().lifecycleState() == QWebEnginePage.LifecycleState.Frozen, "sleeping tab")
    for page in notices():
        browser.saved_pages.save(page.page, private=False, now=page.saved_at)
    # Force an observable reveal before scrolling. The Find count alone can
    # arrive before Chromium has actually repositioned the viewport.
    assert browser.current_browser() is first
    js(first, "scrollTo(0,3000)")
    wait_until(lambda: first.page().scrollPosition().y() > 2900 and js(
        first, "document.querySelector('p').getBoundingClientRect().bottom < 0"
    ), "initial Find target outside the viewport")
    browser.toggle_find_bar()
    browser.find_bar.setText("timetable")
    wait_until(lambda: browser.find_toolbar.count.text() == "1 / 1" and first.page().scrollPosition().y() < 100
               and js(first, "document.querySelector('p').getBoundingClientRect().top >= 0"), "Find reveal")
    js(first, f"document.querySelector('input').value='{SECRET}'")
    js(second, "document.querySelector('input').value='other pane'")
    js(first, "scrollTo(0,1320)")
    wait_until(lambda: abs(js(first, "scrollY") - 1320) < 4
               and abs(first.page().scrollPosition().y() - 1320) < 4, "first scroll")
    pair.link_button.click()
    wait_until(lambda: abs(js(second, "scrollY") - 1320) < 4, "linked scroll")
    original = tuple(tabs.widget(i) for i in range(tabs.count()))
    changes = QSignalSpy(tabs.currentChanged)
    assert not requests and not guard.denied

    def paste(d):
        d.text.setPlainText("\n".join([FERRY, SHUTTLE, first_link, FERRY, tagged,
                                       "https://user:private@example.test/", "file:///untrusted"]))
        d.collect()
        assert d.receipt.added == 2 and d.receipt.duplicates == 3 and d.receipt.rejected == (6, 7)

    def tags(d):
        assert d.list.count() == 1 and not d.apply.isEnabled()
        assert tagged in d.review.toPlainText() and last_link in d.review.toPlainText()
        QTest.keyClick(d.list, Qt.Key.Key_Space)
        assert d.revision.removed == 2 and d.apply.isEnabled()
        d.apply.click()

    def export(d):
        assert len(d.sources) == 2 and not d.included
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(reader), "")):
            d._save()
        assert reader.is_file()
        text = reader.read_text(encoding="utf-8")
        assert "55 min" in text and "1 h" in text
        assert not any(value in text for value in (PRIVATE, PRIVATE_TAB, SECRET, "other pane", first_link))

    def save(d):
        assert first_link in d.preview.toPlainText() and last_link in d.preview.toPlainText()
        assert not any(value in d.preview.toPlainText() for value in (PRIVATE, SECRET, PRIVATE_TAB, "user:private"))
        d.name.setText("Sailing plan")
        d.confirm.click()

    def stale(d):
        assert d.preview.toPlainText() == f"{first_link}\n\n{last_link}"
        load(other, ARTICLE, "https://weather.example.test/current")
        d.confirm.click()

    def build(d):
        d.tabs.click()
        assert len(d.basket.links) == 4 and PRIVATE_TAB not in d.basket.urls
        assert d.list.table.item(2, 1).text() == "Sleeping"
        inspect_modal(d.paste.click, "Add addresses", paste)
        assert d.list.before.missing(d.basket) == (first_link, tagged)
        inspect_modal(d.tags.click, "Review campaign tags", tags)
        assert not d.tags.isVisible() and d.basket.urls[-1] == last_link
        d.list.undo.click()
        assert d.tags.isVisible() and d.basket.urls[-1] == tagged
        d.list.redo.click()
        assert not requests and not guard.denied
        assert len(d.basket.links) == 6 and d.list.before.missing(d.basket) == (first_link, last_link)
        shot(d, "links")
        d.list.preset.setCurrentIndex(4)
        d.list.apply.click()
        assert d.basket.urls == (FERRY, SHUTTLE)
        inspect_modal(d.reader.click, "Export Offline Reader", export)
        d.list.remove.click()
        assert not d.numbers.isEnabled()
        d.list.undo.click()
        d.list.undo.click()
        assert len(d.basket.urls) == 6 and not requests
        inspect_modal(d.save.click, "Save a new workspace", save)
        assert d.saved and browser.workspaces[0]["id"] == d.saved
        inspect_modal(d.go.click, REVIEW, stale)
        assert "changed" in d.status.text(), d.status.text()
        assert not d.opened and not guard.denied and not requests

    inspect_modal(browser.open_link_basket, TITLE, build, timeout=30)
    generations = tuple(v.property("document_generation") for v in original)
    assert len(browser.workspaces) == 1 and not requests

    def launch(d):
        assert d.preview.toPlainText() == f"{first_link}\n\n{last_link}"
        assert not requests and not guard.denied
        d.confirm.click()

    def check(d):
        # The old weather address is intentionally absent after the background navigation.
        assert len(d.list.before.missing(d.basket)) == 3
        d.list.update_list(d.basket.select([0, 1, 2, 4, 5]))
        inspect_modal(d.go.click, REVIEW, launch)
        assert d.opened == 2, d.status.text()

    def manager(d):
        assert d.basket.isEnabled()
        inspect_modal(d.basket.click, TITLE, check, timeout=15)

    inspect_modal(command(browser, "Research workspaces"), "Research Workspaces", manager, timeout=25)
    assert tabs.count() == len(original) + 2
    new = [tabs.widget(len(original) + i) for i in range(2)]
    wait_until(lambda: all(v.property("document_generation") and not v.property("loading") for v in new),
               "two background navigations")
    assert [v.url().toString() for v in new] == [first_link, last_link]
    assert all(v.property("load_ok") and v.page().profile() is browser.profile for v in new)
    assert Counter(requests) == Counter(["/arrival", "/timetable?q=night"]) and not guard.denied, requests
    assert len(changes) == 0 and tabs.active_pair is pair and tabs.currentWidget() is first
    assert tabs.partner(first) is second and first.property("pinned") and pair.link_button.isChecked()
    assert tuple(tabs.widget(i) for i in range(len(original))) == original
    assert tuple(v.property("document_generation") for v in original) == generations
    assert browser.find_bar.isVisible() and browser.find_bar.text() == "timetable"
    assert browser.find_toolbar.count.text() == "1 / 1"
    assert abs(js(first, "scrollY") - 1320) < 4 and abs(js(second, "scrollY") - 1320) < 4
    for view, value in ((first, SECRET), (second, "other pane"), (private, PRIVATE)):
        assert js(view, "document.querySelector('input').value") == value
    assert asleep.page().lifecycleState() == QWebEnginePage.LifecycleState.Frozen
    assert actions(browser) == before and browser.save_settings()
    data = browser.store.path.read_text(encoding="utf-8")
    assert not any(value in data for value in (PRIVATE, PRIVATE_TAB, SECRET, "other pane", "user:private"))
    assert "Sailing plan" in data and last_link in data and "utm_campaign" not in data and not browser.archive_workers
    print("Zero visits during review, reader export, workspace save and a stale confirmation.")
    print("Exactly two confirmed loopback loads. Split, scroll, pins, form values, Find, sleep and privacy passed.")


def main():
    if not __debug__:
        raise ValueError("Use Python without optimization.")
    faulthandler.dump_traceback_later(135, exit=True)
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="basket-", ignore_cleanup_errors=True) as folder, loopback() as fixture:
        root = Path(folder)
        with window(root / "profile") as browser:
            host, requests = fixture
            guard = LocalOnly(browser, QUrl(host).port())
            original = browser._wire_browser

            def isolate(view):
                original(view)
                view.page().setUrlRequestInterceptor(guard)
                view.settings().setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)

            with patch.object(browser, "_wire_browser", side_effect=isolate):
                exercise(browser, host, requests, guard, root)
    faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
