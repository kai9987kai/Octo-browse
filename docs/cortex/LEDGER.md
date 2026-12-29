# OctoBrowse 4.1 engineering record

**Windows x64 validation record.** These measurements were taken before
publication, starting from the complete 4.0 preview. OCTO-CORTEX is opt-in.
See [the lesson](README.md#try),
[how to rerun the checks](REPRODUCE.md), [research results](RESULTS.md),
[ranking comparison](REVIEW.md) and [model limitations](MODEL_CARD.md).

## Release verification

The [4.0 snapshot](https://github.com/kai9987kai/Octo-browse/commit/d32f69584e32877cd5543ea68db5a5c8c65b219c)
and [4.1 implementation](https://github.com/kai9987kai/Octo-browse/commit/6992a5734f79da44a7bd3f16da3d4418b241dd98)
preserve the development stages described below. After the initial push,
the [Windows job](https://github.com/kai9987kai/Octo-browse/actions/runs/52509229856/job/162450453185)
failed ten tests. A short Windows temporary path reproduced all ten failures.
A fresh checkout also changed line endings in two SVG assets.
The [checkout and CI fix](https://github.com/kai9987kai/Octo-browse/commit/f690cccf2bf37212c48ece802e699e8563ae1f92)
gave the runner a canonical temporary directory and preserved SVG hashes.
It left the storage guard and tests unchanged. [The next main run](https://github.com/kai9987kai/Octo-browse/actions/runs/52510276030)
passed all 706 tests on Windows and both Linux targets, as well as the
Windows browser checks. The local measurements below retain their original scope.

## What was preserved

The original `main` checkout and `cortex-lab` share Git base
`e33b60de9a8f723e07b833c3fdd8a802f575753a`, the commit for v3.9.
The 4.0 preview contained additional work. The [4.0 inventory](validation/baseline.json)
identifies all 235 working files at 17:20 UTC on 28 December 2026.
Its digest is `63eeedc5f987758deb387f8cec110c965f497f42db24406694e3d518be0a820d`.
The digest hashes the sorted, compact JSON object mapping paths to lowercase
file SHA-256 values. The prior 4.0 source ZIP hashes to
`d8f3920ff778cc9b1862169579171618666f43f97c484cfb5e8afbb3ac9dcfb6`.

Before development the status, index listing, binary diff, individual
source files, old distribution hashes and 4.0 source archive were saved
locally. A separate working tree started from those exact source bytes.
The [preservation check](validation/protected.json) compares the source
and two protected copies with the original record. It also checks the
original status, index listing, diff and all 5,329 files in the old release
and distribution folders. The candidate has no new commit or tag.
No remote release, push, account operation or user-profile migration
was performed. Local construction and testing do not imply publication.

The [stage fingerprints](validation/checkpoints.json) cover 39 development
checkpoints through packaging and validation. M0 recorded the protocol.
The subsequent input lock covers 42 files including the trained model and
analysis code. For each stage the saved delta ZIP was checked against
its file list. Combining those hashes with the protected 4.0 inventory
reproduced the complete tree digest. All 33 checkpoints from preregistration
onward retained the same frozen input hashes. Each later study also
retained its additional input hashes from M6ReprintPlan and M6TwoPlan
onward, respectively. The [ranking comparison inputs](validation/review-plan.json)
were verified at M6Review and each subsequent checkpoint.
Times are local workstation observations without external timestamping.
The adjacent candidate report and review patch describe the final source
after this ledger was written. They stay outside the ZIP so the archive
does not contain its own digest.

### Inventory comparison

| Checked surface | 4.0 | 4.1 | Outcome |
| --- | ---: | ---: | --- |
| Existing Python signatures | 820 | 820 checked | All retained across 65 prior modules |
| Feature labels | 92 | 93 | Lab added |
| Menu labels | 92 | 93 | Data → Cortex Research Lab |
| Command labels | 83 | 84 | Searchable from Ctrl+K |
| Distinct shortcut declarations | 39 | 39 | No new binding |
| Live QAction bindings | 50 | 50 | Same sequence and action text |
| Fresh profile fields on disk | 29 | 29 | Same keys and settings defaults |
| Prior test programs and helpers | 64 | 64 checked | All unchanged |
| Discovered test methods | 519 | 706 | 187 additional tests, no skips |

See [signature and feature comparison](validation/regression.json),
[full test names and hashes](validation/tests.json) and the
[current survey and runs](validation/final.json). A label check cannot
prove that a feature works. The live exercises below test behavior.

The source archive has **466 files**. Of the 235 original files, 215 are
byte-identical and 20 changed. The remaining 231 files are additions.
No original path was removed. The changes include implementation,
verification tools, documentation, examples and research records.

Integration
adds a lazy action, theme selectors scoped to the dock and lifecycle hooks.
Saved Pages gained read-only metadata and revision helpers. The two
Research Boards modules preserve the active observer on an already marked
duplicate. Other edits cover versioning, documentation, build scripts,
the CI definition and packaging. New files implement the four engines,
six views, local sample, fixtures, tests and evidence. See the original
[4.0 release notes](../../RELEASE_NOTES_v4.0.md) and
[4.0 validation](../validation/4.0.md) for the inherited functionality.

## Windows checks

One Windows 11 ARM64 host, x64 Python processes under emulation.
The 3.10 runtime reports the same kernel build as Windows 10. All
performance results describe this host. The software-rendered offscreen
and Windows desktop runs use temporary synthetic profiles. Standard
desktop screenshots use a 0.666667 Qt scale multiplier on the 150%
display. The keyboard lesson also ran at the regular desktop scale.

In [14 extra layout exercises](validation/review-layout.json), the
keyboard lesson passed under Qt 6.8 and 6.12. The Windows runs covered
125%, 150% and 200%. The offscreen plugin reported zero font families
and produced placeholder boxes in the first four offscreen captures.
Those runs establish interaction and geometry only. Repeating all four
with the local Segoe UI font in the test process restored readable text
in a spot check. No font files are included in the distribution.

The first full unpacked source run captured the [Windows lesson](README.md#try)
without a compiled adapter. All seven Harbor screenshots in the source
matched the corresponding PNG files from that run byte for byte. The
adjacent candidate JSON records the digests from both archive runs.
Image equality is specific to these inputs, platform, scale and theme.

The unit columns give passed tests and elapsed seconds. The final two columns give summed workflow seconds, excluding the separate coverage calculation.

| Python / Qt runtime | PyQt | WebEngine | 4.0 units / s | 4.1 units / s | Legacy s, 4.0 / 4.1 | Lab s |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 3.10.22 / 6.12.1 | 6.12.2 | 6.140.1 | 519 / 58.7 | 706 / 53.0 | 400.1 / 180.2 | 159.9 |
| 3.12.10 / 6.12.1 | 6.12.2 | 6.140.1 | 519 / 43.1 | 706 / 52.1 | 347.0 / 165.7 | 128.5 |
| 3.13.14 / 6.12.1 | 6.12.2 | 6.140.1 | 519 / 42.8 | 706 / 47.9 | 409.1 / 181.0 | 164.0 |
| 3.13.14 / 6.8.2 | 6.8.1 | 6.8.2 | 519 / 43.2 | 706 / 47.5 | 393.2 / 172.8 | 150.6 |

All 25 earlier workflow commands per environment have matching arguments,
modes and coverage settings across both versions. The 100 checks on the
candidate are repeats of those 25 workflows on four environments. The
72 supplemental checks cover 18 cases per environment. They include the
stdlib example, receipts, tables, distribution inputs, signatures,
migration and six scenarios each on desktop and offscreen. Test programs
write to separate QA directories. Timing and log digests accompany each
group. No prior assertion, timeout or test was removed or shortened.

* **With the Lab off** the live survey retained the original ordered
  commands after excluding the one new action. Both surveys retained
  the same four chunk identities, text hashes and lexical scores.
  The fresh profile loaded zero Lab modules. The browser still has
  static action metadata and a few lifecycle checks.
* **Split and research tools** cover focused navigation, independent
  Find, form values, linked scroll, moving and closing partners,
  comparison, saved copies, quote marks, review, research transfers,
  Reader View and session recovery. The existing 4.0 executable smoke
  checks are recorded with the baseline.
* **Cortex** covers opt-in and teardown, exact Unicode offsets, unsafe
  inputs, model faults, reference vectors, bounded suggestions, votes,
  stale receipts, damaged storage, reversible reading, source identity
  and the original split comparison. A manual pair also works with no
  automatic link. The comparison tests preserve the original text across
  highlighting, swap and keyboard selection.
* **Lifecycle** covers independent windows with duplicate addresses,
  21 rapid requests, real frozen and discarded tabs, cancellation, DOM
  mutation and cross-connection deletion. A separate [renderer-loss
  check](validation/renderer.json) stopped only a verified direct child
  of the disposable process, once offscreen and once on the Windows
  desktop. The existing repeated-failure guard suppressed reloading.
  Both runs cleared the preview, citations, manual pair, comments and
  binding. Recapture at the same URL required a new generation.
  A [later recovery matrix](validation/review-recovery.json) repeated
  the original control and added a comparison of live rankings, a
  two-question plan and an inspection already in progress. It used
  each Python and Qt configuration on the desktop and offscreen without
  an adapter. All 16 runs cleared their state and blocked stale citation
  reuse. The request monitor observed no external requests.

### Coverage

| Python / Qt | Core | UI | Cortex core | Cortex UI | All | With legacy flows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3.10.22 / 6.12.1 | 96.35% | 92.02% | 97.92% | 91.39% | 76.96% | 86.06% |
| 3.12.10 / 6.12.1 | 96.35% | 92.02% | 97.92% | 91.39% | 76.96% | 86.05% |
| 3.13.14 / 6.12.1 | 96.35% | 92.02% | 97.92% | 91.39% | 76.96% | 86.06% |
| 3.13.14 / 6.8.2 | 96.35% | 92.02% | 97.92% | 91.39% | 76.96% | 86.06% |

Coverage is line coverage. The first five measures use unit runs alone.
The last combines those runs with the legacy workflows. The totals
include `main.py`. The separate supplemental suite does not inflate
these measures. The core and UI package gates are 90% and 80%.

### Profiles and privacy

| Starting profile | Settings fields checked | Saved copies retained | Other checks |
| --- | ---: | ---: | --- |
| 3.7 | 28 | No Saved Pages fixture | 3 session tabs, 1 workspace, history and anchored note |
| 3.8 | 29 | 3 | Same session and note checks |
| 3.9 | 29 | 3 | Same session and note checks |
| 4.0 | 33 | 3 | Two boards, three notes, saved split, backup restore and undo |

The 4.0 fixture contains more populated fields than a fresh profile.
Its six stages are 4.0 seed, 4.1 disabled, 4.1 enabled, rollback to 4.0,
return to 4.1 and verification in 4.0 after reset. The settings and plain
archive retained their exact hashes. Unchanged index refreshes wrote zero
rows. Only explicit preference persistence created a sidecar. The 4.0
reader ignored it. Reset removed it. Protected transfers through the UI
were checked in both directions, including both import orders and reopening
with two boards, four notes, five links and four versions. One intentionally
unavailable reference remained unavailable.

Fresh-process scans checked the following counts of files after seeding and after restart.

| Python / Qt | Offscreen seed / restart | Desktop seed / restart |
| --- | ---: | ---: |
| 3.10.22 / 6.12.1 | 45 / 47 | 45 / 47 |
| 3.12.10 / 6.12.1 | 45 / 47 | 45 / 47 |
| 3.13.14 / 6.12.1 | 45 / 47 | 45 / 47 |
| 3.13.14 / 6.8.2 | 40 / 42 | 40 / 42 |

The scanner checks ten markers in ASCII and both UTF-16 orders. It
fails on a marker, rechecks the file inventory after the scan and
requires every file to be readable. Positive controls span the chunk
boundary. Synthetic lock controls exercise recovery and failure.

Another [192 pairs of sessions](validation/cycles.json) ran in synthetic
Qt windows. The first used a vote, note, manual pair, preview and
a ranking dialog. The 192 comparisons included a normal close, cancellation
during the initial comparison and cancellation during a policy request.
Each of eight
runs repeated close, disable and close during three queued searches eight
times. The second session tested two questions, grouped citations, private
switches and closing during work. Across all 384 sessions, profile directories
remained empty after teardown. The harness recorded no retained objects from
fourteen tracked classes after workers drained, Qt deletion and collection.

The [Windows](validation/retention-windows.json) and
[offscreen](validation/retention-offscreen.json) widget inventories found
no residual test strings among seven markers. The first repeat of the
original lesson had five more Qt descendants on Windows and four more
offscreen than the first run. Both gained five label text layout objects.
Only offscreen lost a button animation.
Subsequent same-phase type counts stayed stable in both 24-session runs.
The dock remains available for reuse. These checks do not measure heap erasure.

### Memory after opening and closing the Lab

The [desktop memory probe](validation/dock-memory.json) followed four
alternating pairs of processes. Each started on a fresh dashboard and
ran eight periods. One stayed idle, the other opened the dock, ranked
the lesson, used Visual preview and closed the dock each time. The
first three rows compare the active process with its own dashboard.
The last two also subtract the corresponding idle process change from
its own starting point. Values are host working set differences in MiB.

| Snapshot | Median | Pair 1 | Pair 2 | Pair 3 | Pair 4 |
| --- | ---: | ---: | ---: | ---: | ---: |
| First panel open, before enabling | +22.66 | +23.48 | +21.60 | +22.36 | +22.96 |
| First lesson with native ranking | +23.80 | +25.22 | +23.38 | +23.11 | +24.22 |
| First active preview | +23.98 | +25.66 | +23.59 | +23.26 | +24.38 |
| After first close, idle-adjusted | +17.21 | +18.68 | +16.52 | +17.16 | +17.27 |
| After eighth close, idle-adjusted | +21.65 | +21.80 | +21.09 | +21.51 | +22.53 |

The target period was 1.8 seconds. Actual periods including collection
were 1.813–1.864 seconds. All idle controls finished with zero Lab package
modules imported. Previously opened processes retained 34 Lab modules
and a reusable hidden dock. Closing clears the session, but does not
reclaim all working memory. Measurements include allocator and UI
caches. They exclude WebEngine child processes and cannot distinguish
resident code from private heap allocations.

No synthetic private or form canary was found in the scanned profile,
SQLite files, logs, backups, diagnostics or child output. The offscreen
plugin can report GPU and window-management warnings. These are recorded
in the local logs. The checks use blocked requests and synthetic markers.
They do not prove that arbitrary public text is free of sensitive content,
that every possible external service is inert or that private information
cannot appear in operating system memory. See [privacy limits](README.md#privacy).

## Timing and data integrity

### Browser with Cortex off

All 17 deterministic trace digests matched for all four batches,
including the 2,771,000-byte archive. No Cortex package loaded on
these dashboard runs. Startup used isolated profiles and alternating
order. Cold means an empty bytecode cache. Warm uses an existing
bytecode cache. OS caches and unrelated machine load were uncontrolled.
Dashboard covers import through first ready state. Process includes
interpreter launch and teardown. Times are medians in milliseconds.
Δ is the median of paired 4.1 minus 4.0 values and can differ from the
difference between the two displayed medians.

| Batch | Pairs | 4.0 dashboard | 4.1 dashboard | Δ | 4.0 process | 4.1 process | Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [first](validation/compatibility-first.json) cold | 4 | 1633.69 | 1620.88 | -42.16 | 3160.66 | 3207.84 | -43.76 |
| [first](validation/compatibility-first.json) warm | 8 | 1081.88 | 1116.31 | +34.51 | 2254.88 | 2332.64 | +65.72 |
| [second](validation/compatibility-second.json) cold | 6 | 1813.74 | 1993.90 | +180.16 | 3442.26 | 3802.88 | +377.36 |
| [second](validation/compatibility-second.json) warm | 16 | 1560.44 | 1534.91 | -27.50 | 4860.70 | 3834.47 | -56.19 |
| [final](validation/compatibility-final.json) cold | 12 | 2930.72 | 2909.11 | -39.83 | 5129.85 | 5081.98 | +21.64 |
| [final](validation/compatibility-final.json) warm | 18 | 1609.85 | 1618.92 | +11.95 | 3030.30 | 3019.52 | +10.79 |
| [desktop](validation/compatibility-desktop.json) cold | 12 | 2739.87 | 2740.43 | -36.88 | 5025.92 | 5176.72 | +124.16 |
| [desktop](validation/compatibility-desktop.json) warm | 18 | 1717.62 | 1716.28 | +7.39 | 3343.75 | 3295.51 | -43.49 |

Two smaller batches gave different timing directions. A longer repeat
was specified before it ran. The desktop batch covers the final reader
and two-question controls. All batches are shown. In the second
batch one process lasted over 50 seconds while its dashboard was ready
within three seconds. Process duration can be dominated by shutdown.
There is no reliable startup speed claim or proof of latency equivalence.

Peak working set and post-close readings are for the Python host in MiB
and exclude independent renderer processes.

| Batch | 4.0 peak | 4.1 peak | Δ | 4.0 after close | 4.1 after close | Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [first](validation/compatibility-first.json) cold | 277.15 | 277.24 | +0.28 | 259.89 | 259.53 | -0.10 |
| [first](validation/compatibility-first.json) warm | 271.50 | 271.59 | -0.03 | 254.17 | 254.31 | -0.01 |
| [second](validation/compatibility-second.json) cold | 277.06 | 276.23 | -1.61 | 259.54 | 259.38 | -0.69 |
| [second](validation/compatibility-second.json) warm | 271.47 | 271.41 | +0.34 | 254.03 | 253.94 | +0.05 |
| [final](validation/compatibility-final.json) cold | 276.88 | 277.01 | +0.50 | 259.12 | 259.44 | +0.34 |
| [final](validation/compatibility-final.json) warm | 271.07 | 270.73 | -0.14 | 253.65 | 253.35 | -0.26 |
| [desktop](validation/compatibility-desktop.json) cold | 277.39 | 278.04 | +0.84 | 260.15 | 260.14 | +0.21 |
| [desktop](validation/compatibility-desktop.json) warm | 271.65 | 271.44 | -0.54 | 254.32 | 254.03 | -0.42 |

Final paired workflow medians in milliseconds, 6 pairs. Each query
row times the whole batch. The two prompt checks never contact an API.
The operational output comparisons are stronger evidence than timing
variation at this scale.

| Work | 4.0 | 4.1 | Δ |
| --- | ---: | ---: | ---: |
| Index 5,000 with FTS5 | 286.173 | 281.659 | +0.613 |
| Refresh FTS5 | 95.686 | 91.359 | -4.079 |
| 17 FTS5 queries | 1653.465 | 1642.178 | +5.096 |
| Index 5,000 with LIKE | 81.892 | 80.799 | -0.743 |
| Refresh LIKE | 90.758 | 91.953 | +1.803 |
| 17 LIKE queries | 4388.106 | 4363.848 | -8.836 |
| Compare versions | 7.906 | 6.339 | -1.567 |
| Align panes | 1.226 | 1.207 | -0.020 |
| 17 passage searches | 9.074 | 9.293 | +0.243 |
| Build summary prompt | 12.643 | 13.076 | +0.389 |
| Build Q&A prompt | 16.937 | 17.440 | +0.514 |
| 17 Saved Pages searches | 252.782 | 255.632 | +2.940 |
| Write and verify 250 copies | 221.588 | 222.183 | +2.951 |
| Read 250 | 123.439 | 121.873 | -1.193 |
| Restore 250 | 96.709 | 100.322 | +2.270 |
| Undo restore | 29.270 | 28.941 | -0.984 |
| Whole process | 9826.985 | 9944.220 | +64.565 |

### Full Saved Pages catalog with Cortex enabled

The [capacity trial](validation/capacity.json) populated 250 copies with
12 million characters. It selected ten versions totaling 480,000 characters
through the Qt controls, compared an early 4.1 build with the source
freshness fix and alternated run order over four pairs. The selector
itself is a real Qt dialog with an automated acceptance step. The host
window is a test double. No renderer or remote content is involved.
Both modes were tried in each process.

| Median time in ms | FTS5 earlier | FTS5 fixed | FTS disabled earlier | FTS disabled fixed |
| --- | ---: | ---: | ---: | ---: |
| List metadata under tracing | 13.99 | 14.07 | 13.44 | 13.37 |
| Build picker | 39.31 | 36.77 | 36.95 | 36.99 |
| Read and validate selection | 195.07 | 191.00 | 189.42 | 190.98 |
| Dispatch | 119.83 | 9.91 | 118.79 | 8.59 |
| Worker and render | 325.69 | 88.34 | 306.47 | 73.74 |
| Longest timer interval | 144.11 | 34.66 | 138.09 | 52.30 |
| Cancel to idle | 7.21 | 6.13 | 6.79 | 6.51 |

All 16 searches produced identical ordered source fingerprints and starting
offsets. Each scanned 320 passages and returned 64, with clipping shown.
Listing the catalog read no bodies. Accepting the selection read ten.
Twenty unchanged timer audits read no further bodies. An over-budget
selection left the current result intact. No trial changed the library.

The earlier guard repeated sensitive-text checks for already validated,
immutable text on the UI thread. Re-reading the selected row and comparing
identity fields exactly avoids that scan. A delayed live-tab response also
needs fresh saved sources immediately before presentation. Initial capture
still pays for validation. **Dispatch** ends when the worker is submitted.
**Worker and render** includes dispatch, worker execution and result
delivery. The timer interval measures responsiveness. These measurements
describe two 4.1 iterations. 4.0 had no equivalent tool. The
[earlier capacity run](validation/capacity-early.json) and [earlier
memory probe](validation/dock-memory-early.json) remain available.

### Opening the Lab

A [deferred panel experiment](ARRIVAL.md) saved 9.25 MiB at the welcome
screen and 191.29 ms through the first results in eight paired runs.
The median first Enable action took 200.10 ms, above the 150 ms limit.
The candidate keeps the existing opening path. Both implementations
left the Lab unloaded before the explicit visit.

### Optional backend

The [model file checks](validation/policy-integrity.json) rejected 30,048
individual bit changes, 3,756 shortened files and 256 one-byte extensions
on each of Python 3.10, 3.12 and 3.13. The Python and C99 checks were
independent. Adapter output remained unchanged on every rejection. All
twelve valid controls passed before and after the changes. See
[runtime boundaries](MODEL_CARD.md#runtime-boundary).

The [native run](validation/resources.json) and [no-DLL run](validation/fallback.json)
used the same 64 candidate identifiers for each workload. The second
ran from an unpacked source preflight with no adapter. The two runs
were separate. Within each, method order rotated after each pass and
two warm-ups were excluded. These are observed p95 times in ms after
extraction, with 40 passes on 11,952 characters and 10 on 102,376
characters. The long-sample p95 equals the maximum.

| Task | DLL | DLL long | No DLL | No DLL long |
| --- | ---: | ---: | ---: | ---: |
| Original ordering | 5.51 | 21.86 | 11.83 | 52.18 |
| Cortex with features | 9.58 | 40.87 | 23.52 | 97.05 |
| PICO with features | 12.08 | 43.87 | — | — |
| Native call only | 2.45 | 3.22 | — | — |
| Evidence graph | 13.98 | 30.60 | 33.57 | 73.89 |
| Complete Original | 23.34 | 68.76 | 57.73 | 198.97 |
| Complete Cortex | 24.42 | 70.70 | 56.70 | 171.88 |
| Complete PICO request | 26.25 | 85.57 | 60.29 | 189.34 |

PICO requests fall back to the simple ordering when no verified runtime
is present. The complete path includes building the evidence graph.
Only the ranking stage has a 100 ms p95 engineering target. Timings here
describe one host and do not establish a general upper bound.

| Backend | First probe ms | RSS after imports, B | Δ after probe, B | Δ with result, B | Long worker traced peak, B |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 10.00 | 43,843,584 | +1,150,976 | +1,724,416 | 2,305,934 |
| No DLL | 9.52 | 43,307,008 | +233,472 | +1,417,216 | 2,288,268 |

RSS changes are relative to the Python process after imports. Tracing
measures Python allocations separately. The adapter has a 1,344-byte
C work structure and 15,104 bytes of FFI input/output for 64 candidates.
The packed policy is 3,756 bytes. The 107,520-byte x64 adapter is separate.
See the [model card](MODEL_CARD.md) for parity and the promotion decision.

### Interleaved runtime follow-up

Even Original slowed between the initial runs. Those differences cannot
be attributed to the adapter. A [separate check](validation/runtime-pairs.json)
kept both results above and used four new pairs in alternating order.
Eight fresh Python interpreters ran with byte-identical sources and
inputs. Only the optional DLL differed. Each cell gives the median of
four observed p95 values followed by their range, in milliseconds.
Δ is the median of four paired differences, DLL present minus absent.
The first three rows in each block time ranking. The complete rows
include graph construction. The no-DLL PICO request uses the fallback.

| Case | Task | DLL median (range) | No DLL median (range) | Paired Δ |
| --- | --- | ---: | ---: | ---: |
| Standard | Original | 11.70 (7.98–11.89) | 12.73 (11.55–13.23) | -1.04 |
| Standard | Cortex with features | 22.87 (14.37–23.50) | 22.81 (22.62–25.48) | -1.18 |
| Standard | PICO with features | 29.61 (19.12–29.90) | — | — |
| Standard | Complete Cortex | 58.42 (35.46–60.52) | 60.18 (58.32–64.64) | -3.06 |
| Standard | Complete PICO request | 64.39 (39.51–65.03) | 64.91 (60.42–70.77) | -0.53 |
| Long | Original | 58.09 (52.10–59.88) | 57.25 (52.55–61.68) | +0.84 |
| Long | Cortex with features | 109.85 (99.18–112.58) | 100.55 (100.35–128.34) | +4.04 |
| Long | PICO with features | 110.98 (109.43–117.03) | — | — |
| Long | Complete Cortex | 186.10 (169.93–201.36) | 171.81 (168.64–178.57) | +12.49 |
| Long | Complete PICO request | 189.10 (182.88–212.98) | 176.07 (170.60–179.35) | +15.89 |

Standard rank-only observations below 100 ms p95 included 8 of 8 Cortex runs and 4 of 4 native PICO runs.

Long rank-only observations below 100 ms p95 included 1 of 8 Cortex runs and 0 of 4 native PICO runs.

These are engineering observations on the same host. In particular,
ten long inputs per process make the p95 sensitive to one slow pass.
All individual observations remain in the linked files. This diagnostic
did not change the frozen model, the original results or the decision
to retain deterministic defaults.

### Desktop worker and evidence inspection

The [worker comparison](WORKER.md) measures a later implementation of
the same ranking rules. The deterministic worker reached the 100 ms p95
goal on all recorded rank-only loads. Native experimental PICO took
107.11 ms p95 on the mixed-script load. A [separate two-question
check](TWO_QUESTIONS.md) took 105.02 ms p95 on its mixed load. Both
misses and the full worker measurements remain in the records.

The [shared passage scan](REVIEW.md) reproduced the original matches
across 540 public conditions per backend. The later mixed-script check
took 36.44 ms p95 for both questions, down from a paired 83.38 ms.
This change affects the additional passes after a joint search. The
PICO measurement above is a separate workload. Comparing positions
from the joint result kept the existing citations, comments and trail.

[Reprint tests](REPRINTS.md) and [two-question tests](TWO_QUESTIONS.md)
compare inspections within four steps. The extra modes require explicit
selection. Neither changes the original order, Coverage default, evidence
warnings or a saved passage.

## Packaging and release boundaries

The local [build manifest](validation/windows.json) describes unsigned
Windows x64 outputs from Python 3.12.10. The frozen verifier compared
102 application modules with compiled code and
12 assets with the working files. It inspected both Python archives
and compared the bundled runtimes. The C99 adapter was required during
the native Lab smoke tests. No research dataset, training tools or
third-party ML runtime was required to open the Lab.

PowerShell 7.7 parsed all nine packaging scripts without a syntax error.
The release builder ran under Windows PowerShell. The optional
PSScriptAnalyzer module was unavailable locally. The remote workflow
ran later, as described under [Release verification](#release-verification).

| Executable | Bytes | SHA-256 |
| --- | ---: | ---: |
| `OctoBrowse-4.1.exe` | 202,887,170 | `8000e23b4924d182262334fe3678bd65c5939ca23b93e96c2d778d353432983e` |
| `OctoBrowse-4.1-Setup.exe` | 145,948,029 | `fe1faeb3af7c6f6b00274cb0e4c7c202b776f74d5ee518c5e7c9a1ae3239f364` |

### Package changes relative to 4.0

| Output | 4.0 bytes | 4.1 bytes | Δ bytes | Δ |
| --- | ---: | ---: | ---: | ---: |
| Application folder | 491,143,704 | 491,524,080 | +380,376 | +0.077% |
| Portable program | 202,578,317 | 202,887,170 | +308,853 | +0.152% |
| Installer | 145,674,437 | 145,948,029 | +273,592 | +0.188% |

The [folder comparison](validation/distribution-delta.json) retained
all 2,654 paths. Of those, 2,652 matched byte for byte. The application
executable changed. Python's `base_library.zip` differed as an archive,
but all 155 members had matching names and uncompressed contents.
The six additions are the C99 adapter, its upstream license, the lesson
page, the packed policy, the reference vectors and the inspection weights.

Each PyInstaller pass emitted [94 warnings](validation/build-warnings.json).
Both warning lists matched 4.0 after grouping by import name or requested
library and requesting file. They include `tzdata`, two `pycparser`
tables and unresolved Windows library lookups. Startup and offline tests
below exercise real code paths. Some optional imports and other Windows
installations remain untested.

### Execution checks

The [installer probe](validation/installer.json) checked archive integrity,
extracted the application into a new directory with the pinned unpacker,
and compared all 2,660 paths and file hashes against staging
(491,524,080 bytes). No file was hardlinked back to staging.
Each of the folder, portable and extracted programs passed startup, legacy
workflow, existing demo and Cortex smoke checks. The setup program was
not run against Windows. The installer uses the existing application ID.
Extraction does not test registry, shortcuts, upgrades or uninstall.

In the [optional-file check](validation/frozen-fallback.json), a separate
temporary folder build ran all three legacy smoke flags without the model
or adapter. With just the model restored the Lab passed in fallback mode.
With both restored it passed in required-native mode. Two negative
controls returned the expected code 1. The Lab self-check requires a
verified model, and the strict native check also requires the DLL.
The original staged files and the final copy matched by SHA-256.

### Packaged smoke durations

The following are wall-clock seconds from the installer audit. Each
mode runs once per format with a fresh test profile and exits. These
figures include shutdown, built-in delays, scenario work and any
temporary extraction. They do not measure time to an interactive tab.
The portable program pays the extraction cost each time it starts.

| Smoke flag | Extracted | Folder | Portable |
| --- | ---: | ---: | ---: |
| `--smoke-test` | 6.02 | 4.13 | 14.24 |
| `--workflow-smoke` | 10.28 | 6.99 | 22.66 |
| `--demo-smoke` | 2.23 | 1.84 | 14.60 |
| `--cortex-smoke` | 2.62 | 2.58 | 14.95 |

### Source archive

The [source run](validation/source-qa.json) used a separate unpacked
candidate with no native adapter. All 706 unit tests passed, followed
by the 25 earlier workflows and 18 supplemental checks. These extra
checks are outside the four-environment totals. The final archive
includes the validation records and documentation completed after that
run. Application and test file identities were checked again.

The [helper wheel](validation/wheel.json) contained 54 matching files.
It ran without third-party site packages on Python 3.10, 3.12 and 3.13.
Each interpreter checked 12 vectors and resolved the nine tutorial
passages in each of the three orders. Requesting PICO without a DLL
gave the Cortex order. Each interpreter also ran distinct and two-question
planning, compared all 27 positions and checked the shared plan against
the reference. The desktop browser continues to require Qt.

The [audit controls](validation/audit-controls.json) changed copies of
40 fields in memory, one at a time. Each mismatch failed its intended
guard. Both unmodified passes succeeded. This checks consistency of
the supplied records. It cannot authenticate a publisher.

The ZIP is source-only and its checksum sits next to it. The adjacent
review patch uses the uncommitted 4.0 inventory as its base.
The accompanying file manifest records the tree digest and every
changed path. Use a separate empty directory for verification. Local
checksums help verify file integrity. The binaries are unsigned.

### Portable path comparison

The [international path check](validation/portable-paths.json) compared
the protected 4.0 and final 4.1 portable files under `Portable (Été 42) • 港 Δ`.
The same startup, workflow and Boards lesson calls passed on both.
The three pairs of logs matched. The 4.1 Cortex lesson also passed
with the native adapter required. No files remained in any of the
seven temporary folders. Only Direct3D cache files remained under
the seven redirected homes. This compares executable launches, without
testing shell associations or an installed upgrade. See [the
procedure](REPRODUCE.md#portable-programs-in-international-folders).

A reboot interrupted a previous packaging run during PyInstaller after
706 unit tests passed, and interrupted an early portable path trial.
Neither incomplete run counts toward the results above. The 464
source files at M6AppProof, Git status and protected distribution
hashes were checked again. The builder started from fresh staging
and reran the full test suite. Later edits added verification code
and records without changing application inputs.

## Failures and decisions

[Development records](validation/development.json) preserve earlier
failures separately from the final runs. The fixture and coverage checks
were kept strict.

* The first survey exited early. The successful run supplied an application
  name and checked the test directory. The legacy signature tool could not
  inspect a cached property. The new wrapper checks the getter and leaves
  the old inspector intact.
* A provisional native digest correctly blocked installation. The reviewed
  compiler output was pinned before scoring. Subsequent compilation had
  to reproduce the exact digest. Three fresh fits [matched the shipped
  files](validation/refit.json). The compact model still lost on both
  public panels. No learned policy was promoted.
* Opening the split comparison inside a renderer callback timed out.
  The dialog now opens after the callback returns. A privacy restart test
  originally expected a dashboard where the normal tab could be restored.
  The fixture now closes its test tab before restart. Separate migration
  tests check session restoration.
* A partial suite log had no verdict. A later 578-test pass missed the
  UI coverage gate at 71.31%. Adding control tests brought the 598-test
  run to 93.08%. A 619-test run had one failure for missing versioned
  notes. It passed after the notes were supplied. Two compact viewport
  failures led to scrollable tab contents with accessible keyboard focus.
* The next run passed 24 of 25 legacy workflows. Re-selecting an already
  marked quote removed its observer before a deferred scan. A page change
  in that interval produced the wrong status in three of three focused
  reproductions on 4.0 and on early 4.1. Preserving the watcher fixed all
  three. This repair also applies with Cortex disabled. The original
  board workflow then passed and an extra check exercised off, on and
  closed states.
* A complete four-environment pass at 622 tests preceded two saved-copy
  regressions and five manual comparison tests. The two checks for delayed
  deletion and repeated extraction failed before the fix and passed after.
  A keyboard test initially missed a fourth filter match in the reprint.
  Offscreen Qt also focused the list and selected a second quotation
  automatically. The corrected fixture checks the reprint, and initial
  focus goes to the filter. The first renderer-loss fixture contained only
  one HTML paragraph. It was corrected to use three separate paragraphs.

* A desktop update interrupted the development session during archive
  validation. The running process kept its logs and completed checks.
  The original deployment and preview files were independently hashed
  again. Timings come from several sessions on one shared host.
* The first 64-passage ranking timings came in below 100 ms p95.
  The later paired runs missed that threshold on many long inputs.
  See [the per-process samples](validation/runtime-pairs.json).
  No slow pass was discarded. This limits the performance claim even
  though every result passed structural validation.
* The supplemental rerun on Python 3.12 initially passed 17 of 18 cases.
  During the offscreen privacy scan Windows denied access to a temporary
  file after child exit, then reported a sharing violation on cleanup.
  The scan was incomplete. [The first attempt](validation/scan-attempt.json)
  retains the failing exit code and original log hash. The scanner now
  retries an entire scan for at most six seconds on a transient missing or
  locked file. A changed inventory invalidates that pass. Marker detection
  still fails immediately and persistent locks fail. New canaries check
  that a private switch drops the manual comparison filter and its undo
  state. All four supplemental suites were run again. The application,
  original tests and discovered unit cases were unchanged by this fix.
* After the first local build, the [intermediate runs](validation/iterations.json)
  exercised the optimized desktop worker and the two new inspection modes.
  In a 139-test development run a simulated host change inherited an
  earlier test's cached native adapter and failed one assertion. Native
  tests now start with a fresh cache. A new negative control supplies
  an invalid file of the expected size. Both follow-up runs and each full suite
  passed. The production loader still validates the bundled adapter.
* A synthetic article exposed text inside multi-token or unusually spaced
  roles, a slider, a hidden region and a closed disclosure. The isolated
  reader now checks individual role tokens and skips closed disclosures
  and summary controls. Changing a role or the open state expires the
  capture. The regression also requires ordinary article text in an open
  disclosure. Both WebEngine modes passed. The restart scan now checks
  a question in a confirmed separate plan, custom controls and collapsed
  text in addition to the original fixture.
* The [comparison development record](validation/review-iterations.json)
  includes the last pre-comparison run on 678 methods. The first new
  eight-test scan check had two incorrect fixture assumptions about the
  initial ordering and the strength of a distractor. The corrected cases
  compare against the original reference on interleaved sources and keep
  the occupied rank of an unoffered passage. Two new keyboard checks
  initially assumed that a manual pair was already selected and that
  Home jumped to the first row. Explicit pair selection and Ctrl+Home
  fixed those assumptions. The native and fallback lesson checks require
  exact positions and preservation of an unfinished comment.
* The seeded comparison initially stopped on a rejected numeric source
  and then on an unsplittable question. Both outcomes are counted in
  the final checks. No seed or public question changed. The ranking
  dialog, worker dispatch and shared scan were verified in both backend
  modes. All 519 original methods were checked again in the final suite.

No test suite can rule out every regression. Native ARM64 binaries,
other operating systems, remote CI, paid APIs, real user accounts,
in-place installation, upgrade of an installed copy and uninstall were
outside these runs. The protected profiles and installer checks used
disposable data. Do not infer code signing or publisher trust from hashes.
