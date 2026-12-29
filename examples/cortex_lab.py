"""Launch the interactive lesson, or reproduce the article exercise without Qt or any external files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def check() -> None:
    from octobrowse.cortex.inspection import Trail, follow_up, suggest
    from octobrowse.cortex.ranking import Order, Request, analyze
    from octobrowse.cortex.tutorial import FOLLOW_UP, QUESTION, tutorial
    from octobrowse.cortex.visual import Presentation, Preview

    selection = tutorial("offline-lesson")
    result = analyze(Request(1, selection, QUESTION, Order.ORIGINAL))
    graph = result.graph
    if not graph.repeated or not graph.differences or result.insufficient or len(result.ranked) != 9:
        raise RuntimeError("The expected evidence was missing.")
    print(QUESTION)
    print("Candidates for inspection:")
    trail = Trail((), 2)
    for number in ("42", "37"):
        offer = suggest(graph, result.ranked, trail)
        if not offer:
            raise RuntimeError("Missing inspection.")
        part = graph.rows[offer.index].part
        if not selection.resolves(part) or number + " nests" not in part.quote:
            raise RuntimeError("The selected quotation or its identity changed.")
        trail = trail.visit(graph, offer.index)
        print(f"{part.source.title} [{part.start},{part.end})  {part.quote}")
        copy = Preview.create(selection, part.source, part)
        if copy.change(Presentation(size=19)).undo().style != copy.style or copy.text != part.source.text:
            raise RuntimeError("Preview check failed.")
    if follow_up(graph, trail) != FOLLOW_UP:
        raise RuntimeError("Unexpected next step.")
    print("The bulletin repeats the newsletter.")
    print(FOLLOW_UP)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Run the example without starting the browser.")
    if parser.parse_args().check:
        check()
    else:
        from main import main

        sys.argv[:] = [sys.argv[0], "--cortex-demo"]
        sys.exit(main())
