"""Address equality, untrusted paste, reversible edits and the existing workspace format."""

import unittest

from octobrowse.ferry_lesson import FERRY, PIER, SHUTTLE
from octobrowse.link_basket import (
    MAX_INPUT, MAX_LINES, MAX_LINKS, MAX_UNDO, Basket, Destination, Edits, eligible, pasted,
)
from octobrowse.workspaces import MAX_WORKSPACE_TABS, make_workspace, normalize_workspaces, workspace_to_markdown


def links(n):
    return [f"https://island.test/{i}" for i in range(n)]


class Rules(unittest.TestCase):
    def test_complete_http_addresses(self):
        for address in (
            "https://hello.example", "http://localhost:8080/", "http://127.0.0.1:1/path",
            "https://[::1]:443/a", "https://[2001:db8::1]", "https://帆船.test/港口?a=1&b=2#夏",
            "https://example.test/OCTOBROWSE.local?q=1", "https://octobrowse.local.example/",
            "https://example.test/a%20b?x=%3A", "https://sailing.example/path@catalogue#",
        ):
            with self.subTest(address=address):
                self.assertTrue(eligible(address))

    def test_reject_malformed_ambiguous_reserved_and_nonweb_addresses(self):
        for raw in (
            None, 5, "", "mailto:a@example.test", "javascript:void(0)", "file:///notes", "octo://blocked",
            "https://octobrowse.local/", "http://OCTOBROWSE.LOCAL.:80/", "https://octobrowse。local/",
            "https://user:password@example.test", "https://@example.test", "http://a.test:/",
            "http://a.test:0", "http://host:99999", "https://-dash.test", "http://a..test",
            "http://[::nope]/", "http://[::1]junk/", "http://127.1/", "http://2130706433/",
            "http://0x7f.0.0.1/", "https://example.test/../a", "https://example.test/%2e%2e/a",
            "https://example.test\\a", "https://example.test/%5Cfoo", "https://a.test/a%0ab",
            "https://a.test/?x=%E2%80%AE", "https://a.test/\u202eb", "https://a.test/\x00",
            "https://a.test/space here", "https://a.test/%zz", "https://a.test/%ff",
            "<https://example.test>", "https://example.test/<iframe>", "https://a.test/" + "a" * 4096,
        ):
            with self.subTest(raw=str(raw)[:48]):
                self.assertFalse(eligible(raw))

    def test_exact_destination_groups_and_distinct_saved_source(self):
        a = "https://island.test"
        more = ("?", "#", "?#", "#a", "#b", "?x=1", "?x=1#", "?x=1#a", "?x=1#A")
        candidates = (a, a + "/", "HTTPS://ISLAND.TEST:443/", *(a + tail for tail in more),
                      "http://island.test", a + ":444", a + "/route", a + "/Route")
        basket, receipt = Basket().collect(candidates, "Pasted")
        self.assertEqual(basket.urls, (a, *candidates[3:]))
        self.assertEqual(receipt.duplicates, 2)
        self.assertEqual(basket.links[0].count, 3)
        self.assertEqual(len({r.source for r in basket.links[:6]}), 1)
        self.assertEqual(len({r.source for r in basket.links[6:10]}), 1)
        self.assertNotEqual(basket.links[0].source, basket.links[6].source)

    def test_preserve_first_order_choice_and_all_origins(self):
        b, _ = Basket().collect([FERRY, PIER], "Pasted")
        b = b.select([1])
        b, receipt = b.collect([SHUTTLE, FERRY, FERRY, "https://secret@x.test/"], "Open tabs")
        self.assertEqual(receipt.rejected, (4,))
        self.assertEqual(receipt.added, 1)
        self.assertNotIn("secret", repr(b) + repr(receipt))
        self.assertIn("entries 4", receipt.describe())
        self.assertEqual(b.links[0].origins, ("Pasted", "Open tabs"))
        self.assertEqual(b.links[0].count, 3)
        self.assertEqual(b.urls, (PIER, SHUTTLE))
        self.assertEqual(b.move(2, -1).urls, (SHUTTLE, PIER))
        self.assertEqual(b.remove().select([0]).urls, (FERRY,))
        for indices in [[3], [-1], [True], [1.0]]:
            with self.assertRaises(ValueError):
                b.select(indices)
        with self.assertRaises(ValueError):
            b.move(0, -1)
        with self.assertRaises(ValueError):
            b.collect([FERRY], "unknown")

    def test_no_truncation_on_overflow(self):
        b, _ = Basket().collect(links(MAX_LINKS), "Saved Pages")
        self.assertEqual(len(b.links), MAX_LINKS)
        with self.assertRaises(ValueError):
            b.collect([PIER], "Pasted")
        self.assertNotIn(PIER, b.urls)
        with self.assertRaises(ValueError):
            Basket().collect((FERRY for _ in range(MAX_LINES + 1)), "Open tabs")
        with self.assertRaises(ValueError):
            pasted("x" * (MAX_INPUT + 1))
        with self.assertRaises(ValueError):
            pasted("x\n" * (MAX_LINES + 10))

    def test_markdown_is_explicit_and_title_never_a_destination(self):
        one = "https://shuttle.test/港?a=1&b=2&c=&amp;"
        record = make_workspace("<script>", [{"url": one, "title": "https://bad.test/a ]( <invalid> )"}, FERRY])
        export = workspace_to_markdown(record)
        self.assertEqual(Basket().collect(pasted(export), "Pasted")[0].urls, ())
        urls = pasted(export.replace("\n", "\r\n"), markdown=True)
        self.assertEqual(urls, ("https://shuttle.test/%E6%B8%AF?a=1&b=2&c=&amp;", FERRY))
        self.assertEqual(Basket().collect(urls, "Workspace")[0].urls, urls)
        self.assertEqual(pasted(f" {FERRY} \r\n  \n\t{SHUTTLE}\n"), (FERRY, SHUTTLE))
        for invalid in (FERRY, export + "more", export.replace("Saved tabs: 2", "Saved tabs: 3"),
                        export.replace("](<", "]("), export.replace("](<", "](<bad>)](<")):
            with self.assertRaises(ValueError):
                pasted(invalid, markdown=True)

    def test_bounded_undo_redo_and_branching(self):
        edits = Edits()
        edits.undo()
        edits.redo()
        self.assertFalse(edits.can_undo)
        for url in links(MAX_UNDO + 2):
            edits.update(edits.current.collect([url], "Open tabs")[0])
        edits.update(edits.current)
        last = edits.current
        for _ in range(MAX_UNDO + 10):
            edits.undo()
        self.assertEqual(len(edits.current.links), 2)
        self.assertFalse(edits.can_undo)
        for _ in range(MAX_UNDO + 10):
            edits.redo()
        self.assertEqual(edits.current, last)
        edits.undo()
        edits.update(Basket())
        self.assertFalse(edits.can_redo)

    def test_workspace_validation_round_trip_and_capacity(self):
        b, _ = Basket().collect(links(MAX_WORKSPACE_TABS + 1), "Pasted")
        with self.assertRaises(ValueError):
            b.workspace("Island")
        b = b.select(range(MAX_WORKSPACE_TABS))
        item = b.workspace(" Island  plan ", now=10)
        self.assertEqual(item["name"], "Island plan")
        self.assertEqual([row["url"] for row in item["tabs"]], list(b.urls))
        self.assertEqual(normalize_workspaces([item]), [item])
        for name in ("", " \t", "x" * 81, "Hidden\u202edata"):
            with self.assertRaises(ValueError):
                b.workspace(name)
        with self.assertRaises(ValueError):
            Destination("file:///x")
        for changed in ((), (b.links[0], b.links[0])):
            with self.assertRaises(ValueError):
                Basket(changed).workspace("Example")
