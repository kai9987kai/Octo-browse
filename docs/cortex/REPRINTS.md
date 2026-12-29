# Finding a second passage among reprints

**Distinct rank** follows the order you chose in Explore. After each
inspection it skips wording groups you've already seen. The highest
remaining match comes next. If the Lab groups two reports that differ
in an important detail, you can read both. Each retains its own title,
fingerprint, version and offsets. A group makes no claim about authorship.

## Try it

Start `python main.py --cortex-demo`. In **Explore**, choose **Cortex**.
After the search, open **Next evidence → Distinct rank**. Select **Inspect
next** until the newsletter or the bulletin has been inspected. Select
the grouped title, then **Compare**. The two exact quotations open
side by side, without an extra step. Return to **Next evidence** and
choose **Undo last**. The rank and available alternatives follow the
restored trail. Both copies stay in Explore throughout.

![Next evidence with one of the two reprints available for comparison](../images/harbor-distinct.png)

## Two labeled paragraphs, four inspections

The [second protocol](REPRINT_PROTOCOL.md) froze the design and
[additional input hashes](validation/reprint-inputs.json) after the
[original study](RESULTS.md) and before scoring these panels. It tested
256 other SQuAD titles in 64 disjoint groups of four. Each group supplied
six pairs of questions. Each pair needed two independently labeled
paragraph locations. We constructed the pairings and the reprints. The
article text, questions and answer locations come from [SQuAD 1.1](SOURCES.md).
There was no further training or selection of models.

Every policy got the same 32 paragraphs, then the same 64 after copying
every article to a second test origin. Finding the same paragraph twice
earns at most one hit. The budget was four inspections per pair, with
permission to stop sooner. The table counts cases that found **both**
labeled locations. Each column includes all 192 assigned cases.

| Inspection policy | First, once | First, reprints | Confirmation, once | Confirmation, reprints |
| --- | ---: | ---: | ---: | ---: |
| Original order | 48 | 32 | 54 | 34 |
| Cortex rank | 58 | 44 | 72 | 50 |
| Distinct rank | 58 | 58 | 72 | 72 |
| Coverage first | 62 | 56 | 69 | 69 |
| Learned selector on Cortex order | 47 | 47 | 56 | 60 |

With reprints, Distinct rank gained **7.3 percentage points** over
Cortex rank in the first panel and **11.5 points** in confirmation.
The paired 95% intervals were +4.2 to +10.9 and +7.3 to +15.6 points.
The differences from Coverage first were much smaller. The intervals
were −2.1 to +4.2 and −2.1 to +5.2. **Coverage first stays the default.**
Resampling drew 4,000 matched sets of 32 whole groups per panel with
seed 401714. Intervals are descriptive, without multiplicity adjustment.
The clean and repeated conditions differ in both duplication and size.

### Why so many misses?

The joint question often had no single passage covering half its terms
or a matching phrase. The normal support check declined **106 of 186**
accepted questions in the first panel and **104 of 192** in confirmation.
One group of six in the first panel failed source checks and counted as
six misses. No question was clipped. Thirty-one original paragraphs were
clipped, including two labeled answer positions beyond the visible text.
All these cases remained in the denominators.

This failure motivated [Two questions](TWO_QUESTIONS.md). It asks the
reader to confirm both parts before scoring each separately. We tested
that option on the remaining 120 eligible titles under a new protocol.

A separate **forced control** spent all four steps and ignored the
support and match checks. Its reprint scores for the five rows above
were 74, 107, 144, 134 and 80 in the first panel and 71, 100, 150, 141
and 87 in confirmation. These scores do not describe the browser.
Spending the full budget can recover a label even when an excerpt offers
little support. The data cannot establish factual agreement, source
independence or human reading speed.

### Exactness and composition

The harness verified all **36,288** candidate citations against the
captured text, source and start and end offsets. All 12,096 planted copy
links were present. There were 12 other exact links. Their presence
alone cannot tell us if an author copied another author. A separate
[desktop replay](validation/reprint-desktop.json) checked 756 guarded
sequences, 2,096 trail states and 1,672 opportunities to compare a grouped
quotation, including repeated appearances across steps. All decisions
matched the [frozen numeric traces](validation/reprint-traces.json).
These are calls into the desktop logic. The Windows lesson tests exercise
the actual controls, keyboard interaction and view changes.

The primary selector row isolates the selector on deterministic Cortex
order. The Lab's experimental C1 control requires PICO. In a **post hoc**
native replay on the same pairs, C1 found both locations 44 and 50 times
with reprints. PICO rank alone scored 25 and 35, Distinct rank on PICO
scored 51 and 60 and Coverage first on PICO scored 55 and 61. C1 yielded
to Coverage first 104 times in each repeated panel. The guard, deadlines
and ordering matter. Results for one composition cannot be assigned to
another. See the [complete rates, costs and paired differences](validation/reprint-results.json).

## Reproduce

From the source root, verify the protocol, grouping, labels, budgets,
paired resampling and archived summary using only the standard library.

```powershell
python -B -S -m research.cortex.check_reprints
python -B -S -m research.cortex.reprints --verify docs/cortex/validation
```

For a full replay put the two [pinned public files](REPRODUCE.md) in
`build/public`. Use a fresh output path. The first command reruns the
original comparator, the second verifies its output, and the third
checks the actual desktop Distinct rank logic against the bundled traces.

```powershell
python -B -S -m research.cortex.reprints --public build/public --output build/reprint-run
python -B -S -m research.cortex.reprints --verify build/reprint-run
python -B -S -m research.cortex.reprint_desktop --public build/public --verify
```

Compare `trace_sha256` to the [bundled result](validation/reprint-results.json).
On the supported x64 build with the [reviewed native adapter](../../native/cortex/README.md),
add `--native` to the last command to require and verify the exploratory
PICO replay as well. No downloaded article text enters the receipts.
