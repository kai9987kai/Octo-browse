# OctoBrowse 4.2 measurements

The new browser tools answer two different questions. **Match quotes** helps
locate supporting text. **Keep changes** helps someone else check a correction.
Both use the existing quote checker. The search improvement comes from
processing the same candidates with less work.

These are local measurements on fictional examples. They establish the
behavior of the implementation on the stated inputs. Human usefulness,
external websites and performance on other machines remain open questions.

[Illustrated guide](README.md) · [Checks and limits](VALIDATION.md) ·
[History plan](PROTOCOL.md) · [Change plan](CHANGES.md) · [Search plan](SEARCH.md)

## Following quotations

The [96 histories](histories.json) contain 624 quotations and 645 versions.
Each history has 3–10 captures of one source. A trail checked 4,124
quotation–version combinations. All agreed with the individual, full-history
checks, including the offsets and source slices of positive results.

| Observed outcome | Count |
| --- | ---: |
| Exact | 1,332 |
| Spacing changed | 696 |
| Repeated with unresolved location | 711 |
| Missing | 1,385 |

| Local check | Quotations found | Median ms per history | Sample p95 ms |
| --- | ---: | ---: | ---: |
| Latest copy only | 328 | — | — |
| Existing two-copy review | 472 | 1.80 | 2.58 |
| Individual full histories | 605 | 16.08 | 37.92 |
| Board-wide trail | 605 | 4.74 | 8.08 |

The two-copy review was fastest among the timed methods and remains
available. The full trail found 133 additional quotations in older editions.
Nineteen had no unambiguous match anywhere. The check reuses one prepared
body per saved copy, reducing preparations from 4,124 to 645. This comparison
includes the local store reads, rotates the order of the methods and
excludes GUI painting and event-loop delays.

The [first run](pilot.json) used single line breaks that Saved Pages normalized
away. It did not adequately exercise the spacing distinction. The replay
uses paragraph breaks with the same seed, source families and ordering. The
two runs are related. Both are retained.

## Selecting copies

Each rule below receives the same 96 histories. The strongest match for a
quotation is exact where available, otherwise a unique spacing-only match.
Character counts refer to the selected source text before packaging.

| Rule | Copies | Characters | Located | Strongest matches retained |
| --- | ---: | ---: | ---: | ---: |
| Latest per source | 96 | 90,826 | 328 | 239 |
| Last strongest match per quotation | 326 | 337,028 | 605 | 605 |
| Greedy coverage | 244 | 232,649 | 605 | 605 |
| Match quotes | 243 | 231,211 | 605 | 605 |
| All copies | 645 | 647,777 | 605 | 605 |

The bounded search agreed with exhaustive selection on every small case.
Median selection time was 0.116 ms. Compared with greedy coverage, it saved
one copy on one history and tied on 95. It used fewer characters four times,
the same count 91 times and **more** once. The solver prioritizes the number
of copies over text size. Greedy selection remains a strong fallback.

### Can compact selection lose a match?

The [four-edition check](../../examples/check_transfer_plans.py) is a
separate correctness test. For one source with four editions, a quote
can have its strongest match in any of 15 nonempty sets of editions.
Two quotes with the same set impose the same requirement. The check
covers all 32,768 combinations of those sets, including the empty one,
with two different page-length patterns. Each board also has an absent
quote and a repeated quote. An independent check tries every selection
of editions in order of copy count, total text length and recency.

**Match quotes** returned the expected optimum in all 65,536 cases. With
the search budget set to zero, the fallback still kept every strongest
match. The [counts](selection.json) show the cost of skipping the search.

| Edition lengths in characters | Fallback used more copies | Same count but more text | Only recency differed |
| --- | ---: | ---: | ---: |
| 504, 504, 504, 504 | 14 | 0 | 160 |
| 504, 668, 539, 784 | 10 | 208 | 0 |

In a separate 32-edition case, 16 quotes each had a different pair of
possible copies. The planner hit its 4,096-state limit and retained 16
copies covering all 16 quotes. It correctly withheld a minimum claim.
These checks concern known matches. A quote absent from the checked text
or a change elsewhere on the page still needs review.

### What arrives after a transfer?

The [file replay](../../examples/check_transfer_files.py) writes both
encrypted files for each tram selection, reads them through the backup
readers and imports the pages into an empty database. It compares complete
edition contents and capture times, then checks the imported board. Local
database IDs are assigned by the receiving library.

| [Tram selection](transfer-files.json) | Copies imported | Quotations found | Changes visible |
| --- | ---: | ---: | ---: |
| Match quotes | 2 | 5 | 0 |
| Keep changes | 6 | 5 | 6 |
| Latest | 2 | 2 | 0 |
| All copies | 6 | 5 | 6 |

All four matched the [offline lesson](TRAM.html). A second preview showed
no further additions. Undo removed the imported copies and left each
test database empty. The note merge used an in-memory research library.

## Preserving corrections

[Explore the day-by-day comparison](TRANSFERS.html) locally. Switch between
four change rates and four transfer choices. The calendar follows one route
per rate. The totals include all 16 routes at that rate.

[Another 64 fictional histories](changes.json) each have four quotations
and 30 daily versions. Each change is counted per quotation. An inspection
requires both adjacent copies where that quotation changed status. The
experiment also checked that collapsing consecutive identical statuses
produces the same ordered sequence after selection.

| Chance of change per quote per day | Copies kept by Keep changes, of 480 | Changes retained | Changes retained by Match quotes |
| --- | ---: | ---: | ---: |
| 5% | 157 | 79 / 79 | 0 |
| 20% | 385 | 368 / 368 | 0 |
| 50% | 473 | 891 / 891 | 14 |
| 90% | 480 | 1,667 / 1,667 | 7 |
| Total | 1,495 / 1,920 | 3,005 / 3,005 | 21 |

**Keep changes** retained all 256 ordered histories and every known
strongest match. It saved no space at 90% turnover. **Match quotes** used
117 versions and retained the strongest matches but seldom kept a complete
transition. Choose **All copies** for changes unrelated to a tracked quotation.
The unit suite also checks all 5,460 status sequences of lengths one to six.

## Library search

The reference is [v4.1 at 99f8912](https://github.com/kai9987kai/Octo-browse/commit/99f891294b1cf374139e90ce1c193bd3cb85b0db).
The new implementation keeps at most the display limit of ranked rows while
streaming SQL results. It can skip body matching when the title or URL proves
the match, or when the row cannot beat the current cutoff. It still considers
late winners, retains the same tie order and discards partial FTS results
before falling back to LIKE.

The existing 17-query workflow on 5,000 records produced identical ordered
results in both versions. Six alternating process pairs yielded these
measurements after the search change. The [data before the change](before-search.json)
and [paired runs after it](workflows.json) are included.

| Backend | 4.1 median ms | 4.2 median ms | Median paired time reduction | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| FTS5 | 2,223.25 | 513.61 | 77.52% | 75.97–79.57% |
| LIKE | 5,943.81 | 2,387.07 | 59.95% | 59.30–60.73% |

The release build went through [six more paired runs](VALIDATION.md#final-paired-measurements).
FTS5 took 75.21% less time per batch at the paired median and LIKE took
58.31% less time. The final run also checked comparison, passage search,
prompts, saved copies and backups. All 17 output checks matched 4.1.

A [second comparison](search.json) used eight fresh alternating pairs,
separating common, selective, absent and topic-specific queries on 5,000
ASCII or multilingual records. Times below are medians for each complete
query group, excluding index construction, verification and warmup.

| Workload | FTS5 ms, 4.1 → 4.2 | LIKE ms, 4.1 → 4.2 |
| --- | ---: | ---: |
| ASCII, four common queries | 729.29 → 341.13 | 853.21 → 446.15 |
| ASCII, six selective queries | 2.60 → 2.24 | 288.13 → 284.67 |
| ASCII, three absent queries | 0.46 → 0.44 | 116.14 → 116.56 |
| ASCII, four topic queries | 292.18 → 125.20 | 417.62 → 254.07 |
| Multilingual, four common queries | 1,291.95 → 412.34 | 1,513.47 → 614.67 |
| Multilingual, six selective queries | 3.00 → 2.42 | 661.39 → 536.76 |
| Multilingual, three absent queries | 0.46 → 0.45 | 275.48 → 214.31 |
| Multilingual, four topic queries | 543.17 → 158.40 | 832.20 → 400.49 |

**Limits.** Absent ASCII LIKE queries were slightly slower. The paired
reduction was −0.16% with a 95% interval of −3.46% to +0.44%. Selective
ASCII LIKE queries also had an interval spanning zero. The conclusions
concern these query sets. They do not predict all searches or tail latency.

With 500 matching, 9,800-character bodies, peak traced Python allocations
during a query fell from 5,068,946 to 531,051 bytes with FTS5 and from
5,069,336 to 542,153 bytes with LIKE. These are reductions of 89.52% and
89.31%. The measurement excludes SQLite's native allocations, web renderers
and the rest of the browser.

The paired reductions use the median of the individual percentage changes,
which can differ from comparing two medians. Intervals use 10,000 paired
bootstrap samples with seed 42022. Search data used seed 42021. Time and
allocation reductions met the [predeclared criteria](SEARCH.md).

An additional [compatibility replay](differential.json) compares complete
ordered output including title, address, source ID, kind and snippet for
the same version of SQLite on each side. It uses 2,500 seeded queries
with varied limits and kind filters in two insertion orders, on both
backends. Each environment compared 10,000 searches per browser version.
This check is separate from the speed comparisons.

## Storage follow-up

In the [final paired run](final-workflows.json), some indexing and backup
steps took longer even though the search batches were faster. To check
whether the differences persisted, we ran [20 more process pairs](storage.json)
without the intervening searches, comparisons or prompt generation.
The same 5,000 records, 250 saved copies and nine expected output digests
were used for both versions. Version 4.1 went first in odd pairs and 4.2
in even pairs. Positive percentages mean less time in 4.2.

| Operation | 4.1 median ms | 4.2 median ms | Median paired reduction | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Build FTS5 index | 284.61 | 199.36 | +31.92% | +28.38 to +34.52% |
| Refresh FTS5 | 91.51 | 90.42 | +0.22% | −4.03 to +4.51% |
| Build LIKE index | 76.67 | 78.22 | −4.46% | −14.76 to +1.24% |
| Refresh LIKE | 89.28 | 88.87 | −0.69% | −7.20 to +4.73% |
| Write and check backup | 200.21 | 203.03 | −0.53% | −22.51 to +8.73% |
| Read backup | 121.01 | 114.16 | +1.67% | −1.84 to +10.72% |
| Restore | 92.73 | 90.77 | +0.84% | −3.97 to +8.72% |
| Undo | 29.56 | 29.05 | −3.85% | −9.64 to +4.35% |

All 40 processes produced all nine expected results, including the same
2,771,000-byte Saved Pages backup. Each refresh performed zero writes.
The clearest timing difference was in FTS5 index construction. LIKE
index creation remained slower at the paired median. The estimates for
the other operations are too uncertain to rule out a slowdown. These are
exploratory checks chosen after viewing the full workflows. The archive
here uses the standard `.octopages` format. See the [encrypted transfers](#what-arrives-after-a-transfer)
for separate correctness checks.

## Reproduce locally

Use the repository root and a trusted, unpacked v4.1 checkout in place of
`../Octo-4.1-reference`. The comparison scripts execute code from that
checkout. All fixtures are generated locally. The first four commands
do not require PyQt or a v4.1 checkout.

```bash
python -I -S -B tests/benchmark_trails.py --verify
python -I -S -B tests/benchmark_trails.py --pilot
python -I -S -B tests/benchmark_changes.py --verify
python -I -S -B examples/check_transfer_plans.py --verify
python -I -B examples/check_transfer_files.py --verify
python -I -S -B examples/check_library_search.py ../Octo-4.1-reference
python -I -S -B tests/benchmark_library_window.py ../Octo-4.1-reference --pairs 8
python -I -S -B examples/check_storage_costs.py ../Octo-4.1-reference --output storage-run.json
python -B -m research.cortex.compatibility ../Octo-4.1-reference --cold 6 --warm 10 --workflows 6 --output local-run.json
```

Replay checks compare deterministic fields. Rerun measurements on a quiet
machine and retain every sample. See [validation](VALIDATION.md) for
environment details, startup, workflow controls and package checks.
