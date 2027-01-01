# OctoBrowse 4.6

**Table Lens** lets you compare two tables, trace changes back to the original cells and test how each change affects the total. You decide which pages to read, which fields describe the same row and which details leave the window.

## Downloads

| File | When to use it |
| --- | --- |
| [Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6.exe) | Run OctoBrowse on Windows x64 without installing it. |
| [Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Setup.exe) | Install OctoBrowse for your user account. |
| [Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-source.zip) | Get the source, examples, tests and build scripts for this release. |
| [SHA-256 checksums](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/SHA256SUMS.txt) | Check the three files above. The [build manifest](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-build-manifest.json) records the browser inputs. |

Two optional downloads work independently.

- [Table Reports for Windows x64](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Table-Reports.exe) · [SHA-256](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Table-Reports.exe.sha256) · Compare local files without installing Python or opening the browser.
- [Offline workshop ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Workshop.zip) · [SHA-256](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Workshop.zip.sha256) · Extract the folder and open `OPEN.html` for five exercises and a printable worksheet.

The Windows executables are **unsigned**. Windows may show a publisher warning. Close OctoBrowse and back up your profile before upgrading. A normal portable launch uses your usual profile.

## Try Harbor Post

Run `python main.py --table-demo` from a source checkout with the [desktop dependencies](README.md#install). On Windows, [try_tables.cmd](packaging/try_tables.cmd) starts the same lesson. For the portable EXE use `.\OctoBrowse-4.6.exe --table-demo`.

The lesson opens two fictional dispatches in a split view with a disposable profile. Both routes improved their on-time rates by ten percentage points. The district rate still fell from 83% to 37%. Move the slider in **Mix Check** to compare the months with the same route shares. Close Table Lens and choose **2 Totals** on the status bar. Try including just the paired rows. Choose **3 Tie** to see where two shifts trade places.

## Use your own data

- Choose **Data → Table Lens** or search **Ctrl+K** for *Table Lens*. Opening it leaves the page alone. Choose **Read this tab**, open a local UTF-8 CSV, TSV or .octotable file, or choose an example.
- Split two public tabs with **Ctrl+Shift+E** and choose **View → Compare Pane Tables**. The original **Compare Pane Text** remains available with **Ctrl+Shift+X**.
- In **Explore**, select a field and filter by an amount such as `1 kg`. Sort by selecting a heading. **Columns** shows repeat counts, blanks and ranges. **Show on page** rechecks the captured table and original cell before scrolling.
- **Groups** uses the filtered rows. Choose a label and a value to inspect subtotals and each group's share of the sum. Select a group and inspect an individual source row without losing your filter.
- Choose **Match rows** to preview up to three key fields. Repeated or incomplete keys remain unpaired. Compare changed values, equivalent amounts in different units and rows present on just one side.
- **Changes** counts differences across all uniquely named common fields. Choose a field, then open a specific change in **Compare**. Check unmatched headings by hand.
- In **Totals**, press Space in the first column to try changes individually. Check that the data has no subtotal rows. In **Mix Check**, use disjoint groups and separate columns for counts and totals. The breakdown describes the arithmetic. It cannot establish a cause.
- **Report** starts with counts. Review data before including it in an offline HTML file. **Save A** or **Save B** stores the entire normalized table, including filtered-out rows, in a checksummed .octotable file. Check an exported file against the same preview without running it.

## More than two editions

Open [the three-month report](docs/tables/BETWEEN.html) locally and choose **Returned**. In April and June the North dusk bag weighed 800 g. In May it weighed 950 g. A separate reading in hours keeps another bag under **Review**.

The [source companion](docs/tables/BETWEEN.md) follows a field through 3–12 CSV, TSV or .octotable files in your chosen order. It uses the same matching and unit rules as the desktop tool. Generate a report with Python’s standard library. Read it offline in an ordinary browser without Python. The desktop tool compares two tables at a time.

## How much would have to change for a tie?

Open [the three-route example](docs/tables/SHIFTS.html) locally and select **Nearest tie**. Moving 6% of all deliveries from Town to Ridge brings the two rates to 73.6%. A shift of 7% can put A ahead. The [Share shifts calculator](docs/tables/SHIFTS.md) finds the closest tie and the range of possible gaps for your own two tables. It runs from source and produces a keyboard-accessible report for offline reading and printing.

## Build a report with a file picker

Open [Table Reports](docs/tables/REPORTS.md) with the separate Windows portable EXE
or run `python -I examples/table_reports.py` with the desktop dependencies.
Use **Try example** on either tab or choose your own files.
Set the keys once and fill empty choices by unique heading. Review the matches, inspect the
source rows and save or verify an offline report. Data fields require an explicit choice at export.

Choose **Compare fields** on the returned May reading. From April to May the recorded
journey time increased by five minutes and the mass by 150 g. Switch to the April and June
pair. The mass matches and the journey column has disappeared. Unmatched headings remain
visible for review. Extra fields stay in the inspector.

## Boundaries and upgrade

Table Lens has no background collection, network service or new profile schema. It skips private and sleeping tabs, non-web pages, sensitive controls and unsupported layouts. Use public data only. A page can contain sensitive text even when it has no forms. File and clipboard actions are explicit. A checksum can detect a mismatch with a known snapshot. It does not authenticate the publisher.

Existing Saved Pages and research backup formats are unchanged. To return to [4.5](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.5), close 4.6 and keep your `.octotable` files for a later return. Version 4.5 cannot read them.

## Validation and known issues

All 1,255 unit tests passed across four Python and Qt combinations on Windows. Of 800 validation commands, 793 passed on the first attempt and seven passed on retry. The installer check compared all 2,660 extracted files with the staged build. It did not exercise a live install, upgrade or uninstall.

Two portable runs under load left files in temporary folders on exit. The later serial comparison completed without those warnings.

See [validation details](docs/tables/VALIDATION.md) for the test matrix, repeat attempts,
earlier profile transfers and the observed portable cleanup warnings.
