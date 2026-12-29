"""Matched temporary-profile comparisons with Cortex off. Run only on trusted OctoBrowse source trees."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import platform
import re
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).resolve()
QUERIES = ("", "harbor", "shorebird 125", "Straße", "STRASSE", "Málaga", "東京", "rare field", "notpresent",
           "survey coast", "café", "field–station", "T43", "bird", "岩", "2026", "har* OR survey")


def digest(items) -> str:
    raw = json.dumps(items, sort_keys=True, ensure_ascii=True, allow_nan=False, default=dataclasses.asdict)
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def memory() -> dict:
    """Whole process after the temporary dashboard closes. Include allocator and runtime high water marks."""
    if sys.platform != "win32":
        return {}
    import ctypes
    from ctypes import wintypes as wt

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("faults", wt.DWORD)]
        _fields_ += [(k, ctypes.c_size_t) for k in ("peak", "now", "pp", "p", "np", "n", "page", "peak_page")]

    get = ctypes.WinDLL("psapi").GetProcessMemoryInfo
    get.argtypes = [wt.HANDLE, ctypes.POINTER(Counters), wt.DWORD]
    get.restype = wt.BOOL
    counters = Counters()
    if not get(wt.HANDLE(-1), ctypes.byref(counters), ctypes.sizeof(counters)):
        raise OSError("Process memory unavailable.")
    return {"peak_working_set_bytes": counters.peak, "after_close_bytes": counters.now}


def flows(root: Path) -> dict:
    from octobrowse.ai_context import build_qa_prompt, build_summary_prompt, split_page_text
    from octobrowse.library_index import MAX_LIBRARY_RECORDS, LibraryIndex
    from octobrowse.page_archive import plan_restore, read_backup, write_backup
    from octobrowse.page_changes import align_panes, compare_pages
    from octobrowse.passages import find_passages
    from octobrowse.readability import ReadablePage
    from octobrowse.saved_pages import MAX_COPIES, SavedPages
    from octobrowse.version import __version__

    assert MAX_LIBRARY_RECORDS == 5000 and MAX_COPIES == 250
    samples, traces = {}, {}

    def run(label, action):
        start = time.perf_counter()
        value = action()
        samples[label] = round((time.perf_counter() - start) * 1000, 4)
        traces[label] = digest(value)
        return value

    records = []
    for i in range(MAX_LIBRARY_RECORDS):
        topic = ("café", "Málaga", "東京", "Straße", "岩")[i % 5]
        text = "Rare field record" if i % 503 == 0 else "A visit to the harbor"
        records.append({
            "kind": ("Note", "Page", "History")[i % 3], "source_id": f"T{i}", "title": f"{topic} field station {i}",
            "url": f"https://survey.example.test/coast/{i}",
            "snippet": f"{text}. The {topic} coast survey counted {i % 197} shorebirds near the jetty, May 2026.",
        })
    for fts in (True, False):
        mode = "fts5" if fts else "like"
        with LibraryIndex(root / (mode + ".sqlite"), enable_fts=fts) as index:
            if index.fts_enabled != fts:
                raise RuntimeError("This paired comparison needs SQLite with FTS5 and an explicit LIKE control.")
            assert run(mode + "_index_5000", lambda: index.rebuild(records)) == 5000
            changed = index._connection.total_changes
            run(mode + "_refresh_5000", lambda: index.rebuild(records))
            assert changed == index._connection.total_changes
            run(mode + "_queries_17", lambda: [index.search(query) for query in QUERIES])
    texts = [f"Log {i} · 岩. The coast survey counted {i % 79} shorebirds at sunrise. Café on the Straße."
             for i in range(120)]
    older = ReadablePage("\n\n".join(texts), "Harbor", "https://survey.example.test/coast")
    newer = dataclasses.replace(older, text="\n\n".join(p.replace("coast", "estuary") if i % 9 == 1 else p
                                                         for i, p in enumerate(texts)))
    run("compare_versions", lambda: compare_pages(older, newer))
    run("align_panes", lambda: align_panes(older, newer))
    run("find_passages_17", lambda: [find_passages(newer.text, q) for q in QUERIES])
    chunks = split_page_text(older.text, title=older.title, url=older.url)
    run("summary_prompt", lambda: build_summary_prompt(chunks))
    run("qa_prompt", lambda: build_qa_prompt(chunks, "Where were the shorebirds counted?"))
    with SavedPages(root / "saved.sqlite") as pages:
        for i in range(MAX_COPIES):
            item = dataclasses.replace(older, url=older.url + f"/{i % 50}", text=f"Version {i}\n\n" + older.text)
            pages.save(item, private=False, now=500 + i)
        assert pages.usage().copies == 250
        run("saved_search_17", lambda: [pages.search(q) for q in QUERIES])
        path = root / "sample.octopages"
        assert run("backup_write_verify_250", lambda: write_backup(pages, path)) == MAX_COPIES
        traces["backup_bytes"] = hashlib.sha256(path.read_bytes()).hexdigest()
        incoming = run("backup_read_250", lambda: read_backup(path))
        plan = plan_restore((), incoming)
        with SavedPages(enable_fts=False) as other:
            receipt = run("restore_250", lambda: other.restore((), plan.order({s.key for s in plan.sources})))
            assert pages.snapshot() == other.snapshot()
            assert run("undo_250", lambda: other.undo_restore(receipt)) == MAX_COPIES
            assert not other.snapshot()
        return {"version": __version__, "trace_sha256": traces, "backup_bytes": path.stat().st_size, **samples}


def sample(root: Path, mode: str) -> dict:
    sys.path.insert(0, str(root))
    if mode == "flows":
        with tempfile.TemporaryDirectory(prefix="octo-compat-") as directory:
            result = flows(Path(directory))
    else:
        from tests.benchmark_startup import dashboard

        result = dashboard(root)
        result.update(memory())
    if any(k.startswith(("octobrowse_ui.cortex", "octobrowse.cortex")) for k in sys.modules):
        raise RuntimeError("Disabled run imported Cortex.")
    if Path(sys.modules["octobrowse.version"].__file__).resolve() != root / "octobrowse/version.py":
        raise RuntimeError("The wrong application tree was loaded.")
    return result


def compare(legacy: Path, cold: int, warm: int, workflow: int) -> dict:
    if sys.flags.optimize or legacy == ROOT or min(cold, warm, workflow) < 1 or max(cold, warm, workflow) > 30:
        raise ValueError("Use a separate trusted tree, assertions on and 1–30 samples in each group.")
    baseline = None
    report = {"python": platform.python_version(), "os": platform.platform(), "sqlite": sqlite3.sqlite_version,
              "scale_override": os.environ.get("QT_SCALE_FACTOR"), "cortex_modules_loaded": 0, "queries": QUERIES,
              "notes": "Cold means empty private bytecode cache. OS caches are uncontrolled. All profiles are fresh. "
                       "Process time includes shutdown. RSS is for the Python host only. Times in milliseconds.",
              "samples": {}, "median": {}, "paired_median_delta": {}}
    def version(root: Path) -> str:
        code = (root / "octobrowse/version.py").read_text(encoding="utf-8")
        match = re.search(r'^__version__\s*=\s*"(\d+\.\d+(?:\.\d+)?)"', code, re.MULTILINE)
        if not match:
            raise ValueError("The tree needs a numeric OctoBrowse version.")
        return match[1]

    prior, candidate = version(legacy), version(ROOT)
    if prior == candidate:
        raise ValueError("Use different OctoBrowse releases.")
    trees = [(prior, legacy), (candidate, ROOT)]
    with tempfile.TemporaryDirectory(prefix="octo-compare-") as tmp:
        for mode, count in (("cold", cold), ("warm", warm), ("flows", workflow)):
            samples = {v: [] for v, _ in trees}
            report["samples"][mode] = samples
            for i in range(count):
                if mode == "cold":
                    cache = Path(tmp) / f"empty-{i}"
                for key, tree in trees:
                    args = [sys.executable, "-I", "-X", f"pycache_prefix={cache / key}", str(SCRIPT), str(tree),
                            "--measure", mode]
                    started = time.perf_counter()
                    done = subprocess.run(args, cwd=tree, capture_output=True, timeout=150)
                    duration = (time.perf_counter() - started) * 1000
                    if done.returncode:
                        raise RuntimeError(done.stderr[-1600:].decode("utf-8", "replace"))
                    values = json.loads(done.stdout.splitlines()[-1])
                    assert values.pop("version") == key
                    if mode == "flows":
                        trace = values.pop("trace_sha256")
                        baseline = baseline or trace
                        if baseline != trace:
                            raise ValueError(f"Outputs differ for {[k for k in trace if baseline.get(k) != trace[k]]}")
                        report["unchanged_sha256"] = trace
                        report["backup_bytes"] = values.pop("backup_bytes")
                    else:
                        assert values.pop("had_bytecode") == (mode == "warm")
                        runtime = {n: values.pop(n) for n in ("qt", "platform")}
                        assert report.setdefault("runtime", runtime) == runtime
                    samples[key].append({**values, "process_ms": round(duration, 2)})
                print(mode, i + 1, "of", count, flush=True)
                trees.reverse()
            report["median"][mode] = {
                key: {name: round(statistics.median(row[name] for row in rows), 4) for name in rows[0]}
                for key, rows in samples.items()
            }
            report["paired_median_delta"][mode] = {
                name: round(statistics.median(b[name] - a[name] for a, b in
                                             zip(samples[prior], samples[candidate], strict=True)), 4)
                for name in samples[prior][0]
            }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cold", type=int, default=4)
    parser.add_argument("--warm", type=int, default=8)
    parser.add_argument("--workflows", type=int, default=6)
    parser.add_argument("--measure", choices=("cold", "warm", "flows"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.measure:
        print(json.dumps(sample(args.legacy.resolve(strict=True), args.measure)))
    elif args.output:
        summary = compare(args.legacy.resolve(strict=True), args.cold, args.warm, args.workflows)
        with args.output.open("x", encoding="ascii", newline="\n") as output:
            output.write(json.dumps(summary, indent=2) + "\n")
        print("All disabled outputs matched. Median candidate minus baseline:")
        print(json.dumps(summary["paired_median_delta"], indent=2))
    else:
        parser.error("Please provide --output.")
