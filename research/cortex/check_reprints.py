"""Self-tests for the reprint scorer. Uses four fictional articles only."""

from __future__ import annotations

import copy
import itertools

from .reprint_scores import METHODS, MODES, matched, score
from .reprints import PAIRS, observe, prepare_group, question


def self_test():
    articles = []
    for index, place in enumerate(("river", "coast", "valley", "estuary")):
        parts = []
        for number in range(8):
            text = f"Harbor survey recorded {number + 1} nests in {place} area {number}."
            qa = {"id": f"example-{index}-{number}", "question": f"How many nests in {place} area {number}?",
                  "answers": [{"text": str(number + 1), "answer_start": text.index(str(number + 1))}]}
            parts.append({"context": text, "qas": [qa]})
        articles.append({"paragraphs": parts, "title": place})
    selections, slots, choices, clipped = prepare_group(7, articles)
    assert not clipped
    ids = []
    for i, pair in enumerate(PAIRS):
        query, info = question(7, i, pair, choices)
        assert tuple(g // 8 for g in info["targets"]) == pair and info["outside"] == 0
        ids.extend(info["ids"])
        for name, expected in (("once", 32), ("twice", 64)):
            result = observe(selections[name], query, slots)
            assert result["citations"] == expected and result["duplicate_links"] == expected - 32
            assert not result["abstain"]
            for mode, method in itertools.product(MODES, METHODS):
                trail = result[mode][method]
                assert len(set(trail)) == len(trail) == 4
                assert set(trail) <= set(range(expected))
    assert len(set(ids)) == 12
    for selection in selections.values():
        abstention = observe(selection, "unmatchedword", slots)
        assert abstention["abstain"] and all(not picks for picks in abstention["guarded"].values())
        assert all(len(picks) == 4 for picks in abstention["forced"].values())
    assert score([1, 33, 34, 2], {1, 2}) == (1, 0, 2, 2, 4)
    assert score([33, 34, 1, 2], {1, 2}) == (1, 1, 2, 2, 4)
    assert score([33, 1], {1, 2}) == (0, 0, 1, 1, 2)
    assert score([], {1, 2}) == (0, 0, 0, 0, 0)
    low = [0] * 32
    high = [3] * 32
    draws = [range(32)] * 4000
    assert matched(high, low, draws)["interval"] == [0.5, 0.5]
    assert matched(low, high, draws)["interval"] == [-0.5, -0.5]
    assert matched(high, high, draws)["ties"] == 32
    blocked = copy.deepcopy(articles)
    blocked[1]["paragraphs"][3]["context"] = "password: placeholder"
    assert not prepare_group(7, blocked)[0]
    assert question(1, 0, PAIRS[0], [[], [], [], []]) == ("", {"blocked": "missing"})
    print("Reprint fixtures, eligibility, identity, duplicate credit, budgets, abstention and paired scores passed.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Run with assertions enabled.")
    self_test()
