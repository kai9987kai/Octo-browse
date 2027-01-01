# Table Reports

Use the file picker to follow a value across editions or see whether a different mix of groups could change a comparison. Inspect the source row behind a finding, then compare it with another edition to see what else changed. The tool works on in-memory copies and can save a self-contained HTML report for someone else to read offline.

## Open the tool

**Windows x64.** Download [OctoBrowse-4.6-Table-Reports.exe](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Table-Reports.exe) and its [SHA-256 checksum](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Table-Reports.exe.sha256) into a `TableReports` folder. It runs on its own without installing Python or launching OctoBrowse. Choose **Try example** on either tab. For personal files, use **Add files** inside the window. The program refuses launch arguments other than its explicit test switch. The optional tool is unsigned. Check the [recorded size and SHA-256](companion.json) against a trusted copy before running it.

**From source.** Install the existing [desktop dependencies](../../README.md#install) in a trusted checkout or extracted source tree. On Windows, open [packaging/table_reports.cmd](../../packaging/table_reports.cmd). It uses `.venv` in that tree if available, then falls back to `python` on the search path. From any supported source environment run the following in the project root.

```powershell
python -I -B examples/table_reports.py
```

You can also use the standard-library [history](BETWEEN.md) and [share](SHIFTS.md) commands without Qt. The two forms and the commands use the same calculations and HTML renderers. The portable browser and installer contain the [two-table browser tool](README.md#work-with-your-own-data). You can use **Save A** and **Save B** there and bring the resulting `.octotable` files into either report.

## Find a change that disappeared

1. On **Between editions**, choose **Try example**. The columns move each month. The three keys identify a particular bag at one pier during one shift. The same keys appear in the table order list so you can check the mapping before you proceed.
2. Choose **Review findings**. Type `returned` into the filter. North · Dusk · Blue changed twice. In April the bag weighed 800 g, in May 0.95 kg, and in June 0.8 kg. The first and last weights are equal.
3. Select the May reading. Choose **Inspect rows** or press Enter on that reading. Find the weight in row 10, cell 4. You can inspect the journey time and remark too, even though neither field was part of the comparison. Press Escape to return to the same finding.
4. Search for `review`. Look for a weight reported in hours. The comparison keeps the uncertain case separate from the returns. Missing, repeated and blank readings also need review. Rows with incomplete keys stay unpaired.

![A returned reading with all three source positions](reports.png)

## What else changed?

Select the May reading for North · Dusk · Blue. Choose **Compare fields**. The two columns marked **A** and **B** show the readings in input order. The bag gained 150 g. Its journey also took five minutes longer. **Changes and checks only** brings those two changes together. Select either finding to read both original values and their physical cell addresses below the table.

Use the pair selector to switch to April and June. The weight returned to its original value. June has no matching Journey or Remark column. The display marks those April fields **Check A** and leaves the B side unpaired. Press Escape to return to the same reading and filter.

![The April and May fields for the blue bag, including the journey time](fields.png)

The picker lists every pair of editions in which the selected key identifies exactly one row, including nonconsecutive editions. The largest history offers 66 pairs. A blank, missing or repeated key cannot select an arbitrary occurrence. To inspect one of several occurrences, use **Inspect rows**.

**Matched by** distinguishes the keys and measures you chose from extra fields with exactly one matching heading path on both sides. An explicit mapping takes priority over the names. The remaining fields have no positional fallback. Unit conversions use the same rules as the two-table browser view. These extra fields stay in the inspector, including when you save a detailed report.

## Try a different mix

Switch to **Share shifts**. Choose **Try example** and **Review findings**. At the middle blend, the rates are 73% and 76%. Select **Nearest tie**. In the lower table, Town loses six points of share and Ridge gains six. The Island share stays at 40%. Both rates now read 73.6%.

Choose **Back to fields**. Change **Maximum move** to 5.99%, then 6%, then 6.01%, reviewing after each change. With the first limit, B keeps the lead and the closest tie is marked outside the limit. At 6%, a tie just becomes possible. At 6.01%, either side can lead. Very small gaps can round to the same displayed number. The decision uses exact fractions. See [the assumptions and limits](SHIFTS.md#method-and-limits).

Search for `Ridge`, select a scenario and inspect the group. The two input rows have different orders and column positions. **Inspect rows** shows the fields from both sides together with their original addresses. **Compare fields** shows the observed count and total for the selected group side by side. They describe the original inputs even when the chosen scenario changes the shares.

## Use your files

1. Start on an empty tab. **Clear** discards the inputs and choices on that tab only. Choose **Use header row** as appropriate for the next CSV or TSV import. The choice has no effect on `.octotable` snapshots. You can add files in several batches.
2. Choose **Add files**. Use public, local UTF-8 files. Check their visible order. **Move up** and **Move down** move a table and its column choices together. For a history, the order should be chronological. For a rate comparison, the gap is B minus A.
3. Select a table in the top grid. Choose **Key 1**, then Key 2 and Key 3 only if necessary. Use keys in order and the same number of keys for every table. Choose a separate value field or two separate fields for the count and the total. For rates, use one row per disjoint group with no subtotals.
4. **Fill by heading** fills empty slots from the selected table when a heading is unique on both sides. A manual choice takes precedence. If two columns share a heading, use their numbered positions and check the input grid. Confirm that the fields mean the same thing.
5. Choose **Review findings**. Search by key or finding in a history, by scenario or group in a rate comparison. Use the arrow keys to select a row. Tab moves out of a grid without stepping through every cell. A missing source row has no inspection button available.

## Save, verify and start over

The following keys apply inside the Table Reports window on Windows. They leave browser shortcuts unchanged.

| Key | Action |
| --- | --- |
| Ctrl+O | Add files while choosing fields |
| Ctrl+Enter | Review findings once enough inputs are present |
| Ctrl+F | Select the findings filter |
| Ctrl+S | Choose a new report filename while reviewing |
| Escape | Close an inspector, cancel a calculation or return from findings to the fields. On the input screen it closes the window. |

**Save new HTML** requires an unused filename. Each saved report includes all findings at the selected level, even if you filtered the view. A history starts with counts only. Share shifts starts with aggregate results. **Include details** adds identifiers, values, source positions and fingerprints. Inspect those contents before sharing. Unused columns visible in the row inspector are excluded from the report, although fingerprints cover the whole normalized input.

**Check file** reads the chosen HTML as bytes and compares it with the selected report. It never runs the file. A summary match covers only what the summary contains. A detailed match helps reproduce a calculation and cannot authenticate its source. No filename or path is automatically added to a report. Cell text itself can contain identifying information.

The tool does not follow changes to an input on disk. To use a newer version, remove the copy and add the file again. **Back to fields** retains the selected inputs and drops the report. The next review starts at the summary level. Closing the window ends both sessions. Files deliberately saved remain on disk. System file dialogs can retain recent locations.

## Recheck the interface

```powershell
python -I -B examples/check_table_reports.py
```

The exercise uses fictional data. It supplies paths in place of manual file-dialog clicks, operates the real widgets, checks the same reports against the command-line examples and tests cancellation, reordering, missing fields, duplicate keys, incompatible mappings and file changes. It leaves the browser closed.

## Build or check the standalone tool

The optional [builder](../../packaging/build_reports.py) requires Windows, x64 Python, PyInstaller and the desktop dependencies. The recorded build used Python 3.12.10 and PyInstaller 6.22.3. Use a fresh destination with an existing parent. No download or automatic installation is part of this command.

```powershell
python -I -B packaging/build_reports.py --output ReportsBuild
```

The builder compares the bundled Python code and resources with the local sources before running the report checks on Windows and offscreen. Keep the EXE, JSON record and `.exe.sha256` together. Its `intermediate` directory contains build files and disposable test homes. A new build can produce a different executable digest.

To check the **downloaded executable** in the `TableReports` directory, run the following from trusted matching source. This reads the EXE as bytes. It also checks the browser evidence and can take a moment.

```powershell
python -I -S -B packaging/verify_tables.py --reports TableReports
```

The separate [Windows checks](standalone.json) used a path with spaces and non-ASCII characters and a search path containing only Windows system directories. See [validation](VALIDATION.md) for build warnings and platform limits.
