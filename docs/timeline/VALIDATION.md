# OctoBrowse 4.3 validation

[Try the example](TIMELINE.html) · [Use the new tools](README.md) ·
[Evaluation plan](PROTOCOL.md) · [Release notes](../../RELEASE_NOTES_v4.3.md)

## Scope and reference

The reference was the clean 564-file [4.2 release tree](https://github.com/kai9987kai/Octo-browse/commit/e613b7e69ada838a673bcc2e53610017af14bef3).
The local comparisons used disposable
profiles, original fictional pages, simulated histories and loopback
servers. The results below apply to those cases on one machine. They do
not cover every website, hardware configuration or human workflow.

| Inventory | 4.2 | 4.3 | Items lost |
| --- | ---: | ---: | ---: |
| Catalogued features | 97 | 100 | 0 |
| Menu labels | 96 | 98 | 0 |
| Palette commands | 87 | 89 | 0 |
| Global shortcuts | 39 | 39 | 0 |
| Unit tests | 839 | 925 | 0 |

All 106 previous Python test files retained their contents. The comparison
checked 1,040 signatures and 1,233 public declarations in 89 modules.
[The input history](source-4.3.json) records 16 added and nine changed
Python application files. The two older application inventories remain
replayable. Test counts exclude standalone scripts and repeated runs.

## Phrase Timeline

**Searching a large collection took much less temporary Python memory
and slightly more time.** Both paths perform the same new literal search.
One takes a full Saved Pages snapshot. The other reads copies in order,
keeps counts and identifying details, then fetches selected copies for
display. Neither path uses FTS. Inputs, saved order, digest work and
results matched. Timing and allocation were measured separately.

| Saved text | Snapshot peak | Stream peak | Paired peak reduction | Snapshot time | Stream time | Paired time increase |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12 copies, 24,000 characters | 41,454 B | 23,531 B | 43.23% | 4.05 ms | 5.86 ms | 41.62% |
| 100 copies, 12 million characters | 12,210,114 B | 322,839 B | 97.36% | 411.62 ms | 445.39 ms | 2.67% |

[Four pairs per size](stream.json) alternate the order. Each percentage
is the median of the four within-pair relative changes. Separate time
and byte medians are rounded for display. The large case cleared the 50%
allocation goal. These are `tracemalloc` peaks. They exclude most SQLite,
Qt, OS and WebEngine memory. This experiment compares two implementations
of a new feature and says nothing about 4.2 search speed.

The [substring comparison](../../tests/test_phrase_match.py) independently
checks offsets in the original Unicode strings, repeated occurrences,
whitespace boundaries, multi-character folds and cancellation. The live
exercise checked the selected occurrence of a repeated quote after restart,
the saved reader, stale report dismissal and the private-tab boundary.
It observed zero external page requests.

## Which copies keep the changes?

In the lesson, **Match quotes** finds five of six quotations with two
copies. No neighboring pair is complete, so this selection retains zero
of the six observed status changes. Review gaps proposes additions without
unchecking the original selection.

| Extra copies allowed | Changes retained | Latest copies present | Extra text characters |
| ---: | ---: | ---: | ---: |
| 0 | 0 / 6 | 0 / 2 | 0 |
| 1 | 2 / 6 | 1 / 2 | 142 |
| 2 | 4 / 6 | 1 / 2 | 239 |
| 3 | 5 / 6 | 1 / 2 | 327 |
| 4 | 6 / 6 | 2 / 2 | 428 |

The [transfer study](budget.json) enumerated 8,256 initial selections
across 33 small histories. All 41,216 choices at the different limits
matched direct enumeration, including tie breaks. A change counts only
if both neighboring copies of that source are present.

| Rule at the same limit | More changes with the planner | Ties | Fewer | Net changes retained |
| --- | ---: | ---: | ---: | ---: |
| Add the best next copy repeatedly | 3,037 | 38,179 | 0 | +4,148 |
| Prefer the latest copies first | 15,966 | 25,250 | 0 | +39,490 |

The score measures changes in quotation status. It cannot rank truth or
usefulness. The encrypted desktop round trip compared two editions, added
two copies, undid and reapplied the additions, verified all four exported
copies, then exercised cancellation, separate restores and both undos.

### Compare files directly

The [backup utility](../../examples/backup_review.py) compares exact copies,
multiplicity and order without restoring either file. A separate enumeration
checked all 14,641 pairs of sequences of length zero through four over
three symbols. In 3,834 pairs, more copies were shared than could be
matched in order. Counting shared records alone would miss this distinction.

Each environment read all four combinations of plain and protected files.
The comparisons agreed and the four inputs stayed byte-identical.
The checks also cover a wrong password, truncation, a noninteractive terminal,
output collisions, partial duplicates, escaped titles and omitted identifying
fields. [See the report](BACKUPS.html) or [inspect the results](offline.json).

### At the collection limits

The [capacity exercise](../../examples/check_full_timeline.py) saved 250
editions from one fictional source with 48,000 characters each. Their
clock times ran backwards. The last five characters alternated between
the two departures, after a word containing `ß`. All 250 citations
pointed to the original offsets `[47995, 48000)`. The timeline found
249 consecutive changes. The two quotations changed status 498 times.

Starting empty, every extra-copy limit from 0 to 250 matched the known
optimum for this sequence. A block of 125 copies preserves 124 adjacent
pairs and 248 status changes. The second archive had all 125 selected
copies in order. Both restore operations were undone and both test
collections ended empty. This checks the collection limits and a specific
shape of history. It does not establish worst-case latency.

## Reopen only missing tabs

The [workspace study](planner.json) evaluated 14,580 cases with repeated
addresses, two layouts and up to two existing tabs. Opening every workspace
alongside the existing tabs would create 87,480 tabs across these cases.
Opening missing occurrences created plans for 68,682, avoiding **18,798**
tab openings. This sum across synthetic scenarios measures planned tab
opens. Network traffic and typical user savings remain unmeasured.

At that minimum number of new tabs, the planner matched the maximum
number of complete new splits found by direct enumeration. It retained
more complete splits in 3,438 cases than matching addresses in saved order
and in 948 cases than preferring singles first. All other cases tied.
On 506 fixtures at the 50-tab limit, planning and choosing took a median
of 3.89 ms, 5.55 ms at p95 and 16.94 ms at maximum. Page loading is separate.

The browser exercise recorded exactly the two selected loopback loads.
It checked the pre-existing split, independent Find state, form values,
scrolling, sleeping and private tabs. Previewing the selection initiated
no loads. Actual opening performs ordinary web navigation.

## Compatibility and rollback

All tests ran on Windows 11 build 28120 with x64 Python on an ARM64 host.
Python 3.10 reports that build as Windows 10. The desktop exercises used
the Windows Qt backend and offscreen mode with GPU acceleration disabled
for the offscreen runs. The Windows backend used a scale factor of 0.666667.
The original 4.2 tree passed 839 tests and all 63 baseline commands on
Python 3.12.10 with Qt 6.12.1. The two coverage totals were 96% and 92%.

| Python | Qt runtime | Tests passed | Commands passed | Core coverage | UI coverage |
| --- | --- | ---: | ---: | ---: | ---: |
| 3.10.22 | 6.12.1 | 925 / 925 | 86 / 86 | 96% | 92% |
| 3.12.10 | 6.12.1 | 925 / 925 | 86 / 86 | 96% | 92% |
| 3.13.14 | 6.8.2 | 925 / 925 | 86 / 86 | 96% | 92% |
| 3.13.14 | 6.12.1 | 925 / 925 | 86 / 86 | 96% | 92% |

The [matrix record](validation.json) contains command arguments, versions,
timings, status, earlier failures and the old and new inventories. There
are 86 commands per environment. One is the entire unit suite. Coverage
floors remain 90% for the core and 80% for the UI. The matrix used
byte-checked snapshots of the application and tests. Later edits to the
guides, source-only tools, validation scripts, workflow and one new
browser test received separate checks. The application and all 925
unit tests remained unchanged from the matrix.

Two additional Windows runs exercised 15 layout and workspace tests
at each of 150% and 200% display scale. All 30 executions passed with
zero skips. At the native 150% setting, the existing Saved Pages dialog's
minimum width was 693 logical pixels with the same fixture on both
versions in both palettes. The offscreen backend reported a larger
minimum of 1,335 pixels on both versions. This older dialog can still
require more space than the new responsive views.

The upgrade probes use temporary profiles generated by the actual
previous source trees. The existing 3.7, 3.8 and 3.9 checks cover
workspaces, tabs, notes, visits, saved copies where supported, and index
refresh. The 4.0 probe includes the Cortex UI and research data.
For 4.1 and 4.2 the [new probe](../../tests/upgrade_timeline_smoke.py)
goes from the old app to 4.3, edits a protected transfer with the older
code, returns to 4.3 for merge, undo and reapply, then checks rollback
and return. Saved order is 1, 4, 2 with copy 2 still current. The
preferences digest stays constant. The previous 4.1-to-4.2 script
has a literal 4.2 assertion. The baseline ran that original script.
The preview ran the new sequence against both older versions. The old
script and all old unit tests are still present.

### Measured 4.2 and 4.3 behavior

The [first comparison](compatibility.json) overlapped other work.
The Unicode fallback search was slower on that run. We therefore
specified a [complete repeat](PROTOCOL.md#follow-up-after-the-first-compatibility-run)
and ran it after the source and packaging jobs finished. The [repeat
record](repeat.json) retains the second set of timings. Both used the
same original benchmark programs, Python 3.12.10, Qt 6.12.1, SQLite
3.49.1, alternating order, separate processes and temporary storage.

**All search result digests and counts matched.** Each timing below sums
17 searches over 5,000 synthetic records before taking the median of six
runs per version. Each percentage is the median of the six within-pair
changes in elapsed time. Positive means slower on 4.3.

| Search | First 4.2 → 4.3, ms | Paired change | Repeat 4.2 → 4.3, ms | Paired change |
| --- | ---: | ---: | ---: | ---: |
| FTS5, ASCII | 363.90 → 342.92 | −3.20% | 472.84 → 499.85 | +5.79% |
| FTS5, Unicode | 429.19 → 432.65 | +2.28% | 624.62 → 612.17 | −1.85% |
| LIKE, ASCII | 842.95 → 825.60 | +0.39% | 1,189.19 → 1,149.04 | −2.22% |
| LIKE, Unicode | 1,372.37 → 1,572.59 | +3.61% | 1,901.99 → 1,869.88 | −2.04% |

The library index file is byte-identical. The direction of each paired
timing difference changed on the repeat. CPU scheduling, power and caches
were uncontrolled. Neither run establishes a change in search speed.

| Operation | First 4.2 → 4.3 | Repeat 4.2 → 4.3 |
| --- | ---: | ---: |
| Dashboard, empty bytecode directory | 3,025 → 2,378 ms | 4,827 → 2,783 ms |
| Dashboard, warm bytecode | 1,631 → 1,469 ms | 1,841 → 1,784 ms |
| Write and verify protected backup | 2.020 → 2.152 s | 2.526 → 2.348 s |
| Read protected backup | 1.052 → 1.041 s | 1.569 → 1.272 s |
| Restore | 0.474 → 0.385 s | 0.755 → 0.541 s |
| Undo | 0.342 → 0.369 s | 0.479 → 0.461 s |

There was one empty-bytecode launch and six warm launches per version
in each run. Empty bytecode says nothing about the OS file cache.
The backup entries are medians of two samples per version per run.
At 250 copies from 50 sources and 12 million characters, every plain
archive had the same SHA-256. Each protected backup decoded to the same
records as its plain counterpart. Reopening retained the original
versions, repeat import added zero copies and undo left zero copies.
These small samples support compatibility checks only.

### Failures and fixes

- The first Python 3.12 candidate ran 921 tests. A missing 4.3 release
  note and a narrow transfer layout failed. The release note was added.
  Transfer controls now wrap at narrow widths and have regression tests.
- On the next candidate, one of 923 tests found a transient horizontal
  scroll range left after shrinking the timeline. Activating the local
  layouts before measuring the viewport fixed the stale size. The new
  checks cover the immediate result and the settled layout. Neither
  earlier candidate progressed to the other three environments. The
  results remain in the matrix record.
- A first check of collapsed HTML details used the width of a hidden
  descendant. Chromium retained that width. The check now measures the
  disclosure's own height before and after activation. The optional
  backup filter is also exercised with the keyboard.
- The initial extracted source ZIP passed all 925 unit tests and 25
  of 26 commands. The offscreen workspace exercise timed out positioning
  a pane **before** the action under test. One of eight diagnostic runs
  reproduced the issue. A trace showed a jump from 1,300 pixels back
  to zero after Find had reported a result. The new test now places
  the match outside the viewport, waits for the exact Find result and
  visible match, then checks the intended position through both Qt and
  the renderer. It keeps the original post-open assertions, timeouts
  and two-load limit. The [additional record](offline.json) separates
  the initial result from the repeats. The revised probe passed 24 of
  24 runs, three on each backend in each environment. Changes were
  confined to the test, accompanying evidence and checks. The application's
  binary inputs stayed identical.

### Isolation and existing research

The [offline checks](offline.json) include three repetitions of each
of seven disposable launch modes on both Qt backends. All 42 launches
left zero profile and preference files at exit. Ten scratch files in
total appeared in the immediate checks and all were gone after 350 ms.
With synthetic file locks of 0.45 and 2.1 seconds, cleanup succeeded.
A persistent lock left only the held file until release.

The previous research replay covered 17 commands, including 40 damaged
and two unchanged audit controls, the full serving checks, the fallback
comparison and the existing transfer studies. No ranking policy or model
was promoted. The [guide](TIMELINE.html), [report](REPORT.html) and
[backup comparison](BACKUPS.html) each loaded exactly one local document
and made zero other requests in the monitored browser checks. The layout
checks cover 16 widths from 320 to 1,320 pixels. They total 2,944 checks
across the three documents, two backends and four environments.
The request checks cover those documents alone. Chromium logged graphics
context and shared-image warnings on some runs. The assertions on
loaded content, size, controls and requests passed.

## Windows packages

These are **unsigned Windows x64** builds made with Python 3.12.10 and
PyInstaller 6.22.3. The [manifest](windows.json) gives file sizes, SHA-256
values, version resources, every application input and the validation steps.
The executable comparison checked 138 Python sources, 12 assets, 2,659
runtime files and 14 embedded entries.

| Package | Bytes | SHA-256 |
| --- | ---: | --- |
| Portable | 203,141,537 | `d8a30c4438eac591bd425214e8f5b675945b4ebbc4c379d382a4e2636d013882` |
| Installer | 146,325,332 | `296a321612a5b3d79c7a9d41a81b554b52c80e0143c8d3b1343e3aaae5c7a731` |

- The [distribution comparison](distribution.json) found 2,658 of 2,660
  folder files byte-identical to 4.2. The main executable changed and the
  base Python ZIP retained all 155 entry contents. No paths were added or
  removed. Both PyInstaller phases emitted the same 94 warning counts
  and categories as the reference. The raw logs retained the warnings.
- The build exercised 16 launches. [Installer inspection](installer.json)
  checked archive integrity, extracted all files to a new directory and
  verified all 2,660 names and SHA-256 values. Seven modes then ran on
  each of the folder, extracted and portable apps. [Path tests](paths.json)
  ran all seven from a folder containing spaces and non-ASCII characters.
- The [fallback exercise](fallback.json) ran ten checks in an independent
  folder. Six ordinary modes ran without the model or DLL. Two negative
  controls returned the expected nonzero exit status for a missing model
  and a required but absent native library. The model-only and restored
  native runs both succeeded.
- The first compiler attempt stalled. The retry produced the pinned
  native adapter. An inherited PowerShell module search path prevented
  `Get-FileHash` from loading at the end of the folder build. The folder
  executable was hashed separately before resuming packaging with a clean
  module path in the child process. The build's own 925 tests passed.
  A later verification from the source-only root correctly rejected the
  native setting mismatch. Running the same verifier in the build tree
  with the pinned DLL checked both EXEs. All 150 inputs matched the source
  tree byte for byte.

The installer was **extracted and tested without installing it**.
Windows registry, shortcut, upgrade-in-place and uninstallation behavior
were not tested. Linux CI, native ARM64 packaging and physical x64 hardware
were not exercised locally.

The [4.3 verifier](../../packaging/verify_timeline.py) accepted the
original reports. [Negative checks](../../packaging/check_timeline_controls.py)
rejected 48 deliberately damaged copies, including changed legacy counts,
missing migration details, altered comparison results and incorrect
package hashes. These checks run in memory and leave the records intact.

## Reproduce

From the extracted source folder, use Python 3.10 or newer. Run the
following checks with assertions enabled. The first two validate recorded
evidence and exercise damaged inputs in memory. They do not launch an EXE
or reproduce timing measurements. The remaining commands recompute
deterministic decisions, fixture outputs and the standalone comparisons.

```powershell
python -I -S -B packaging/verify_timeline.py
python -I -S -B packaging/check_timeline_controls.py
python -I -S -B packaging/verify_preview.py
python -I -S -B packaging/check_preview_controls.py
python -I -S -B examples/check_transfer_budget.py --verify
python -I -S -B examples/check_workspace_plan.py --verify
python -I -S -B tests/benchmark_timeline.py --verify
python -I -S -B examples/check_timeline_compatibility.py --verify
python -I -S -B examples/check_backup_review.py
python -I -S -B examples/check_full_timeline.py
python -I -S -B examples/timeline_guide.py --check
```

For a new timing measurement choose new filenames. The scripts refuse
to replace existing reports.

```powershell
python -I -S -B tests/benchmark_timeline.py --output my-stream.json
python -I -S -B examples/check_workspace_plan.py --output my-planner.json
```

Use the application's [normal environment](../../README.md#install)
for Qt and protected backups. The following PowerShell commands use
disposable fixtures and profiles. The workspace exercise starts a local
loopback server. Use a dedicated shell for the temporary Qt variables.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QTWEBENGINE_CHROMIUM_FLAGS = '--disable-gpu'
$env:QT_QUICK_BACKEND = 'software'
python -B -m unittest discover -s tests
python -B main.py --workflow-smoke
python -B main.py --timeline-smoke
python -B tests/live_timeline_smoke.py
python -B tests/live_transfer_review.py
python -B tests/live_workspace_plan.py
python -I -B examples/check_backup_review.py --protected
python -I -B examples/check_timeline_guide.py
python -I -B examples/check_timeline_guide.py --report
python -I -B examples/check_timeline_guide.py --backups
```

For the two additional scale checks, use the Windows backend, the host's
normal 150% display setting and a fresh shell. To repeat the second run,
set `$env:QT_SCALE_FACTOR = '1.333333'` before launching Python again.

```powershell
$env:QT_QPA_PLATFORM = 'windows'
python -B -m unittest tests.test_timeline_layout tests.test_workspace_plan_ui tests.test_trail_review.ChangeReview.test_application_style_narrow_and_wide_layouts_in_both_palettes
```

To compare earlier releases, supply paths to **trusted** unpacked
source directories. These commands execute the referenced code. Run the
startup comparison from a fresh shell with the Windows Qt backend. It
uses a new bytecode directory for each version. Avoid concurrent builds
when measuring timings.

```powershell
python -B -m research.cortex.regression ..\OctoBrowse-4.2
python -S -B -m research.cortex.evolution ..\OctoBrowse-4.2
python -B tests/upgrade_timeline_smoke.py ..\OctoBrowse-4.1 --version 4.1
python -B tests/upgrade_timeline_smoke.py ..\OctoBrowse-4.2
$env:QT_QPA_PLATFORM = 'windows'
$env:QT_SCALE_FACTOR = '0.666667'
python -I -B examples/check_timeline_compatibility.py ..\OctoBrowse-4.2 --output my-comparison.json
```

For the full Windows package check, download all six assets from the
[4.3 release](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.3)
to one folder. Extract `OctoBrowse-4.3-source.zip` separately and run
the checker from its `OctoBrowse-4.3` directory. Point it at the original
folder containing **both EXEs, the source ZIP, its .sha256 sidecar,
the build manifest and SHA256SUMS.txt**. The source must match exactly,
including line endings. Use the unmodified extracted source or the
original working tree. The separate PowerShell checker supports individual
downloads as described in the [walkthrough](README.md).

```powershell
python -I -S -B packaging/verify_timeline.py --artifacts ..\release
.\packaging\check_download_controls.ps1
```

These checks establish consistency with the supplied records. They
cannot authenticate a publisher or replace testing a fresh build.
