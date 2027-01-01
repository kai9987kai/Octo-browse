# What the Table Lens checks establish

The browser comparisons use published 4.5 commit `4c20eb2a3cd824f62c331165476f3602b427f661` and the 4.6 preview on one Windows ARM64 computer running an x64 build. Synthetic fixtures use no browsing history. See the [plan](PLAN.md), [reversal follow-up](FOLLOWUP.md) and [cell return protocol](RETURNS.md). All times below are local observations.

## Row identity

The [64 constructed comparisons](quality.json) cover eight families with insertions, omissions, reordering, empty or duplicate labels, mixed scripts, accents and composite keys. The truth set contains 312 usable pairs. Repeated or incomplete keys are deliberately unpairable. Extra guesses count as errors even if the same method also found every usable pair.

| Pairing method | Correct pairs | Wrong pairs | Missed usable pairs |
| --- | ---: | ---: | ---: |
| Row position | 80 | 304 | 232 |
| First occurrence | 312 | 64 | 0 |
| Table Lens, unique complete key | 312 | 0 | 0 |

These controls compare approaches on the same fixtures. The user supplies the intended identity. The study does not show that a suggested key has the right meaning, that spelling variations refer to the same entity or that different reports measured the same thing.

In the [picker comparison](keys.json), each 511-row input has 16 columns. The reference scores the candidates exhaustively. The optimized implementation avoids counting a pair if its maximum possible overlap cannot improve on either single field. Both returned exactly the same ordered suggestions. Each timing cell shows median / nearest-rank 95th percentile in milliseconds from 12 alternating paired rounds.

| Input | Exhaustive picker | Optimized picker |
| --- | ---: | ---: |
| Unique | 102.42 / 136.44 | 12.55 / 19.72 |
| Duplicates | 127.04 / 157.61 | 47.06 / 54.68 |
| Sparse | 139.32 / 173.80 | 13.40 / 14.74 |
| Gaps | 165.60 / 189.21 | 72.13 / 103.19 |

This compares two implementations developed for 4.6. The older browser had no table key picker. The gap case can still exceed 100 ms before drawing the dialog.

## Rates, ties and reversals

The original panel of 6,561 two-group comparisons found **872 unique ties and no strict reversals**. It checks exact changes, decomposition, common shares and ties, but cannot establish that a positive reversal would be detected. The [larger panel](reversals.json) retains those cases and covers all 160,000 ordered comparisons with totals 1–5. Independent integer cross-products found 150 cases with both groups improving while the aggregate fell, 150 with the reverse pattern and 159,700 other cases. The full application run agreed with all classes. The two panels overlap.

The quick verification rebuilds the class digest and reruns the 300 positives. Use `python -I -S examples/check_reversals.py --full` to repeat all negative decisions too. The test checks a finite mathematical definition. It cannot tell whether real-world groups are disjoint or why a change occurred.

## Returning to the page

The reader rechecks cell identity and the entire captured grid before moving. In two simultaneous panes, one in reverse order, all 216 targets were centered within one CSS pixel. Each measurement also checked the other pane, navigation history and document generations. Replacing a cell with an identical clone invalidated the session at each size. No external request was observed on either test page.

Each row below includes 36 cell returns per display mode. Capture covers both tables in a single session. Return times include the Qt handoff and page checks. This supplemental exercise ran while other validation work was active.

| Rows per table | Windows capture (ms) | Windows median / p95 (ms) | Offscreen capture (ms) | Offscreen median / p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| 24 | 42.5 | 17.3 / 20.6 | 77.2 | 20.0 / 36.1 |
| 180 | 111.0 | 50.7 / 66.5 | 163.3 | 62.2 / 81.0 |
| 510 | 308.9 | 132.4 / 158.1 | 388.0 | 171.9 / 192.7 |

[Windows readings](returns-windows.json) · [Offscreen readings](returns-offscreen.json)

A page with complex styling, additional nodes or slower script execution can exceed the scan budget even if its grid dimensions fit. The two rendered modes on this computer do not cover every accessibility configuration or website.

## Existing browser workloads

The [first run](compatibility.json) and [repeat](repeat.json) each alternate launch order for seven dashboard pairs, six library pairs and two backup pairs. Library result fingerprints and the ordinary archive digest matched. Protected and ordinary backups restored the same content, reopened exactly and left no additions on undo. Each capacity trial used 250 copies of 50 sources containing 12 million characters.

| Measurement | First run | Repeat |
| --- | ---: | ---: |
| First uncached dashboard, 4.5 → 4.6 (ms) | 4,156.58 → 3,029.89 | 3,154.77 → 3,175.36 |
| Warm dashboard median, 4.5 → 4.6 (ms) | 1,890.21 → 1,630.22 | 1,885.22 → 1,831.66 |
| FTS5 ASCII, paired time change | −6.43% | −2.93% |
| FTS5 Unicode | +0.80% | −7.94% |
| LIKE ASCII | +9.14% | −8.28% |
| LIKE Unicode | −1.89% | +3.08% |

The [three-copy control](timing.json) uses identical 4.5 copies A and C, with 4.6 as B. Startup includes a separate uncached pass (3,217.73, 3,325.80 and 3,166.20 ms), followed by all six launch orders twice. Backups use each order once. Each round compares B to the mean of A and C, with the absolute A–C gap relative to the same mean. The table shows medians. A positive change indicates longer elapsed time.

| Measurement | 4.5 A | 4.6 B | 4.5 C | Paired change | Control gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Warm startup (ms) | 1,728.17 | 1,846.77 | 1,821.41 | +2.91% | 5.60% |
| Protected read (s) | 1.325 | 1.274 | 1.217 | −3.88% | 7.80% |
| Protected write and verification (s) | 2.388 | 2.423 | 2.561 | −6.19% | 9.45% |
| Restore (s) | 0.566 | 0.623 | 0.562 | +11.38% | 12.03% |
| Undo (s) | 0.434 | 0.467 | 0.483 | −0.34% | 10.29% |

The inconsistent search changes, slower warm startup in the three-copy control and slower restore all warrant caution. These measurements show functional compatibility on the tested workloads. They do not establish a general speedup, timing equivalence or a worst-case performance bound.

In [18 separate dashboard launches](idle.json), the same 47 application modules were loaded on both versions. None of the 22 new application modules loaded. The 4.6 parent process had a median working set of 277,884,928 bytes, measured 500 ms after the local dashboard loaded. The median paired difference was −91,136 bytes, smaller than the median absolute difference of 180,224 bytes between the two controls. Renderer processes and the open Table Lens tool were outside this idle measurement.

In a [second set of 18 launches](idle-repeat.json), the same modules loaded. The 4.6 median working set was 281,853,952 bytes. Its median paired difference was +530,432 bytes with a range of −3,971,072 to +2,355,200 bytes. The two identical 4.5 copies had a median absolute difference of 3,780,608 bytes. Private bytes rose by a paired median of 1,153,024 bytes, with a 3,512,320-byte control gap. The working-set change switched sign between studies. These runs support the lazy loading check and leave the exact memory cost uncertain.
