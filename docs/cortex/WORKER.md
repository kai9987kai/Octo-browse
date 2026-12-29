# Faster on-device research

The desktop Lab and the command-line study use the same documents, scores
and evidence rules. The worker spends less time splitting text and counting
terms. This is a CPU optimization after the study. It does not improve the
relevance numbers or change the role of the model.

[Try the offline lesson](README.md#try) · [Study](RESULTS.md) ·
[Validation](LEDGER.md) · [Underlying timings](validation/runtime-pairs.json)

## What changed

The [original study](../../research/cortex/lock.json) stays frozen. In an
initial follow-up, seven of eight long deterministic runs and all four
long native runs missed the 100 ms rank-only target. Profiling pointed to
repeated tokenization. The first improvement passed the
[initial engineering checks](serving-first.md) but mixed text still took
154.0–164.8 ms at p95 for deterministic ranking. A second
[decision record](serving-v2-decision.md) kept the same controls and added
a mixed-script speed check. These are engineering observations from one
Windows ARM64 computer running x64 Python under emulation.

1. The original ranker now needs a single token list per title or body
   in the desktop worker. Counts and phrase checks reuse that list.
   No profile, process-wide cache or cross-request text is involved.
2. ASCII tokenization uses a fixed translation table. Original's
   apostrophe rules still use its existing regular expression. The
   alternate word grammar retains the original handling of NFKC
   normalization, case folding and single CJK characters.
3. A long ASCII span inside a mixed paragraph is eligible only at the
   beginning, end or between literal spaces. These cuts keep joined
   characters, combining sequences and contractions intact. Unbroken
   tokens and short spans stay together. Offsets always index the
   unchanged captured Unicode text.
4. Repeated whole-word tests share a scan on case-folded text before
   normalization. The boundary expression includes underscores. The
   negation pattern handles contractions. Both date grammars need one
   of the existing month or year prefixes. A tested prefix check avoids
   a full date scan on unrelated text.

The [generator](../../research/cortex/serving.py) reads functions from
the trusted, hash-checked reference and emits a [static module](../../octobrowse/cortex_serving.py)
during development. The app imports it only through the opt-in Lab.
There is no generation, code evaluation or module replacement at runtime.
The [recorded queue change](validation/serving-dispatch.json) reconstructs
both versions of the dispatcher. After timing the original worker we
added a separate request type for [Two questions](TWO_QUESTIONS.md).
The audit checks the earlier hash and the new module. The single-question
scoring code and measurements remain frozen.

A [further queue change](validation/review-dispatch.json) adds a read-only
[ranking comparison](REVIEW.md) and routes separate questions through a
shared scan. That comparison and those incremental timings have their own
checks. None of the single-question results below include either action.

Preflight checks and tests compare the module with the generator. The
study, helper interfaces and prior AI context code stay on their original
implementations. The C99 adapter, weights and backend decision are unchanged.

## Matched measurements

Each row uses 40 measured pairs after two warm-ups, alternating which
implementation runs first and rotating method order. Each pair sees the
same 64 passages. Standard has 11,952 characters. Long and mixed each
have 102,376. Mixed inserts accents, apostrophes, CJK and compatibility
characters into the long fixture while preserving length. It tests one
workload and does not establish performance across languages.

The p95 is the 38th smallest of 40 times in milliseconds. Delta is the
median of paired desktop minus reference times. A negative value means
faster. The reference column uses the frozen code in the same process.
The first optimization was measured in an earlier session, with its own
paired reference. The last column counts pairs the desktop worker won.

### Ranking after extraction

| Adapter and choice | Text | First p95 | Reference p95 | Desktop p95 | Δ ms | Faster |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| DLL present, Cortex | Standard | 16.5 | 26.2 | 17.3 | -9.1 | 39/40 |
| DLL present, PICO | Standard | 23.1 | 37.3 | 25.7 | -9.7 | 40/40 |
| DLL present, Cortex | Long | 50.0 | 124.3 | 61.7 | -56.6 | 40/40 |
| DLL present, PICO | Long | 59.1 | 123.6 | 64.4 | -58.5 | 40/40 |
| DLL present, Cortex | Mixed | 164.8 | 189.9 | 83.3 | -94.3 | 40/40 |
| DLL present, PICO | Mixed | 164.0 | 189.5 | 107.1 | -93.2 | 39/40 |
| DLL absent, Cortex | Standard | 15.5 | 27.1 | 16.7 | -8.3 | 40/40 |
| DLL absent, Cortex | Long | 48.0 | 123.8 | 63.3 | -58.6 | 40/40 |
| DLL absent, Cortex | Mixed | 154.0 | 180.9 | 80.9 | -93.6 | 40/40 |

Eight of nine ranking runs had p95 below 100 ms in the second check.
Native PICO on mixed text reached 107.1 ms p95. Three of its 40 trials
exceeded 100 ms. The slowest took 253.7 ms. No sample was discarded.

### End-to-end worker

This second table includes bounded passage collection, feature extraction,
sorting and evidence graph creation. It excludes browser capture, native
widget rendering and scheduling. When the DLL is absent, the PICO request
exercises the deterministic fallback. The rank-only budget does not apply
to this table.

| Adapter and choice | Text | First p95 | Reference p95 | Desktop p95 | Δ ms | Faster |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| DLL present, Cortex | Standard | 52.6 | 67.4 | 60.2 | -9.4 | 38/40 |
| DLL present, PICO | Standard | 63.3 | 79.2 | 65.6 | -12.5 | 36/40 |
| DLL present, Cortex | Long | 111.7 | 202.5 | 133.3 | -69.8 | 40/40 |
| DLL present, PICO | Long | 128.7 | 205.9 | 135.4 | -71.7 | 40/40 |
| DLL present, Cortex | Mixed | 287.7 | 302.6 | 163.9 | -135.9 | 40/40 |
| DLL present, PICO | Mixed | 288.6 | 315.6 | 182.9 | -132.2 | 40/40 |
| DLL absent, Cortex | Standard | 52.2 | 68.7 | 59.5 | -11.0 | 36/40 |
| DLL absent, Fallback | Standard | 58.1 | 75.9 | 60.4 | -10.5 | 39/40 |
| DLL absent, Cortex | Long | 116.1 | 215.4 | 128.9 | -75.0 | 40/40 |
| DLL absent, Fallback | Long | 114.7 | 208.9 | 124.1 | -74.1 | 40/40 |
| DLL absent, Cortex | Mixed | 269.6 | 315.0 | 175.3 | -139.0 | 40/40 |
| DLL absent, Fallback | Mixed | 277.3 | 306.8 | 171.8 | -128.6 | 40/40 |

### Traced memory

Separate untimed calls measured peak Python allocations during a full
PICO request or its fallback. These figures omit native allocations,
Qt, engine child processes and prior imports. See [the ledger](LEDGER.md)
for process memory and disabled start-up checks.

| Environment | Text | Reference bytes | Desktop bytes | Δ |
| --- | --- | ---: | ---: | ---: |
| DLL present | Standard | 1,463,744 | 1,454,332 | -0.64% |
| DLL present | Long | 2,305,427 | 2,294,523 | -0.47% |
| DLL present | Mixed | 2,357,990 | 2,347,709 | -0.44% |
| DLL absent | Standard | 1,444,715 | 1,442,130 | -0.18% |
| DLL absent | Long | 2,293,507 | 2,282,556 | -0.48% |
| DLL absent | Mixed | 2,349,031 | 2,341,558 | -0.32% |

## Output identity and limits

For each backend, both revisions agreed with the reference on **73,448
accepted rows**, with 14,248 containing non-ASCII text. This covered
1,120 synthetic queries across four splits and 888 accepted public
questions across two. The same eight public test questions failed the
existing source guard. They were excluded from row comparison. The
original study retains them as misses. This is a repeatability check
using known inputs. It is not fresh evidence of model quality.

Each run checked the 55-feature vectors, original and deterministic scores,
stable order, source identifiers, exact offsets, matching terms and complete
evidence graphs. An additional 36 end-to-end requests per backend included
all three orders, both feedback rules, no feedback and abstention. Each
backend matched its corresponding reference, including availability and
nine cancellation points. The test suite checks all ASCII pairs in word
context, Unicode blocks and mixed-script seams. Arbitrary future inputs
and every possible runtime are beyond these checks.

## Reproduce

Use the [research setup and pinned public input files](REPRODUCE.md).
The first three checks also work without the public inputs or DLL.
Use separate fresh folders for the native and fallback runs. Compile
the approved adapter only in the native folder. Keep the files in each
folder separate and run the timing command without other intensive work.

```powershell
python -S -B -m research.cortex.serving --check
python -S -B -m research.cortex.serving_checks --full
python -B -m unittest tests.test_cortex_serving tests.test_cortex_scans
python -S -B -m research.cortex.serving_checks --full --public .\build\public --output .\parity.json
python -S -B -m research.cortex.serving_cost --output .\cost.json
```

Append `--require-native` to the last two commands in the native folder.
Do not overwrite measurement files. For a historical comparison, the
[first optimization](validation/serving-first.json) includes the original
decision, outputs, timings and a reviewable unified diff of the generator
relative to this version. Its [later decision](validation/serving-decision.json)
records the code used for the second benchmark. These timestamps are local.

* [Native identity](validation/serving-native.json) and [native times](validation/serving-cost-native.json)
* [Fallback identity](validation/serving-fallback.json) and [fallback times](validation/serving-cost-fallback.json)

Do not compare absolute clock times across machines as an accuracy test.
The normal browser and feature-off startup still use no worker.
