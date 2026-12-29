"""The local tokenizer must preserve Unicode and source boundaries exactly."""

from __future__ import annotations

import re
import sys
import unittest
from dataclasses import replace

from octobrowse import ai_context, cortex_serving as worker
from octobrowse.cortex import features, ranking
from octobrowse.cortex.sources import collect
from octobrowse.cortex.tutorial import QUESTION, tutorial


class MixedTextTests(unittest.TestCase):
    def same_tokens(self, value):
        self.assertEqual(value, "".join(worker._runs(value)))
        self.assertEqual(worker.words(value), features.words(value))
        self.assertEqual(worker._tokenize(value), ai_context._tokenize(value))

    def test_long_ascii_runs_have_literal_space_boundaries(self):
        for length in (0, 1, 63, 64, 95, 96, 97, 127, 128, 512):
            for part in ("x", "_", "'", " ", "\t", "3"):
                span = part * length
                for value in (
                    "é" + span + "海", "é " + span + " 海", "ﬁ" + span + " \u0301",
                    "𐐀" + span + " " + span + "ß", span + " Ø", "Ø " + span,
                    "👓 " + " a'bÆƕ c " + span + " 翻訳 " + span + " 部",
                ):
                    self.same_tokens(value)

    def test_normalization_and_contractions_at_a_fast_span(self):
        for term in ("ﬁ", "㍿", "①", "ℌ", "İ", "ß", "ſ", "\u0301", "\u0327", "カ\u3099",
                     "각", "\u200d", "ﬂ’Ä", "ΑΊ", "Δϒ", "🏳️‍🌈", "l'équipe"):
            phrase = "we've re-read 43 words. " * 8
            for left in (term, term + " ", "x'" + term + " ", "Ꜳ’" + term):
                for right in (" " + term, term + "語", " \u0301" + term):
                    self.same_tokens(left + phrase + right)

    def test_date_prefix_filter_handles_every_casefold_exception(self):
        # IGNORECASE can match a non-ASCII code point for an ASCII
        # letter. The optimization is valid only on already folded text.
        letter = re.compile("[a-z]", re.I)
        exceptions = {c for c in map(chr, range(128, sys.maxunicode + 1))
                      if letter.fullmatch(c) and not c.casefold().isascii()}
        for char in exceptions:
            folded = char.casefold()
            for prefix in features._DATE_PREFIXES:
                self.assertFalse(any(re.fullmatch(re.escape(c), folded, re.I) for c in prefix))
        for prefix in features._DATE_PREFIXES:
            text = f"年 {prefix.upper()} 11 号".casefold()
            self.assertTrue(worker.possible_date(text))

    def test_folded_words_and_whole_word_cues_keep_their_meaning(self):
        words = ["according", "reported", "said", "survey", "instead", "defined", "does", "is", "not", "sın",
                 "dİdn’t", "isn’t", "didn't", "non", "neıther", "wıthout", "pas", "km", "kwh", "％", "%",
                 "miles", "ſep 19", "Sep ٢", "18٤٢", "2027-08-10", "O’Brien", "２１", "revised", "Km",
                 "ANNOUNCED", "⑵", "Ꜳ", "example"]
        selection = tutorial("cues")
        for left, right in (("", ""), ("国", "井"), ("_a", "_x"), ("_", "_"), ("é", "µ"), (" ", "。"),
                            ("ø ", "\u0301"), ("・", "国"), ("—", "´")):
            body = "\n".join("Écho " + left + word + right for word in words)
            doc = replace(selection.documents[0], text=body)
            parts = collect(replace(selection, documents=(doc,)), QUESTION)[0]
            self.assertEqual(len(parts), len(words))
            self.assertEqual(worker.prepare(QUESTION, parts), features.prepare(QUESTION, parts))

    def test_dates_and_measurements_in_two_distinct_scripts(self):
        selection = tutorial("editions")
        for before, after in (
            ("ſeptember 3, 2024", "Sept 4, 2024"), ("3 Jan 2024", "3 Jan 2023"),
            ("19٩٩", "20١٠"), ("18 Jan", "18 Feb"), ("2023-11-22", "2024-12-21"),
            ("2 km", "13 km"), ("14%", "16%"), ("no increase", "increase"),
        ):
            docs = tuple(replace(doc, text=f"État 東京. Harbor records {term}. " + "Survey station " * 10)
                         for doc, term in zip(selection.documents[:2], (before, after), strict=True))
            req = ranking.Request(3, replace(selection, documents=docs), "harbor survey station", ranking.Order.SIMPLE)
            self.assertEqual(worker.analyze(req), ranking.analyze(req))

    def test_long_alternating_runs_and_unbroken_tokens(self):
        for chunk in ("号", "ř", "ğ ", "\u200c", "’", "˙", "ن", "a’b", "Ａ", "中_"):
            for sep in (" ", "\t", "\n", "\r", "", "'", "_"):
                self.same_tokens(((chunk + sep + "x" * 97 + sep) * 18)[:1600])


if __name__ == "__main__":
    unittest.main()
