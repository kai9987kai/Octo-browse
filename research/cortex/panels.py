"""Read pinned, local SQuAD files for the separately scored source-location check."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from octobrowse.cortex.budget import MAX_PASSAGE, MAX_QUERY
from octobrowse.cortex.features import terms
from octobrowse.cortex.sources import Document, Kind, Passage, check_plain

FILES = {
    "train-v1.1.json": "3527663986b8295af4f7fcdff1ba1ff3f72d07d61a20f487cb238a6ef92fd955",
    "dev-v1.1.json": "95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9",
}
MAX_FILE = 40_000_000
DATE = 1780531200.0


def hashed(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def read(folder: Path, name: str) -> list[dict]:
    if name not in FILES:
        raise ValueError("Use the two published filenames.")
    root = folder.absolute()
    path = root / name
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > MAX_FILE:
        raise ValueError("Unexpected evaluation file or directory.")
    with path.open("rb") as file:
        data = file.read(MAX_FILE + 1)
    if hashlib.sha256(data).hexdigest() != FILES[name]:
        raise ValueError("Official SQuAD 1.1 file digest mismatch.")
    return json.loads(data)["data"]


@dataclass(frozen=True, slots=True)
class PublicCase:
    family: str
    question: str
    query: str = field(repr=False)
    pool: tuple[Passage, ...] = field(repr=False)
    gold: int
    clipped: int
    gold_clipped: bool
    answer_visible: bool
    query_clipped: bool
    rejected: bool


def families(folder: Path, split: str) -> list[dict]:
    if split not in ("test", "confirmation"):
        raise ValueError("Only the two evaluation panels can access the public files.")
    fresh = read(folder, "dev-v1.1.json")
    if split == "test":
        dev = {entry["title"] for entry in fresh}
        articles = [entry for entry in read(folder, "train-v1.1.json") if entry["title"] not in dev]
    else:
        articles = fresh
    eligible = [article for article in articles if len(article["paragraphs"]) >= 10]
    ordered = sorted(eligible, key=lambda article: hashed(article["title"]))
    return ordered[:64] if split == "test" else ordered


def article_cases(article: dict) -> Iterator[PublicCase]:
    """Keep paragraph order, label by answer location and use no answer text as a feature."""
    title = article["title"]
    family = hashed(title)
    paragraphs = article["paragraphs"][:64]
    questions = [(hashed(q["id"]), index, q) for index, p in enumerate(paragraphs)
                 for q in p["qas"] if q.get("answers")]
    parts = [p["context"][:MAX_PASSAGE] for p in paragraphs]
    limited = [len(p["context"]) > MAX_PASSAGE for p in paragraphs]
    sources: list[Passage] = []
    try:
        source = Document(family, "article", Kind.EXAMPLE, 1, title.replace("_", " "),
                          "https://evaluation.example.test/article", "\n\n".join(parts), DATE,
                          clipped=any(limited))
        offset = 0
        for text in parts:
            p = Passage(source, offset, offset + len(text))
            if p.quote != text:
                raise AssertionError("Captured paragraph drift.")
            sources.append(p)
            offset += len(text) + 2
    except ValueError:
        # No relaxing the browser source gate. Charge zero for every question in a blocked family.
        sources.clear()
    for ident, gold, question in sorted(questions, key=lambda item: item[0])[:8]:
        query = question["question"][:MAX_QUERY]
        accepted = bool(sources and terms(query))
        try:
            check_plain(query, MAX_QUERY)
        except ValueError:
            accepted = False
        visible = any(answer["answer_start"] + len(answer["text"]) <= len(parts[gold])
                      for answer in question["answers"])
        yield PublicCase(family, ident, query if accepted else "", tuple(sources) if accepted else (),
                         gold, sum(limited), limited[gold], visible, query != question["question"], not accepted)


def public(folder: Path, split: str) -> Iterator[PublicCase]:
    for article in families(folder, split):
        yield from article_cases(article)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate file hashes without scoring or transmitting any text.")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    for filename, checksum in FILES.items():
        read(args.folder, filename)
        print(filename, checksum)
