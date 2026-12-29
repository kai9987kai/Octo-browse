# OctoBrowse 4.2 local release verification

This is a local, unsigned build of the Windows x64 application. Testing took
place on Windows 11 build 28120 on an ARM64 host using x64 Python and Qt.
The checks used fictional content and disposable profiles. They did not
use a personal browsing profile or require an API key.

[Try the lesson](TRAM.html) · [Guide and rollback](README.md) ·
[Studies](RESULTS.md) · [Test details](validation.json) · [Earlier attempts](attempts.json)

## What changed from 4.1

The reference is [v4.1 at 99f8912](https://github.com/kai9987kai/Octo-browse/commit/99f891294b1cf374139e90ce1c193bd3cb85b0db).
All 466 tracked files were inventoried before editing. A detached reference
checkout had 108 line-ending differences and no unexplained changes.
The 29 earlier distribution and preview files checked against the original
inventory retained their SHA-256 values. The [source inventory](source-4.2.json)
records reversible differences from the original application inputs, the
new modules and the new test files. The Windows manifests cover the actual
bytes used to build each candidate.

| Check | 4.1 | 4.2 | Missing or changed legacy entries |
| --- | ---: | ---: | ---: |
| Unit tests | 706 | 839 | 0 |
| Feature list | 93 | 97 | 0 |
| Menu entries | 93 | 96 | 0 |
| Palette commands | 84 | 87 | 0 |
| Shortcuts | 39 | 39 | 0 |

The [comparison](../../research/cortex/regression.py) also checked the
85 original test files, 847 runtime signatures and 1,047 public declarations.
The three new menu entries are Evidence Trails, Guided Transfer and Tab
Organizer. The Lab's Save quote action appears inside Explore. Temporary
sessions are requested at launch. There is no settings or archive format bump.

## Windows regression checks

Each row ran the full suite, both coverage gates, 25 existing browser and
upgrade checks, 18 Cortex checks and 17 preview checks, including the
new real-window and offscreen exercises. These are the same unit tests
repeated in four environments. The broader checks include the suite itself.

| Python | PyQt | Qt | WebEngine | SQLite | Unit tests | Core / UI coverage | Checks |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| 3.12.10 | 6.12.2 | 6.12.1 | 6.140.1 | 3.49.1 | 839 | 96% / 92% | 63 / 63 |
| 3.13.14 | 6.8.1 | 6.8.2 | 6.8.2 | 3.50.4 | 839 | 96% / 92% | 63 / 63 |
| 3.10.22 | 6.12.2 | 6.12.1 | 6.140.1 | 3.53.1 | 839 | 96% / 92% | 63 / 63 |
| 3.13.14 | 6.12.2 | 6.12.1 | 6.140.1 | 3.50.4 | 839 | 96% / 92% | 63 / 63 |

The [test report](validation.json) includes commands, timings, the baseline,
upgrades and the separate 15-step offline replay. Coverage thresholds are
90% for `octobrowse` and 80% for `octobrowse_ui`. The application entry point
has separate browser coverage through the live exercises.

On Python 3.12, 14 of the 19 original offscreen logs reported a graphics
fallback from GLES3 in each version. Qt logged shared-image messages in
four of these logs in 4.1 and three in 4.2. Neither message appeared in
the corresponding 19 Windows-mode logs in either version. Offscreen runs
explicitly disable GPU acceleration. The comparison counts logs containing
each message, regardless of how often the message repeated.

- **Profiles.** The 3.7, 3.8 and 3.9 fixtures retained 28, 29 and 29 legacy
  settings fields respectively, plus sessions, history, an anchored note and
  a workspace. The latter two preserved three saved versions each. Refreshing
  an unchanged library made zero index writes. The 4.0 round trip reopened
  protected archives in both directions with both restore orders.
- **4.1 exchange.** A 4.1 profile sent a board from 4.2, edited the earlier
  quotation in 4.1 and merged both edits in 4.2. The next two opens used
  4.1 and 4.2 again. Two notes, two boards and three copies survived. The
  second saved version stayed current. Settings were byte-identical across
  each read-only portion and the preference file stayed identical throughout.
- **Split tabs.** The organizer exercised 11 tabs including two live panes,
  pinned, private and sleeping views and duplicate addresses. It checked
  draft values, linked scroll positions, Find, document generations, history
  counts, stale proposals and undo. No page navigation, tab switch or wake
  was needed for ordering. The unit suite also checked move counts against
  an exhaustive bound for 16,072 permutations and choices of fixed slots
  through seven tabs.
- **Offline reading.** The tram guide ran in four native configurations
  plus offscreen. Each run checked four choices at 15 widths, keyboard
  controls, all six disclosures and four painted states. Each made one
  local document request and zero other requests.
- **Transfer calendar.** The [day-by-day comparison](TRANSFERS.html) ran
  in the same five configurations. Each run checked 16 combinations at 15
  widths, all 120 statuses per view, which days were highlighted, both
  keyboard groups and all four totals for the selected option.
  [Recorded results](transfer-guide.json) include the request count per run.
- **Compact selection.** An [independent enumeration](RESULTS.md#can-compact-selection-lose-a-match)
  checked 65,536 four-edition optima and the same number of zero-budget
  fallback results. It also exercised the state limit on 32 editions.
- **Protected files.** The [four lesson transfers](RESULTS.md#what-arrives-after-a-transfer)
  preserved every selected edition. Repeating the preview proposed no
  additions. Undo emptied each test page database.
- **Cortex.** The existing replay verified 355,976 citation checks and
  rejected all 40 intentionally damaged controls while accepting both
  unchanged controls. The model, adapter, selector and golden vectors kept
  their previous digests. These checks preserve the earlier research
  conclusions. They do not establish a new model-quality gain.

## Temporary sessions and shutdown

[Measurements and failures](shutdown.json) distinguish profile folders
from the portable launcher's unpacked libraries and other temporary files.

In the first small Windows comparison, 2 of 8 v4.1 exits and 2 of 8 early
4.2 exits left profile files behind. Early retry tests passed. A later,
heavily loaded run exposed a longer-lived lock. One of 36 launches left
a profile and reported failure. Five more returned a failure elsewhere in
the workflow or Cortex checks. The later file-lock experiment reproduced a
cleanup failure under controlled conditions. It does not identify the
particular file that was locked in the earlier browser run.

| Duration of a real Windows file lock | Earlier attempt | Revised cleanup |
| --- | --- | --- |
| 0.45 s | Removed after release | Removed after release |
| 2.1 s | Held file and four unrelated files left | Removed after release |
| Held throughout cleanup | Held file and four unrelated files left | Reported failure, only the held file left |

Once the handle closed, a subsequent cleanup removed the remaining folder.
A normal launch does not scan other folders. The owner checks the directory
identity before retries and refuses a redirected or replaced root.
The revised delay budget on Windows is 1.63 s, extended to 5.23 s after a
sharing violation, lock or busy directory. These bounds are on scheduled
waits. File operations also take time. An interactive failure displays the
folder to its owner. Forced termination can leave data without warning.

The final [session check](../../packaging/verify_sessions.py) ran all six
disposable launch modes three times on each of two Qt platforms, using a
separate home and scratch directory per process. All 36 returned zero.
No session profile or Cortex preference file remained at process exit or
at the 350 ms recheck. The scratch directories contained no files at either check. Removing files does not guarantee
secure erasure. Downloads, exports and activity on websites can persist.

Separately, a source-level check simulated the two packaging flags only
when calling the normal-window exit routine. Eight pairs of real Qt
processes wrote and reopened isolated stores. Each retained six notes,
one board and six copies. A private test marker was absent from store
files as plain UTF-8 and UTF-16LE. The window and application were
destroyed before each return. This targeted check did not open an
installed profile or examine encoded data or operating system caches.

## Windows packages

The [build manifest](windows.json) covers 122 application sources and 12
assets. Build checks compare compiled inputs, runtime files, embedded
entries, package resources and file versions. Both programs report
4.2.0.0. Check file sizes and SHA-256 values against the local manifest
before running either unsigned program.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `OctoBrowse-4.2.exe` | 203,038,938 | `4311bf3fc13c083a574347646c7bf040f023ceb3e6b7131338eb1db3cad42922` |
| `OctoBrowse-4.2-Setup.exe` | 146,117,435 | `b9258e0601256a3f3f0ae9e9a07b2f0126d274fbf9505d9bf17cd61f9e050e22` |

- The [runtime comparison](distribution.json) accounts for all 2,660 files
  against v4.1. There were 2,657 byte-identical files. The application
  executable changed. All 155 members of the repacked Python library
  matched, and only line endings changed in the Harbor lesson. Overall
  payload size increased by 151,733 bytes. Both PyInstaller passes reported 94 warnings
  matching the corresponding 4.1 runs. These included optional imports and
  Windows system libraries. The check compares warning lists explicitly.
- The build exercised 14 launches. The [installer check](installer.json)
  verified the archive, extracted it and matched every file by name and
  SHA-256 with no hard links to staging. It ran all six modes on the
  extracted app, the original folder and the portable EXE.
- The [portable path check](paths.json) ran six modes under a Unicode
  directory with isolated home and temporary paths. The [fallback
  checks](fallback.json) ran nine cases with combinations of missing and
  restored optional components. Two require an error exit. A missing
  model cannot pass the model lesson and a missing adapter cannot pass a
  native-required run.
- These tests did not run Setup on an installed profile, uninstall the
  program or check OS registration, signing or SmartScreen. The target
  is x64. Native ARM64, Linux and macOS builds, hosted CI and live cloud
  services were outside this local validation.

### Time for a complete packaged check

| Check | Extracted installer, s | Build folder, s | Portable EXE, s |
| --- | ---: | ---: | ---: |
| `--smoke-test` | 8.27 | 4.89 | 24.50 |
| `--workflow-smoke` | 14.80 | 9.19 | 32.19 |
| `--demo-smoke` | 3.28 | 3.07 | 23.64 |
| `--cortex-smoke` | 3.99 | 3.79 | 23.32 |
| `--trails-smoke` | 3.37 | 3.24 | 16.82 |
| `--temporary-smoke` | 1.99 | 1.95 | 16.59 |

Each cell is a single process run including launch, the scripted actions
and exit. The portable EXE also unpacks its runtime and removes it on
exit. Times can include file scanning and cache effects. Use the paired
dashboard measurements below for startup comparisons between versions.

## Final paired measurements

[Raw results](final-workflows.json) use fresh disposable profiles and
alternating 4.1 and 4.2 process order on the same host. Each startup
sample measures from source through the dashboard. Cold uses an empty
bytecode cache. Warm reuses bytecode. OS caches were uncontrolled.
Working set covers the Python host and excludes separate render processes.
Neither version loaded any Cortex modules during ordinary startup.
All 17 workflow digests agreed with the original [pre-change traces](before-search.json).

| Median operation | 4.1 | 4.2 | Median paired reduction (%) | 95% interval (%) |
| --- | ---: | ---: | ---: | ---: |
| Cold dashboard | 4,200.34 | 3,614.03 | +15.31 | -4.70 to +25.01 |
| Cold process including exit | 7,623.49 | 6,305.18 | +10.52 | -2.97 to +27.41 |
| Cold peak host memory, MiB | 273.96 | 273.31 | +0.08 | -0.28 to +0.80 |
| Warm dashboard | 2,241.11 | 2,160.67 | +1.24 | -3.34 to +12.53 |
| Warm process including exit | 4,313.76 | 4,319.70 | +0.89 | -6.05 to +7.87 |
| Warm peak host memory, MiB | 266.96 | 267.03 | -0.08 | -0.33 to +0.20 |
| Index 5,000 records, FTS5 | 398.72 | 319.72 | +14.59 | -20.34 to +37.10 |
| Refresh 5,000, FTS5 | 144.44 | 128.32 | +3.13 | -17.45 to +28.01 |
| 17 FTS5 queries | 2,439.21 | 650.82 | +75.21 | +71.05 to +80.40 |
| Index 5,000 records, LIKE | 118.92 | 125.13 | -14.26 | -33.58 to +24.65 |
| Refresh 5,000, LIKE | 132.39 | 151.68 | -3.36 | -31.35 to +5.07 |
| 17 LIKE queries | 6,924.16 | 2,805.67 | +58.31 | +57.29 to +62.11 |
| Compare versions | 11.45 | 11.25 | +21.41 | -29.76 to +46.49 |
| Align panes | 1.91 | 1.50 | +4.47 | -19.07 to +60.97 |
| 17 passage searches | 14.45 | 10.97 | +5.42 | -4.56 to +54.14 |
| Build summary prompt | 20.22 | 17.50 | +18.34 | -6.96 to +61.02 |
| Build Q&A prompt | 24.00 | 23.29 | +10.55 | -22.13 to +28.67 |
| 17 Saved Pages searches | 341.98 | 359.77 | +2.60 | -63.30 to +17.98 |
| Write and check 250 copies | 250.34 | 278.02 | -6.59 | -62.69 to +15.99 |
| Read 250 copies | 142.15 | 178.61 | -13.51 | -52.62 to +9.47 |
| Restore 250 copies | 110.26 | 121.67 | -6.50 | -32.85 to +29.19 |
| Undo restore | 39.35 | 39.19 | -0.43 | -16.71 to +35.95 |

Times are in milliseconds unless marked MiB. Positive percentages mean a
decrease. Intervals resample matched pairs 10,000 times with seed 42022.
There are six cold pairs, ten warm pairs and six workflow pairs. Differences
on these fixtures can include local scheduling variation. The two 17-query
batches took less time in every pair. The intervals for dashboard readiness,
peak host memory and all other controls included zero. A previous
[measurement during development](workflows.json) found a 3.35% increase
in warm process time including shutdown, with a 95% interval of +0.18%
to +8.30%. That increase did not persist in the final run. There is no
clear gain in startup time or whole-process memory.

LIKE index creation, unchanged refresh and several backup operations
had slower paired medians. The [storage follow-up](RESULTS.md#storage-follow-up)
checks these operations independently. Uncertainty remains around small
slowdowns.
See [the full search study](RESULTS.md#library-search) for separate broad,
selective, absent and multilingual queries, memory and possible slowdowns.

## Earlier attempts

The original suite passed at the reference. An initial signature command
used a 4.0 argument for the 3.9 comparison. The corrected run checked 615
signatures with no incompatibility. [Development results](attempts.json)
retain the earlier counts and incomplete runs.

- The first spacing pilot collapsed single newlines. The corrected fixture
  uses paragraph breaks. Both results remain in [the study](RESULTS.md).
  During development, small-window checks caught clipping in transfer,
  comparison and close controls. Tests also caught stale identifiers,
  missing fixtures and address-dependent callback comparisons.
- During concurrent building and testing, existing browser checks timed
  out while loading a snapshot and waiting for board highlights. Two
  runs stopped during a host session interruption. The 827-test portable
  build timed out with a temporary extraction warning. Its remaining 13
  files were Qt libraries and the WebEngine executable. The portable exit
  path now explicitly releases its Qt application after the last window.
- A new organizer exercise attempted to scroll immediately after Find
  reported a result. A trace showed both panes still at zero before the
  organizer opened. The exercise now waits for both panes to paint, checks
  the source and partner within two pixels of 325 and retains the Find
  count. Twelve focused repetitions passed before the final matrix. The
  only changes between the two application test snapshots were this new
  test and its source inventory. The original tests and timeouts stayed intact.
- An early guide check missed a selected border. A later Qt 6.8 run
  measured a two-pixel difference between a requested window width and
  its CSS viewport. The guide checks now compensate for that offset and
  wait for each exact CSS width. Qt printed shared-image warnings on
  some resizes. The checks include layout, displayed counts and keyboard
  behavior. They do not certify rendering on every GPU or display scale.
- The extra exit probe initially expected a repeated passage to hide
  an earlier exact match. The corrected check verifies both the earlier
  match and the later ambiguity. The test page also triggered a default
  icon request. The guard blocked it in two runs. Embedding the fixture
  icon kept the same guard in place with zero blocked requests.
- The final four-environment run completed **252 of 252 checks** on
  the first pass. Each run collected all 839 unit tests with no skips.
  All 85 original test files and the new test files match the tested
  snapshots. The separate follow-up checks of the new guides and
  transfer examples are outside this total.

## Run the checks

Use a trusted source tree with the dependencies in the [installation
instructions](../../README.md#install). The two report checks use only
the standard library. They verify consistency of local evidence, without
running the two executables. The optional `--artifacts` argument checks
their size and content as well.

```powershell
python -I -S -B packaging/verify_preview.py
python -I -S -B packaging/check_preview_controls.py
python -I -S -B packaging/verify_preview.py --artifacts .\release
python -B -m unittest discover -s tests
python -B tests/live_trails_smoke.py
python -B tests/live_tab_organizer.py
python -B tests/live_temporary_session.py
python -I -B examples/check_trail_guide.py
python -I -S -B examples/transfer_guide.py --check
python -I -B examples/check_transfer_guide.py
python -I -S -B examples/check_transfer_plans.py --verify
python -I -B examples/check_transfer_files.py --verify
python -B tests/upgrade_trails_smoke.py ../Octo-4.1-reference
python -I -S -B packaging/verify_locks.py
python -I -B packaging/verify_sessions.py --output build/session-check
```

Adjust the executable directory for your machine. The transfer check
runs code from both source trees. Use a trusted 4.1 checkout. The last
two commands require Windows. Use a new output directory for each session
check. The isolated logs and synthetic test folders remain there for review.

For the studies, use the [reproduction commands](RESULTS.md#reproduce-locally).
For historical checks, follow the [Cortex guide](../cortex/README.md).
Build only in a separate copy with a fresh build and release directory as
described in the [Windows build guide](../../README.md#building-the-windows-release).
