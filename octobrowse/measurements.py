"""Conservative, locale-independent readings from short labelled fields.

The input stays literal. Integer amounts use billionths of each family's base
unit. Even a millionth of a millimetre has an exact representation.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass

from .phrase_match import Check, Span
from .readability import MAX_READABLE_CHARS

SCALE = 1_000_000_000
MAX_LABEL = 72
MAX_VALUE = 48
MAX_FIELD = 180

# Case matters for symbols. In particular, MB and Mb cannot be interchanged.
_UNITS = {
    "": ("Number", 1000),
    "%": ("Percentage", 1000),
    "mm": ("Distance", 1), "cm": ("Distance", 10), "m": ("Distance", 1000), "km": ("Distance", 1_000_000),
    "ms": ("Duration", 1), "s": ("Duration", 1000), "min": ("Duration", 60_000), "h": ("Duration", 3_600_000),
    "mg": ("Mass", 1), "g": ("Mass", 1000), "kg": ("Mass", 1_000_000),
    "mL": ("Volume", 1), "ml": ("Volume", 1), "L": ("Volume", 1000),
    "W": ("Power", 1000), "kW": ("Power", 1_000_000),
    "Wh": ("Energy", 1000), "kWh": ("Energy", 1_000_000),
    "B": ("Storage", 1000), "kB": ("Storage", 1_000_000), "MB": ("Storage", 10**9),
    "GB": ("Storage", 10**12), "KiB": ("Storage", 1024 * 1000), "MiB": ("Storage", 1024**2 * 1000),
    "GiB": ("Storage", 1024**3 * 1000), "°C": ("Celsius", 1000), "°F": ("Fahrenheit", 1000),
}
_WORDS = {
    "second": "s", "minute": "min", "hour": "h", "millisecond": "ms",
    "millimetre": "mm", "millimeter": "mm", "centimetre": "cm", "centimeter": "cm",
    "metre": "m", "meter": "m", "kilometre": "km", "kilometer": "km",
    "gram": "g", "kilogram": "kg", "litre": "L", "liter": "L", "watt": "W", "byte": "B",
}
_NAMES = {word + s: symbol for word, symbol in _WORDS.items() for s in ("", "s")} | {"percent": "%"}
_MONEY = {"£": "GBP", "€": "EUR", "GBP": "GBP", "EUR": "EUR", "USD": "USD", "$": "$"}
_SYMBOLS = {kind: symbol for symbol, (kind, scale) in _UNITS.items() if scale == 1000}

_CLOCK = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
_DECIMAL = re.compile(
    r"(?:(£|€|\$|GBP|EUR|USD)[ \t\u00a0\u202f]*)?"
    r"([+\-−]?)([0-9]{1,12})(?:\.([0-9]{1,6}))?[ \t\u00a0\u202f]*([a-zA-Z°%]{0,16})"
)
# Delimit whole fields, never numbers inside ranges, sentences or other tokens.
# Treat a question mark or a spaced decimal continuation as ambiguous.
# "Time: 90?" and "Cost: 1. 200" are not unambiguous readings.
_BREAK = re.compile(r"[\r\n;|•\u2028\u2029]+|\.(?=\s|$)(?![ \t\u00a0\u202f]*[0-9])|[!?](?=\s|$)")
_SEPARATOR = re.compile(r"[:=：]|\t+| (?i:is|was) ")
_SPACE = re.compile(r"\s+")
_HORIZONTAL = " \t\u00a0\u202f"
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def _decimal(amount: int) -> str:
    whole, fraction = divmod(abs(amount), SCALE)
    tail = f".{fraction:09d}".rstrip("0").rstrip(".")
    return ("−" if amount < 0 else "") + str(whole) + tail


@dataclass(frozen=True, slots=True)
class Quantity:
    kind: str
    amount: int

    def display(self, *, difference: bool = False) -> str:
        amount = self.amount
        sign = "+" if difference and amount > 0 else ""
        if self.kind == "Clock":
            minutes = amount // SCALE
            if difference:
                return f"{sign}{_decimal(amount)} min on the clock"
            return f"{minutes // 60:02d}:{minutes % 60:02d}"
        if self.kind == "Percentage":
            return sign + _decimal(amount) + (" percentage points" if difference else "%")
        if self.kind == "Duration" and amount and amount % (60 * SCALE) == 0:
            return sign + _decimal(amount // 60) + " min"
        if self.kind in _MONEY.values():
            return f"{sign}{_decimal(amount)} {self.kind}"
        suffix = _SYMBOLS[self.kind]
        return sign + _decimal(amount) + (" " + suffix if suffix else "")


def parse(value: str) -> Quantity | None:
    """Accept a complete, bounded amount. Never infer currency or decimal punctuation."""
    if not value or len(value) > MAX_VALUE:
        return None
    if time := _CLOCK.fullmatch(value):
        return Quantity("Clock", (int(time[1]) * 60 + int(time[2])) * SCALE)
    match = _DECIMAL.fullmatch(value)
    if not match:
        return None
    prefix, sign, whole, fraction, suffix = match.groups()
    millionths = int(whole) * 1_000_000 + int((fraction or "").ljust(6, "0"))
    if sign in ("-", "−"):
        millionths = -millionths
    if prefix or suffix in _MONEY:
        if prefix and suffix:
            return None
        return Quantity(_MONEY[prefix or suffix], millionths * 1000)
    unit = _UNITS.get(_NAMES.get(suffix.lower(), suffix))
    if unit is None:
        return None
    kind, multiplier = unit
    return Quantity(kind, millionths * multiplier)


def difference(first: Quantity | None, last: Quantity | None) -> Quantity | None:
    if first is None or last is None or first.kind != last.kind:
        return None
    return Quantity(first.kind, last.amount - first.amount)


def label_text(label: str) -> str:
    """Normalize spaces only in a field name, never rewrite the saved passage."""
    if not isinstance(label, str) or len(label) > MAX_LABEL or _CONTROL.search(label):
        raise ValueError(f"Use one field name of at most {MAX_LABEL} characters.")
    text = _SPACE.sub(" ", label.strip().rstrip(":=：").rstrip())
    if (not text or not any(c.isalpha() for c in text)
            or any(unicodedata.category(c).startswith("C") or c in ":=：;|•" for c in text)):
        raise ValueError("Enter a field name, such as Crossing time.")
    return text


def key(label: str) -> str:
    return unicodedata.normalize("NFC", label).casefold()


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    start: int
    value_start: int
    end: int
    raw: str
    quantity: Quantity | None
    literal: str

    @property
    def span(self) -> Span:
        return Span(self.start, self.end)


def _field(text: str, start: int, stop: int, wanted: str) -> Field | None:
    # Limit label probing even for a single extremely long line.
    while start < stop and text[start] in _HORIZONTAL:
        start += 1
    match = _SEPARATOR.search(text, start, min(start + MAX_LABEL + 5, stop))
    if not match:
        return None
    label = text[start:match.start()].rstrip(_HORIZONTAL)
    if not label or len(label) > MAX_LABEL or _CONTROL.search(label):
        return None
    clean = _SPACE.sub(" ", label)
    if wanted and key(clean) != wanted:
        return None
    try:
        name = label_text(clean)
    except ValueError:
        return None
    pos = match.end()
    uncertain = text[stop:stop + 1] in ("?", "!")
    while pos < stop and text[pos] in _HORIZONTAL:
        pos += 1
    while pos < stop and text[stop - 1] in _HORIZONTAL:
        stop -= 1
    # Count unrecognized and overlong values too. A second unusable field
    # must never make a repeated label look unique.
    raw = text[pos:stop] if stop - pos <= MAX_VALUE else ""
    value = None if uncertain or stop - start > MAX_FIELD else parse(raw)
    literal = text[start:stop] if value else ""
    return Field(name, start, pos, stop, raw, value, literal)


def fields(text: str, *, wanted: str = "", check: Check | None = None) -> Iterator[Field]:
    """Yield source offsets. Pass a normalized key to restrict work to one label."""
    if len(text) > MAX_READABLE_CHARS:
        raise ValueError("Page exceeds the readable text limit.")
    start = 0
    if check:
        check()
    for index, boundary in enumerate(_BREAK.finditer(text)):
        if check and not index % 128:
            check()
        if item := _field(text, start, boundary.start(), wanted):
            yield item
        start = boundary.end()
    if item := _field(text, start, len(text), wanted):
        yield item
