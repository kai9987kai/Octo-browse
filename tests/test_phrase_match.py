"""A deliberately slow substring oracle, independent of the production offset map."""

import random
import re
import unittest

from octobrowse.phrase_match import MAX_PHRASE, Phrases, Span, TextIndex
from octobrowse.readability import MAX_READABLE_CHARS


def exhaustive(text: str, term: str, match_case: bool, spaces: bool) -> list[Span]:
    def transform(value: str) -> str:
        if spaces:
            value = re.sub(r"\s+", " ", value)
        return value if match_case else value.casefold()

    def boundary(index: int) -> bool:
        return (not spaces or index in (0, len(text))
                or not (text[index - 1].isspace() and text[index].isspace()))

    goal = transform(term)
    matches = []
    cursor = 0
    for i in range(len(text)):
        if i < cursor or not boundary(i):
            continue
        for end in range(i + 1, len(text) + 1):
            if boundary(end) and transform(text[i:end]) == goal:
                matches.append(Span(i, end))
                cursor = end
                break
    return matches


class Matches(unittest.TestCase):
    def test_compare_to_exhaustive_original_slices(self):
        seed = random.Random(4231)
        letters = "aAẞßSsiİ\u0307🧪夜Σςσ \t\nﬀf"
        for _ in range(240):
            text = "".join(seed.choices(letters, k=seed.randrange(1, 17)))
            start = seed.randrange(len(text))
            term = text[start:start + seed.randrange(1, 6)]
            if not term.strip():
                term = "ss"
            for sensitive in (False, True):
                for spaced in (False, True):
                    query = Phrases(term, match_case=sensitive, flexible_space=spaced)
                    expected = exhaustive(text, term, sensitive, spaced)
                    view = TextIndex(text, query)
                    count = view.counts()
                    self.assertEqual(count, (len(expected), 0), (text, query))
                    self.assertEqual([view.locate(0, i + 1) for i in range(count[0])], expected, (text, query))

    def test_original_code_points_and_multiline_input(self):
        text = "🚋 Straße \n  Nord   STRASSE\tNORD"
        query = Phrases("STRASSE NORD", "ss", flexible_space=True)
        view = TextIndex(text, query)
        self.assertEqual(view.counts(), (2, 2))
        for which, words in enumerate((("Straße \n  Nord", "STRASSE\tNORD"), ("ß", "SS"))):
            for n, original in enumerate(words, 1):
                span = view.locate(which, n)
                self.assertEqual(span.start, text.index(original))
                self.assertEqual(text[span.start:span.end], original)

    def test_never_cut_a_case_expansion_in_half(self):
        view = TextIndex("sßİ", Phrases("ss", "i"))
        self.assertEqual(view.counts(), (1, 0))
        self.assertEqual(view.locate(0), Span(1, 2))
        self.assertEqual(TextIndex("ﬀ", Phrases("f", "ff")).counts(), (0, 1))

    def test_independent_literal_non_overlapping_occurrences(self):
        view = TextIndex("aaaaA .+.*", Phrases("aa", ".+", match_case=True))
        self.assertEqual(view.counts(), (2, 1))
        self.assertEqual(view.locate(0, 2), Span(2, 4))
        self.assertEqual(view.locate(1), Span(6, 8))
        self.assertEqual(TextIndex("AAA", Phrases("a", "aa")).counts(), (3, 1))

    def test_absence_repeated_noise_and_final_occurrence(self):
        view = TextIndex("a" * MAX_READABLE_CHARS, Phrases("a", "b"))
        self.assertEqual(view.counts(), (MAX_READABLE_CHARS, 0))
        self.assertEqual(view.locate(0, MAX_READABLE_CHARS), Span(MAX_READABLE_CHARS - 1, MAX_READABLE_CHARS))
        for position in ((1, 1), (0, 0), (2, 2), (0, MAX_READABLE_CHARS + 1)):
            with self.assertRaises(ValueError):
                view.locate(*position)
        with self.assertRaises(ValueError):
            TextIndex("a", Phrases("a")).locate(1)

    def test_query_and_text_limits(self):
        for parts in (("",), (" ",), ("a", " "), ("a", "A"), ("SS", "ß"), ("x\0",),
                      ("\ud800",), ("b", "x" * (MAX_PHRASE + 1)), ("a  b", "A b", False, True)):
            with self.assertRaises(ValueError):
                Phrases(*parts)
        with self.assertRaises(ValueError):
            TextIndex("a" * (MAX_READABLE_CHARS + 1), Phrases("a"))

    def test_cancellation_in_projection_and_search(self):
        def stop():
            raise InterruptedError

        with self.assertRaises(InterruptedError):
            TextIndex("ß" * 5000, Phrases("ss"), stop).counts()
        with self.assertRaises(InterruptedError):
            TextIndex("a", Phrases("a"), stop).locate(0)
