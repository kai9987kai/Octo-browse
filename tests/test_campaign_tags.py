"""Tag review is opt-in, lossless for untouched fields, scoped and reversible."""

from __future__ import annotations

import threading
import unittest
from unittest.mock import patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from octobrowse.campaign_tags import TAGS, combine, has_tags, preview, revise
from octobrowse.link_basket import Basket, Edits
from octobrowse_ui.basket_actions import PasteDialog
from octobrowse_ui.basket_review import normalized
from octobrowse_ui.campaign_review import TagDialog
from tests.test_basket_ui import BasketFrame
from tests.test_trail_view import wait

SITE = "https://islands.test/arrival"
PLAIN = SITE + "?q=late+ferry&page=2#bay"
MARKED = SITE + "?q=late+ferry&utm_campaign=A&page=2#bay"
SIGNED = SITE + "?sig=123&utm_source=news"
SHORT = SITE + "?gclid=abc#"


def basket(*addresses):
    return Basket().collect(addresses, "Pasted")[0]


class CampaignTests(unittest.TestCase):
    def test_keep_query_order_opaque_values_and_empty_fragments(self):
        before = SITE + "?q=ça+va%2B&utm_medium=web&tag=1&tag=2&lang=&utm_id=late#x?utm_source=B"
        after = SITE + "?q=ça+va%2B&tag=1&tag=2&lang=#x?utm_source=B"
        links = basket(before, SHORT, MARKED, SITE + "?q=a=b&gclid=b", SITE + "?fbclid=")
        self.assertTrue(has_tags(links))
        revision = revise(links, {0, 1, 3, 4})
        self.assertEqual(revision.after.urls, (after, SITE + "#", MARKED, SITE + "?q=a=b", SITE))
        self.assertEqual((revision.removed, revision.edited, revision.grouped), (5, 4, 0))
        self.assertEqual(links.links[0].address, before)
        self.assertEqual(revise(links, set()).after, links)
        for name in TAGS:
            self.assertEqual(revise(basket(SITE + f"?{name}=x"), [0]).after.urls, (SITE,))

    def test_unknown_signed_ambiguous_and_malformed_queries_abstain(self):
        for query in ("sig=x", "token=x", "unknown", "utm_source", "q=3;a=1", "q=1&", "", "Q=1",
                      "q=0&" * 66 + "page=1", "x-amz-signature=abc", "expires=2", "key=abc", "%71=5"):
            b = basket(SITE + "?utm_campaign=one&" + query)
            p, = preview(b)
            self.assertTrue(p.reason, query)
            self.assertEqual(p.after, p.before)
            with self.assertRaises(ValueError):
                revise(b, [0])
        for raw in ("UTM_SOURCE=hello", "u%74m_source=a", "q=gclid", "q=utm_term=2", "#?utm_campaign=2"):
            b = basket(SITE + "?" + raw)
            self.assertEqual(preview(b), ())
            self.assertFalse(has_tags(b))

    def test_group_only_checked_links_and_undo_in_original_order(self):
        links = basket(MARKED, SITE, SHORT)
        links, _ = links.collect([PLAIN, MARKED], "Workspace")
        edits = Edits()
        edits.update(links)
        revision = revise(links, (0, 2))
        edits.update(revision.after)
        self.assertEqual(edits.current.urls, (PLAIN, SITE, SITE + "#"))
        self.assertEqual(edits.current.links[0].origins, ("Pasted", "Workspace"))
        self.assertEqual(edits.current.links[0].count, 3)
        self.assertEqual((revision.grouped, revision.removed), (1, 2))
        edits.undo()
        self.assertEqual(edits.current, links)
        edits.redo()
        self.assertEqual(edits.current, revision.after)
        unselected = links.select([0])
        self.assertIn("unchecked", preview(unselected)[0].reason)
        with self.assertRaises(ValueError):
            revise(unselected, [0])
        self.assertEqual(preview(links.select([3])), ())

    def test_cancelled_and_invalid_or_stale_selection(self):
        b = basket(MARKED, SIGNED, SHORT)
        for indices in ((-1,), (1,), (3,), (True,), (2.0,)):
            with self.assertRaises(ValueError):
                revise(b, indices)
        proposals = preview(b)
        with self.assertRaises(ValueError):
            combine(b.move(0, 1), proposals, [0])
        self.assertTrue(preview(b, normalize=lambda value: "")[0].reason)

        def cancel():
            raise InterruptedError

        with self.assertRaises(InterruptedError):
            preview(b, check=cancel)
        with self.assertRaises(InterruptedError):
            b.collect([SITE], "Open tabs", check=cancel)


class CampaignUI(BasketFrame):
    def test_individually_opt_in_edit_and_undo(self):
        d = self.dialog()
        d.assemble((PLAIN, MARKED, SIGNED, SHORT), "Pasted", self.review())
        self.assertTrue(d.tags.isVisible())
        original = d.basket

        def review_one(form):
            self.assertIn(MARKED, form.review.toPlainText())
            self.assertIn(PLAIN, form.review.toPlainText())
            self.assertFalse(form.apply.isEnabled())
            form.list.setCurrentRow(1)
            self.assertIn("Kept intact", form.review.toPlainText())
            self.assertFalse(form.list.item(1).flags() & Qt.ItemFlag.ItemIsUserCheckable)
            form.list.item(0).setCheckState(Qt.CheckState.Checked)
            self.assertTrue(form.apply.isEnabled())
            self.assertEqual(form.revision.grouped, 1)
            form.apply.click()
            return form.result()

        with patch.object(TagDialog, "exec", return_value=0):
            d.tags.click()
        self.assertEqual(d.basket, original)
        with patch.object(TagDialog, "exec", review_one):
            d.tags.click()
        self.assertEqual(d.basket.urls, (PLAIN, SIGNED, SHORT))
        self.assertEqual(d.basket.links[0].count, 2)
        d.list.undo.click()
        self.assertEqual(d.basket, original)
        self.b.save_settings.assert_not_called()
        self.b._add_web_tab.assert_not_called()

    def review(self):
        from octobrowse_ui.basket_review import review
        return review(self.b)

    def test_bulk_processing_uses_a_worker_and_keeps_ui_live(self):
        d = self.dialog()
        values = [f"{SITE}/{i}?q=boat&utm_medium=print" for i in range(70)]
        threads = set()

        def normalize(address):
            threads.add(threading.get_ident())
            return normalized(address)

        def paste(form):
            form.text.setPlainText("\n".join(values))
            form.collect()
            return form.result()

        def select(form):
            form.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            form.resize(480, 550)
            form.show()
            QTest.qWait(20)
            form.list.item(2).setCheckState(Qt.CheckState.Checked)
            form.apply.click()
            return form.result()

        with patch.object(PasteDialog, "exec", paste), patch("octobrowse_ui.link_basket.normalized", normalize):
            d.paste.click()
            self.assertTrue(d.job)
            wait(lambda: d.job is None)
            self.assertEqual(d.basket.urls, tuple(values))
            with patch.object(TagDialog, "exec", select):
                d.tags.click()
                self.assertTrue(d.job)
                wait(lambda: d.job is None)
            self.assertEqual(d.basket.urls[2], SITE + "/2?q=boat")
        self.assertTrue(threads)
        self.assertNotIn(threading.get_ident(), threads)
        self.assertFalse(self.b.archive_workers)

    def test_cancel_and_private_switch_publish_no_batch(self):
        d = self.dialog()
        slow = threading.Event()
        received = threading.Event()

        def block(value):
            received.set()
            slow.wait(3)
            return value

        large = tuple(f"{SITE}/{i}" for i in range(60))
        with patch("octobrowse_ui.link_basket.normalized", block):
            d.assemble(large, "Pasted", self.review())
            wait(received.is_set)
            self.b.tabs.setCurrentWidget(self.private)
            slow.set()
            wait(lambda: not self.b.archive_workers)
            self.assertFalse(d.isVisible())
            self.assertEqual(d.basket.urls, ())
            self.b.save_settings.assert_not_called()

    def test_real_paste_filter_is_literal_and_full_addresses_are_visible(self):
        d = self.dialog()
        d.assemble((SITE + "?q=one&utm_source=search", SIGNED), "Pasted", self.review())
        self.assertEqual(d.list.table.item(1, 0).text(), SIGNED)
        self.assertTrue(d.tags.isVisible())
        d.list.preset.setCurrentIndex(1)
        d.list.apply.click()
        self.assertFalse(d.tags.isVisible())

    def test_reflow_in_place_as_actions_appear_and_disappear(self):
        from octobrowse_ui.chrome import stylesheet

        self.b.setStyleSheet(stylesheet(self.b.colors, "assets/close.svg"))
        d = self.dialog()
        for width in (480, 570, 730, 846, 1090):
            d.resize(width, 580)
            QTest.qWait(20)
            d.assemble((MARKED, SIGNED), "Pasted", self.review())
            QTest.qWait(35)
            self.assertTrue(d.tags.isVisible())
            self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0, width)
            d.list.remove.click()
            self.assertFalse(d.tags.isVisible())
            self.assertFalse(d.basket.urls)
