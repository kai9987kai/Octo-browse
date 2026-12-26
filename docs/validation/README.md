# OctoBrowse 3.8 validation

These are local Windows checks against 3.7 at
`e81e226b8636659fb87cbaa0addd03e154b68e41`. Both runs used x64 Python
on the same Windows 11 ARM64 host. The browser and migration tests used
temporary profiles and synthetic documents.

## Compatibility and runtime

| Check | Local result |
| --- | --- |
| Python 3.12.10, PyQt6 6.12.2, Qt 6.12.1, WebEngine 6.140.1 | 370 unit tests passed |
| Python 3.13.14, PyQt6 6.8.1, Qt and WebEngine 6.8.2, PyQt6-WebEngine 6.8.0 | 370 unit tests passed |
| Unit statement coverage on each runtime | 57% total, 94% for `octobrowse`, 88% for `octobrowse_ui` |
| Unit plus seven local runtime runs on Python 3.12 | 73% total, 94% for `octobrowse_ui` |
| Ruff, source compilation and dependency checks | Passed |
| mypy on the 23 modules in `octobrowse` | Passed |
| Python helper wheel | All 23 modules matched source. Save, reopen, search and HTML export passed from the wheel. |

The [test counts, runtime versions and coverage totals](checks-3.8.json)
include 300 unchanged test methods from 3.7 and 70 new ones. Python 3.10
syntax was checked locally. The Python 3.10 runtime and Linux jobs remain
for hosted CI.

The [upgrade run](upgrade-3.7.json) created the profile with 3.7 code, opened
it in 3.8, toggled the new compact rail and compared the serialized settings.
All 28 pre-existing fields survived. The session kept duplicate URLs, order,
a pin and the active index. A workspace, quote anchor and two recorded visits
survived. The rebuilt search index could find *Straße* with *strasse*.

The same check compared the registered labels in both source trees. All
73 feature entries, 76 menu labels and 59 command labels were present in
3.8, which has 77, 82 and 63 respectively. This inventory tests discovery.
It cannot establish that every interaction still behaves identically.

The [main runtime runs](workflows-3.8.json) cover both entry points, the
embedded workflow probe, the existing live browser suite and the new workspace
suite. Native runs exercised both clean state and a damaged metadata cache.
The damaged file stayed byte-for-byte intact while search used an in-memory
index. The [Qt 6.8 runs](qt-6.8.json) cover the same probe and both live suites
offscreen. The native workspace suite also passed at normal display scaling
on that runtime.

The workspace suite follows an article through review, cancellation, two
versions, a selection note, a changed quotation and an old-version search.
It checks workspace grouping, cancellation, private-tab exclusion, keyboard
bindings, independent Find state and closed-tab restoration. The HTML export
test opens the selected older copy in WebEngine with external requests blocked
and counted. It recorded zero attempts, checked desktop and narrow layouts
and printed a PDF. The [sample](../examples/shorebird-reader.pdf) fits on
one page. The [illustrated guide](../saved-pages.md) uses native screenshots.

## Search measurements

The [benchmark](../../tests/benchmark_search.py) checks result IDs and order
before measuring queries. It creates a temporary database for each collection.
Both releases used Python 3.12.10, SQLite 3.49.1 and FTS5, with 3.7 run first.
The metadata workload contains 500 synthetic notes with 5,761,890 characters.
Times are medians of five calls in milliseconds, except for the single initial
build. Lower is faster.

| Metadata operation | 3.7 | 3.8 |
| --- | ---: | ---: |
| Initial build, one observation | 176.791 | 154.865 |
| Unchanged refresh | 364.989 | 55.623 |
| Common body prefix `river` | 639.824 | 39.524 |
| Title prefixes `field re` | 661.484 | 44.122 |
| One result `canary399` | 2.031 | 0.273 |
| No result `absent` | 0.073 | 0.157 |

Five unchanged refreshes recorded 23,182 SQLite changes in 3.7 and zero
in 3.8. The count includes index maintenance. The no-result metadata query
took 0.084 ms longer. [3.7 timings](search-3.7.json) and
[3.8 timings](search-3.8.json) include all samples.

The saved-text workload compares 3.8 with and without FTS5. The English
collection has 100 copies totalling 11,600,900 characters. The mixed-script
collection has 20 copies totalling 2,136,180 characters and includes *Straße*,
accented letters, Japanese text and emoji. Each `sand` query must include
the final word *sandpiper* in every excerpt.

| Saved-text query | FTS5, ms | Fallback, ms |
| --- | ---: | ---: |
| English opening, `shorebirds water` | 30.851 | 23.400 |
| English final word, `sand` | 45.491 | 41.539 |
| English no result | 0.227 | 52.505 |
| Mixed opening, `strasse cafe` | 10.321 | 8.058 |
| Mixed final word, `sand` | 173.632 | 171.239 |
| Mixed no result | 0.228 | 105.902 |

FTS5 avoided scanning bodies for absent terms. A scan was often faster
when every document matched and the reader had to create an excerpt for each
one. Late matches in long mixed-script pages remain more expensive. Repeated
phrases, a single host, process load and SQLite caching limit generalization.
These calls measure database operations. UI delays, network load time and
real-world browsing speed are outside this benchmark.

## Reproduce locally

Use a project virtual environment with the dependencies from the
[installation guide](../../README.md). Run from the project root.

```powershell
python -m pip install "coverage>=7.6" ruff mypy
python -m compileall -q main.py alpha.py octobrowse octobrowse_ui tests packaging/verify_frozen.py
python -m pip check
ruff check .
python -m mypy
python -m coverage run -m unittest discover -s tests -v
python -m coverage report
python -m coverage report --include="octobrowse/*" --fail-under=90
python -m coverage report --include="octobrowse_ui/*" --fail-under=80
```

The native probes move their temporary browser away from the desktop. The
live suites write their synthetic screenshots and exports under `build/qa/`.

```powershell
python main.py --smoke-test
python alpha.py --smoke-test
python main.py --workflow-smoke
python tests/live_ui_smoke.py
python tests/live_workflow_smoke.py --damaged-cache
python tests/live_workflow_smoke.py
```

For an offscreen run, use a separate shell and set `QT_QPA_PLATFORM=offscreen`,
`QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu` and `QT_QUICK_BACKEND=software`.
Some offscreen runs logged graphics-context warnings. Native runs also check
the composited dashboard. Early development runs occasionally timed out at
the first local-file navigation. The test now disables automatic favicon
lookup for its synthetic web origins and checks completion explicitly.

To compare with the trusted 3.7 revision in a local Git clone, use a fresh
scratch folder. The upgrade test imports the old code in a separate Python
process. Use only a checkout you trust.

```powershell
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("octobrowse-" + [guid]::NewGuid())
$old = Join-Path $scratch "baseline"
New-Item -ItemType Directory -Path $scratch | Out-Null
git archive --format=zip --output="$scratch/old.zip" e81e226 main.py octobrowse
Expand-Archive -LiteralPath "$scratch/old.zip" -DestinationPath $old
New-Item -ItemType Directory -Path "$old/tests" | Out-Null
Copy-Item -LiteralPath tests/benchmark_search.py -Destination "$old/tests"
python tests/upgrade_smoke.py $old
python "$old/tests/benchmark_search.py" --metadata-only
python tests/benchmark_search.py
```

## Windows packages

The [Windows manifest](windows-3.8.json) records the local artifacts, hashes
and checks. The verifier compared 36 compiled application files and six data
files in each format against the build tree and checked six deferred imports.
It rejected an earlier 3.8 build containing stale modules. The input hashes
describe local file bytes, including line endings. Rebuilding can change the
binary hashes.

PyInstaller reported 45 Windows libraries that its scan could not resolve.
All 45 were present in the host's System32 directory. It also warned about
`tzdata`, `pycparser.lextab` and `pycparser.yacctab`. The exercised application
paths passed on this host. Testing on a clean x64 machine would add evidence
about distribution to other systems.

Run the [release pipeline](../../README.md#building-the-windows-release) on
trusted local source to rebuild and verify. Both the portable executable and
the application folder used by the installer run startup and offline workflow
probes. The installer itself is checked for version and hash only. These
Windows files are unsigned. Hosted CI, installation and removal, public sites,
paid API requests and microphone capture were outside these local checks.
