"""Native indices, omitted stops, origin changes and same-address history races."""

import unittest
from dataclasses import replace
from itertools import product
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QUrl

from octobrowse.journey import MODES, Journey, Stop, direction, window
from octobrowse_ui.journey import _read, capture, show_journey, travel

PIER = "https://walk.example.test/pier"


def point(index, url=PIER, title="Evening boat"):
    return Stop(index, url, title, 1711111111000 + index)


def trail():
    return Journey(9, 4, (
        point(0), point(1, "https://walk.example.test:443/dock", "Market"), point(2, "https://hills.example.test/"),
        point(4), point(5, PIER + "#floor"), point(6, "http://walk.example.test/"),
        point(7, "https://walk.example.test:457/station/%C3%89t%C3%A9", "灯台"), point(8),
    ))


class JourneyTests(unittest.TestCase):
    def test_native_index_and_repeat_identity_are_independent_of_display(self):
        j = trail()
        self.assertEqual(j.occurrence(4), (2, 3))
        self.assertEqual(j.results(mode="repeats"), (0, 4, 8))
        self.assertEqual(j.results(mode="same"), (0, 1, 4, 5, 8))
        self.assertEqual(j.results(mode="away"), (2, 6, 7))
        self.assertEqual(j.results(mode="back"), (0, 1, 2))
        self.assertEqual(j.results(mode="forward"), (5, 6, 7, 8))
        self.assertEqual(j.results(mode="edges"), (1, 6, 7, 8))
        self.assertEqual(j.results("PIER"), (0, 4, 5, 8))
        self.assertEqual(j.results("été 灯"), (7,))
        self.assertEqual(j.results("station", "same"), ())
        self.assertEqual(j.at(7).origin, "https://walk.example.test:457")
        self.assertEqual(j.at(1).origin, "https://walk.example.test")
        self.assertEqual(point(1, "https://[::1]:8080/guide").origin, "https://[::1]:8080")
        self.assertEqual([direction(i, j.current) for i in (2, 4, 5)], ["Back 2", "Here", "Forward 1"])
        self.assertNotIn("boat", repr(j))
        self.assertNotIn(PIER, repr(j))

    def test_omission_does_not_create_a_false_origin_boundary(self):
        for labels in product("ab-", repeat=5):
            stops = tuple(point(i, f"https://{c}.example.test/") for i, c in enumerate(labels) if c != "-")
            for focus in stops:
                j = Journey(5, focus.index, stops)
                edges = []
                for s in stops:
                    i = s.index
                    if i == j.current:
                        continue
                    closer = labels[i + (1 if i < j.current else -1)]
                    if closer not in (labels[i], "-"):
                        edges.append(i)
                self.assertEqual(j.results(mode="edges"), tuple(edges))
                for step in (1, -1):
                    alternatives = [s.index for s in stops if s.origin != focus.origin and
                                    (s.index - focus.index) * step > 0]
                    expected = min(alternatives, key=lambda i: abs(i - focus.index), default=None)
                    self.assertEqual(j.edge(focus.index, step), expected)

    def test_selection_filters_and_limits(self):
        j = trail()
        self.assertEqual(tuple(window(4000, 2500)), tuple(range(2450, 2551)))
        self.assertEqual(window(100, 1), range(52))
        self.assertEqual(j.choose((2, 6)), 2)
        self.assertEqual(j.choose((2, 6), 6), 6)
        self.assertEqual(j.edge(4, 1, (0, 7)), 7)
        self.assertIsNone(j.choose(()))
        for action in (lambda: j.results("x" * 181), lambda: j.results(mode="missing"),
                       lambda: window(30, -1), lambda: window(10, 10), lambda: window(True, 0),
                       lambda: j.edge(8, 0), lambda: j.at(3), lambda: j.at(False),
                       lambda: replace(j, current=3), lambda: replace(j, stops=()),
                       lambda: replace(j, stops=(*j.stops, j.stops[-1])),
                       lambda: replace(j, stops=tuple(reversed(j.stops)))):
            with self.assertRaises(ValueError):
                action()
        self.assertEqual(set(MODES), {"same", "away", "repeats", "all", "back", "forward", "edges"})

    def test_private_or_unsafe_destinations_are_unavailable(self):
        for url in ("about:blank", "chrome://settings", "file:///tmp/x", "javascript:void(0)",
                    "https://octobrowse.local/", "https://user@walk.example.test/path",
                    PIER + "/auth/", PIER + "?token=value", PIER + "#/checkout", PIER + "/%0d%0a",
                    PIER + "/%2570ayment", PIER + "?q=%E2%80%AE"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                point(1, url)
        for title in ("Unstable\u2066", "fake\nsite", "1234567890123456", "Key\u2028title"):
            with self.assertRaises(ValueError):
                point(1, title=title)
        with self.assertRaises(ValueError):
            point(-1)

    def test_missing_origin_generated_redirect_or_sensitive_title(self):
        h = Mock()
        item = h.itemAt.return_value
        item.lastVisited.return_value.toMSecsSinceEpoch.return_value = point(2).visited_ms
        item.title.return_value = "Evening boat"
        item.url.return_value = QUrl(PIER)
        item.originalUrl.return_value = QUrl(PIER)
        self.assertEqual(_read(h, 2), point(2))
        item.title.return_value = "Sign in"
        self.assertIsNone(_read(h, 2))
        item.title.return_value = "Evening boat"
        for url in (PIER + "/other", "data:text/html,test", PIER + "#token", PIER.replace("walk", "away")):
            item.originalUrl.return_value = QUrl(url)
            self.assertIsNone(_read(h, 2))
        item.url.return_value = QUrl("about:blank")
        self.assertIsNone(_read(h, 2))
        item.isValid.return_value = False
        self.assertIsNone(_read(h, 2))

    def test_private_window_never_requests_the_history(self):
        view = Mock()
        view.property.return_value = True
        b = SimpleNamespace(shutting_down=False, current_browser=lambda: view, set_status=Mock())
        with self.assertRaises(ValueError):
            capture(b)
        self.assertFalse(show_journey(b))
        view.page.assert_not_called()
        b.set_status.assert_called_once()

    def test_native_item_is_revalidated_at_action_time(self):
        original = trail()
        doc = Mock()
        h = doc.page.history.return_value
        with (patch("octobrowse_ui.journey._active", return_value=True) as active,
              patch("octobrowse_ui.journey.capture") as snapshot, patch("octobrowse_ui.journey._read") as read):
            for altered in (replace(original, current=5), replace(original, size=10),
                            replace(original, stops=(point(0, PIER + "/next"), *original.stops[1:])),
                            replace(original, stops=(replace(original.at(0), visited_ms=0), *original.stops[1:]))):
                snapshot.return_value = (doc, altered)
                self.assertFalse(travel(None, doc, original, 0))
            snapshot.return_value = (doc, original)
            read.return_value = point(0, title="Race")
            self.assertFalse(travel(None, doc, original, 0))
            read.return_value = point(0)
            for target in (3, 4, False, -1):
                self.assertFalse(travel(None, doc, original, target))
            active.return_value = False
            self.assertFalse(travel(None, doc, original, 0))
            active.side_effect = RuntimeError()
            self.assertFalse(travel(None, doc, original, 0))
            h.goToItem.assert_not_called()
            active.side_effect = None
            active.return_value = True
            self.assertTrue(travel(None, doc, original, 0))
            h.goToItem.assert_called_once_with(h.itemAt.return_value)
            doc.view.setUrl.assert_not_called()
