"""Independent checks on the workspace multiset, pair and navigation semantics."""

import copy
import unittest
from itertools import product

from octobrowse.workspace_plan import Opening, Present, address_key, plan
from octobrowse.workspaces import MAX_WORKSPACE_TABS, make_workspace

A = "https://a.example/"
B = "https://b.example/"
C = "https://c.example/"


def workspace(*addresses, split=None):
    tabs = [{"url": url, "title": f"Page {i}", "pinned": i == 1} for i, url in enumerate(addresses)]
    for first, second in split or ():
        tabs[first]["split"] = {"partner": second, "layout": "rows", "share": 630}
    return make_workspace("Example", tabs, now=1)


class WorkspacePlanTests(unittest.TestCase):
    def test_related_preserves_origin_boundaries_and_missing_multiplicity(self):
        entries = workspace(A, A + "a#top", A + "b?view=2", "https://A.EXAMPLE:443/c",
                            "https://a.example:843/", "http://a.example/", "https://sub.a.example/",
                            "https://user@a.example/", "https://a.example.fake/", A + "a#top",
                            split=[(0, 2), (1, 5)])
        result = plan(entries, [Present(3, A)])
        for anchor in (0, 1, 3, 9):
            self.assertEqual(result.related(anchor, pair=False), (1, 2, 3, 9))
        for i in (4, 5, 6, 8):
            self.assertEqual(result.related(i, pair=False), (i,))
        for i in (-1, 7, 10, True):
            self.assertEqual(result.related(i, pair=False), ())
            self.assertEqual(result.related(i, pair=True), ())
        self.assertEqual(result.related(0, pair=True), (2,))
        self.assertEqual(result.related(2, pair=True), (2,))
        self.assertEqual(result.related(5, pair=True), (1, 5))
        self.assertEqual(result.related(9, pair=True), ())

    def test_navigation_identities_preserve_boundaries(self):
        self.assertEqual(address_key(A), address_key("HTTPS://A.EXAMPLE:443"))
        self.assertEqual(address_key("http://a.example"), address_key("http://A.EXAMPLE:80/"))
        self.assertEqual(address_key("https://[::1]:443"), address_key("https://[::1]/"))
        urls = [A, A + "?", A + "#", A + "?#", A + "?a=1", A + "?a=1#v", A + "#v", A + "#V", A + "#?",
                A + "a%2Fb", A + "a/b", A + "A/b", "http://a.example/", "https://a.example:8443/"]
        keys = [address_key(url) for url in urls]
        self.assertNotIn(None, keys)
        self.assertEqual(len(set(keys)), len(urls))

    def test_unsupported_addresses_and_titles_stay_outside(self):
        rejected = ["file:///C:/test", "about:blank", "javascript:alert(1)", "data:text/plain,try",
                    "octo:commands", "https://octobrowse.local./", "http://octobrowse.local",
                    "https://guest@a.example", "https://@a.example", "https://a.example/%xx",
                    "https://a.example:99999", "https:/a.example/", A + "two words", "https://a.example\\test"]
        result = plan(workspace(*rejected, A), [], excluded=frozenset({len(rejected)}))
        self.assertEqual(result.unavailable, len(rejected) + 1)
        self.assertFalse(any(place.address or place.title for place in result.places))
        self.assertEqual(result.missing, ())
        self.assertNotIn("guest", repr(result))
        self.assertIsNotNone(address_key("https://octobrowse.local.example/"))
        self.assertIsNone(address_key(None))

    def test_multiset_small_duplicate_patterns_one_match_per_occurrence(self):
        for saved in product((A, B, C), repeat=4):
            original = workspace(*saved)
            for current in product((A, B, C), repeat=3):
                result = plan(original, (Present(i, name) for i, name in enumerate(current)))
                seen = [p.present.position for p in result.places if p.present]
                self.assertEqual(len(set(seen)), len(seen))
                for key in {A, B, C}:
                    expected = max(0, saved.count(key) - current.count(key))
                    self.assertEqual(sum(p.missing and p.address == key for p in result.places), expected)

    def test_single_first_leaves_a_complete_pair_including_reversed_partner(self):
        saved = workspace(A, B, B, C, split=[(1, 0)])
        original = copy.deepcopy(saved)
        result = plan(saved, [Present(4, B, True)])
        self.assertTrue(result.places[2].present.sleeping)
        self.assertEqual(result.places[0].partner, 1)
        self.assertEqual(result.places[1].partner, 0)
        self.assertTrue(result.places[1].pinned)
        self.assertEqual(result.choose(result.missing), Opening((0, 1, 3), (), 1, 0))
        self.assertEqual(result.choose([0], complete_pairs=True), Opening((0,), (), 0, 1))
        self.assertEqual(saved, original)

    def test_independent_partial_pairs_never_override_manual_choices(self):
        saved = workspace(A, B, C, C, A, B, split=[(1, 0), (2, 3), (4, 5)])
        result = plan(saved, [Present(0, A), Present(1, C)])
        self.assertEqual(result.choose([1, 3, 5]), Opening((1, 3, 5), (), 0, 3))
        self.assertEqual(result.choose([1, 3, 5], complete_pairs=True), Opening((0, 1, 2, 3, 5), (0, 2), 2, 1))
        self.assertEqual(result.choose([], complete_pairs=True), Opening((), (), 0, 0))
        unavailable = plan(workspace(A, "file:///page", split=[(0, 1)]), [])
        self.assertEqual(unavailable.choose([0], complete_pairs=True), Opening((0,), (), 0, 1))

    def test_repeated_partner_across_splits_prefers_a_complete_missing_pair(self):
        saved = workspace(A, B, A, C, split=[(0, 1), (2, 3)])
        result = plan(saved, [Present(0, A), Present(1, C)])
        self.assertEqual(result.missing, (0, 1))
        self.assertEqual(result.choose(result.missing), Opening((0, 1), (), 1, 0))
        self.assertEqual(result.places[2].present.position, 0)

    def test_same_address_pairs_use_two_occurrences(self):
        saved = workspace(A, B, A, A, C, B, C, C, split=[(0, 1), (2, 3), (4, 5), (6, 7)])
        result = plan(saved, [Present(0, A), Present(1, C)])
        self.assertEqual(result.choose(result.missing).pairs, 2)
        self.assertEqual(len(result.missing), 6)

    def test_invalid_inputs_cannot_move_selected_indices(self):
        saved = workspace(A, B)
        for invalid in ([Present(-1, A)], [Present(True, A)], [Present(2, A), Present(2, B)]):
            with self.assertRaises(ValueError):
                plan(saved, invalid)
        result = plan(saved, [Present(0, A)])
        for invalid in ([0], [-1], [2], [1, True], [1.0], ["1"]):
            with self.assertRaises(ValueError):
                result.choose(invalid)
        saved["tabs"].insert(0, {"url": ""})
        with self.assertRaises(ValueError):
            plan(saved, [])
        with self.assertRaises(ValueError):
            plan({}, [])

    def test_full_workspace(self):
        result = plan(workspace(*([A] * MAX_WORKSPACE_TABS)), [Present(i, A) for i in range(30)])
        self.assertEqual(result.missing, tuple(range(30, MAX_WORKSPACE_TABS)))
        self.assertEqual(result.present, 30)
