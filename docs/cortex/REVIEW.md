# Why did that passage move?

**Compare rankings…** shows how each order would place the quotations
already in Explore. It preserves your question, selection of sources,
inspection budget, saved comments and any comment still being edited.
Use it to investigate a surprising suggestion before changing the
active order.

[Try the offline lesson](README.md#try) · [Research results](RESULTS.md) ·
[Worker timings](WORKER.md) · [Two questions](TWO_QUESTIONS.md)

## Check the Harbor Watch example

1. Run `python main.py --cortex-demo`. In **Explore**, choose **Original**
   and type `Harbor nesting pairs`. Press Enter.
2. Select the third quotation. Open **Compare rankings…** and check
   **Moved only**. The field register mentions a second visit and the
   original tally sheets. Its title contains *Harbor*, but the quoted
   paragraph contains none of the three query terms.
3. Read across the row. **Original** puts it third. **Cortex** puts it
   seventh. Four passages rose, one fell, four stayed in place and four
   of the original top five remained in the top five. The count uses
   the full list even when the table is filtered.
4. Use the arrow keys to compare the other excerpts. **Ctrl+Home** goes
   to the first visible row in the chosen order. **Show in Explore**
   selects that exact passage in the existing analysis. **Esc** closes
   the comparison without selecting a different result.

![Five moved excerpts, with the field register selected and its original quote and span visible](../images/harbor-rankings.png)

| Column | How to read it |
| --- | --- |
| Original | Existing lexical order on the same shortlist |
| Cortex | Deterministic score, excluding learned preferences |
| PICO | Experimental order if available. A dash means no model order was returned |
| Shown | The actual Explore order, including any adjustment you chose |
| Change | Movement from Original to the method chosen above the table. A smaller position is better |

This is a comparison of positions. The words, dates and source identity
are unchanged. A higher position cannot tell you which report is correct.
For the discrepancy between 42 and 37, use the separate **Compare** tab
to check the boundaries covered by the two survey counts.

## What runs

The [position helper](../../octobrowse/cortex_positions.py) reuses the
existing Original rows and static scores. It verifies a complete, unique
permutation and resolves each quote against its capture. **Include PICO**
requests local inference on the same features. A successful PICO analysis
can reuse its static order. When the backend is missing or the joint
question lacks enough matching evidence, the dialog explains the gap
and leaves that column blank. The fallback remains available under its
own name. A comparison does not cast a vote or spend an inspection.

The [dialog](../../octobrowse_ui/cortex/rankings.py) runs the calculation
on the window's worker and checks the source generation again before
display and return. It never fetches another article. Changing the
**active** order still starts a fresh analysis and resets the associated
session work. Finish any edits you want to keep before doing that.

The separate [two-question check](TWO_QUESTIONS.md) uses a
[shared passage scan](../../octobrowse/cortex_rescore.py). It tokenizes
each selected quotation once, counts words needed by either side, computes
each question's own scores and uses the original lexical tie break where
needed. Even a row that cannot be offered still takes its place in the
ranking. No text cache survives the job. The
[original implementation](../../octobrowse/cortex_pair.py) is still the
reference and is independently callable.

## How the two paths were checked

The [protocol](REVIEW_PROTOCOL.md) and [input hashes](validation/review-plan.json)
were recorded before the new cost probe. Both the
[native](validation/review-native.json) and
[missing-adapter](validation/review-fallback.json) checks compared full
independent analyses on the same rows. Replaying the old questions
measures implementation agreement. It supplies no fresh relevance labels.

| Per backend | Analyses | Passage observations | Position checks | Two-question plans | Offers |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prior public conditions | 540 | 25,920 | 77,760 | 540 | 2,228 |
| Seeded stress cases | 183 | 3,907 | 11,721 | 180 | 5,782 |

All plans agreed, including order, ranks, matched terms and omissions.
The position checks cover three orders, using the deterministic fallback
when the full PICO analysis falls back. On 353 public cases the joint
support check declined inference. For the other 187, only the verified
native run displayed model ranks. The fallback kept its PICO cells empty.
Of 192 seeded inputs, nine were refused at source admission and three
admitted queries had no usable split. Both workers declined those three.
The counts include repeated use of documents. The checks also interrupted
the shared scan at ten cancellation points.

## Incremental CPU time

Windows ARM64 host, x64 CPython 3.12.10, 64 passages. Two warmups and 40
paired trials alternated execution order. The first two columns time both
extra questions together. A negative paired difference means less work
time for the shared scan. Peak traced Python allocations were measured in
separate calls. [Every measurement](validation/review-cost.json) is
available, including the additional tie-heavy diagnostic.

| Input | Reference p95 ms | Shared p95 ms | Median paired difference ms | Reference → shared peak bytes |
| --- | ---: | ---: | ---: | ---: |
| Standard | 17.59 | 10.25 | −6.64 | 355,209 → 195,058 |
| Long | 51.38 | 30.37 | −22.14 | 1,268,388 → 1,035,678 |
| Mixed scripts | 83.38 | 36.44 | −44.32 | 1,415,386 → 1,054,157 |
| Repeated ties | 51.38 | 29.49 | −19.62 | 1,270,065 → 1,039,210 |

The three planned workloads passed the exactness, paired duration, p95
and allocation criteria. Each row had 40 of 40 faster shared calls.
The earlier [105.02 ms mixed-script result](TWO_QUESTIONS.md#incremental-work)
was from a different run. The paired reference here shows why comparing
against that earlier number alone would overstate the improvement.

| Input | Full Cortex reanalysis p95 ms | Positions from existing result p95 ms |
| --- | ---: | ---: |
| Standard | 31.34 | 0.31 |
| Long | 70.08 | 0.47 |
| Mixed scripts | 94.90 | 0.37 |
| Repeated ties | 63.60 | 0.32 |

The last column calculates positions for a result you already have.
The full analysis also builds the evidence graph. Both omit source
capture, Qt layout, user interaction and optional new PICO inference.
These measurements cannot establish how long every page or device takes.
The [single-question PICO timing miss](WORKER.md#ranking-after-extraction)
remains in the record.

## Reproduce

Use a fresh source extraction without a local adapter first. The synthetic
checks and timing probe need only the files in that extraction. Create the
output directory first. The checks refuse to overwrite existing files, so
choose new output names for later runs.

```powershell
python -B -S -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
python -B -S -m research.cortex.review_checks --output build/review-stress.json
python -B -S -m research.cortex.review_cost build/review-cost.json
```

To replay the public conditions, prepare both
[pinned files](REPRODUCE.md#re-run-the-held-out-study) under `build/public`.

```powershell
python -B -S -m research.cortex.review_checks --public build/public --output build/review-fallback.json
```

After [building and verifying the optional adapter](REPRODUCE.md#native-adapter-and-timing),
request the native check explicitly. The check fails if the detected
backend differs from the requested one.

```powershell
python -B -S -m research.cortex.review_checks --public build/public --native --output build/review-native.json
python -B -S -m research.cortex.audit
```

Compare the public and stress decision digests with the corresponding
archived backend. Elapsed times can vary. The audit verifies the archived
code and dispatcher changes, compares counts and recomputes the timing
criteria from the recorded samples.

The [recovery probe](REPRODUCE.md#optional-isolated-renderer-recovery)
also exercises a live comparison and unfinished inspection after a
renderer exits. See [all 16 checks](validation/review-recovery.json).
The file includes the local rehearsal of the synthetic comparison in
the Linux CI definition. Those commands ran on Windows.
