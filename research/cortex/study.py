"""Run locked measurement once in a fresh output directory. No browser profile, network or hidden fitting."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

from octobrowse.cortex.inference import diagnose

from .adaptation import replay
from .fixtures import SEED, manifest
from .lock import verify
from .metrics import RESAMPLES
from .panels import FILES, read
from .scoring import disagreements, external, synthetic


def write(directory: Path, name: str, data: object) -> None:
    with (directory / f"{name}.json").open("x", encoding="utf-8", newline="\n") as fp:
        fp.write(json.dumps(data, ensure_ascii=True, indent=2, allow_nan=False) + "\n")


def exercise():
    """No held-out data. This path never consults SQuAD or the evaluation disagreement pairs."""
    from .panels import article_cases
    from .scoring import Parity, ranking, verify as verify_pool

    probe = diagnose()
    _, histories = replay("calibration", smoke=True)
    dry = synthetic("development", histories, probe.verified, smoke=True)
    if dry["queries"] != 8 or dry["citation_failures"] or dry["parity"]["native_packed_different"]:
        raise RuntimeError("Synthetic preflight failed.")
    article = {"title": "Practice", "paragraphs": [
        {"context": f"The {i} birds nested by the western pier.",
         "qas": [{"id": str(i), "question": "Where did the birds nest?",
                  "answers": [{"answer_start": 0, "text": "The"}]}]} for i in range(65)]}
    for case in article_cases(article):
        variants, _, _ = ranking(case.query, case.pool, Parity(probe.verified))
        if verify_pool(case.pool, variants) != 320:
            raise RuntimeError("Paragraph preflight failed.")
    print("Practice data passed with two development families and a generated 64-paragraph article.")


def main(folder: Path, output: Path, require_native: bool):
    if sys.flags.optimize:
        raise SystemExit("Keep all replay checks enabled.")
    lock = verify()
    if manifest() != json.loads(Path(__file__).with_name("fixtures.json").read_bytes()):
        raise SystemExit("Fixture digest mismatch.")
    for name in FILES:
        read(folder, name)
    probe = diagnose()
    if not probe.reference_ok or (require_native and not probe.verified):
        raise SystemExit("The requested reference backend did not pass its golden checks.")
    output.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    receipt = {"lock": lock, "seed": SEED, "paired_resamples": RESAMPLES,
               "python": platform.python_version(), "numpy": np.__version__, "os": platform.platform(),
               "runtime": probe.backend if probe.verified else "Packed Python research oracle only",
               "model": probe.checksum, "golden": probe.count, "max_error": probe.max_error, "panels": {}}
    for split in ("test", "confirmation"):
        print("Replaying feedback", split, flush=True)
        feedback, histories = replay(split)
        write(output, "feedback-" + split, feedback)
        print("Evaluating original cases", split, flush=True)
        study = synthetic(split, histories, probe.verified)
        write(output, "field-" + split, study)
        print("Locating public paragraphs", split, flush=True)
        public = external(folder, split, probe.verified)
        write(output, "public-" + split, public)
        for label, data in (("field", study), ("public", public)):
            scores = data["ranking"]
            receipt["panels"][label + "-" + split] = {
                "families": scores["families"], "queries": data["queries"],
                "mean_ndcg10": {key: v["ndcg10"] for key, v in scores["mean"].items()},
                "strongest_simple": scores["strongest_simple"], "effect_gate": scores["passes_effect_gate"],
                "citations": data["citations_verified"], "native_decision_mismatches":
                    data["parity"]["native_packed_different"],
            }
    write(output, "disagreements", disagreements())
    receipt["seconds"] = time.perf_counter() - started
    receipt["sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(output.glob("*.json"))}
    receipt["all_effect_gates"] = all(p["effect_gate"] for p in receipt["panels"].values())
    if verify() != lock:
        raise RuntimeError("Lock changed mid-study.")
    write(output, "study", receipt)
    print("Complete", lock, "all effect gates:", receipt["all_effect_gates"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument("--public", type=Path, help="Local directory containing the two pinned SQuAD files.")
    cli.add_argument("--output", type=Path)
    cli.add_argument("--require-native", action="store_true")
    options = cli.parse_args()
    if options.smoke:
        exercise()
    elif not options.public or not options.output:
        cli.error("Provide --public and a fresh --output or use --smoke.")
    else:
        main(options.public, options.output, options.require_native)
