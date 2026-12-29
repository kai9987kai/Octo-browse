"""Check a frozen study and optionally compare all non-timing fields with a fresh rerun."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .lock import ROOT, verify

ARCHIVED = ROOT / "docs/cortex/validation/study"
PARTS = ("disagreements", *(f"{group}-{split}" for group in ("feedback", "field", "public")
                           for split in ("test", "confirmation")))
LIMIT = 2 * 1024**2


def check(folder: Path) -> tuple[dict, dict]:
    """Read only known filenames. Always validate original raw checksums before ignoring durations."""
    results = {}
    hashes = {}
    for name in (*PARTS, "study"):
        path = folder / f"{name}.json"
        if not path.is_file() or path.is_symlink() or path.stat().st_size > LIMIT:
            raise ValueError(f"Missing or invalid receipt {name}.")
        raw = path.read_bytes()
        hashes[path.name] = hashlib.sha256(raw).hexdigest()
        results[name] = json.loads(raw)
    receipt = results["study"]
    if receipt["lock"] != verify() or receipt.pop("sha256") != {k: v for k, v in hashes.items() if k != "study.json"}:
        raise ValueError("Receipt or evaluation input mismatch.")
    times = {"study": receipt.pop("seconds")}
    citations = 0
    decisions = 0
    for key in PARTS:
        data = results[key]
        if key.startswith("feedback-"):
            for group, report in data.items():
                times[key + "/" + group] = report.pop("mean_joint_update_us")
        elif key != "disagreements":
            times[key] = data.pop("seconds")
            panel = receipt["panels"][key]
            if (panel["citations"] != data["citations_verified"] or data["citation_failures"]
                    or panel["mean_ndcg10"] != {m: v["ndcg10"] for m, v in data["ranking"]["mean"].items()}
                    or panel["effect_gate"] != data["ranking"]["passes_effect_gate"]
                    or panel["native_decision_mismatches"] != data["parity"]["native_packed_different"]):
                raise ValueError(f"Invalid or inconsistent panel {key}.")
            citations += panel["citations"]
            decisions += data["parity"]["decisions"]
    if receipt["all_effect_gates"] != all(v["effect_gate"] for v in receipt["panels"].values()):
        raise ValueError("Summary decision mismatch.")
    return results, {"hashes": hashes, "citations": citations, "decisions": decisions, "durations": times}


def compare(first: Path, second: Path | None = None) -> dict:
    results, details = check(first)
    record = {"lock": results["study"]["lock"], "first": details}
    if second is not None:
        replay, other = check(second)
        if results != replay:
            names = [k for k in results if results[k] != replay[k]]
            raise ValueError(f"Non-timing fields differ in {names}. Compare on the same platform and backend.")
        record.update(replay=other, equal_non_timing_fields=True)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=Path, default=ARCHIVED)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    result = compare(args.first, args.replay)
    if args.save:
        with args.save.open("x", encoding="ascii", newline="\n") as file:
            file.write(json.dumps(result, indent=2) + "\n")
    print(result["lock"], result["first"]["citations"], "citations checked.",
          "Strict replay matched." if args.replay else "Archive verified.")
