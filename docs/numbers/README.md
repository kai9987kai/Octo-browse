# Number Trails and Link Basket · 4.4

**Did the ferry get faster?** The first timetable gives a crossing time of
1.5 hours. The next says 90 minutes. Only the third notice advertises a
shorter trip. Use the original text to check each step.

[Interactive guide](ISLAND.html) · [Sample report](CROSSING.html) · [Between backups](BETWEEN.html) ·
[Hands-on workshop](#restore-and-review-the-fictional-notices) ·
[Checks and limitations](VALIDATION.md)

## Start without your own data

- **Just a browser** — open [ISLAND.html](ISLAND.html) from the extracted
  source. Choose a notice and a time limit. Expand **Read this notice**.
  Change the reading list below the chart. The file works offline with
  scripts disabled. Tab and the arrow keys reach the choices.
- **OctoBrowse from source** — follow the
  [installation steps](../../README.md#install), then run
  `python main.py --numbers-demo`. On Windows you can also run
  [try_numbers.cmd](../../packaging/try_numbers.cmd).
- **Windows x64** — open PowerShell in the folder with
  the portable EXE and run `.\OctoBrowse-4.4.exe --numbers-demo`.
  The Windows packages are unsigned. A plain double-click opens your
  normal profile.

The desktop lesson uses a temporary profile. Its **Link Basket** starts
with a repeat, two routes with saved copies, and a pier map without one.
Click **Select only** with **With saved copies** selected. Click
**Number Trails**. No visit is needed. All names and notices in this
lesson are fictional. Keep the addresses offline.

## Read a change

1. Look at the first two rows. **Equivalent value** means the amount
   stayed the same even though the text changed.
2. Click **Next crossing** with `75 min` as the upper limit. The third
   notice is at the limit. A crossing goes in either direction between
   above the limit and at or below it.
3. Click **Pin reading**. Give the chart focus and press **End**. The
   manual comparison shows a decrease of 20 minutes. The **Change**
   column shows a decrease of 5 minutes from the preceding notice.
   Each answers a different question.
4. Try **Next gap**. One notice omits the time and the next has both
   65 and 80 minutes. Pick the evening field to compare it manually.
   The chart leaves both gaps open. Even if you set the limit to 60
   minutes, the first clear reading after a gap cannot establish a crossing.
5. Choose **Latest per source** to see the two routes. Select a row and
   press **Enter** for that route's history. A difference between routes
   never counts as an automatic change over time.

![The ferry chart and both comparison intervals](crossing.png)

The chart uses saved order, with equal space for each edition. A day
with no saved copy has no row. Dates record when a copy was saved. They
cannot establish the time of publication or the actual sailing duration.

## Find a field in your collection

Press **Ctrl+K** from a standard tab and search for **Number Trails**, or
use **Data → Number Trails**. You can also start from a selected label in
**Saved Pages**, or a group of checked addresses in **Link Basket**.

Click **Find fields**. Filter the names, change the sort or select
**Changes only**. The ferry exercise has four fields. Across both routes,
*Crossing time* has seven clear readings, four comparable pairs, one
rewrite and three changes. A pair needs consecutive, unique, compatible
readings from the same source. The counts include the shuttle even when
the history view is showing only the ferry.

![Fields ranked by the number of changes in the nine copies](ferry-fields.png)

Choose **Trace selected field** or enter a field name and press **Enter**.
Use a chart point or a table row to inspect the original text. In your
own library you can read the saved copy offline or capture a note on the
precise occurrence. If another window changes the library, run the trace
again. **Copy citation** and **Copy pair** include identifying details.
The copy number identifies a saved edition in this library. An archive
uses its own order and has no persistent database row IDs.

### What counts as a reading

Use a short labelled field, for example `Distance: 1.25 km`,
`Seats available = 40%`, `Price was £5` or `Last departure: 18:45`.
The comparison uses the whole field. Numbers embedded in prose, ranges,
dates, decimal commas, thousands separators and guesses about a publisher's
intent are outside this grammar. Try [Phrase Timeline](../timeline/README.md)
to follow wording or unsupported values.

| Input | Interpretation |
| --- | --- |
| `1.5 h` and `90 min` | Same quantity. Hours, minutes, seconds and milliseconds share a scale. |
| `85%` to `75%` | A decrease of ten percentage points. |
| `18:00` to `18:15` | Fifteen minutes later on a 24-hour clock. There is no assumption of rollover at midnight. |
| `1 MB` and `1 MiB` | Different sizes. The unit symbols are case-sensitive. |
| `£5` and `GBP 5` | Same amount. A bare dollar sign stays distinct from USD. There is no exchange-rate conversion. |
| `20°C` and `68°F` | Different scales. Compare only within a scale. |
| Two fields with the same name | Inspect each occurrence. No automatic choice or interpolation. |

### Field reference

Put the label at the start of a line or field. Separate it from the
value with `:`, `：`, `=`, a tab, ` is ` or ` was `. A newline, semicolon,
vertical bar or bullet can separate fields. Try a short label that
appears consistently in your saved copies. `Trip: 75 min` and
`Trip: 1.25 h` compare directly. `Trip: about 75 min` needs a person
to interpret it. Use a period for decimals and omit grouping marks.

| Quantity | Accepted symbols | Examples with the same value |
| --- | --- | --- |
| Duration | `ms` `s` `min` `h` | `90000 ms` = `1.5 min` |
| Distance | `mm` `cm` `m` `km` | `25 cm` = `0.25 m` |
| Mass | `mg` `g` `kg` | `1250 mg` = `1.25 g` |
| Volume | `mL` `ml` `L` | `750 mL` = `0.75 L` |
| Power | `W` `kW` | `1250 W` = `1.25 kW` |
| Energy | `Wh` `kWh` | `300 Wh` = `0.3 kWh` |
| Storage | `B` `kB` `MB` `GB` `KiB` `MiB` `GiB` | `1 MiB` = `1048576 B` |
| Temperature | `°C` `°F`, each on its own scale | `−4 °C` = `-4.0°C` |
| Money | `£` `GBP` `€` `EUR` `$` `USD` | `EUR 3.50` = `3.5 EUR` |
| Percentage | `%` | `7.5%` = `7.50 percent` |
| Count or other plain number | Leave the unit blank | `+32` = `32.0` |
| Time of day | `HH:MM` from `00:00` to `23:59` | Use `09:05` for five past nine in the morning. |

Symbols are case-sensitive. Put a currency sign before the digits.
Three-letter currency codes work before or after them. Spelled-out
units admit singular and plural forms, in any letter case. They include
millisecond, second, minute, hour, millimetre, centimetre, metre,
kilometre, gram, kilogram, litre, watt and byte. US spellings ending in
*meter* or *liter* work too. Use `percent` for both singular and plural.
For other units, use the symbols in the table. A leading `+`, `-` or
`−` is accepted on a decimal amount.

From the source folder, run
`python -I -S -B examples/check_field_reference.py` to verify the
examples above. This also checks clock readings, unit conversions,
Unicode field names and the Python example below. No Qt installation
or library is needed for this exercise.

The [parser](../../octobrowse/measurements.py) matches field names using
Unicode normalization and case folding. The input text and citation offsets stay
unaltered. A label can have up to 72 characters. A value can have 48,
including up to twelve integer digits and six fractional digits. Values
use integer arithmetic. The final drawing positions are rounded.

**Find fields** lists up to 160 labels with a recognized amount. You
can type a name directly even when it is missing from the list. A trace
retains up to twelve occurrences per edition for inspection. Check the
original copy if there are more. Missing, unrecognized and repeated
readings interrupt automatic comparisons. A unit mismatch also withholds
the change. A matching field name alone cannot establish that two authors
meant the same thing.

### Check a report

**Report** previews the current history or the latest rows. It includes
the field name, dates, readings and any limit. Manual pins stay in the
dialog. Source titles, addresses, exact fields, Unicode offsets and text
hashes require a separate choice. The screenshot shows that choice
enabled on fictional data.

![Optional source details with exact field excerpts and offsets](report.png)

**Save HTML** creates a standalone, unencrypted document. **Check file**
compares the chosen file with the exact bytes this selection would produce,
without loading the file as a page. Match the field, scope, source order,
limit, example mode and disclosure settings. A difference can be as small
as a changed line ending. An exact match establishes reproducibility of
the displayed report. It cannot establish authorship, omitted information
or the accuracy of the original claim.

## Review a reading list

Use **Data → Link Basket**, **Ctrl+K**, or the button in **Research
Workspaces**. Add standard tabs from this window, saved addresses, a
workspace, or pasted web addresses with one per line. Select **Use
OctoBrowse workspace Markdown** for a list exported by OctoBrowse.
That import brings in addresses only. Original titles, pins, groups and
split layouts stay in the source workspace.

![One currently open route, two saved addresses and a tagged duplicate](basket.png)

- **Review duplicates.** The first address keeps its place. The count
  records repeats. Default ports group together. A different query or
  fragment can mean a different destination, even with an empty delimiter.
  Saved copies follow the existing Saved Pages rule for fragments.
- **Choose a set.** Select a row to see the full destination. Check rows
  individually or choose a preset and **Select only**. Use **Move up**,
  **Move down**, **Remove checked**, **Undo** and **Redo**. The basket is
  temporary and retains up to 16 undo steps.
- **Work offline.** Use **With saved copies** to trace a field or export
  a reader. **Copy links** includes queries and fragments. **Save new
  workspace** shows the addresses first and creates a separate list.
  It cannot replace an existing workspace or silently drop excess rows.
- **Open missing** presents the full destinations for confirmation.
  Existing and sleeping tabs count as present. Private tabs are excluded.
  Refresh if the current window changes. Confirming opens the missing
  pages in background tabs and makes normal web requests. Undo in the
  basket only reverses list edits. It cannot retract a visit or an export.

Paste up to 500 lines and 262,144 characters. A basket holds up to 250
distinct links. Only ordinary, complete HTTP and HTTPS addresses without
embedded credentials are eligible. Check the summary for skipped rows.
The existing 50-tab and 40-workspace limits still apply.

### Review campaign tags before editing

**Review tags** appears for checked links with recognized campaign keys.
The proposed edits start unchecked. Compare the full addresses and check
only the ones you intend to change. **Apply to basket** shows its effect
in the list. Use **Undo** to reverse it.

![Review of one removable field and one potential duplicate](tags.png)

The [allowlists](../../octobrowse/campaign_tags.py) use exact, lower-case
names. Known fields such as `utm_source` and `gclid` can be removed.
An unknown parameter, a semicolon, an ambiguous part or a collision with
an unchecked row prevents the edit. Kept fields and the fragment retain
their original spelling and order during the edit. Two checked links can
become one destination. The edit cannot guarantee that a site will show
the same content, that tracking has stopped or that sharing is safe.

## Restore and review the fictional notices

Use a new local folder under an existing directory. These commands
assume the root of the extracted source tree.

```bash
python -I -S -B examples/ferry_workspace.py --output CedarIsland
python main.py --temporary
```

The first command creates two plain backups, a workspace Markdown list,
two self-contained HTML reports and `SHA256SUMS.txt`. The generator
refuses to reuse an existing folder. The second starts a separate,
disposable session. Check for the **Temporary session** badge before
continuing. Do this exercise with the example files only.

1. Choose **Continue to browser**. Press **Ctrl+Alt+B** to open **Saved
   Pages Backup**. Choose **Open backup** and select
   `01-First-four.octopages`. Click **Select all → Restore selected**.
2. Open `02-All-nine.octopages` in the same dialog. Select all. Leave
   **Keep my current version for existing sources** checked. Restore
   five additional copies. The original current copies stay current.
   Choose **Undo last restore** before closing the window. Four copies
   remain.
3. Open the second backup again, select all, clear the keep-current
   checkbox and restore. You now have nine copies in the example order.
   Compare the two input sets in `04-Compare-backups.html`.
4. Close the backup dialog. In **Link Basket**, choose **Paste links**
   and check **Use OctoBrowse workspace Markdown**. Paste the entire
   contents of `03-Link-Basket.md`. Click **Add to basket**.
5. Open **Review tags** and select the proposed removal of `utm_source`.
   **Apply to basket** groups the duplicate. Try **Undo** and **Redo**.
   The new list has two saved routes and one unsaved map. No need to
   open any of the links.
6. Select **With saved copies → Select only → Number Trails**. Trace
   `Crossing time` with an empty limit. In the ferry history choose
   **Report → Check file** and select `05-Crossing-time.html`. Leave
   the details box clear. The exact match checks the real restore
   against a separately generated report.
7. Close the temporary session when finished. Files you created in
   `CedarIsland` and any explicit exports or clipboard copies remain.

To run the same exercise in a disposable browser automatically, use
`python -I -B examples/check_ferry_workspace.py`. It supplies one
already-open ferry tab using local HTML and checks that its unsent
draft survives. The optional `--screenshots` argument accepts a new
folder. The addresses in the screenshots are all fictional.

### Work directly from a backup

The [command-line tool](../../examples/number_trails.py) accepts existing
`.octopages` and `.octopagesx` files. Use a local terminal. It prompts
privately for the field name and, when needed, the backup password or
limit. No field name or password needs to go into your command history.
The example's first source is the ferry. Enter `Crossing time` when asked.

```bash
python -I -S -B examples/number_trails.py --backup CedarIsland/02-All-nine.octopages --names
python -I -S -B examples/number_trails.py --backup CedarIsland/02-All-nine.octopages --source 1 --check CedarIsland/05-Crossing-time.html
python -I -S -B examples/number_trails.py --backup CedarIsland/02-All-nine.octopages --latest --ask-limit
python -I -S -B examples/number_trails.py --example --check docs/numbers/CROSSING.html
```

Use `--html new-file.html` to save a report or `--details` to include
identifying information. Source numbers start at 1 in most recently
saved order. The built-in example carries a fictional-example label.
The restored backup uses the Saved Pages label. Use the matching report
for each. An encrypted backup needs the existing encryption dependencies.
If you are using a protected archive, omit `-S` so Python can find them.
The terminal, clipboard and generated HTML can expose sensitive information
even if the source backup has a password.

### Compare two backups

Has a value changed since a previous backup? Read the
[example comparison](BETWEEN.html) or run the source utility below.
With the workshop backups enter `Crossing time` at the hidden prompt.

```bash
python -I -S -B examples/number_review.py --example
python -I -S -B examples/number_review.py CedarIsland/01-First-four.octopages CedarIsland/02-All-nine.octopages --check docs/numbers/BETWEEN.html
python -I -B examples/number_review.py CedarIsland/01-First-four.octopages CedarIsland/02-All-nine.octopages --ask-limit --html CedarIsland/limits.html
```

File order matters. A is the starting point. For each source the utility
checks that B begins with **all** of A's copies in order, including
multiplicity, saved times and content. A shorter history, changed records
or a different order prevents an automatic continuation. Other sources
may be interleaved. Neither file is restored or edited.

For a continuation, expand **Inspect steps in B**. Follow the numbers
after `#` to the corresponding positions in that backup. In the ferry
example, three steps lack a unique pair of readings. The last step from
60 to 55 minutes is clear. The shuttle's change from 50 minutes to one
hour is also clear. Matching endpoints can hide changes along the way.
The report marks a return only if each step is comparable and at least
one changed. It cannot infer missing events or verify a file's age.

The default output omits titles, addresses, passwords and surrounding
text. Review the field name and values before sharing. The chosen field,
numbers, order and optional limit still appear in plain text. For either
password-protected input use `python -I -B` with dependencies installed.

## Keyboard and privacy

| Control | Action |
| --- | --- |
| Ctrl+K | Find either command in a standard tab |
| Ctrl+Alt+B | Open Saved Pages Backup |
| Tab and Shift+Tab | Move between controls |
| Enter in a field or limit | Trace the field |
| Left, Right, Home, End on the chart | Move between readings |
| Enter on a latest row | Open that source's history |
| Space on a checkable row | Toggle the row |
| Escape | Close the current dialog when idle |

No global shortcuts were added. Both tools are opened on demand. They
use standard tabs and saved copies. A switch to a private tab closes the
review. There is no automatic capture, model activation or background
request. A pasted link can still contain an access token. Check addresses
and the report preview before copying, saving, printing or sharing.
The browser's existing extension, trusted automation and cloud summary
controls are separate.

## Python integration

Run this example from the project root. It needs only the standard library.

```python
from octobrowse.ferry_lesson import FIELD, notices
from octobrowse.measurements import parse
from octobrowse.number_series import Series
from octobrowse.number_trails import discover, scan

copies = notices()
print([(item.name, item.changes) for item in discover(copies).labels])
data = scan(copies, FIELD)
route = data.sources[0]
limit = parse("75 min")
assert limit is not None and route.crossings(limit) == (2,)
view = Series.select(data, route, limit)
assert view.rows[2].reading.value == limit
```

For a file-backed library, pass `SavedPages.read_sources(path, urls)`
to `discover` or `scan`. Use a tuple of explicitly chosen addresses.
An empty tuple reads nothing. `None` reads the entire library. The
iterator opens SQLite read-only and filters before unpacking bodies.
Use a fresh iterator for each pass. For an in-memory collection use its
owning connection's snapshot. Keep the readings tied to the same saved
edition and verify the text before using any offsets.

```mermaid
flowchart LR
    A[Standard tabs and workspace links] --> B[Link Basket]
    C[Pasted addresses] --> B
    B --> D[Checked sources]
    D --> E[Saved Pages read-only selection]
    E --> F[Find fields or trace one label]
    F --> G[Per-source readings and exact spans]
    G --> H[Table and chart]
    G --> I[Optional report]
    D --> J[Confirm missing destinations]
    J --> K[Background tabs]
```

The [pure number engine](../../octobrowse/number_trails.py) and
[list operations](../../octobrowse/link_basket.py) have no authority to
visit sites. The [desktop trace](../../octobrowse_ui/number_trails.py)
and [basket](../../octobrowse_ui/link_basket.py) enforce window identity,
freshness and cancellation. The browser rechecks destinations at confirmation.

## Upgrade, rollback and troubleshooting

- Close OctoBrowse and back up the entire profile before trying a normal
  upgrade. The Saved Pages and research backup dialogs each cover only
  their own data. Keep copies of older backups and their passwords.
- No schema conversion or new preference is required. Close OctoBrowse 4.4
  before reopening [4.3](../../RELEASE_NOTES_v4.3.md). Deliberately saved
  notes and workspaces use the existing formats. Unsaved baskets, pins
  and scans disappear with their dialogs. Keep your exported reports.
- An empty field list can mean no saved copies, an empty selection or
  no recognized labels. Check a saved passage and enter a name directly.
  A chart needs comparable quantities. The table and exact passage are
  still available when a combined scale would be misleading.
- If a saved collection or a tab changes during review, refresh the list
  or run the trace again. Do not open a stale list to work around a
  warning. For a report mismatch, compare the exact scope and disclosure
  choices before assuming the underlying documents changed.

See the [measurement plan](PROTOCOL.md), [additional checks](REVIEW_PLAN.md),
[archive controls](CHANGE_PLAN.md) and [validation record](VALIDATION.md)
for test scope and known limitations.
