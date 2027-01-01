"""Cross-check shared paragraph boundaries and exact return locations against plain strings."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from octobrowse.readability import ReadablePage  # noqa: E402
from octobrowse.revision_map import scan  # noqa: E402
from octobrowse.saved_pages import SavedPage  # noqa: E402
from octobrowse.section_history import NO_BOUNDS, section  # noqa: E402

HERE = ROOT / "docs/maps"
OPTIONS = ("LABR", "LACR", "LARB", "LBABR", "ABR", "LR")
WORDS = {"L": "Été", "A": "The crossing", "B": "A blue boat 🛶", "C": "A grey boat 🛶", "R": "端"}


def steady(versions, key):
    if any(v.count(key) != 1 for v in versions):
        return False
    for a, b in ((0, 1), (1, 2), (2, 3), (0, 3)):
        left, right = versions[a], versions[b]
        for word in left:
            if left.count(word) == right.count(word) == 1:
                if (left.index(key) < left.index(word)) != (right.index(key) < right.index(word)):
                    return False
    return True


def compare(versions, totals):
    source = "https://port.example.test/guide"
    copies = [SavedPage(i + 1, 1_704_444_444 - i,
                        ReadablePage("\n\n".join(WORDS[x] for x in v), str(i), source))
              for i, v in enumerate(versions)]
    chart = scan(copies)
    stable = {key for key in WORDS if steady(versions, key)}
    ids = {t.text: k for k, t in enumerate(chart.tracks)}
    totals["histories"] += 1
    for i, text in enumerate(versions):
        for j, key in enumerate(text):
            totals["references"] += 1
            left = [w for w in text[:j] if w in stable]
            right = [w for w in text[j + 1:] if w in stable]
            nth = text[:j + 1].count(key)
            try:
                result = section(chart, ids[WORDS[key]], i, nth)
            except ValueError as e:
                assert str(e) == NO_BOUNDS and (not left or not right)
                totals["declined"] += 1
                continue
            assert left and right
            top, bottom = left[-1], right[0]
            assert chart.tracks[result.above].text == WORDS[top]
            assert chart.tracks[result.below].text == WORDS[bottom]
            assert (result.reference.place.version, result.reference.place.paragraph) == (i, j + 1)
            totals["supported"] += 1
            sequences = [v[v.index(top) + 1:v.index(bottom)] for v in versions]
            patterns = list(dict.fromkeys(sequences))
            assert tuple(patterns.index(v) + 1 for v in sequences) == result.patterns
            for k, lines in enumerate(result.editions):
                totals["sequences"] += 1
                totals["empty"] += int(not lines)
                assert [chart.tracks[p.row].text for p in lines] == [WORDS[w] for w in sequences[k]]
                for offset, p in enumerate(lines, versions[k].index(top) + 1):
                    v, copy = versions[k], copies[k]
                    assert p.occurrence == v[:offset + 1].count(v[offset])
                    assert p.place == chart.locate(copy, p.row, k, p.occurrence)
                    real = sum(len(WORDS[w]) + 2 for w in v[:offset])
                    assert p.place.start == real and p.place.end == real + len(WORDS[v[offset]])
                    totals["exact_locations"] += 1
                    totals["later_occurrences"] += int(p.occurrence > 1)


def replay():
    stats = Counter()
    for versions in product(OPTIONS, repeat=4):
        compare(versions, stats)
    assert stats["histories"] == 1296 and stats["supported"] + stats["declined"] == stats["references"]
    plan = (HERE / "CONTEXT.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(plan_lf_sha256=hashlib.sha256(plan).hexdigest(), vocabulary=WORDS, options=list(OPTIONS),
                observations=dict(sorted(stats.items())), all_checks_matched=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    answer = replay()
    if parser.parse_args().verify:
        if json.loads((HERE / "context.json").read_bytes()) != answer:
            raise SystemExit("The shared-boundary comparison changed.")
        print("All reference histories, patterns and paragraph locations matched.")
    else:
        print(json.dumps(answer, indent=2))
