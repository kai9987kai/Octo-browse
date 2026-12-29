"""Bounded checks that saved quotations still occur in extracted source text.

These checks establish text presence only. They do not establish that a source
is accurate, that it supports a claim, or that its contents are unchanged.
"""

from __future__ import annotations

import ipaddress
import re
from bisect import bisect_left
from dataclasses import dataclass
from urllib.parse import urlsplit

from .quote_anchor import CONTEXT_CHARS, QuoteAnchor
from .readability import MAX_READABLE_CHARS


MAX_QUOTE_CHARS = 8_000
MAX_SOURCE_URL_CHARS = 8_192
MAX_EXCERPT_CHARS = 480
MAX_QUOTE_CHECKS = 100
_SPACE_RE = re.compile(r"\s+")
_NONSTANDARD_SPACES = re.compile(r"\s{2,}|[^\S ]")
_BAD_PERCENT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")


@dataclass(frozen=True, slots=True)
class QuoteCheck:
    """An observation about a full quote in the supplied page text."""

    status: str
    candidates: int = 0
    excerpt: str = ""
    message: str = ""
    matched_text: str = ""
    start: int = -1
    end: int = -1


@dataclass(frozen=True, slots=True)
class _PreparedText:
    text: str
    folded: str
    breaks: list[int]
    removed: list[int]

    def original(self, boundary: int) -> int:
        """Translate a folded Python code-point boundary to the input text."""
        return boundary + self.removed[bisect_left(self.breaks, boundary)]


def _fold(value: str) -> str:
    return _SPACE_RE.sub(" ", value)


def _fold_with_spans(text: str) -> tuple[str, list[int], list[int]]:
    """Store offsets only where the folded and original lengths diverge."""
    breaks: list[int] = []
    removed = [0]

    def collapse(match: re.Match[str]) -> str:
        extra = match.end() - match.start() - 1
        if extra:
            breaks.append(match.start() - removed[-1])
            removed.append(removed[-1] + extra)
        return " "

    return _NONSTANDARD_SPACES.sub(collapse, text), breaks, removed


def _prepare_text(text: str) -> _PreparedText:
    bounded = text[:MAX_READABLE_CHARS] if isinstance(text, str) else ""
    return _PreparedText(bounded, *_fold_with_spans(bounded))


def _occurrences(text: str, quote: str) -> tuple[int, int]:
    """Count overlapping matches without allocating an entry for each one."""
    first = text.find(quote)
    if first < 0:
        return 0, first
    if len(quote) == 1:
        return text.count(quote), first
    if text.find(quote, first + 1) < 0:
        return 1, first
    # Without a common prefix/suffix, non-overlapping count is exact.
    if quote[0] not in quote[1:] or quote[-1] not in quote[:-1]:
        return text.count(quote), first
    # A short list of genuinely separate occurrences is common even with
    # self-overlapping words. Avoid a Python scan in that case.
    position = first
    for count in range(1, 17):
        position = text.find(quote, position + 1)
        if position < 0:
            return count, first
    if text.count(quote[0]) == len(text):
        return len(text) - len(quote) + 1, first
    # Repetitive sources with long overlapping quotes can make repeated
    # find() calls rescan gigabytes. Count these in one linear KMP pass.
    prefix = [0] * len(quote)
    matched = 0
    for i in range(1, len(quote)):
        while matched and quote[matched] != quote[i]:
            matched = prefix[matched - 1]
        if quote[matched] == quote[i]:
            matched += 1
        prefix[i] = matched
    if not prefix[-1]:
        return text.count(quote), first
    count = matched = 0
    for char in text:
        while matched and quote[matched] != char:
            matched = prefix[matched - 1]
        if quote[matched] == char:
            matched += 1
            if matched == len(quote):
                count += 1
                matched = prefix[-1]
    return count, first


def _excerpt(text: str, start: int, end: int) -> str:
    left = max(0, start - 96)
    right = min(len(text), end + 96, left + MAX_EXCERPT_CHARS)
    return ("…" if left else "") + text[left:right] + ("…" if right < len(text) else "")


class QuoteMatcher:
    """Reuse one bounded text index during an incremental, cancellable review."""

    def __init__(self, text: str) -> None:
        self._source = _prepare_text(text)

    def check(self, quote: str, anchor: QuoteAnchor | None = None) -> QuoteCheck:
        return _check_prepared(self._source, quote, anchor)


def check_quote(
    text: str, quote: str, anchor: QuoteAnchor | None = None
) -> QuoteCheck:
    """Check the complete quote, allowing whitespace changes and no others.

    All occurrences, including overlapping and whitespace-equivalent ones,
    count as candidates. Multiple occurrences stay ambiguous unless exactly
    one reproduces every character of the anchor's stored surrounding context.
    The saved position hint never grants a match. Only the first
    ``MAX_READABLE_CHARS`` of the supplied text are inspected.
    """
    return QuoteMatcher(text).check(quote, anchor)


def check_quotes(
    text: str, items: list[tuple[str, QuoteAnchor | None]]
) -> list[QuoteCheck]:
    """Check at most the first 100 quotations, preparing source text once.

    Results preserve input order and the behavior of ``check_quote``. Entries
    after ``MAX_QUOTE_CHECKS`` are not inspected. No prepared text is cached
    outside this call, so checks against another page always use fresh text.
    """
    if not items:
        return []
    matcher = QuoteMatcher(text)
    return [matcher.check(quote, anchor) for quote, anchor in items[:MAX_QUOTE_CHECKS]]


def _check_prepared(
    prepared: _PreparedText, quote: str, anchor: QuoteAnchor | None
) -> QuoteCheck:
    if not isinstance(quote, str) or not quote.strip():
        return QuoteCheck("empty", message="No quoted text is available to check.")
    if len(quote) > MAX_QUOTE_CHARS:
        return QuoteCheck("missing", message="The quote exceeds the 8,000-character check limit.")
    text = prepared.text
    if not text:
        return QuoteCheck("missing", message="The quote was not found in the extracted page text.")
    quote = quote.strip()
    folded = prepared.folded
    needle = _fold(quote)
    count, position = _occurrences(folded, needle)
    if not count:
        return QuoteCheck("missing", message="The full quote was not found in the extracted page text.")

    if count > 1:
        eligible = 0
        context_valid = (
            isinstance(anchor, QuoteAnchor)
            and isinstance(anchor.exact, str)
            and len(anchor.exact) <= MAX_QUOTE_CHARS
            and _fold(anchor.exact.strip()) == needle
            and isinstance(anchor.prefix, str)
            and isinstance(anchor.suffix, str)
            and len(anchor.prefix) <= CONTEXT_CHARS
            and len(anchor.suffix) <= CONTEXT_CHARS
        )
        if context_valid and anchor is not None and (anchor.prefix or anchor.suffix):
            prefix, suffix = _fold(anchor.prefix), _fold(anchor.suffix)
            eligible, context_start = _occurrences(folded, prefix + needle + suffix)
            position = context_start + len(prefix)
        if eligible != 1:
            return QuoteCheck(
                "ambiguous",
                count,
                message=f"The full quote occurs {count} times; its saved context does not identify one occurrence.",
            )

    start, end = prepared.original(position), prepared.original(position + len(needle))
    matched = text[start:end]
    status = "exact" if matched == quote else "normalized"
    detail = (
        "The full quote is present verbatim."
        if status == "exact"
        else "The full quote is present with whitespace changes only."
    )
    if count > 1:
        detail += f" Saved context identifies one of {count} occurrences."
    return QuoteCheck(status, count, _excerpt(text, start, end), detail, matched, start, end)


def capture_quote_anchor(text: str, quote: str, *, offset: int | None = None) -> QuoteAnchor | None:
    """Capture context for a unique passage or a verified selection in this text.

    An offline text editor can identify the exact selected slice. Live DOM
    selections without this information must never guess between duplicates.
    """
    if not isinstance(quote, str) or not quote.strip() or len(quote) > MAX_QUOTE_CHARS:
        return None
    quote = quote.strip()
    fallback = QuoteAnchor(exact=quote)
    if not isinstance(text, str) or not text:
        return fallback
    text = text[:MAX_READABLE_CHARS]
    if type(offset) is int and offset >= 0 and text.startswith(quote, offset):
        end = offset + len(quote)
        return QuoteAnchor(
            exact=quote, prefix=text[max(0, offset - CONTEXT_CHARS):offset],
            suffix=text[end:end + CONTEXT_CHARS], offset_hint=offset,
        )
    prepared = _prepare_text(text)
    needle = _fold(quote)
    position = prepared.folded.find(needle)
    if position < 0 or prepared.folded.find(needle, position + 1) >= 0:
        return fallback
    start, end = prepared.original(position), prepared.original(position + len(needle))
    return QuoteAnchor(
        exact=quote,
        prefix=text[max(0, start - CONTEXT_CHARS) : start],
        suffix=text[end : end + CONTEXT_CHARS],
        offset_hint=start,
    )


def source_identity(value: str) -> tuple[object, ...] | None:
    """Return the source key shared by quote checks and saved revisions."""
    if (
        not isinstance(value, str)
        or not value
        or len(value) > MAX_SOURCE_URL_CHARS
        or any(character.isspace() or ord(character) < 32 or ord(character) == 127 for character in value)
        or "\\" in value
        or _BAD_PERCENT_RE.search(value)
    ):
        return None
    try:
        parsed = urlsplit(value)
        scheme = parsed.scheme
        if scheme not in {"http", "https", "file"}:
            return None
        hostname = parsed.hostname or ""
        port = parsed.port
        if scheme in {"http", "https"} and not hostname:
            return None
        if parsed.path and not parsed.path.startswith("/"):
            return None
        if scheme == "file" and (not parsed.path.startswith("/") or port is not None or "@" in parsed.netloc):
            return None
        if parsed.netloc.count("@") > 1 or parsed.netloc.endswith(":"):
            return None
        if hostname:
            if ":" in hostname:
                ipaddress.IPv6Address(hostname)
            else:
                ascii_host = hostname.encode("idna").decode("ascii")
                if not re.fullmatch(r"[A-Za-z0-9_.-]+", ascii_host) or ascii_host.startswith(".") or ".." in ascii_host:
                    return None
        userinfo = parsed.netloc.rsplit("@", 1)[0] if "@" in parsed.netloc else None
        if (scheme, port) in {("http", 80), ("https", 443)}:
            port = None
        path = parsed.path or ("/" if scheme in {"http", "https"} else "")
        return scheme, hostname.lower(), port, userinfo, path, parsed.query
    except (ValueError, UnicodeError):
        return None


def same_source_url(left: str, right: str) -> bool:
    """Compare source identity, normalizing only an empty HTTP(S) path to `/`."""
    identity = source_identity(left)
    return identity is not None and identity == source_identity(right)
