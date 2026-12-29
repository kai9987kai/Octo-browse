# Reproduce the OctoBrowse 4.1 checks

Use a new trusted source directory and disposable profiles. The commands
below are PowerShell examples run at the source root. Use different, fresh
output directories on subsequent runs. Keep assertions enabled. A source
ZIP has no compiled adapter, private profile, raw public corpus or Git
history. Unpack the archive and keep its directory structure intact.

For commands that write measurements, create the output directory once
at the root of the source extraction. Use new filenames for repeated
runs. The offline verification commands below can also run read-only.

```powershell
python -B -S -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
```

## Read and verify offline

With Python 3.10 or later, the following checks need no desktop dependency,
compiler, training package, network or API key. They validate the original
receipts, recompute synthetic fixture identities and exercise the lesson.

```powershell
python -I -S -B examples/cortex_lab.py --check
python -B -m research.cortex.lock
python -B -S -m research.cortex.check_payload
python -S -B -m research.cortex.serving --check
python -S -B -m research.cortex.serving_checks --full
python -S -B -m research.cortex.check_reprints
python -S -B -m research.cortex.reprints --verify docs/cortex/validation
python -S -B -m research.cortex.check_two
python -S -B -m research.cortex.two_questions --verify docs/cortex/validation
python -B -m research.cortex.fixtures
python -B -m research.cortex.reproduce
python -B -m research.cortex.report --check
python -B -m research.cortex.brief --check
python -B -m research.cortex.audit
python -B -m research.cortex.check_audit
```

Expected input lock
`34d1edfaff74b46a306c993c8c68d61488ec15488cb69ea4b2202f8f8c8817f3`.
The first [protocol](PROTOCOL.md) digest was recorded before evaluation.
[The second lock](../../research/cortex/lock.json) fixes code and assets.
Do not reseal it to get past a mismatch. Reproduction verifies receipt
hashes and reconciles panel counts. The [table generator](../../research/cortex/report.py)
also accepts `--output build/my-tables.md` for a fresh Markdown copy.
Reading the archived results is distinct from running the experiment again.

The [interactive HTML brief](REPORT.html) is generated from the same
receipts. The generator checks each change in family means and the
improved, tied and declined counts before drawing the bars. Use
`python -B -m research.cortex.brief --output my-report.html` to write
a new copy. The controls need no JavaScript. Use Tab and arrow keys
to move between groups and choices. The expanded score tables show
abbreviated source identifiers that match the full IDs in the JSON.
The [inspection charts](REPORT.html#inspect) use the two follow-up
studies. Select single copies, reprints or removal of the second
article. The report generator verifies the archived numeric decisions
and scores before using them.

`audit` reconciles the protected 4.0 inventory, actual test files,
workflow names and commands, profile transitions, four timing batches,
the helper wheel record, teardown results and Windows payload checks.
It enumerates the application sources and assets independently and checks
their hashes against the Windows manifest. It accepts platform line-ending
changes in text files. The source ZIP verifier requires exact bytes.
The audit recomputes startup medians, paired differences and full-library
timing medians from individual observations.
It also compares the recovery runs, scaled lessons and
[file integrity counts](validation/policy-integrity.json) with the
corresponding test scripts and expected configurations.
`check_audit` tests 40 deliberate changes to copies of records in memory.
Each change must fail at its intended check. It verifies the unchanged
files before and after the experiment.
Run `python -B -m research.cortex.audit --artifacts release`
to also hash both local Windows executables without launching them. This
checks consistency with the recorded build. It does not identify a publisher
or replace a fresh run of the desktop checks.

## Desktop regression checks

Start with [the original install steps](../../README.md#install). These
commands use the desktop environment. On Linux, install Qt's native runtime
libraries and use the offscreen configuration from [CI](../../.github/workflows/quality.yml).
Never pass a live user directory as a legacy source tree. These tests
import and execute Python from the reference directories.

```powershell
python -m pip check
python -m unittest discover -s tests -v
python -I -B packaging/verify_frozen.py --cortex-inputs
python -B -m research.cortex.check_brief --output build/report-test
python main.py --cortex-smoke
python -m research.cortex.qa --output build/qa-cortex
python -m research.cortex.capacity build/capacity.json
python -B -m research.cortex.cycles
python -B -m research.cortex.qt_retention
```

`--cortex-smoke` walks through the offline lesson, grouped reprints, a
two-question review, a comparison of rankings, both original citations
and an undo. It checks
that an insufficient-evidence warning survives separate inspection
and that turning the Lab off discards the query, plan and alternatives.

The session probe runs 24 pairs of lessons in one synthetic Qt window. The first
uses a vote, an annotation, a manual comparison, a comparison of ranks
and a reversible preview.
It alternates between closing, disabling and cancelling a burst of searches.
After draining workers and deferred Qt deletion it checks the profile
directory, note and filter controls, undo state and fourteen Python object
types. The other lesson exercises separate questions and grouped
alternatives, closing during work and switching to a private tab.
The shorter retention probe also checks seven test markers in text
controls and inventories Qt types after each session.
These are lifetime checks. They cannot establish that the OS or a
native allocator has wiped memory.

For the [rank comparison and shared passage scan](REVIEW.md#reproduce),
run `research.cortex.review_checks` in a source tree with the optional
adapter and in a separate clean tree without it. Replay the same public
cases in both. Time the additional work with `research.cortex.review_cost`.

`qa` runs the standard-library lesson, lock and report checks, input
verification, the app's own probe, live sources, layout and keyboard
lesson, shared board and Lab watcher, two-window lifecycle and private
restart checks. It records commands by case name, exit codes, environment,
elapsed times and log hashes in `results.json`, with screenshots of
fictional pages and local logs beside it. The capacity check uses
a fresh 250-copy SQLite library, a test window, the real native chooser
and worker, and no web surface.

Use the 4.0 preview source ZIP with SHA-256
`d8f3920ff778cc9b1862169579171618666f43f97c484cfb5e8afbb3ac9dcfb6`.
For Windows, supply trusted unpacked 3.7, 3.8 and 3.9 source trees as well
to rerun the complete earlier matrix. Example paths below represent those
four trees. The archive does not include them.

```powershell
python -m research.cortex.regression ..\v40
python -I -B tests/upgrade_cortex_smoke.py ..\v40 --ui
python -m research.cortex.qa --legacy40 ..\v40 --legacy-matrix ..\v37 ..\v38 ..\v39 --output build/full-qa
python -m research.cortex.compatibility ..\v40 --cold 6 --warm 16 --workflows 6 --output build/compatibility.json
```

Repeat inside each target environment listed in [the ledger](LEDGER.md).
Add `--native` to `qa` to require the pinned PICO backend. On the 150%
Windows test desktop, `--scale 0.666667` gave the 100% reference layout.
Omitting that option uses the desktop scale. Offscreen runs use software
Qt Quick and disable the GPU. Tests redirect browser data to synthetic
directories. Smoke programs should run sequentially. For timings, close
unrelated heavy workloads. Cold and warm mean fresh versus primed Python
bytecode caches and fresh processes, with no deliberate OS cache flush.
The startup measurement ends at a ready trusted dashboard, with whole
process time and working set reported separately.

For the standalone HTML viewport test on a 150% Windows display,
`$env:QT_SCALE_FACTOR = '0.6666666666666666'` gives an exact 1.0
device pixel ratio. A rounded multiplier can change CSS width by one
pixel. Clear the override with `Remove-Item Env:QT_SCALE_FACTOR`
when finished if it was previously unset.

The [additional layout runs](validation/review-layout.json) exercised
`python -B tests/live_cortex_lesson.py` with `OCTO_CORTEX_SHOTS` pointing
to a new folder per run. On a 150% Windows desktop the multipliers for
125%, 150% and 200% were `0.8333333333333334`, the system default and
`1.3333333333333333`. The Windows offscreen plugin can lack a font
catalog. If controls render as boxes, check a native Windows run
before drawing conclusions about text fit. The extra offscreen runs
registered the system's Segoe UI with `QFontDatabase.addApplicationFont`
inside the disposable process and called `app.setFont(QFont("Segoe UI", 9))`
before the same lesson. No installed font or browser preference changed.

The coverage gate uses `coverage[toml]`. Run the same unmodified tests
while capturing statements. Each original workflow has the same assertions
and timeout with or without instrumentation. For combined coverage, run
the relevant desktop script under `python -m coverage run --append`.
Older-checkout migration subprocesses are outside coverage.

```powershell
python -m coverage run -m unittest discover -s tests -v
python -m coverage report --include="octobrowse/*" --fail-under=90
python -m coverage report --include="octobrowse_ui/*" --fail-under=80
ruff check .
python -m mypy
```

### Optional isolated renderer recovery

On Windows, run this separately in a disposable desktop **test** environment
with the ordinary desktop requirements and `psutil==7.2.2`. It starts a new
temporary profile, verifies that a specific renderer is a direct child of
that process, then stops **only that test renderer**. It accepts no profile
or process identifier. The browser's existing repeated-failure guard keeps
it from requesting the synthetic origin. The check requires a fresh capture
at the same address before new results can appear.

Repeat with `--review` to keep a comparison of live rankings, a
confirmed two-question plan and one completed inspection on screen
or in the Lab during the loss. The [recovery runs](validation/review-recovery.json)
cover both scenarios on each of the four Windows configurations,
offscreen and on the desktop. Use a new process for each command.

```powershell
python -B -m research.cortex.renderer_loss --output build/renderer-check.json
python -B -m research.cortex.renderer_loss --review --output build/renderer-review.json
```

## Refit without accessing the public panels

Desktop dependencies are sufficient to use the product. To repeat the
offline research use a separate x64 Python 3.12.10 tools environment and
the [pinned requirements](../../research/cortex/requirements.txt). Dependency
installation is an explicit preparation step. With downloaded packages
available, use an offline wheelhouse instead. Only the Windows x64 compiler
is pinned. NumPy is needed for fitting and study scoring, psutil for memory
measurement, and ziglang for this native build.

```powershell
py -3.12 -m venv build\research-env
$tools = '.\build\research-env\Scripts\python.exe'
& $tools -m pip install -r research\cortex\requirements.txt
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
& $tools -m research.cortex.train build/fit-a
& $tools -m research.cortex.train build/fit-b
& $tools -m research.cortex.refit build/fit-a build/fit-b --output build/refit.json
& $tools -m research.cortex.selector
& $tools -m research.cortex.schedules
& $tools -m research.cortex.study --smoke
```

The original 280 fictional families stay separate by source. Training
uses 128 families, development 24, test 64 and confirmation 64. The
[fixture manifest](../../research/cortex/fixtures.json) includes counts,
IDs, license and hashes. `train` exports float parameters, packed PICO,
development statistics and golden vectors. `refit` compares all four against
the shipped files byte for byte. `selector` and `schedules` fit their own
training or calibration streams and check the frozen outputs. No command
updates an installed model. New hardware or libraries can change numerical
results. Record the environment and any discrepancies before interpreting
a new run.

## Native adapter and timing

For the post-study desktop implementation, use [the paired worker
protocol](WORKER.md#reproduce). The following commands measure the
frozen reference used for the original study.

In a clean source tree without a compiled adapter, first measure the
deterministic fallback. Native compilation validates the MIT upstream
files, compiler version, model and resulting binary against the existing
pins. It refuses to install a mismatched build. The optional `--check`
recompiles without installing. Do not lower the guard if it fails.

```powershell
& $tools -m research.cortex.resources build/fallback.json --samples 40
& $tools native/cortex/build.py
& $tools native/cortex/build.py --check
python -B -S -m research.cortex.check_payload --native
& $tools -m research.cortex.resources build/native.json --samples 40
& $tools -m research.cortex.runtime_pairs build/runtime-pairs.json
& $tools -m research.cortex.check_selector build/advisor.json --require-native
python -m research.cortex.qa --native --output build/native-qa
python -B -m research.cortex.dock_memory --output build/dock-memory.json
```

Both resource runs use identical post-extraction data. The first two
cycles warm caches. Timing order rotates. The check reports lexical,
feature, graph, native and complete worker costs with sample arrays.
The additional `runtime_pairs` check starts eight isolated interpreters
over four pairs. One temporary source copy gets the verified adapter.
The second uses the same code and model without a DLL. Run order alternates
between pairs. The report includes every sample and recomputes the observed
95th percentiles in the receipt audit. Avoid running builds at the same time.

`dock_memory` is a Windows desktop measurement. Run from the desktop
environment with the native adapter present. It alternates four pairs
of fresh dashboard and active processes, each with eight observation
periods. Each active period opens the Lab, ranks the lesson, previews a
local copy and closes the Lab. It records the host working set and
checks that an idle browser never imports either Cortex package. The
working set excludes separate WebEngine renderers and includes reuse
of memory by the interpreter, UI, native libraries and allocator.

[Capacity](../../research/cortex/capacity.py) also covers selection and
dispatch through desktop controls. It uses a different workload and
cannot substitute for the preregistered 64-passage benchmark.

The [first opening study](ARRIVAL.md) tested deferring five panels.
Run `python -B -S -m research.cortex.check_arrival` to recompute the
decision from all eight pairs without starting Qt. The prototype missed
the activation bound. It is preserved only as a reviewable diff.

## Re-run the held-out study

Explicitly obtain the two unmodified [publisher files and license](SOURCES.md#data)
for SQuAD 1.1. Store only `train-v1.1.json` and `dev-v1.1.json` in a local
folder such as `build\public`. The study has no downloader. It requires
the exact file hashes in the protocol, checks them before parsing,
and never uses either file for fitting. Title hashes determine eligibility
and article ordering. Question ID hashes determine the eight questions
per family. Each article contributes up to 64 paragraphs. Retain all
rejections and clipped labels. No local browsing data is accepted.

The [reprint study](REPRINTS.md#reproduce) uses the same files and
256 other titles. Its protocol, inputs, traces and paired analysis
are separate. Verify the recorded judgments without the corpus using
`python -B -S -m research.cortex.reprints --verify docs/cortex/validation`.
The [two-question study](TWO_QUESTIONS.md#reproduce) uses the remaining
120 titles. It includes a control with B's article absent. Use fresh
output paths for every run.

```powershell
& $tools -m research.cortex.panels build/public
& $tools -m research.cortex.study --public build/public --output build/study-a --require-native
& $tools -m research.cortex.study --public build/public --output build/study-b --require-native
& $tools -m research.cortex.reproduce --replay build/study-a
& $tools -m research.cortex.reproduce --first build/study-a --replay build/study-b --save build/replay.json
```

On a machine without the pinned backend, omit `--require-native` to use
the packed research oracle. Compare the two fresh runs with each other.
Strict equality to the archived native runs requires the matching runtime
and platform fields. The desktop uses deterministic fallback on that
machine. `reproduce` verifies each internal digest before excluding only
durations and update timing from the comparison. `all_effect_gates: false`
is the recorded research outcome, not a verification exception.

## Build an unsigned Windows candidate

Use an isolated, reviewed Git checkout and a build interpreter with
desktop dependencies, PyInstaller and Inno Setup available. The original
[packaging guidance](../../README.md#building-the-windows-release) applies.
Keep adequate free space on the build and temporary drives, including
onefile extraction. The reference build used PyInstaller 6.22.3.
Compile the optional adapter first if desired. Build verification checks
the actual embedded code, assets, resource paths, Python archives and
Cortex pins before executing offline tests.

```powershell
$python = (Resolve-Path '.\.venv\Scripts\python.exe').Path
powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_release.ps1 -Python $python -SkipDependencyInstall -VersionedReports
python -I -B packaging/build_source.py --preview --manifest release/OctoBrowse-4.1-build-manifest.json
python -I -B packaging/build_source.py --preview --verify --manifest release/OctoBrowse-4.1-build-manifest.json
```

`--preview` includes reviewed non-ignored Git working files. Omit it
for a clean release commit. The source builder excludes generated
directories and rejects unapproved files. It checks every archived
application input against the Windows manifest. The source includes
native source and its notices. The binary is a separate build product.

For the optional Windows payload comparison, use the same locally obtained
Inno Unpacker 2.67.11 archive as the [4.0 audit](../validation/installer-4.0.json).
Its required SHA-256 is
`851772538a041229102ad9964542d49dc00c74002e3091a70469c079ae368f52`.
The helper reads the pinned tool from the supplied ZIP, verifies Setup's
digest, tests the archive, extracts only application files and checks
every path and hash against staging. It then probes the extracted,
one-folder and one-file applications with all four smoke flags in
temporary profiles. Use only trusted builds. Never run this on an
untrusted installer or Python tree.

```powershell
python -I -B packaging/verify_installer.py --unpacker ..\innounp-2.zip --output build/installer-audit
python -I -B packaging/verify_fallback.py --installer-report build/installer-audit/installer.json --output build/fallback-audit
```

The second check needs room for one more temporary copy of the staged
application. It verifies the full payload digest before copying any files.
It tests legacy startup, workflow and demo without the optional model or
DLL. It adds the model, tests fallback, then adds the verified DLL and
tests native mode. Two negative controls deliberately expect exit code
1 from the Lab self-test, once without a model and once with native
inference required but no DLL. They are recorded separately from passes.

No installer action is performed. Registration, in-place replacement,
real shortcuts and uninstall still need a disposable Windows installation
test. Nothing here pushes a branch, creates tags or publishes a release.

### Portable programs in international folders

[Portable path checks](validation/portable-paths.json) ran x64 copies
under `Portable (Été 42) • 港 Δ` with `临时 (Temp)` as the temporary
folder. The first launch used the startup check. The second exercised
the workflow probe. The last legacy launch tested the Boards lesson.
The 4.1 executable also ran the Cortex lesson with the native adapter
required. Every call used a fresh profile. The three legacy logs
matched across versions. No temporary file, smoke profile or saved
preference file remained under the test folders after exit. Windows
left Direct3D cache files under the redirected local data folder.
The probe covers only the directories it creates.
The timing fields include other work on the same computer and are
unsuitable for comparing startup speeds. The probes invoke the EXEs
directly. They do not test shortcuts or Windows registration.

To repeat the 4.1 probe, use the trusted local versioned Windows build
and run from the source root. The helper first verifies the build
manifest. To compare the exact 4.0 preview, supply your own trusted
copy with SHA-256
`253c3a0754f08441ec557039bf72eefcf9c4af2d09e57375080aa3a1fed0e9a8`.
The second command is optional. Change the path to match your copy.
Choose fresh output directories below `build`.

```powershell
python -I -B packaging/verify_paths.py --output build/paths-41
python -I -B packaging/verify_paths.py --reference ..\OctoBrowse-4.0.exe --output build/paths-40
```

The helper removes only its verified scratch EXE. It keeps a JSON
record, logs and local cache directories for inspection. The recorded
trial used the Windows platform plugin with `QT_SCALE_FACTOR=0.666667`
to compensate for a desktop at 150%. Use your normal scale on a
different display.

### Remaining Windows installation checks

Use a disposable Windows user and a VM snapshot with no personal profiles.
The existing setup identity is shared between versions. Setup can close
running copies and replaces `_internal` under the application directory.
A different installation folder alone does not isolate the registry.

1. From a clean snapshot, verify the setup digest. Install per user with
   the desktop icon option left clear. Check the Start menu entries, the
   absence of that desktop icon and the installed file version.
2. Start the installed program with `--cortex-demo`. Check the two counts,
   a preview and Undo, then close the program. Open a regular synthetic
   profile and verify that the Lab and saved preferences start off.
3. Restore the snapshot before testing upgrade. Install 4.0, create two
   fictional saved versions, a board, a note, a split and a workspace.
   Export backups, close the browser and copy the closed profile.
4. Install 4.1 with the desktop icon requested. Check versions, shortcuts,
   the split, the saved text and the note anchor. Compare the plain
   `.octopages` archive bytes. For protected backups compare the records
   after restoring them into another disposable profile.
5. Close the browser. Exercise uninstall and inspect the Start menu,
   desktop, per-user program registration and test profile separately.
   Record exactly what remains. Restore the VM snapshot.

These steps are a checklist only. The installed application and its
uninstaller have not been exercised by the payload checks.
