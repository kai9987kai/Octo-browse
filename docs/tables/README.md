# Table Lens · OctoBrowse 4.6

Two reports can present the same rows in different orders, swap column headings around or express a duration in different units. Table Lens lets you check what actually changed and trace each result back to the original cell.

## Try Harbor Post

**For the complete workshop**, extract the [workshop ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Workshop.zip) and open `OPEN.html`. The five questions, practice tables, printable answer sheet and guide to 13 earlier examples all run offline. No executable is needed to read the questions or check your answers. Use Tab to move between questions and the arrow keys to choose. The sheet uses modern browser support for CSS `:has`. Print before answering for a blank worksheet.

To build the same 31 files from source, choose a new local folder. The commands use the Python standard library.

```powershell
python -I -S examples/table_workshop.py --output TableWorkshop
python -I -S examples/table_workshop.py --verify TableWorkshop
```

Open `TableWorkshop/OPEN.html`. The `HarborPost` subfolder has the first four exercises. `BetweenEditions` has the April, May and June tables used by the fifth. The workshop checks its own files against the matching source. It leaves unrelated files in a destination alone.

![Five questions at the harbor with the delivery and pier exercises](workshop.png)

**Without installing anything**, save [START.html](START.html) locally and open it in a recent browser with CSS `:has` support. All three puzzles, six original tables and answers are in one file. It makes no network requests. Tab moves between groups, arrow keys change a selection and Space toggles a shift. The disclosures below each puzzle include the underlying tables. Printing includes all three puzzles.

**In the desktop app**, start the fictional two-pane lesson from the repository root.

```powershell
python main.py --table-demo
```

With the Windows portable EXE, run `.\OctoBrowse-4.6.exe --table-demo`. From source, use [try_tables.cmd](../../packaging/try_tables.cmd) with the desktop dependencies. The lesson uses temporary browser storage. Closing it leaves your normal profile alone. Files you deliberately save and text you copy can outlive a temporary session.

1. **Delivery rates.** In April, Town delivered 81 of 90 on time and Island delivered 2 of 10. In May, the corresponding counts were 10 of 10 and 27 of 90. Each route improved by 10 percentage points. The district total fell from 83% to 37% because the share on the slower Island route rose from 10% to 90%. In **Mix Check**, give the months equal shares. The comparison becomes 55% versus 65%. Try Home and End on the chart. Both endpoints still favour May.
2. **Pier log.** Close the tool, then choose **2 Totals** on the status bar. Try matching by Pier alone. Four North entries remain unresolved. Restore **Pier + Shift** to recover both pairs. With Mail / Mass selected, April’s 4,200 g becomes 4,300 g using only the paired rows. Including the new East shift and removing South gives 4,400 g. North at dusk is unchanged because 800 g equals 0.8 kg.
3. **Drill down.** Choose A, filter Mail / Mass to **Above** `0.5 kg`, then choose **Groups**. Use Pier as the label and Mass as the amount. View North, select its dusk entry, and inspect the row. **Show on page** returns to the cell in the source. The earlier merged North cell belongs to two logical rows.
4. **Storm watch.** Use **3 Tie**. Morning achieves 60% on both routes. Evening reaches 80% in Town and 40% on Island. Give each shift equal route shares to see the 60% tie. There is no strict reversal in this example.

The web exercise labels the Town share directly. The desktop slider instead blends the distributions in A and B. At the midpoint the two examples happen to have a 50% Town share. Other tables can have different shares there.

![The delivery exercise in Mix Check, with the shared rates at 55% and 65%](delivery.png)

[Welcome screen](start.png) · [Trial totals](totals.png) · [Group drill-down](groups.png)

### A fourth puzzle with real files

In the extracted workshop folder, open `HarborPost/OPEN-ME.html`. From source, generate a fresh practice folder.

```powershell
python -I -S examples/harbor_workspace.py --output HarborPost
python -I -S examples/harbor_workspace.py --verify HarborPost
```

**The two blue bags** gives you an April CSV and a May TSV. The columns move and the weights switch from grams to kilograms. Try matching only two of Pier, Shift and Bag. Every combination leaves ambiguous rows. Use all three to match eight pairs, then inspect the changes. Six pairs use different units for the same mass. Selecting the blue bag at North at dusk in [Changes](changes.png) takes you from April’s row 4 to May’s row 10.

The generator also writes six snapshots for puzzles 1–3, an answer sheet and a checksum list. It requires a new folder and never overwrites existing work. To reproduce the answer from the fourth puzzle, use the explicit keys and the same disclosure level.

```powershell
python -I -S examples/table_lens.py HarborPost/04-April.csv HarborPost/04-May.tsv --key 1:3 --key 2:5 --key 3:1 --details --check HarborPost/04-Answer.html
```

### A fifth puzzle across three months

Open [Between editions](BETWEEN.html) locally. Select **Returned** and find the bag whose recorded weight changed in May, then returned to its April weight. Switch to **Review** and find a unit that cannot represent a mass. The [source companion](BETWEEN.md) makes this report from 3–12 files in the order supplied. It can follow the same key through columns that change positions. The desktop app works on two tables at a time.

### Could a different mix change the result?

Open [How far from a tie?](SHIFTS.html) locally. In this separate three-route example, every blend between the observed mixes gives B a higher rate. Choose **Nearest tie**. Moving 6% of the total from Town to Ridge gives both sides 73.6%. Choose **Lowest B − A** to see what a 7% shift could do.

The [Share shifts calculator](SHIFTS.md) can use your own paired files. Set a limit on the share that may move. The report shows the lowest and highest possible gaps under that limit, the nearest tie and the allocations that achieve them. It uses the desktop Mix Check rate calculation and explores common shares outside the two observed mixes.

## Work with your own data

For a visual way to create a multi-edition or share report, open [Table Reports](REPORTS.md).
It accepts snapshots from the browser and does not require an open tab. Select a reading
and choose **Compare fields** for a side-by-side look at any two qualifying editions.
Windows users can [download the separate portable tool](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Table-Reports.exe). The [source launcher](../../packaging/table_reports.cmd)
uses the desktop dependencies. The controls below are in the browser itself.

Use public information. The browser cannot determine whether a visible table contains confidential data.

| Action | How to use it |
| --- | --- |
| Open | **Data → Table Lens**, the context menu of a standard tab, or search **Ctrl+K**. Opening the tool does not read the tab. |
| Read | Choose **Read this tab**. With two eligible tables on one page, select a second table in B. For different pages, split with **Ctrl+Shift+E**, then choose **View → Compare Pane Tables**. **Ctrl+Shift+X** still compares pane text. |
| Open files | Choose **Open file → Open in A** or **Open in B**, inspect the preview, then accept. CSV and TSV use UTF-8. Turn off the first-row heading option when appropriate. A saved `.octotable` preserves cell spans and headers. |
| Explore | Search all cells or a single field, sort by a heading and try **Repeated**, **Unique**, **Blank** or a unit-aware filter. Use the chart or keyboard to select rows. An address counts physical table rows and cells, including header rows. |
| Columns | Look for blanks, repeated values and incompatible kinds of amount before comparing. |
| Groups | Choose a label and amount. Subtotals use the visible selection. Select an entry within a group to return to its original row. Shares require a complete, nonnegative sum with a positive denominator. |
| Match rows | Confirm the intended key fields on each side, up to three. A recommendation only identifies useful overlap. A unique name or number can still represent the wrong entity. |
| Compare | Pick a field on each side. Review changes, same amounts in different units, cells requiring a unit check, rows appearing on one side and ambiguous keys. |
| Changes | Review all uniquely shared header paths. Select a field and a row to open the individual difference in Compare. Pair renamed or ambiguous fields manually. |
| Totals | Check that rows are additive and contain no subtotals. Try the paired entries, the additions or the removals. Space in the first column switches an individual change. The full waterfall stays fixed for reference. |
| Mix Check | Choose disjoint groups with the same meaning on both sides. Select separate count and denominator columns. Rates alone cannot recover the group weights. |
| Save and verify | **Report** starts with counts. Inspect details before including values. **Save A** or **Save B** includes all normalized rows regardless of filters. **Check a file** compares exact bytes without rendering a supplied report. |

Explore filters affect the current table view and its summaries. Cross-table comparisons operate on the complete selected tables. **Clear** drops the working selection. Read the page again to refresh a snapshot. A return to the page checks the tab, document, structure, text and original cell identity before scrolling. Replacing a cell with an identical clone invalidates the jump. Ordinary in-page changes do not continuously update an open analysis.

### How the comparison works

- Cell whitespace is folded and trimmed. Exact key comparisons retain case, spelling and Unicode code points. The tool pairs only a complete key appearing exactly once in each table. Suggestions consider single fields and two-field combinations. Choose up to three fields manually.
- Shared fields use the full path through the header rows. For time and mass comparisons, `1.5 h` and `90 min` or `1 kg` and `1000 g` are equivalent. An incompatible or unrecognized value can require review. A missing row and a blank cell have different meanings.
- Each trial starts with the complete A sum and applies just the selected row differences. A genuinely absent row contributes zero on that side. Missing amounts, ambiguous keys, spanning value cells, incompatible quantities and non-additive clocks, temperatures or percentages block a total.
- Mix Check uses exact fractions until display. It splits the observed change into **within groups** (rate changes times average shares) and **change of mix** (share changes times average rates). In the first lesson, +10 pp and −56 pp add to −46 pp. A strict reversal requires every group to move opposite to the overall rate. A tie, a flat group or mixed directions does not qualify. This arithmetic cannot establish causation or account for missing observations.

## Integrate with a local repeat check

The standard-library command runs without Qt, browser state, a network service or an API key. Start in the repository root. Use two local `.csv`, `.tsv` or `.octotable` files. Provide one-based column pairs in A:B order. The first example uses fictional mail tables. The remaining commands assume two files with a two-column row key.

```powershell
python -I -S examples/table_lens.py --example mail
python -I -S examples/table_lens.py april.csv may.tsv --key 1:2 --key 2:1
python -I -S examples/table_lens.py april.csv may.tsv --key 1:2 --key 2:1 --output counts.html
python -I -S examples/table_lens.py april.csv may.tsv --key 1:2 --key 2:1 --check counts.html
python -I -S examples/table_lens.py april.csv may.tsv --key 1:2 --key 2:1 --value 3:4 --fail-on-change
```

The terminal shows counts only. Use `--details` with `--output` or `--check` for a report that includes fingerprints and data. A counts-only match verifies just those counts. Reports use exclusive creation and never run supplied HTML. Use `--value 3:4` for a single pair of columns even when their headings differ. Add `--no-header` with `--value` for heading-free CSV or TSV. The command does not save inputs or read browser tabs.

| Exit | Meaning |
| --- | --- |
| 0 | Completed. Without `--fail-on-change` this includes comparisons with differences. |
| 1 | With `--fail-on-change`, a changed value, incompatible reading, unresolved key, unmatched row or unmatched field was found. Equivalent quantities and mere reordering do not trigger this status. |
| 2 | Invalid options, unsuitable data, inaccessible path or existing output file. |
| 3 | Report bytes differ at the selected disclosure level. |

### Boundaries and recovery

The reader runs only on request in an isolated top-frame world. It does not visit links, submit forms, change cells, execute formulas, call a model or request a new permission. Sensitive routes and control contexts, private or inactive pages, nested tables, hidden content and unsupported layouts can be refused. The checks are conservative heuristics. Text in visible page cells can still include personal information. A table implemented as a canvas, a virtual scrolling grid or an iframe may need a separately obtained public CSV.

The live reader examines at most 12 table candidates per page and excludes explicit footer sections. It can stop earlier on a time, node or text limit. Only complete rectangular tables are returned. A snapshot is limited to 512 physical rows including headings, 32 columns, 8,192 expanded slots, five header rows, 512 characters per cell and 120,000 characters overall. Local inputs must be at most 1,500,000 bytes. A large detailed report may require a narrower selection. Never include embedded subtotal rows in an additive analysis.

The browser adds no table data to your profile, Saved Pages backups or Cortex learning. Table snapshots are standalone unencrypted files with a format identifier, a SHA-256 fingerprint and normalized cell data. They omit automatic URL, filename and session metadata. Text itself can contain URLs and names. A checksum cannot authenticate a publisher. Delete unwanted exports and clear any copied text separately.

For an upgrade, close the browser and back up your profile. An ordinary portable launch uses your existing profile. To roll back, close 4.6, retain any table files you wish to keep and return to 4.5. There is no new profile schema to remove. Version 4.5 does not interpret `.octotable` files. Windows binaries are unsigned.

## Reproduce

The [release checks](VALIDATION.md) record the versions, first failures, retries and
packaging checks. Run the individual exercises below from the project root.

```powershell
python -I -S examples/table_guide.py --check
python -I examples/check_table_guide.py
python -I -S examples/check_table_review.py
python -I -S examples/harbor_workspace.py --check
python -I examples/check_harbor_workspace.py
python -I -S examples/check_table_history.py
python -I examples/check_history_page.py
python -I -S examples/check_share_shifts.py --panel
python -I examples/check_shift_page.py
python -I examples/check_table_reports.py
python -I examples/check_table_workshop.py
python -I -S examples/check_table_lens.py --verify
python -I -S examples/check_table_keys.py --verify
python -I -S examples/check_reversals.py --full
python -I -S examples/check_table_returns.py --verify
python -I -S examples/check_table_idle.py --verify
python -I -S examples/check_timeline_compatibility.py --verify --tables
python -I -S examples/check_timing_controls.py --verify --tables
python -I -S packaging/verify_tables.py
python -I -S packaging/check_table_controls.py
```

The full reversal run enumerates every positive and negative comparison. The faster `--verify` path rebuilds the expected classes and exercises every positive. The timing checks validate the included records. See the [initial plan](PLAN.md), [follow-up panel](FOLLOWUP.md) and [measurements](MEASUREMENTS.md) for results and limitations. All Harbor Post data and artwork are original fictional examples included under the [project license](../../LICENSE).

For new measurements in a source environment on Windows, supply a verified, separately unpacked 4.5 source release. The reference runs Python code, so use a trusted tree. Choose unused JSON filenames. The [cell return protocol](RETURNS.md) describes the optical and other-pane controls.

```powershell
python -I -B examples/check_table_returns.py --output returns.json
python -I -B examples/check_table_idle.py ../OctoBrowse-4.5 --output idle.json
python -I -S -B examples/check_timeline_compatibility.py ../OctoBrowse-4.5 --output first.json
python -I -S -B examples/check_timeline_compatibility.py ../OctoBrowse-4.5 --output repeat.json
python -I -S -B examples/check_timing_controls.py ../OctoBrowse-4.5 --tables --output control.json
```
