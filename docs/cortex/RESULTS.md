# What improved in OCTO-CORTEX 4.1

[Open the offline comparison](REPORT.html) from the unpacked source.
Choose a public or fictional panel, switch between **Cortex vs Original**
and **PICO vs Cortex**, then expand the family scores. Each bar represents
one article or fictional family. The scale is shown beside each chart.
The page has no script, network dependency or storage.

**The clearest gain was deterministic.** On 384 held-out questions
from 48 separately authored SQuAD articles, choosing **Cortex** instead
of **Original** raised mean nDCG@10 from 0.8225 to 0.8944. The paired
95% interval for the gain was **+0.0526 to +0.0905**. The average cost to
reach the labeled paragraph fell from 2.20 to 1.68 inspections, charging
11 for a miss in the first ten. These are simulated inspection counts.
They do not measure human reading time, accuracy of an answer or a gain
for every query.

**PICO missed its promotion criterion.** It beat both simple controls on
the fictional reports but fell behind Cortex on both public panels.
Original remains the starting order. Deterministic Cortex is a separate
choice and is also the PICO fallback. The inspection and learning results
support experiments, with no automatic browsing or automatic learning.

In a [separate study of reprints](REPRINTS.md), **Distinct rank** found
both target passages in 72 of 192 confirmation cases with four inspections
available. Plain Cortex rank did so in 50, Coverage first in 69. More
than half the paired questions failed the joint support check. The
study kept those misses and did not change the default.

The [next study](TWO_QUESTIONS.md) tested a separate check for each
part. With reprints, both targets were found in 55 of 90 confirmation
cases, up from 27 for joint Distinct rank. Simple alternation reached
49. The [interactive comparison](REPORT.html#inspect) also shows what
happened after removing the article for the second question.

To see how a chosen order affects your own results, [compare positions](REVIEW.md)
on the same quotations in Explore. The desktop can now check two questions
in one scan. The replays test agreement with the previous implementation.
They add no new evidence about relevance.

![Model lab displays the separately authored confirmation results](../images/harbor-benchmarks.png)

## What was compared

[Protocol 1](PROTOCOL.md) and [measurement details](MEASURES.md) fixed the
split, seed, controls, timing budget, scoring, uncertainty and decision
rules before held-out scoring. The [lock](../../research/cortex/lock.json)
covers training, fixtures, model, scoring, pure runtime and upstream
adapter. Two full runs were completed on Python 3.12.10 with NumPy 2.4.6
and the pinned x64 adapter. The evaluation loops took 64.18 and 63.02
seconds. All [non-timing fields matched](validation/replay.json). This
checks repeatability on one machine. It is not an independent replication.

Compare the [machine receipts](validation/study) with the
[generated tables](TABLES.md) for every arm, paired counts, MRR@10,
recall@5 and @10, time-to-evidence proxy, disagreement matrices,
recovery, calibration, cost and ablations. [Reproduction instructions](REPRODUCE.md)
include regeneration and strict comparison. The desktop has no access
to the public dataset. [Sources and rights](SOURCES.md) cover all inputs.

## Retrieval

The same candidate passages, question, source dates and visibility were
used within each comparison. B0 uses the existing lexical scoring function
on the shared candidate pool. B1 is a fixed lexical rule. C0 combines B1
with a newly trained packed relevance policy. All scores below are means
over source families. The intervals resample matched families 2,000 times
with seed 4017. The paired quantity is nDCG@10.

| Panel | Scored questions / families | B0 | B1 | C0 | B1 − B0 [95%] | C0 − B1 [95%] |
| --- | --- | --- | --- | --- | --- | --- |
| Fictional test | 192 / 64 | .5098 | .6317 | .8560 | +.1219 [.1027, .1406] | +.2243 [.2094, .2393] |
| Fictional confirmation | 192 / 64 | .3930 | .5139 | .6725 | +.1209 [.1142, .1273] | +.1586 [.1492, .1686] |
| SQuAD test | 512 / 64 | .8241 | .8657 | .8343 | +.0416 [.0283, .0547] | −.0315 [−.0420, −.0216] |
| SQuAD confirmation | 384 / 48 | .8225 | .8944 | .8735 | +.0719 [.0526, .0905] | −.0209 [−.0323, −.0102] |

In public confirmation B1 improved 37 families, tied six and lost five
against B0. Recall@5 rose from .8932 to .9479. On public test, recall@10
slipped from .9512 to .9492 even as nDCG improved. C0 needed at least
+.03 over the strongest simple method, plus a positive lower bound and
the engineering checks on every required panel. Two of four effect
gates failed. No retraining, new seeds or subset replacement followed.

The model clearly exploits the fictional reporting format. Masking ten
provenance features reduced C0 from .6725 to .5320 in fictional
confirmation. The same mask lifted public test from .8343 to .8491
but reduced public confirmation to .8706. The ablation only masks inputs
for offline scoring. The interface retains citations in every order.

### Abstention and negative examples

* Every synthetic family had one additional unsupported question.
  The common lexical support rule abstained on all 64 unsupported cases
  in each panel. It abstained on zero supported cases in test and **64
  of 192 supported cases in confirmation**. Abstention precision fell
  from 1.00 to .50. The Lab shows the available wording with an
  insufficient-evidence message. A false abstention can still cost a
  useful suggested inspection.
* [SQuAD 1.1](https://rajpurkar.github.io/SQuAD-explorer/) is an
  independently written paragraph-location task. Confirmation uses
  different families from the same collection. The labeled paragraph
  receives credit even when another paragraph could also answer the
  question. These are incomplete relevance judgments. Eight public test
  questions from a rejected source received zero credit. No confirmation
  inputs were rejected. There were 67 and 45 support abstentions on the
  remaining test and confirmation inputs. Fourteen and six labeled
  paragraphs were clipped. One test answer was beyond the cutoff.
  Its original label was retained.
* These results concern the Lab shortlist. Existing FTS5 and LIKE search
  and optional AI prompts were compared separately with 4.0 under
  [disabled-mode checks](LEDGER.md).

## Evidence and duplicate reporting

All **355,976 returned citations** resolved to the correct text slice,
source identity, generation and offsets across the compared lists. Counts
include repeated appearances across methods. Changed-generation controls
were rejected. This verifies deterministic attribution on these examples.
It does not verify the authors’ claims.

On [38 original labeled pairs](validation/study/disagreements.json), the
graph flagged **16 of 21** candidate disagreements, with two false alarms
and five misses. Precision was .889 and recall .762. Date detection was
particularly limited at .667 precision and recall. The three labeled
repetitions were found without a false positive on this small set.
Read the original quotations and check dates, numbers, units and negation
yourself. Similarity cannot prove source independence or deception.

### Four inspections on the fictional reports

The table shows mean distinct relevant facts recovered under a shared
budget of four choices. Each comparison includes all 192 supported
questions per panel. The last column holds initial features fixed,
excluding previously selected positions.

| Panel | Original | Greedy | Coverage first | C1 | C1 + simple | C1 + LANTERN | Frozen offers |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Test | 1.240 | 1.568 | 1.464 | 2.036 | 2.036 | 2.036 | 1.875 |
| Confirmation | .510 | 1.583 | .875 | 1.797 | 1.813 | 1.813 | 1.875 |

C1 beat greedy by .469 [.411, .521] in test and .214 [.156, .276] in
confirmation. It recovered fewer distinct facts than its frozen-offer
ablation on confirmation, a difference of −.078 [−.156, .005].
C1 repeated .026 inspections there, compared with .719 for the ablation.
Coverage first repeated none in either panel but recovered fewer useful
facts. Its default reflects its transparent choices and duplicate avoidance.
The learned strategy has no confirmation on independently authored
multi-document research tasks. The composed C2 and C3 variants produced
identical distinct-fact counts. The simulation did not demonstrate a
reliable preference benefit for evidence recovery.

[Post-study desktop parity](validation/advisor.json) compared 1,536
unrestricted selector choices with zero differences. The user-facing
guard is deliberately stricter. In a separate desktop simulation it used
coverage fallback 178 times on test and skipped C1 on 64 supported
confirmation queries after lexical abstention. Its usefulness cannot be
inferred directly from the four forced choices.

## Explicit feedback

Each regime used 64 matched streams × 480 predictions per policy per
panel. Feedback arrived only after prediction. Signals, delays, errors
and omitted events were identical across policies. The confirmation
numbers below measure expected two-choice regret. Lower is better.

| Schedule | Simple decay | LANTERN | Difference [paired 95%] |
| --- | --- | --- | --- |
| Immediate | .0258 | .0240 | −.0018 [−.0026, −.0009] |
| Delayed | .0330 | .0422 | +.0092 [.0079, .0106] |
| Reordered | .0308 | .0361 | +.0054 [.0043, .0064] |
| Omitted | .0364 | .0398 | +.0034 [.0022, .0047] |
| Wrong-vote bursts | .2565 | .2305 | −.0260 [−.0289, −.0230] |
| Preference change | .1549 | .1294 | −.0255 [−.0280, −.0229] |

LANTERN recovered in 54.84 ticks after changes against 66.11 ticks for
simple decay. Post-burst sign accuracy was only .324 against .291.
With omissions its late-gap accuracy was .925 versus .935 and its
calibration error .077 versus .061. Delayed, reordered and omitted
feedback all favored simple decay on both panels. The no-slow-state
variant also beat LANTERN on immediate confirmation regret. Both rules
together took 8.16–9.20 microseconds per update across the 12 timed
runs. This omits GUI and disk writes. The [complete schedules](TABLES.md)
include a static control and both error metrics.

**Decision** Keep learning and adjustment off. Offer simple decay for
users who want a deterministic preference rule and label LANTERN
experimental. Simulated agreement is not evidence of user satisfaction.

## Resources

[Raw timing samples](validation/resources.json) cover a Windows 11 ARM64
machine running an x64 Python process under emulation. Rotate the order of
measurements after two warm-ups. Times in milliseconds are nearest-rank
p95 over 40 ordinary and 10 long batches of 64 passages. The long-batch
p95 is the observed maximum. The worker measurement includes graph
construction and result creation. DOM extraction, UI, disk, indexing,
model fitting and network time are excluded.

| Work | 11,952 characters | 102,376 characters |
| --- | --- | --- |
| B0 lexical score and sort | 5.51 | 21.86 |
| B1 with features | 9.58 | 40.87 |
| Native PICO with features | 12.08 | 43.87 |
| Native adapter alone | 2.45 | 3.22 |
| Graph alone | 13.98 | 30.60 |
| Complete Original | 23.34 | 68.76 |
| Complete Cortex | 24.42 | 70.70 |
| Complete native PICO | 26.25 | 85.57 |

The 64-passage rankers met the 100 ms p95 target in these initial samples.
The [paired follow-up](validation/runtime-pairs.json) on the same computer
did not consistently reproduce that result. With long passages, only one
of eight deterministic runs and none of four native PICO runs met the
target. The [engineering record](LEDGER.md) retains both measurements.
The later [desktop performance check](WORKER.md) uses a faster lexical
scan and preserves the study code used for these measurements.
C0 costs more than B1. The pinned model fits the 16 KiB target at 3,756
bytes. The optional shared library adds 107,520 bytes. See
[the runtime card](MODEL_CARD.md) for C and FFI memory separately.

The in-process cold diagnostic took 10.00 ms. With imports already loaded,
RSS was 43,843,584 bytes, increasing by 1,150,976 after the probe and
1,724,416 with a first result. After both timing loops and collection
RSS was 52,899,840 bytes. These are process snapshots and include allocator
effects. Python traced peaks for one complete worker were 1,457,882 and
2,305,934 bytes. Do not add RSS, traced peak, native work and FFI values
together. The [engineering ledger](LEDGER.md) covers whole-browser startup,
the optional backend absent, the maximum library and release checks.
