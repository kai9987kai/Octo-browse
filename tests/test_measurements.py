"""Declared field grammar and exact quantities, including adversarial punctuation."""

import unittest

from octobrowse.measurements import MAX_LABEL, SCALE, difference, fields, key, label_text, parse
from octobrowse.readability import MAX_READABLE_CHARS


class MeasurementTests(unittest.TestCase):
    def test_exact_units(self):
        for a, b in [
            ("1.5 h", "90 minutes"), ("0.005 seconds", "5 ms"), ("1 kilometre", "100000 cm"),
            ("2 mg", "0.002 grams"), ("−0.003 kg", "-3 g"), ("1.7 L", "1700 ml"),
            ("2.05 kW", "2050 W"), ("1 kWh", "1000 Wh"), ("0.123 percent", "+0.123%"),
            ("0.05 GB", "50000 kB"), ("2 MiB", "2048 KiB"), ("1 GiB", "1073741824 bytes"),
            ("£18.1", "18.10 GBP"), ("€1", "EUR 1"), ("USD10", "10USD"), ("007.0", "7"),
        ]:
            with self.subTest(a=a, b=b):
                self.assertIsNotNone(parse(a))
                self.assertEqual(parse(a), parse(b))
                self.assertEqual(difference(parse(a), parse(b)).amount, 0)

    def test_smallest_largest_and_negative_zero(self):
        self.assertEqual(parse("0.000001 mm").amount, 1)
        self.assertEqual(parse("−0.000001 mm").display(), "−0.000000001 m")
        self.assertEqual(parse("999999999999.999999 kg").display(), "999999999999999.999 g")
        self.assertEqual(parse("-0.0%").display(), "0%")
        self.assertEqual(parse("−1.01").display(), "−1.01")
        self.assertEqual(parse("1.25 h").amount, 4500 * SCALE)
        self.assertEqual(parse("4\u202fminutes").display(), "4 min")

    def test_displays_and_clock_semantics(self):
        self.assertEqual(parse("20%").display(), "20%")
        self.assertEqual(difference(parse("27%"), parse("30%")).display(difference=True), "+3 percentage points")
        self.assertEqual(parse("23:09").display(), "23:09")
        self.assertEqual(parse("00:00").display(), "00:00")
        delta = difference(parse("23:59"), parse("00:01"))
        self.assertEqual(delta.display(difference=True), "−1438 min on the clock")
        self.assertEqual(parse("£5").display(), "5 GBP")
        self.assertEqual(difference(parse("1 h"), parse("75 min")).display(difference=True), "+15 min")
        self.assertEqual(parse("3.025 GB").display(), "3025000000 B")
        self.assertEqual(parse("12.3 °F").display(), "12.3 °F")

    def test_incompatible_dimensions(self):
        for a, b in [("€5", "£5"), ("$2", "USD 2"), ("5 m", "5 min"), ("20", "20%"), ("3 W", "3 Wh"),
                     ("−10 °C", "14 °F"), ("2 s", "00:02"), ("5 kg", "5 L"), ("12", "12 km")]:
            self.assertTrue(parse(a) and parse(b))
            self.assertIsNone(difference(parse(a), parse(b)))
        self.assertIsNone(difference(None, parse("5 m")))
        self.assertNotEqual(parse("1 kB"), parse("1 KiB"))

    def test_declines_unknown_or_partial_numbers(self):
        for phrase in ("", "¼", "5e2", "inf", "NaN", "4-5", "- 3 h", "2 + 2", "1 km/h", "2026-10-01",
                       "1,500", "1 000", "10 MB/s", "1 Mb", "10 MHz", "7 pm", "9:35", "23:5", "24:00",
                       "23:60", "7:05:30", "1.0000001", "12 minutes each", "$4 £", "€5 EUR", "USD 5.0 kg",
                       "0.25..", "12kg later", "1" * 13, "\u202e2 kg", "1~2", "2 to 4", "£1m", "a" * 4000):
            with self.subTest(value=phrase[:25]):
                self.assertIsNone(parse(phrase))

    def test_labels_and_unicode_offsets(self):
        self.assertEqual(label_text("  Trip  length ："), "Trip length")
        self.assertEqual(key("Straße"), key("STRASSE"))
        self.assertEqual(key("CAFÉ"), key("cafe\u0301"))
        for invalid in ("a" * (MAX_LABEL + 1), "", "1", "Launch\nPage", "Link:a", "A\u202eB", "  ", 1):
            with self.assertRaises(ValueError):
                label_text(invalid)
        text = ("🛥 Intro.\n  Trip  length：  1.30 km. Time was  18 min |  Distance\t500 m• "
                "Fare = £3.25;\r\n Δ is −1.2 °C")
        result = list(fields(text))
        self.assertEqual([r.name for r in result], ["Trip length", "Time", "Distance", "Fare", "Δ"])
        for item in result:
            self.assertEqual(text[item.value_start:item.end], item.raw)
            self.assertEqual(parse(item.raw), item.quantity)
        self.assertEqual(text[result[0].span.start:result[0].end], "Trip  length：  1.30 km")
        self.assertEqual(list(fields(text, wanted=key("TRIP LENGTH"))), result[:1])

    def test_ambiguous_punctuation_hidden_controls_and_large_padding_never_supply_an_amount(self):
        for raw in ("1. 200", "90 min!", "90 min?", "1. 2.", "5\x0b", "\x0c5", "5\x1f", " " * 180 + "5"):
            with self.subTest(value=raw):
                item, = fields(f"Time: {raw}")
                self.assertIsNone(item.quantity)
                self.assertEqual(item.literal, "")
        for label in ("a\x0cb", "a\u2028b", "\x1forder", "a\x85b", "a\u2029b"):
            with self.assertRaises(ValueError):
                label_text(label)
        self.assertEqual(list(fields("Trip\x0blength: 4 km")), [])
        first, second = fields("Trip:\u00a02 min.\nTrip:\t2 min.")
        self.assertEqual(first.quantity, second.quantity)
        self.assertEqual(first.literal, "Trip:\u00a02 min")

    def test_long_lines_and_cancellable_batches(self):
        record, = fields("Name: " + "x" * 10000)
        self.assertIsNone(record.quantity)
        self.assertEqual(record.raw, "")
        self.assertFalse(list(fields("x" * (MAX_LABEL + 2) + ": 4 km")))
        self.assertFalse(list(fields("123: 12")))
        with self.assertRaises(ValueError):
            list(fields("x" * (MAX_READABLE_CHARS + 1)))
        calls = []

        def stop():
            calls.append(1)
            if len(calls) == 3:
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            list(fields("Time: 1 h\n" * 10000, check=stop))
