"""Check the 4.4 field reference, exact conversions, clock readings and original text spans offline."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Iterator
from decimal import Decimal, localcontext
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.ferry_lesson import FIELD, notices  # noqa: E402
from octobrowse.measurements import difference, fields, key, parse  # noqa: E402
from octobrowse.number_series import Series  # noqa: E402
from octobrowse.number_trails import discover, scan  # noqa: E402

# Separate reference in decimal base units. Do not read the implementation's conversion tables.
FACTORS = {
    "Duration": {"ms": ".001", "s": "1", "min": "60", "h": "3600"},
    "Distance": {"mm": ".001", "cm": ".01", "m": "1", "km": "1000"},
    "Mass": {"mg": ".001", "g": "1", "kg": "1000"},
    "Volume": {"mL": ".001", "ml": ".001", "L": "1"},
    "Power": {"W": "1", "kW": "1000"},
    "Energy": {"Wh": "1", "kWh": "1000"},
    "Storage": {"B": "1", "kB": "1000", "MB": "1000000", "GB": "1000000000",
                "KiB": "1024", "MiB": "1048576", "GiB": "1073741824"},
    "Celsius": {"°C": "1"}, "Fahrenheit": {"°F": "1"}, "Number": {"": "1"},
    "Percentage": {"%": "1", "percent": "1", "PERCENT": "1"},
}
WORDS = {
    "ms": ["millisecond"], "s": ["second"], "min": ["minute"], "h": ["hour"],
    "mm": ["millimeter", "millimetre"], "cm": ["centimeter", "centimetre"],
    "m": ["meter", "metre"], "km": ["kilometer", "kilometre"], "g": ["gram"],
    "kg": ["kilogram"], "L": ["liter", "litre"], "W": ["watt"], "B": ["byte"],
}
NUMBERS = ("-999999999999.999999", "−0.000001", "-0", "0", "0.000001", "0.001", "+1", "0.50",
           "60.0", "90", "999999999999.999999")
SPACES = ("", " ", "\u00a0", "\u202f")


def formats() -> Iterator[tuple[str, str, Decimal]]:
    for kind, factors in FACTORS.items():
        for symbol, factor in factors.items():
            for gap in SPACES if symbol else ("",):
                yield kind, "{}" + gap + symbol, Decimal(factor)
            for word in WORDS.get(symbol, []):
                for form in (word, word.title(), word.upper()):
                    for suffix in ("", "s"):
                        yield kind, "{} " + form + suffix, Decimal(factor)
    for sign, kind in (("GBP", "GBP"), ("£", "GBP"), ("EUR", "EUR"), ("€", "EUR"), ("USD", "USD"), ("$", "$")):
        for gap in SPACES:
            yield kind, sign + gap + "{}", Decimal(1)
            if len(sign) == 3:
                yield kind, "{}" + gap + sign, Decimal(1)


def numbers() -> dict:
    variants = tuple(formats())
    assert len(set(variants)) == len(variants) == 265
    examples = {"Clock": parse("00:00")}
    deltas = 0
    for kind, template, factor in variants:
        previous = None
        for number in NUMBERS:
            amount = Decimal("1e9") * Decimal(number.replace("−", "-")) * factor
            literal = template.format(number)
            value = parse(literal)
            assert value and value.kind == kind and value.amount == amount, (literal, kind, value)
            if previous is not None:
                old, reference = previous
                assert difference(old, value).amount == amount - reference
                assert difference(value, old).amount == reference - amount
                deltas += 2
            previous = value, amount
            examples[kind] = value
    assert len(examples) == 16 and all(examples.values())
    blocked = 0
    for a, b in product(examples, repeat=2):
        if a != b:
            assert difference(examples[a], examples[b]) is None, (a, b)
            blocked += 1
    return dict(formats=len(variants), values=len(variants) * len(NUMBERS), kinds=len(examples),
                within_kind_deltas=deltas, cross_kind_pairs_withheld=blocked)


def clocks() -> dict:
    valid = invalid = 0
    for hour, minute in product(range(100), repeat=2):
        literal = f"{hour:02d}:{minute:02d}"
        value = parse(literal)
        if hour < 24 and minute < 60:
            assert value and value.kind == "Clock" and value.display() == literal
            assert value.amount == (hour * 60 + minute) * 10**9
            valid += 1
        else:
            assert value is None, literal
            invalid += 1
    assert (valid, invalid) == (1440, 8560)
    return dict(times_admitted=valid, times_declined=invalid)


def workshop() -> dict:
    # Read literal value pairs. Never execute Markdown content.
    doc = (ROOT / "docs/numbers/README.md").read_text("utf-8")
    table = doc.split("### Field reference\n", 1)[1].split("Symbols are case-sensitive.", 1)[0]
    pairs = re.findall(r"`([^`|]+)` = `([^`|]+)`", table)
    assert len(pairs) == 11
    for a, b in pairs:
        assert parse(a) is not None and parse(a) == parse(b), (a, b)
    copies = notices()
    catalog = [(item.name, item.changes) for item in discover(copies).labels]
    data = scan(copies, FIELD)
    route = data.sources[0]
    limit = parse("75 min")
    assert limit and route.crossings(limit) == (2,)
    view = Series.select(data, route, limit)
    assert view.rows[2].reading.value == limit
    labels = (("Straße", "STRASSE"), ("RÉSUMÉ", "re\u0301sume\u0301"), ("平均 時間", "平均 時間"), ("Σύνολο", "ΣΎΝΟΛΟ"))
    count = 0
    for (literal, query), sep, end in product(labels, (":", "：", "=", "\t", " is ", " was "), ("\n", ";", "|", "•")):
        prefix = f"⛴️ 𐐀{end}"
        expected = literal + sep + " 75 min"
        text = prefix + expected + end + "Next: 99 km"
        row, = fields(text, wanted=key(query))
        assert row.literal == text[row.start:row.end] == expected
        assert row.raw == text[row.value_start:row.end] == "75 min"
        assert row.quantity == limit and row.start == len(prefix)
        count += 1
    return dict(equivalences_in_workshop=len(pairs), workshop_fields=catalog, unicode_quotes=count,
                workshop_table_sha256=hashlib.sha256(table.encode()).hexdigest())


def check() -> dict:
    if not __debug__:
        raise RuntimeError("Run the field checks with Python assertions enabled.")
    with localcontext() as context:
        context.prec = 70
        return numbers() | clocks() | workshop()


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
