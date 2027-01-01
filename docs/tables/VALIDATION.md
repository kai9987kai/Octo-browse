# OctoBrowse 4.6 release checks

These checks cover the Windows x64 build of OctoBrowse 4.6. The reference is [4.5 at 4c20eb2](https://github.com/kai9987kai/Octo-browse/tree/4c20eb2a3cd824f62c331165476f3602b427f661). Its [published source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5-source.zip) has SHA-256 `4d71f457e15b2fe52d40468e7f42b6c6c25255fb2c91a60d0b3d556b06dc7e72`. These runs used Windows 11 on ARM64 with x64 Python and Qt. All profile exercises used disposable data.

[Try the lesson](README.md#try-harbor-post) · [Use your files](REPORTS.md) · [Measurement limits](MEASUREMENTS.md) · [Upgrade and recovery](README.md#boundaries-and-recovery)

## What changed

The two existing application inputs that changed are `main.py` and `octobrowse/version.py`. [The source record](source-4.6.json) identifies their changes and the 22 new modules. The checker reconstructs the 4.5 application inputs and checks the older test files against successive published records. All 166 prior test files and 1,164 prior cases are retained. Ten new test and workflow files add 91 unit cases. The compatibility audit compared 1,706 signatures and 1,836 public declarations across the previous modules.

| Inventory | 4.5 | 4.6 | Previous items missing |
| --- | ---: | ---: | ---: |
| Features listed by the application | 106 | 107 | 0 |
| Menu entries | 104 | 106 | 0 |
| Palette commands | 95 | 97 | 0 |
| Shortcuts | 39 | 39 | 0 |

The browser adds **Table Lens** and **Compare Pane Tables**. Existing shortcuts keep their bindings. The history and share calculators and the [Table Reports](REPORTS.md) window use the same table and unit rules as the browser. Table Reports is also available as a separate local Windows executable. No new storage schema or external service is required.

## Reading the results

Each environment retains the original 176 commands and adds 24. A command can cover many assertions. The 1,255-test unit run is one of those commands. Counts of commands, unit cases, repeated trials and synthetic examples should be read separately.

The first 4.5 attempt stopped after ten commands, eight of them unsuccessful. Three logs reported a memory error. In a fresh isolated 4.5 run, 175 of 176 passed on the first attempt. The Windows Page Map benchmark stopped on an unmoved destination. A separate run of the same command completed all 144 positions.

The [4.6 matrix](validation.json) contains 800 commands. **793 passed on the first attempt**. All seven failures passed on the same command and frozen inputs in a fresh test home. The unit failure was followed by a complete 1,255-case run and both coverage commands. All four environments finished with 97% line coverage in `octobrowse` and 92% in `octobrowse_ui`. The 24 additional commands per environment passed on their first attempts.

| x64 Python | Runtime Qt | Passed on first attempt | Passed on retry | Final unit cases passed |
| --- | --- | ---: | ---: | ---: |
| 3.10.22 | 6.12.1 | 199 / 200 | 1 | 1,255 |
| 3.12.10 | 6.12.1 | 199 / 200 | 1 | 1,255 |
| 3.13.14 | 6.8.2 | 196 / 200 | 4 | 1,255 |
| 3.13.14 | 6.12.1 | 199 / 200 | 1 | 1,255 |

The [output comparison](comparison.json) pairs all 176 inherited commands with each of the four archived 4.5 runs and one fresh 4.5 run. These 880 comparisons reuse the Python 3.12 preview results twice. Of the 880, 484 pairs matched byte for byte, 192 differed in process identifiers or timestamps and 63 in graphics messages. The comparisons also account for 70 inventory reports, 20 extended upgrades, five changes to transfer labels and digests, 15 timing reports, five expanded unit lists and ten coverage reports.

The remaining 16 pairs had an additional `Windows fatal exception: code 0x8001010d` trace on the Qt 6.8.2 preview run. Their completed processes returned zero. The rest of each log matched 4.5. A zero exit alone does not resolve the diagnostic. See the [paired Windows check](DIAGNOSTICS.md).

The drive-space guard paused the Qt 6.8.2 run after commands 116 and 175. It paused Python 3.13 with Qt 6.12.1 after command 117. Each pause occurred between jobs at the same 490,000,000-byte threshold. The continuation checked the source snapshot, completed commands, argument order and saved outputs before resuming. The checkpoint digests include failed attempts.

## First failures and controls

A later pass establishes that a command can succeed on the same inputs. It does not explain a transient failure. The extra comparisons use the same methods in the two versions wherever possible. Timing, system load and browser scheduling can still vary.

- **Link Basket** on Python 3.12 timed out waiting for two background navigations. The additional test checks for no visits during review, export, workspace save and stale confirmation, followed by exactly two confirmed loopback loads.
- **Revision Map** on Qt 6.8 returned from the background job before a detail page was ready. The diagnostic makes the first batch yield at its five-millisecond boundary. Both versions reached a state with the worker finished, filtering pending and the detail page absent. Both later displayed 83 rows and a working detail page. This reproduces a possible timing window.
- **Tab search, split search and Reader View** on Qt 6.8 missed an expected result or timed out. Their original commands are included in the paired series.
- **Cortex ranking** on Python 3.10 failed `test_previous_window_callback_cannot_replace_new_dialog`. The test saw no positions after two replies. A scheduled 700 ms capture check can insert another callback. The separate [callback probe](../../examples/check_ranking_callbacks.py) uses the real timer once per configuration and then all six orders of three replies. Its page is simulated.
- **Page Map** on Python 3.13 with Qt 6.12.1 stopped when the destination stayed put at point u6. The [paired plan](LANDINGS.md) preserves that observation and the earlier 4.5 observation at u1. The comparison keeps every position and excludes only elapsed time.

The [follow-up checks](rechecks.json) passed in all eight Link Basket runs and all 24 Reader View, tab-search and split-pane runs. Each of those four commands ran four times on each version. The [callback probe](callbacks.json) passed 28 sequences per version, 56 in total. In each simulated three-reply sequence, only the latest capture could display the positions.

All [eight additional Page Map runs](landings.json) finished on the first attempt. They used four launches of each version and compared 1,152 readings. The eight completed matrix combinations, including the recovered Windows run, contributed another 1,152. All positions, targets, directions and viewport dimensions matched the archived 4.5 results. Each test declined unrelated pages and counted zero external requests. This result covers the tested page geometries. It cannot rule out another missed scroll.

The [32 matched Windows launches](diagnostics.json) returned zero on all 16 commands in both versions. Each entire log matched the corresponding archived 4.5 log, including commands where the expected file was empty. No additional fault blocks appeared. The cause of the original traces remains unresolved.

## Profiles and data

The migration fixtures cover 3.7, 3.8 and 3.9 settings and workspaces. The 4.0 exercise includes split layout, settings, board and saved-page round trips, restore undo and a missing source link. Each of 4.1 through 4.5 has a six-stage transfer. It seeds the old version, sends to 4.6, edits in the older version, merges, rolls back and returns to 4.6. It checks version order, notes, boards and explicitly missing references. The checks include the plain and protected archives, prior reports, and the two standalone `.octotable` files. A real installation or personal profile is outside these fixtures.

## Reports and examples

The [practice files](practice.json), [version history](histories.json) and [workshop](workshop.json) have independent checks. All 243 combinations of answers to the five questions were exercised. The workbook has 31 files and 26 checked links across 19 HTML pages. A first screenshot check could run before the page finished painting. The final check waits for the top and bottom of the visible area.

The [first history run](histories-first.json) passed the browser checks. A separate PDF text inspection found missing digits in all three printed fingerprints on the Qt 6.8 offscreen backend. The adjusted font choice preserved the calculations. The [print comparison](printing.json) checks ten keys, 27 readings with source positions, three complete fingerprints and zero null characters in each final PDF. The blank worksheet is checked separately.

The [Share shifts comparison](shifts.json) checked the original and reversed row orders, 8,750 budget cases and 1,250 distances to a tie in each environment. Each of eight two-page PDF exports preserved 18 addresses and both fingerprints. The test examples made no external requests. These finite cases do not model real-world constraints on changing a population.

The [first Table Reports checks](reports.json) passed with both displays in all four environments. Inspecting the screenshots exposed a layout issue. At the default size, the last rate scenario needed scrolling. The [revised checks](fields.json) confirm all four scenarios fit. They cover **Compare fields**, source row inspection, two themes, keyboard navigation, cancellation, closing while busy and refusal to overwrite changed reports. They use real Qt widgets with simulated file selections. Two separate launcher checks exercise a virtual environment and the fallback to Python on the search path.

All 76 commands across the final five groups passed. The total consists of 20 practice commands, 16 each for history, workshop and Share shifts, and eight for Table Reports. The previous 16 history and eight Table Reports runs remain available separately. The field comparison also reproduced the expected readings and physical addresses in all 720 permutations of six columns, with six alternating row orders. In a separate 12-edition exercise, all 66 pairs exposed an additional comment in the local inspector data. Both HTML variants excluded that field and the input filenames.

## Windows packages

- The first frozen validation stopped at the portable workflow check after five successful launches. Both binaries were kept. [Repeat validation](distribution.json) of the same pair passed all 22 launches. Of 2,660 staged files, 2,658 match the prior version byte for byte. The application executable grew by 154,662 bytes. All 155 entries of the repacked Python base library match. The two builds had 94 packager warnings each.
- The [Windows build manifest](windows.json) records the two unsigned binaries. [Path checks](paths.json) exercised ten modes with a Unicode path. The [installer check](installer.json) verified all 2,660 extracted files against staging by path and SHA-256. The portable, staged and extracted copies returned zero in 30 launches. No installation, update of a live installation, uninstallation or signature verification by a publisher was performed.
- The [fallback exercise](fallback.json) checked 13 expected outcomes. Two required a nonzero exit, one with the model missing and one requiring a missing native runtime. A prior disk-space stop was retained separately from the completed run.
- Two portable processes in the 30-launch check showed a cleanup warning on exit under load. One left a single Qt library in the temporary unpack folder. The other left 13 runtime files. Both warnings were acknowledged. The [file inventory](cleanup.json) records their sizes and hashes. A successful process return does not prove cleanup. The [serial comparison](PORTABLE.md) was specified after those observations.
- [Launcher tests](launchers.json) used a local argument recorder for eight existing and new demo launchers, including their fallbacks. The [CI controls](ci.json) tested all five failure points and the success path in PowerShell 5.1 and 7. These local checks do not run GitHub Actions.
- The [Table Reports build](companion.json) is an additional unsigned x64 executable of 37,872,130 bytes. The builder compared 100 project modules and four resources with their source and checked that the bundle omitted Qt WebEngine. The Windows and offscreen exercises passed and an unexpected file argument was refused. In [four more launches](standalone.json) from a Unicode directory with only Windows system folders on the search path, the application passed the report exercise and refused a filename, a URL and an extra argument. PyInstaller reported 36 unresolved dependencies naming 28 DLLs. All 28 names were present in the local Windows system directory. This does not establish compatibility with every Windows installation.

All [16 paired portable launches](exit.json) returned zero. Neither version repeated the cleanup warnings during this series. The isolated test homes had no unpack folders, temporary files, other files outside the graphics cache or profile markers at exit. Windows created three graphics cache entries per temporary-session run and five per Page Map run. This check did not scan other system locations.

Each version ran each mode four times. The median time for the full temporary-session check was 14.125 s on 4.5 and 14.617 s on 4.6. For Page Map it was 17.906 s and 20.430 s respectively. These whole-process timings include unpacking, interaction and shutdown. With four observations per mode and version on one machine, the longer medians deserve follow-up. The series cannot determine the cause or frequency of cleanup failures.

## Repeat the checks

Use a trusted copy of the source and the [desktop dependencies](../../README.md#install). The verification tools run locally. The commands below do not download or execute an installer.

```powershell
python -B -m unittest discover -s tests
python -I -B examples/check_ranking_callbacks.py
python -I -B examples/check_table_reports.py
python -I -S -B packaging/verify_tables.py
python -I -S -B packaging/check_table_controls.py
```

The verifier replays finite checks and validates the saved browser and packaging records. It does not relaunch the entire historical matrix. See [the reproduction guide](README.md#reproduce) and the command list in the matrix record for individual checks. Keep private logs, raw test homes, build caches and local page data out of shared archives.

The [negative checks](../../packaging/check_table_controls.py) first accept an intact record, then change one field on a separate in-memory copy. All 245 altered copies were rejected. Examples include a missing test, an altered shortcut, a different cell position, an omitted failure and an incorrect package hash. These are checks of the recorded evidence. They cannot authenticate an unknown publisher.

Use `--artifacts` to compare the browser source, portable EXE, installer and checksums with the recorded build. Add `--reports` to include the separate Table Reports EXE and its checksum. Put the portable EXE, installer, source ZIP, `.zip.sha256`, build manifest and `SHA256SUMS.txt` from the [4.6 release](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.6) in a `Downloads46` directory. For the optional check, include the Table Reports EXE and its `.exe.sha256` there too. Run these commands from the root of a clean extraction of the release source ZIP. The ZIP comparison is byte-for-byte, including line endings. Use the path to the downloads outside the extracted tree.

```powershell
python -I -S -B packaging/verify_tables.py --artifacts ..\Downloads46 --reports ..\Downloads46
.\packaging\verify_downloads.ps1 -Directory ..\Downloads46 -Version 4.6
```

The independent PowerShell command checks the three main browser files. Use a trusted copy of the checksums. Hash agreement alone cannot identify who built a package.
