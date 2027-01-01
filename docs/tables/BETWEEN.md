# Between editions · did anything change along the way?

Two tables are sufficient for a before-and-after comparison. A third can reveal a change between identical endpoints. This source companion follows one chosen value per row across 3–12 public snapshots in the order supplied. It is independent of the desktop binaries. It uses the same grid, exact keys, unit parsing and pair comparisons as Table Lens.

## Try the fifth Harbor Post puzzle

For a graphical walkthrough, launch [Table Reports](REPORTS.md) from source. Choose
**Between editions → Try example → Review findings**, then search for `returned`.

Open [the offline example](BETWEEN.html) in your browser. Editions 01, 02 and 03 are April, May and June. The ten bags use three key fields, Pier, Shift and Bag. The value is Mass. Tab to **Show** and use the arrow keys to change the selection.

1. Choose **Returned**. North · Dusk · Blue moved from 800 g to 0.95 kg to 0.8 kg. Both endpoints represent 800 g. The middle weight differs by 150 g. Follow the cell references to rows 4, 10 and 2, including the headings.
2. Choose **Different**. West · Dawn · Gold fell from 500 g to 450 g. The last two labels use different units for the same weight.
3. Choose **Review**. Two bags are missing from at least one log. West · Dawn · Blue is present throughout, but the June reading is `1 h`, a duration. The comparison cannot resolve the whole series.
4. Choose **Steady**. Five complete keys retained their amounts. Changing a label from `1000 g` to `1 kg` counts as an equivalent amount.

The report is a single HTML file with no scripts or external resources. Filters change the display only. Printing includes every key. There is no confidentiality boundary between hidden and visible rows.

## Run the comparison

From the source root with Python 3.10 or later, create a new folder with three local practice files and verify the included detailed report.

```powershell
python -I -S examples/table_history.py --example --samples BetweenEditions
python -I -S examples/table_history.py BetweenEditions/April.csv BetweenEditions/May.tsv BetweenEditions/June.csv --key 1 --key 2 --key 3 --value 4 --details --check docs/tables/BETWEEN.html
```

Use `--output BetweenEditions/review.html` in place of `--check docs/tables/BETWEEN.html` to write a new file. Existing files are never replaced. To obtain only counts on standard output, omit both `--details` and the file option.

- Provide one, two or three keys. A single one-based column number uses the first file’s complete heading path and requires a unique exact match in every edition. A missing or repeated heading stops the comparison.
- To specify different columns explicitly, give one position for **every** file in order. The same puzzle works with `--key 1:3:4 --key 2:5:3 --key 3:1:2 --value 4:4:1`. Verify the meanings by hand, especially if headings have changed. Use `--no-header` and explicit mappings for headerless CSV or TSV data.
- Each key component must be complete, unique as a tuple in each edition, and spelled the same after whitespace normalization. A value must be nonblank for a complete series. Unrecognized quantities on both sides compare as literal text. One recognized amount facing an incompatible or unrecognized value requires review.
- Editions are compared in command order. No dates are inferred. Reading positions count physical table rows and cells. R3C1 is the first physical cell of row 3. A merged cell can belong to multiple display rows.
- Reports omit the supplied paths. `--details` includes the keys, selected values, column names, positions and normalized table fingerprints. Counts alone cannot identify a file. A detail check can detect changes to an unselected column through its table fingerprint. A checksum does not prove authorship.
- Exit 0 means success. With `--fail-on-change`, a return, differing endpoint, unresolved history or incomplete key returns 1. An invalid request, file or output returns 2. A mismatched report returns 3. The checker compares bytes and never opens an imported HTML page.

Each input has the same [bounded size and layout](README.md) as Table Lens. Reports are limited to 8 MiB. The counts-only report can still fit when the full report exceeds that limit.

## Follow-up protocol

## Decisions to test

- Preserve one record per complete key, in the order each key first appears. List rows without complete keys separately. Require one unambiguous row with a nonempty value in every edition for a complete history.
- Compare each adjacent pair. Never carry a value across a missing, repeated, blank or incompatible reading. Preserve the usable comparisons on either side of such a gap.
- Mark a **return** only when both endpoints agree, at least one intervening amount or literal differed and the entire history is comparable. Equivalent units alone do not count as a change. Check every complete key against a direct first-versus-last Table Lens comparison.
- Distinguish different endpoints, steady histories and unresolved cases. Describe only the supplied snapshots. No assumptions about unobserved transitions, causality or the order of files on disk.
- Use the April CSV and May TSV from the fourth exercise and a third independently specified June table for the example. Reorder columns and rows. The North dusk blue bag should return to 800 g after 950 g in May. A weight reported once in a time unit must remain unresolved.
- Exhaust all length-three and length-four strings over the eight states absent, duplicate, blank, 1 kg, 1000 g, 2 kg, 1 h and literal text. Compare with a separate, hard-coded truth table for those symbols. Treat an entirely absent key as outside the universe. Report endpoint-only misses and false positives. Retain the original key even when a placeholder row is required to keep the table nonempty.
- Try malformed files, duplicate or missing headers, partial keys, a changed file, translated and merged headers, hostile displayed text, private paths, output collisions, ambiguous columns and the size and edition limits. Verify default output omits all supplied values, headings, filenames and fingerprints. Reject mismatched files without rendering them.
- Check keyboard filtering, narrow screens, local-only loading, the full printable report and exact cell addresses in a real rendering engine.

The panel covers finite cases under an explicit identity assumption. Real reports may silently change units, methods, row definitions or reporting dates. Those questions need human review. The controls do not measure whether the chosen key or the supplied order is correct.

## Results

The [final history runs](histories.json) agreed with the separate symbol-based oracle on all 4,608 sequences, including 13,307 adjacent comparisons. The target key was entirely absent twice. There were 48 different endpoints with a complete history, 30 steady histories, 34 returns and 4,494 histories requiring review. Of the 504 sequences with comparable equal endpoints, 34 hid a return and 440 required review. The history check identified all 34 returns with zero false returns. These are counts in a deliberately difficult finite panel. They do not predict how often returns occur in other data.

The command checks include 23 complete invocations and 12 separate invalid mapping cases. A maximum-length set of 12 tables with 511 data rows each fit the counts-only report. The oversized full report was rejected. Verify the panel, layout and printable output separately.

```powershell
python -I -S examples/check_table_history.py
python -I examples/check_history_page.py --screenshots HistoryCheck
python -I examples/check_table_workshop.py --screenshots WorksheetCheck
```

The rendering commands need the desktop dependencies and fresh output directories. The first prints the entire comparison with only **Returned** visible on screen. The second prints a one-page worksheet. Each uses generated fictional inputs in a temporary browser profile.

[Initial reports](histories-first.json) passed the browser checks. An additional [PDF text check](printing.json) using pypdf 6.9.2 found ten null characters in the fingerprint text on Qt 6.8.2 offscreen. The affected positions contained the digit 1 in the HTML. The other seven outputs preserved the three fingerprints. After changing the fingerprint font and number styling, all eight PDFs preserved all 27 values with their key and value cell locations, ten key labels and three complete fingerprints. Each of the eight worksheets contained all five questions and 15 choices without the answer explanations. The PDF parser is only used for this separate inspection.
