"""Exercise the split scorer on fictional text only, including absent targets and damaged traces."""

from __future__ import annotations

from copy import deepcopy

from .two_questions import trial
from .two_scores import CONDITIONS, check_sample, split_order


def self_test() -> None:
    entries = []
    for i, place in enumerate(("river", "coast", "valley", "estuary")):
        parts = []
        for n in range(8):
            key = f"{place}{n}"
            text = f"{place} {key} held the {place} festival."
            if not i and not n:
                text += "\r\nPrinted notice."
            parts.append({"context": text, "qas": [{"question": f"Which {place} {key}?",
                          "answers": [{"text": place, "answer_start": 0}], "id": key}]})
        entries.append({"title": place, "paragraphs": parts})
    block = trial(1, entries)
    assert block["breaks"] == 2 and len(block["cases"]) == 6
    for case in block["cases"]:
        a, b = case["targets"]
        for name, size in zip(CONDITIONS, [32, 64, 48], strict=True):
            sample = case[name]
            assert len(sample["groups"]) == size
            path = [index % 32 for index in sample["steps"]["two_questions"]]
            assert path == ([a] if name == "without_b" else [a, b])
            assert not (name == "without_b" and sample["sides"][1])
            bad = deepcopy(sample)
            bad["steps"]["two_questions"] = []
            try:
                check_sample(name, case["targets"], bad)
            except ValueError:
                pass
            else:
                raise AssertionError("Accepted a changed split decision.")
    groups = {0: 0, 1: 1, 2: 0, 3: 3, 4: 3, 5: 5}
    lists = [[0, 2, 1], [3, 4, 5]]
    assert split_order("two_questions", lists, groups) == [0, 3, 1, 5]
    assert split_order("a_first", lists, groups) == [0, 1, 3, 5]
    assert split_order("alternating", lists, groups) == [0, 3, 2, 4]
    entries[0]["paragraphs"][2]["context"] = ""
    assert all(c["blocked"] == "source" for c in trial(1, entries)["cases"])
    print("Two-question labels, mirror credit, withdrawn targets, blocked cases and decision checks passed.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions.")
    self_test()
