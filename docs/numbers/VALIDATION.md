# OctoBrowse 4.4 · Local checks and limits

These checks compare the 4.4 application with the published
[4.3 commit](https://github.com/kai9987kai/Octo-browse/commit/30fb06c5616f21e774218cd444bdce6aa32583f7)
with Git tree `001425feec1661de29a50bc58aee11396353c99b`. Before editing,
all 635 source inputs agreed byte for byte with the 4.3 source snapshot.
Tests use separate copies, temporary homes and fictional data.

[Original plan](PROTOCOL.md) · [Field and link review plan](REVIEW_PLAN.md) ·
[Two-backup plan](CHANGE_PLAN.md) · [Workshop](README.md)

**The clearest gains were specific to the new tasks.** On the declared
mixed-unit examples the reader avoided 300 mistakes made by comparing
decimal numbers alone. For a 20-copy selection in a 250-copy library,
it unpacked only the selected pages and reduced peak Python allocations
by 97.36% in both runs. Reading the entire library had a small paired
time cost. The existing browser checks passed, including every original
unit test. Startup, search and backup results varied with the run.

[Application checks](#final-application-checks) ·
[Scan measurements](#memory-and-speed-when-selecting-saved-pages) ·
[Baseline comparisons](#existing-operations-on-43-and-44) ·
[Early failures](#development-record) ·
[Reproduce](#check-the-evidence-offline)

## What changed

| Inventory checked against 4.3 | 4.3 | 4.4 |
| --- | ---: | ---: |
| Unit tests | 925 | 1,015 |
| Feature descriptions | 100 | 102 |
| Menu entries | 98 | 100 |
| Palette commands | 89 | 91 |
| Existing shortcuts | 39 | 39 |

The comparison covers 1,176 callable signatures and 1,353 public
declarations in 105 existing modules. It found no losses or signature
changes. All 122 prior test files remain unchanged. The
[reversible source record](source-4.4.json) retains hashes and the
information needed to recover the earlier Python inputs offline.
These inventory checks complement behavioral tests. They cannot prove
that every interaction on every website is unchanged.

**Number Trails** adds field discovery, a chart and table, manual
comparisons, upper limits, exact citations, notes, offline reading and
reports. **Link Basket** adds temporary address collection, checked
edits, campaign review, saved coverage and an opening preview.
Both commands load their UI on demand. The new source examples include
a two-archive comparison. There is no new database schema, network
service, model, background collector, package dependency or shortcut.

## Final application checks

All 456 commands passed across four independent copies, run in
sequence. Each environment ran the same 114 commands. The unit suite
is one command in each run. Each reported `OK` for all 1,015 tests
without skips. Coverage percentages are the rounded figures reported
by coverage.py with a 90% core and 80% UI requirement.

| Python | Qt | Qt WebEngine | Commands | Unit tests | Core | UI |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 3.10.22 | 6.12.1 | 6.140.1 | 114/114 | 1,015 | 97% | 92% |
| 3.12.10 | 6.12.1 | 6.140.1 | 114/114 | 1,015 | 97% | 92% |
| 3.13.14 | 6.8.2 | 6.8.2 | 114/114 | 1,015 | 97% | 92% |
| 3.13.14 | 6.12.1 | 6.140.1 | 114/114 | 1,015 | 97% | 92% |

The [full record](validation.json) includes each command, result and
duration. All four copies came from a verified 701-file snapshot.
The application, its assets and all tests stayed fixed. Further
changes to the source package covered the validation records, guides,
the offline and shutdown verifiers and their rejection checks, the timing
control and a standalone field reference checker with a Linux CI
invocation. The field checker ran separately in the same four
environments.

The browser checks covered Windows Qt and offscreen Qt. They exercised
the old and new tools, private and sleeping tabs, split panes, recovery,
the command palette, the backup and research workflows and Cortex.
Each environment tested the three new local HTML pages in both modes.
Each mode checked 16 widths from 320 to 1,320 pixels, sampled painted
output at 390, 768 and 1,320 pixels and printed all three pages to PDF.
The guide had 208 assertions, the single report 112 and the two-backup
report 80. Each loaded only its own file.

## Results on known inputs

### Values, units and citations

[Reproducible record](comparisons.json) · [Generator and independent arithmetic](../../examples/check_number_trails.py)

All three methods receive the same field boundaries and pairs. The
reference computes quantities separately using rational arithmetic.
The table shows incorrect changed/unchanged decisions, with zero
abstentions on the comparable panel.

| Panel | Pairs | Literal strings | Decimal without units | Number Trails |
| --- | ---: | ---: | ---: | ---: |
| Same unit | 5,300 | 104 | 0 | 0 |
| Alternate spelling | 2,400 | 168 | 0 | 0 |
| Mixed units | 4,000 | 100 | 300 | 0 |
| Total | 11,700 | 372 | 300 | 0 |

The decimal method missed 240 changes and incorrectly flagged 60.
Literal comparison flagged 372 false changes. Number Trails agreed
with all 11,700 reference deltas and all 23,400 original text spans.
Across 22 ambiguity cases, it withheld all 44 adjacent comparisons
that should be withheld. No case was removed. The controls cover a
finite field grammar. They cannot measure accuracy on arbitrary prose
or tell whether a publisher's claim is correct.

Field discovery agreed with separate traces for four fields in nine
notices and sixteen fields in 180 interleaved editions. The larger
panel visited 180 bodies in one pass versus 2,880 when searching each
label separately. These counts measure how many times the bodies were
read. Elapsed time depends on other work too.

### Checking the field reference

The [field reference](README.md#field-reference) includes eleven
equivalences. The [standalone check](../../examples/check_field_reference.py)
reads those pairs without executing any Markdown. It also checks an
independent table of decimal factors, in both directions, and the
documented field separators. This was an additional documentation check
after the main comparison. Its cases are separate from the 11,700 pairs.

| Check | Result |
| --- | --- |
| Unit spellings, spacing and signed amounts | 2,915 of 2,915 values matched across 265 formats |
| Deltas within one kind of quantity | 5,300 of 5,300 matched |
| Pairs of different kinds | All 240 comparisons withheld |
| Every two-digit hour paired with every two-digit minute | 1,440 valid times accepted and 8,560 invalid times rejected |
| Four Unicode labels, six label separators and four field separators | 96 exact original passages |

All four Python environments produced the same result. A separate
local check in Python 3.12 changed a conversion factor, allowed
`24:00`, allowed a power-to-energy comparison and changed one example,
one at a time in memory. The check detected all four changes. It also
refused to run with assertions disabled.

### What happened between two backups

[Example](BETWEEN.html) · [Results](between.json) · [Control code](../../examples/check_number_review.py)

The source utility reviewed all 1,599 nonempty pairs of sequences up
to length three over three distinct records, including 72 reorderings.
It recognized 63 exact continuations. Only an unchanged ordered prefix
allows new steps to be counted. This protects against silently comparing
different histories or assuming a file with more copies must be newer.

Across 2,401 four-reading chains, it reviewed 7,203 steps, withheld
4,704, recognized 294 equivalent rewrites, and recorded 1,470 value
changes and 882 crossings at 75 minutes. Those categories overlap.
Of 257 chains with comparable readings throughout, an endpoint-only
comparison correctly classified 179 and missed 78 that changed and
returned. Reading every step classified 257 correctly. Neither method
had false positives. The second method has access to the intervening
copies. No inference about unsaved events is possible.

The workshop also compares two actual example files in all four
combinations of plain and password-protected archives. It checks
preservation of the inputs, an incorrect password, damaged input, a
byte-altered HTML report, inert presentation of untrusted fields and
the refusal to overwrite an existing output.

The [desktop workshop](../../examples/check_ferry_workspace.py) took
the longer path through the real dialogs. Four environments regenerated
the same six files. Each then ran on Windows Qt and offscreen. All
eight runs restored four notices, added five, undid that addition and
restored the full set of nine. Each reviewed four links, grouped one
duplicate and traced two sources. The report matched the fixture
exactly. The checks found one crossing and two gaps, retained an
unsubmitted draft and observed zero external requests.

### Link decisions

[Results](links.json) · [Control code](../../examples/check_link_basket.py)

The simulation compared 384 synthetic windows and 2,944 expected
missing targets. All target lists matched in order. All 381 attempts
with changed target sets were rejected. The browser smoke test uses
a local loopback server. It checks the absence of premature loads,
then checks two specific requests after confirmation. It also checks a
sleeping page, a private tab, Find, linked split scrolling and both
unsubmitted form values.

| Tag review on 304 example addresses | Exact expected output | Eligible edits missed | Protected links rewritten | Other fields lost |
| --- | ---: | ---: | ---: | ---: |
| Keep all addresses | 160 | 144 | 0 | 0 |
| Drop every query | 16 | 0 | 160 | 288 |
| Apply the proposed safe subset | 304 | 0 | 0 | 0 |

“Protected” here means ineligible under the stated URL grammar.
No website signatures were tested. The counts assume a
person explicitly chooses each offered edit. They do not measure tracking
prevention. The initial selection for campaign edits is empty.

## Memory and speed when selecting saved pages

[First run](scope.json) · [Repeat](scope-repeat.json) · [Measurement code](../../tests/benchmark_number_scope.py)

Each pair ran the same Number Trails query against the same
12,000,000-character SQLite library. The reference took a full snapshot
before filtering. The new reader filtered in SQLite and unpacked the
selected bodies one at a time. Both paths produced identical readings,
ordering and citation metadata. Both used the 4.4 parser.

| Selection | Run | Bodies unpacked | Peak Python MiB | Peak change | Elapsed ms | Time change |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 20 copies | First | 250 → 20 | 12.85 → 0.34 | −97.36% | 201.9 → 136.9 | −28.94% |
| 20 copies | Repeat | 250 → 20 | 12.85 → 0.34 | −97.36% | 252.0 → 186.4 | −23.84% |
| 250 copies | First | 250 → 250 | 12.98 → 0.46 | −96.49% | 1,901.7 → 1,898.0 | +0.27% |
| 250 copies | Repeat | 250 → 250 | 12.98 → 0.46 | −96.48% | 2,587.5 → 2,621.7 | +2.50% |

Each run used four pairs, twice in each order. Timing and allocation
measurements were separate. Arrows compare medians. Percentages are
the median of the changes computed within pairs. A small change can
have a different sign under the two calculations. Peak Python
allocations measured by `tracemalloc` exclude memory outside its
allocator tracing, including most native browser memory.

The sparse selection exceeded the planned 50% reduction in peak Python
allocations in both runs. That selection also took less time. The full
scan used less memory with a small paired time cost in both runs.
This comparison applies only to this offline scan. In a separate dense
edition, the reader counted 24,000 instances, kept twelve for inspection,
withheld the ambiguous value and honored cancellation at check eleven.

## Existing operations on 4.3 and 4.4

[First comparison](compatibility.json) · [Repeat](repeat.json) ·
[Paired benchmark](../../examples/check_timeline_compatibility.py)

Both comparisons used Windows Qt, Python 3.12.10, SQLite 3.49.1,
separate processes and temporary profiles. The two versions took
turns going first. An upward percentage means 4.4 took longer.
The arrows compare per-version medians. The percentages use individual
pairs as in the scan comparison above.

**Search results matched in content, order and counts.** Each measurement
combines 17 searches on 5,000 synthetic records. Each comparison used
six pairs per search method and alphabet. Both FTS5 and the LIKE
fallback were exercised.

| Operation | 4.3 → 4.4, first | Paired change | 4.3 → 4.4, repeat | Paired change |
| --- | ---: | ---: | ---: | ---: |
| FTS5, ASCII | 486.70 → 469.34 ms | −3.40% | 446.86 → 463.16 ms | +2.04% |
| FTS5, Unicode | 594.07 → 570.03 ms | +1.38% | 558.32 → 582.38 ms | +3.46% |
| LIKE, ASCII | 1,151.13 → 1,107.52 ms | −5.08% | 1,138.30 → 1,151.18 ms | +3.91% |
| LIKE, Unicode | 1,773.06 → 1,818.53 ms | −3.64% | 1,817.05 → 1,809.08 ms | +0.69% |

The Unicode FTS5 paired time rose in both runs. The other three
comparisons changed direction. The index implementation and the
workload were unchanged. These results do not establish a general
speed change.

Each comparison also measured one fresh-bytecode and six warm-bytecode
dashboard launches per version, plus two full backup cycles per version.
Dashboard time runs from Python imports to a ready local dashboard.
An empty bytecode cache leaves operating-system caches uncontrolled.
Each backup cycle covered 250 editions from 50 sources and 12 million
characters. All plain archives matched by SHA-256. All protected
archives recovered the same data. Restoration survived reopening,
repeated imports added zero copies and undo left zero restored rows.

| Operation | 4.3 → 4.4, first | Paired change | 4.3 → 4.4, repeat | Paired change |
| --- | ---: | ---: | ---: | ---: |
| Dashboard, empty bytecode cache | 5,249 → 4,618 ms | −12.02% | 3,804 → 6,255 ms | +64.43% |
| Dashboard, warm bytecode cache | 2,038 → 2,369 ms | +6.46% | 1,897 → 1,761 ms | −0.67% |
| Populate the library | 5.216 → 5.475 s | +5.09% | 5.246 → 5.640 s | +7.55% |
| Write and verify plain backup | 0.614 → 0.597 s | −1.58% | 0.647 → 0.643 s | +1.93% |
| Read plain backup | 0.329 → 0.414 s | +25.49% | 0.424 → 0.356 s | −9.67% |
| Write and verify protected backup | 2.248 → 2.733 s | +22.43% | 2.494 → 2.228 s | −8.98% |
| Read protected backup | 1.134 → 1.177 s | +4.22% | 1.366 → 1.113 s | −18.50% |
| Restore | 0.479 → 0.582 s | +21.97% | 0.580 → 0.469 s | −19.09% |
| Undo restore | 0.340 → 0.414 s | +21.62% | 0.418 → 0.357 s | −14.02% |

The initially large differences in starting the app, reading and
protecting backups, restoring and undoing changed direction on repeat.
Populating the library was slower in both sets. Small samples, storage
activity, scheduling and operating-system caches limit the interpretation.

### How much do identical copies vary?

After seeing the timing variation, we ran a separate
[three-way control](../../examples/check_timing_controls.py).
The [full observations](offline.json) are under `timing_controls`.
A and C contained separately staged, byte-identical 4.3 files.
B contained 4.4. Each had its own home and bytecode cache, the same
path depth and the same benchmark programs. The first dashboard launch
for each copy populated its cache. Those times were 3,963, 3,422 and
3,810 ms in A, B, C order. The warm trials then used all six possible
orders twice. The backup trials used all six orders once. No sample
from the original comparison was replaced.

The A, B and C columns are medians. For each group of three we used
the mean of A and C as the reference. The last two columns show the
median percentage difference of B from that reference and the median
absolute gap between A and C as a percentage of that same reference.
The gap is descriptive. It has no interpretation as a confidence bound.

| Measurement | A · 4.3 | B · 4.4 | C · 4.3 | B change | A to C gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Import, ms | 606.980 | 539.440 | 523.270 | −2.40% | 14.62% |
| Construct and show, ms | 715.665 | 716.580 | 793.515 | −8.94% | 18.60% |
| Dashboard after show, ms | 473.650 | 464.900 | 486.195 | −7.97% | 10.90% |
| Warm dashboard total, ms | 1,836.355 | 1,709.715 | 1,806.645 | −6.48% | 10.94% |
| Populate, s | 4.920 | 4.785 | 5.058 | −2.90% | 5.58% |
| Plain write and verify, s | 0.711 | 0.708 | 0.680 | +2.43% | 12.99% |
| Plain read, s | 0.375 | 0.417 | 0.413 | +0.63% | 15.85% |
| Protected write and verify, s | 2.247 | 2.192 | 2.327 | −3.34% | 12.32% |
| Protected read, s | 1.140 | 1.131 | 1.140 | −6.31% | 8.38% |
| Restore, s | 0.501 | 0.473 | 0.530 | −11.02% | 13.67% |
| Undo, s | 0.385 | 0.353 | 0.353 | −7.58% | 19.75% |

For every row here the absolute median change was smaller than the
observed gap between the two controls. The earlier slower population
time did not recur. Together, these runs support content compatibility
and leave small speed differences unresolved.

## Development record

- The unmodified 4.3 baseline passed all 94 commands, including 925
  tests on Python 3.12.10 and Qt 6.12.1. Coverage was 96% in the core
  package and 92% in the UI package.
- An early candidate passed 11 commands including 987 tests. The next
  passed 1,009 tests and 106 of 107 commands. The 4.3 transfer probe
  hit Windows error 5 while publishing a staged pair. Three unmodified
  repeats passed. A held file reproduced the Windows rename condition.
  The fix retries only the final rename on Windows errors 5, 32 or 33
  for at most 0.55 seconds. It checks cancellation, destination conflicts
  and staged file identity again. Six tests cover the publication step.
- Early focused tests also exposed a reader preselection limited to one
  source, a narrow layout overflow, a race between Find and test
  scrolling, and a cleanup error in a test dialog. The reader now keeps
  every checked saved source. The layout adapts to the available width.
  The split probe waits for the visible Find result before scrolling
  and still checks both positions. An archive test now assigns ordinal
  IDs like the archive utility. Database IDs are absent from backups.
- A development run overlapping the Windows build and other browser
  checks passed 1,015 tests and 103 of 110 commands on Python 3.12.
  Five offscreen checks failed waiting for the dashboard, highlights,
  demo or workflow fixtures. A Windows extraction check timed out.
  An offscreen Cortex check rejected a stale source during rapid
  searches. The record retains all seven failures. Timing alone cannot
  establish their cause.
- The first Qt 6.8.2 run passed 1,015 tests and 108 of 110 commands.
  Both Windows and offscreen guide probes counted hidden SVG groups
  with nonempty geometry. Inspection showed six groups with display set to
  none and one visible selection. The revised probe checks both CSS
  display and geometry and also samples painted pixels. Early screenshot
  tests needed to wait for a painted frame and sample the table header
  rather than a nearby chart. The checks still exercise all viewports,
  selections, keyboard groups and printing. The two remaining version
  combinations were deferred until the revised probe was ready.
- The first Windows folder build stopped after compilation because a
  Windows PowerShell 5.1 subprocess inherited a newer PowerShell module
  path and could not resolve `Get-FileHash`. The build scripts now
  resolve the bundled utility and security modules and check the required
  commands up front. The resume checked every source input and the
  previously built folder before building the portable application and
  running the complete release verification.
- The portable executable reported temporary-directory cleanup warnings
  after four successful offscreen probes during the overlapping run.
  They affected Evidence Trails, temporary sessions, Phrase Timeline
  and Number Trails. Windows Restart Manager reported the XtaCache
  service holding temporary Python runtime DLLs. After the locks were
  gone, all 142 leftover files matched the same relative paths, sizes
  and SHA-256 values in the verified application folder. Removing only
  those generated copies reclaimed 1,047,095,976 bytes. These runtime
  files are distinct from browser profiles. A successful launch alone
  does not guarantee immediate removal of an extracted runtime.
- The first launcher revision skipped the previous 4.3 EXE fallback.
  The five previous wrappers now preserve their full original order
  after checking for 4.4. A local argument recorder exercised 24 real
  command selections across six Windows wrappers in temporary paths
  with spaces and parentheses. It checked every supported fallback,
  including the virtual environment path. Application startup is
  tested separately.
- The new Windows CI step initially left two guide exit codes unchecked.
  Every command in that step now has an explicit stop condition. Local
  simulations in Windows PowerShell 5.1 and PowerShell 7.7 ran through
  all six commands on success and stopped at each of the six individual
  failure positions with its original exit code. Each simulation used
  a stand-in process for the command and preserved the actual stop
  conditions. The browser tests run separately.
- The first supplemental timing control stopped on the first 4.3
  launch, before any timing sample was collected. Python puts the
  source path inside the bytecode cache prefix. In the deeply nested
  Windows test directory a one-line probe reproduced the write failure
  at a 251-character cache path and succeeded at 214 characters. The
  control now uses shorter temporary folder names. The original
  dashboard check still requires its cache file to exist.
- The first 48 fresh-profile launches left no temporary browser profile
  or Cortex preference file at either inspection. Three had a scratch
  file immediately after exit. One file remained after 350 ms in the
  first offscreen Phrase Timeline run. A later check 94 seconds after
  the entire set finished found zero files in all 48 scratch folders.
  The exact time and cause of removal are unknown. The existing probe
  returned zero because it checked profiles and preferences. The
  distribution verifier requires an empty scratch folder as well.
  Its 350 ms deadline is unchanged. The new `--strict-scratch` option
  enforces that deadline in the probe itself and rejected the first
  record on replay.

## Profile compatibility

The [command and profile record](validation.json) gives each command's
arguments, the Python and Qt versions, durations, exit codes and the
outcomes of earlier attempts. Angle brackets identify trusted reference
trees. All profiles and archives used here contain synthetic data.

| Starting point | What was checked |
| --- | --- |
| 3.7 | 28 existing settings fields, three session tabs, active tab, workspace, anchored note and two history visits |
| 3.8 and 3.9 | 29 settings fields, the same session checks and three saved versions each |
| 4.0 | 33 fields with Cortex off, on, after rollback and after reset. Restore and undo at each step. Bidirectional UI transfer and reopen. |
| 4.1, 4.2 and 4.3 | Seed, send, edit with the old version, merge, reopen in the old version and return to 4.4. Compare settings, preferences, copies, notes and boards. |

The 4.0 [transfer fixture](../../tests/transfer_smoke.py) deliberately
includes a quote that no longer matches the latest edition. The result
`lost: 1` refers to that one match. All four notes, four editions,
two boards and five card links survived. The test checks content
identity on export, import and reopen in each direction. The
4.3 check also verifies that the earlier version can still use the
profile after 4.4 inspects the saved readings.

### Comparing the original command outputs

We compared the complete Python 3.12.10 runs on the 4.3 reference
and the 4.4 candidate. The [offline record](offline.json) identifies
each command in `legacy_comparison`. Of 94 original commands, 92 used
the same arguments on both versions. For the other two, the
[4.4 transfer wrapper](../../tests/upgrade_numbers_smoke.py) calls
the [unchanged inspection code](../../tests/upgrade_timeline_smoke.py)
with the current version and checks a second disposable profile.

| Difference in captured output | Commands |
| --- | ---: |
| None, including diagnostics | 49 |
| Only Chromium process, thread and time prefixes | 21 |
| Only GPU diagnostics after accounting for those prefixes | 7 |
| Additional tests and updated coverage totals | 3 |
| Version or source and feature inventory | 10 |
| Workspace planner timings | 1 |
| 4.0 migration version and per-transfer content hashes | 1 |
| Extended 4.1 and 4.2 transfer commands | 2 |

Both versions logged Chromium graphics context errors during offscreen
runs with GPU acceleration disabled. The record lists 28 affected
commands on 4.3 and 33 in each expanded 4.4 suite. All of them ran
offscreen. Matching text after accounting for
those lines does not establish graphics acceleration support. The
Windows Qt runs and separate painted-pixel checks provide additional
coverage. No diagnostic line was removed from the local logs.

The [paired rechecks](offline.json) repeated the seven unchanged
browser commands that failed during the overlapping development run.
Each used a fresh home and the original arguments on Python 3.12.
The first round ran 4.3 then 4.4. The second reversed that order.
Both versions passed all fourteen launches each. These follow-ups
provide no direct test of operation under the earlier concurrent load.

### Checking a timing difference in the existing workspace planner

The initial 3.12 runs at different times reported medians of 1.412 ms
for 4.3 and 3.804 ms for 4.4. We investigated that difference with
eight fresh pairs on the same machine. Each pair executed
`python -I -S -B examples/check_workspace_plan.py --verify` once in
each tree with separate temporary homes. The order alternated. The
planner, input generator, reference and supporting modules in
`workspace_plan_repeat.matched_inputs` in the [local results](offline.json)
are byte-identical. All 16 runs agreed with the 14,580 small cases,
506 full-size cases and the 4.3 digest of decisions.

| Per-run statistic | 4.3 median | 4.4 median | Median paired change | Range of paired changes |
| --- | ---: | ---: | ---: | ---: |
| Median | 3.835 ms | 3.841 ms | +0.27% | −1.12% to +13.38% |
| 95th percentile | 5.305 ms | 5.417 ms | +4.43% | −4.50% to +20.34% |
| Maximum | 18.973 ms | 19.077 ms | +6.33% | −39.61% to +24.77% |

The original large difference did not recur. The 4.4 median was lower
in three of eight pairs, and its 95th percentile was lower in two.
These observations do not establish equal performance or a speedup.
The paired column uses the median of the individual percentage changes,
which can differ from the change between the two displayed medians.

## Temporary sessions and research checks

The [offline record](offline.json) contains both the initial inspection
under `earlier_sessions` and the new strict run under `sessions`.
The strict run exercised eight launch modes three times each on Windows
Qt and offscreen. All 48 exited successfully. Neither inspection found
a profile or preference file. Immediately after exit, three scratch
files remained in one Windows research demo and one in a Windows
Phrase Timeline session. All 48 scratch folders were empty at 350 ms.

Three separate Windows tests held a real file open. With locks of
0.45 and 2.1 seconds the cleanup succeeded after release. With the lock
still held it reported incomplete cleanup and left that file alone.
All three test folders were clean after the lock was released and
cleanup completed. These source tests are separate from the portable
EXE's extraction of the Python runtime.

The 17 earlier research, example and transfer checks passed. The
Cortex review replay matched its reference. The original audit
accepted two unchanged controls and rejected 40 altered records.
The browser continues to offer the previous optional Cortex modes.
These checks make no new claim about model accuracy.

## Windows packages

The [build manifest](windows.json) lists the 157 Python files and
12 application assets checked against the package. All fourteen build
checks passed on the resumed build. Both Windows formats include the
optional x64 Cortex adapter. The source package retains the existing
build scripts for that adapter.

The [folder comparison](distribution.json) found 2,658 files identical
to 4.3, with no missing or additional paths. The application EXE grew
by 131,211 bytes. The only other changed file was `base_library.zip`.
Its size and all 155 entries matched. Both PyInstaller builds emitted
94 warnings each. The normalized warning counts matched the recorded
4.1 reference. These builds were unsigned and had warnings.

The [installer inspection](installer.json) checked the archive and
extracted 2,660 files totaling 491,910,660 bytes. All names and file
hashes matched the application folder, with zero hard links back to
the build. The extracted application, the folder build and the portable
EXE each passed eight Windows launch checks. These covered startup, the
offline workflow, research boards, Cortex, Evidence Trails, temporary
sessions, Phrase Timeline and Number Trails. These times include the
checks themselves and, for the portable EXE, runtime extraction.

For the [Unicode path check](paths.json) the portable application was
copied to `Portable (Été 42) • 港 Δ` with a separate temporary folder
called `临时 (Temp)`. Each of the same eight launches succeeded with
its own home. The immediate count at exit was zero for temporary files,
browser profiles and Cortex preferences. The isolated Windows homes did
retain 38 graphics cache files in total. See the development record
above for different results with the earlier overlapping launches.

All eleven [backend checks](fallback.json) returned the expected exit
codes. Without the model and DLL the seven browser checks outside
Cortex still worked. The Cortex self-test rejected a missing model,
ran in fallback mode with only the model, rejected a request to require
the missing native library, then ran with both files restored. The two
expected failures are deliberate controls. The original build was
unchanged throughout.

## Environment and reproducibility

Local host with Windows 11 on ARM64 and x64 Python under emulation.
The Windows packages target x64 and are unsigned. No native ARM64 build,
physical x64 machine, other operating system, remote CI or public
download is certified by these local checks. No installer registration,
upgrade or uninstallation was performed on the host.

### Check the evidence offline

From the 4.4 source folder, these commands use only the Python
standard library. The first five regenerate deterministic results or
validate the published examples. The last four check the recorded
measurements and exercise the verifier on deliberately altered inputs.

```bash
python -I -S -B examples/check_field_reference.py
python -I -S -B examples/check_number_trails.py --verify
python -I -S -B examples/check_number_review.py --verify
python -I -S -B examples/ferry_workspace.py --check
python -I -S -B examples/number_guide.py --check
python -I -S -B examples/check_timeline_compatibility.py --verify --numbers
python -I -S -B examples/check_timing_controls.py --verify
python -I -S -B packaging/verify_numbers.py
python -I -S -B packaging/check_number_controls.py
```

The [4.4 verifier](../../packaging/verify_numbers.py) accepted the
four original groups. The [negative checks](../../packaging/check_number_controls.py)
then rejected all 83 altered copies. These tests change one field at
a time in memory. They include missing tests, a changed profile,
an incorrect timing summary, a failed launcher, a retained scratch
file and changed package contents. They do not authenticate the
publisher of an unsigned download.

To check the [4.4 downloads](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.4),
keep the portable EXE, installer, `OctoBrowse-4.4-source.zip`, its
`.sha256` file, the build manifest and `SHA256SUMS.txt` together.
Extract that source ZIP and run the following from its `OctoBrowse-4.4`
folder, replacing the example path with your download directory.
The verifier compares source bytes, including line endings.

```powershell
python -I -S -B packaging/verify_numbers.py --artifacts "C:\Downloads\OctoBrowse"
```

### Run the software

Use the [installation instructions](../../README.md#install) first.
The following commands exercise the real application and test inputs.
Desktop checks can briefly display windows. The link checks use a
loopback server on this computer.

```bash
python -B -m unittest discover -s tests
python -B main.py --numbers-smoke
python -B tests/live_numbers_smoke.py
python -B tests/live_basket_smoke.py
python -I -B examples/check_number_guide.py
python -I -B examples/check_number_guide.py --between
python -I -B examples/check_ferry_workspace.py
python -I -B examples/check_link_basket.py --verify
python -I -B examples/check_number_review.py --protected
```

On Windows, reproduce the temporary profile check with
`python -I -B packaging/verify_sessions.py --rounds 3 --strict-scratch --output build/check-4.4`.
Supply a new directory under `build`. The logs and test homes remain
there for inspection.

### Repeat the measurements

Use new output paths. The compatibility script **executes code in
both trees**. Supply a trusted, unmodified copy of OctoBrowse 4.3 in
the sibling folder shown below. Use the same machine and Python
environment, run one job at a time and keep all outputs. In the
Windows comparisons the Qt platform was `windows` and the scale
factor was `0.666667`. Timings vary with storage, caches and load.

```bash
python -I -S -B tests/benchmark_number_scope.py --output sample-scope.json
python -I -S -B tests/benchmark_number_scope.py --output sample-repeat.json
python -I -S -B examples/check_timeline_compatibility.py ../OctoBrowse-4.3 --output first-pairs.json
python -I -S -B examples/check_timeline_compatibility.py ../OctoBrowse-4.3 --output second-pairs.json
python -I -S -B examples/check_timing_controls.py ../OctoBrowse-4.3 --output timing-controls.json
```
