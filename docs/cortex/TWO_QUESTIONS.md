# Check two questions separately

When two questions refer to different passages, the combined search may
show **Insufficient evidence**. OctoBrowse can now check each part on
the same passages and show one step at a time. The original result is
still available. This is an optional way to locate text. Even an exact
word match can refer to the wrong subject.

## Try the example

1. Launch `python main.py --cortex-demo` or use `try_cortex.cmd` beside the
   Windows portable executable. The lesson uses a temporary profile.
2. In **Explore**, replace the question with the following text and press Enter.

   > Who counted nesting pairs at dawn? Which newsletter lists a correction?

3. The joint search says **Insufficient evidence**. Choose **Review two
   questions…** under the passages. Check the proposed A and B text.
   You can also open **Next evidence → Two questions**. Nothing has
   been rescored at this point.
4. Choose **Check separately**. The first suggestion is for A.
   Choose **Inspect next for A** and read the register. It says
   “volunteers counted nesting pairs at sunrise.” Sunrise was not the
   exact word in the question. Check whether that distinction matters.
5. **Inspect next for B** shows the newsletter. Use **Compare** on
   the grouped bulletin. Both repeat the same correction. Only two
   steps were spent. **Undo last** returns to the B suggestion.
   **Open in Explore** locates the highlighted step in the original list.

![The register answers A and the newsletter is next for B](../images/harbor-two.png)

For another topic, end each question with `?`, `？` or `؟`. You can
also put exactly one `||` between two phrases. For example, try
`spring tide || newsletter correction`. If the split is wrong, edit
the question in Explore. Changing the query starts a fresh analysis,
including fresh comments and inspection history. Changing the
inspection strategy alone keeps the history and the remaining budget.

## How suggestions work

* The feature uses the existing source and sensitive-text checks. Each
  question needs searchable content. The whole entry is limited to 320
  characters in the helper, with a shared limit of 32 retained search
  terms. The desktop input also enforces its native length limit.
* A confirmed check runs on the window's cancellable worker. It reuses
  only the original result's 64 or fewer passages. It cannot scan more
  pages, recover a passage outside the returned list or wake a tab.
  It does not use the learned model or preferences. Feedback on the
  original results still follows the existing Learning settings.
* Each part gets its own deterministic Cortex order. A candidate must
  match at least half the retained terms or a literal phrase. It must
  also match at least two distinct terms if two are available. The
  counts include repeated wording. Suggestions skip groups already
  inspected, alternate A and B starting with A, and can use the other
  side when one side runs out. A previous inspection still counts,
  even after switching modes. Only an explicit inspection spends a step.
* The bottom status still describes the **joint** search. A split
  suggestion does not revise that judgment. The coverage map concerns
  the whole question. **Stop check** keeps the joint result. Switching
  modes discards the split plan. A changed source or analysis cancels
  outstanding checks. Closing the Lab or switching to a private tab
  discards the session. No second query is sent to any page or API.

## What changed on fresh article families

The earlier [reprint study](REPRINTS.md) declined 210 of 378 eligible
compound searches at the joint support check. Before evaluating the
last 120 eligible SQuAD titles, we froze a [separate plan](TWO_PROTOCOL.md)
and [implementation hashes](validation/two-inputs.json). The first and
confirmation panels each have 15 disjoint groups of four articles.
We constructed six question pairs per group from individually authored
[SQuAD 1.1 questions](SOURCES.md). None of the 120 article titles
appeared in the preceding panels.

The table shows how many of **90 pairs** located **both** labeled
paragraphs within **four inspections**. A second copy earns no second
hit. All methods saw the same text, returned passages and original graph.
The three split strategies received the same separately ranked lists.

| Policy | First, once | First, reprints | Confirmation, once | Confirmation, reprints |
| --- | ---: | ---: | ---: | ---: |
| Joint Original | 24 | 16 | 21 | 16 |
| Joint Cortex rank | 31 | 23 | 27 | 20 |
| Joint Coverage first | 32 | 28 | 27 | 27 |
| Joint Distinct rank | 31 | 31 | 27 | 27 |
| Split, A before B | 47 | 47 | 48 | 48 |
| Split, alternate including reprints | 56 | 49 | 55 | 49 |
| **Two questions** | **56** | **56** | **55** | **55** |

The optional check met the stated joint-comparison criteria on both
panels. With reprints, it gained **27.8 and 31.1 percentage points** over
joint Distinct rank. The paired 95% intervals were +16.7 to +38.9 and
+20.0 to +43.3. Against simple alternation with repeats, the gains were
7.8 and 6.7 points, with intervals +2.2 to +15.6 and +2.2 to +11.1.
With single copies, alternation tied the new strategy. These intervals
use 4,000 paired resamples of whole groups with seed 401715. They are
descriptive, without adjustment for multiple comparisons.

**The same limit allowed different actual costs.** With reprints, the
joint guard declined 53 and 54 pairs. Two questions spent 235 and 231
inspections, versus 148 and 144 for joint Distinct rank. It used fewer
than the 316 and 320 spent by alternation with repeats. It located both
targets by step two in 49 cases per panel. No source or query was blocked.
Twelve paragraphs were clipped across both panels. Two labeled answer
positions were outside the visible text. The labels concern paragraph
locations, including those two.

**Missing-source control.** We removed both copies of B's article.
A still had its original target. Two questions found A in 70 and 68
cases. **It still offered a B match in 1 and 4 cases** despite the
missing title. These rates were below the 10% per-panel cap. The
remaining articles may mention the topic. A suggestion cannot
establish that a target exists, that an answer is correct or that
independent authors agree.

The [interactive report](REPORT.html#inspect) lets you switch panels
and remove B. The [numeric traces](validation/two-traces.json) retain
the separate offers, wording groups and all inspection decisions. The
[results](validation/two-results.json) cover 25,920 candidate citation
checks across 540 conditions, including repeated uses. No additional
article text or queries from the public corpus are distributed.
The pairings, copies and withheld articles are constructed. This study
cannot predict human reading time or natural question frequency.

## Incremental work

The [cost probe](validation/two-cost.json) starts with an available
64-passage result. It times the **two additional ranking passes together**
in a single worker call on the Windows x64 Python 3.12 host under ARM64
emulation. Forty measured calls follow one reference call per workload.
The traced allocation peak comes from a separate call.

| Input | Characters | Median ms | p95 ms | Peak traced bytes |
| --- | ---: | ---: | ---: | ---: |
| Standard | 11,952 | 19.74 | 24.72 | 356,008 |
| Long | 102,376 | 62.57 | 68.22 | 1,268,576 |
| Mixed scripts | 102,376 | 95.73 | 105.02 | 1,414,916 |

The last case exceeded 100 ms. These are additional costs after the
[initial rank and graph](WORKER.md). They exclude UI, source extraction
and inspection time. Traced bytes concern Python allocations. They
cannot measure the total process working set.

The table preserves the original two-pass implementation. The desktop
now [shares the passage scan](REVIEW.md). It matched the original
inspection options on all 540 conditions. The later paired measurement
keeps both implementations on the same machine in alternating order.

## Reproduce

Use Python 3.10 or newer at the source root. The fixture check uses only
original fictional examples. The second command reconstructs the split
decisions and scores from the archived numeric traces.

```powershell
python -B -S -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
python -B -S -m research.cortex.check_two
python -B -S -m research.cortex.two_questions --verify docs/cortex/validation
python -B -S -m research.cortex.two_cost build/two-cost.json
```

For a full run use a fresh output directory and the two [pinned
files](REPRODUCE.md) in `build/public`. No DLL is needed. Compare
`trace_sha256` in both copies of `two-results.json`. The archived digest
starts with `5b995557ff3aafae`.

```powershell
python -B -S -m research.cortex.two_questions --public build/public --output build/two-run
python -B -S -m research.cortex.two_questions --verify build/two-run
```
