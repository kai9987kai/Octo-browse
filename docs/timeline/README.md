# Follow a change from a saved page to a new workspace

[Try the offline guide](TIMELINE.html) · [Read the release notes](../../RELEASE_NOTES_v4.3.md) ·
[Review the checks](VALIDATION.md) · [Return to the browser guide](../../README.md)

## Try the example

The timetable was revised. An earlier quotation still matches a copy on
your computer. You want to know **when the departure changed** and
**which copies will show that change on a second computer**.

Open `TIMELINE.html` locally in a modern browser. The tabs and choices on
that page use only HTML and CSS. Keyboard users can Tab to a group and
move through its options with the arrow keys. No Python installation,
browser profile, server or network connection is needed for this guide.

For the actual desktop dialogs, run one of these commands in the relevant
folder. The source route uses the [normal dependencies](../../README.md#install).

```powershell
python main.py --timeline-demo
.\OctoBrowse-4.3.exe --timeline-demo
```

The [Windows launcher](../../packaging/try_timeline.cmd) also opens the lesson.
This creates a temporary profile. Close the lesson and browser to discard
it. In an existing standard window, **Data → Phrase Timeline → Try the
tram example** loads the same six fictional copies without adding them to
Saved Pages. Files you choose to save and content you copy to the
clipboard can outlive either session.

## Read the original wording

![Two saved editions of the last tram timetable](phrases.png)

1. With A set to `23:40` and B to `23:15`, choose **A only → B only**.
   The first version has the old time. The next contains only the new time.
   The column titles follow saved order, including copies with zero hits.
   In this example four of the six copies belong to the timetable. The other
   two describe the station.
2. Move between columns with the arrow keys. The right pane follows the
   selected version. Selecting a B cell prefers B if available. Use
   **Compare with** to inspect any other version of the same source.
   At narrow widths the panes stack. Previous and Next wrap around.
3. Try A set to `Day tickets`, clear B and choose **A returned**. A return
   requires an earlier match followed by at least one copy without it.
   A count alone cannot tell you why a page changed, or whether the new
   time is correct.
4. Choose **Report**. Read every row. **Copy report** copies plain text.
   **Save HTML** creates a self-contained table with print styles. A report
   covers all editions of the selected source, even when a filter chose
   the starting position. No saved passages, note bodies or other sources
   appear in the table. [Open the example report](REPORT.html) to see what
   travels with the default settings.

### Use your own collection

- Start at **Data → Phrase Timeline** to search all saved text. In **Saved
  Pages**, select text in the reader and choose **Phrase Timeline**. The
  current search text is also usable if there is no selection. Change the
  scope to switch between this address, all saved pages and the lesson.
- In **Evidence Trails**, choose a card with saved copies. Use the whole
  quotation or highlight a shorter part and choose **Phrase Timeline**.
  The quote remains attached to its original board.
- **Ctrl+F** in the dialog focuses A. Press **Enter** in a phrase field to
  run the search. **Ctrl+K** opens the browser command palette outside the
  dialog. There are no new global shortcuts.
- Set **Match case** to require matching capitalization. **Flexible spacing**
  treats each run of Unicode whitespace as one space, so a line wrap need
  not break a match. Matching is literal. It does not expand wildcards,
  remove accents, translate terms or use regular expressions.
- Use **Count changed** for any increase or decrease, **Both in one version**
  to see co-occurrence, **A disappeared** for a fall to zero or **All saved
  sources** to see even a source with no hits. A filter narrows the list
  and the jump targets. Each selected source still shows its complete chart.
- For a repeated phrase, choose an occurrence with the number field or the
  plus and minus buttons. **Take note** opens the existing review dialog
  with the selected passage and its exact location. **Read copy** opens the
  offline reader. These two actions require an actual saved page.
- **Copy citation** includes the exact match, title, full address, copy ID,
  saved date, character range and SHA-256 of the original saved text.
  Offsets start at zero. The end is excluded. They count Unicode code
  points in the stored text, before folding or spacing changes.

Each phrase can contain up to 256 characters. A and B must differ after
the selected matching rules. Matches are non-overlapping within each phrase.
The two counts are independent. For example, `ss` may match a whole `ß`
when case is ignored, but `s` cannot match half of it. No inference,
model or search index is needed. Saved order takes precedence over tied
or reversed clock times. The reader uses the existing limits of 250
copies, 120,000 characters per copy and 12 million in total.

## Bring the right copies

From the lesson choose **Try transfer**. For a real board, start from
**Evidence Trails → Transfer board**. On the receiving side, open **Data →
Guided Transfer** and inspect the two files. Both routes offer **Review gaps**.

![Review at a limit of two extra copies](gaps.png)

1. Choose **Match quotes**. The two chosen copies locate five of the six
   tram quotations, but together they show none of the six changes in
   quotation status. A change needs both neighboring versions of its source.
2. Open **Review gaps**. Choose a pair, then **Compare copies** to inspect
   the text. **Add both sides** fills just that pair. **Add latest** and
   **Add all pairs** are other manual choices.
3. Set **Extra copy limit** to 2 using the slider, number field or chart.
   Choose **Preview suggestion**. In the lesson this brings four of six
   changes along for 239 extra text characters. With four more copies all
   six changes fit. The graph shows the best achievable counts at each
   limit. Manual choices can exceed it. **Reset** clears the proposed additions.
4. Review the full contents of the checked additions. Choose **Use additions**
   to update the checkmarks. Existing selections stay checked. **Undo
   additions** restores them before your next change. Canceling the review
   leaves them alone.
5. Confirm the normal save or restore only after inspecting the selection.
   The [original transfer instructions](../trails/README.md) cover passwords,
   both archive files, the restore preview and separate undo steps.

![Four of six copies checked, with Undo additions available](transfer.png)

The planner counts quotation status changes, then latest copies. Ties favor
fewer additions, fewer characters and later positions. It cannot judge
importance, verify claims, infer missing history or see editions outside
the loaded set. The incoming review only knows the copies you supplied.
Text length is not the encrypted file size. A manually omitted copy can
contain details that matter even if every tracked quotation is unchanged.

## Compare two backups

Open the [fictional comparison](BACKUPS.html). The first file has all
six copies. The second has the four chosen above. Rows 4 and 6 of the
first file both contain the new departure time and are absent from
the second. Use **Only changed sources** to hide the unchanged station
history. **Space** toggles this filter. Expand or collapse a source
with **Enter** on its heading.

To make your own comparison, run the [source utility](../../examples/backup_review.py)
from the extracted source folder. The first command uses only fictional
data and the Python standard library. The second prints a text summary.
The third compares a plain backup with a protected one. Supply your own
local paths and choose a new output filename each time.

```powershell
python -I -S examples/backup_review.py --example --html Example.html
python -I -S examples/backup_review.py First.octopages Second.octopages
python -I examples/backup_review.py First.octopages Second.octopagesx --phrases --html Comparison.html
python -I -S examples/backup_review.py First.octopages Second.octopages --differences
```

Both inputs can be plain or protected, in either order. For protected
files, use an environment with OctoBrowse's backup dependencies and omit
`-S`. In an interactive terminal, enter each password at its own hidden
prompt. With `--phrases`, enter A and optionally B in the same way.
The search ignores case, matches spacing literally and reports counts.
The tool reads the two files directly. It never opens a browser profile
or restores a backup. It refuses to overwrite an existing report.

- **Row** counts from 1 across the entire backup. A row can have a
  different number in the other file. It has no connection to a local
  database ID.
- **C1, C2, …** label identical archived records within one source for
  this comparison. Even a changed capture time or byline makes a different
  record. Two identical copies on one side and one on the other count as
  one shared copy. No particular duplicate is singled out.
- **Shared in order** counts the largest sequence of matching copies in
  the same relative order for each source, then adds those lengths.
  For `C1 C2 C3` versus `C2 C1 C3` all three are shared, but only two
  are shared in order. The score cannot explain how a change happened.
- **Only changed sources** shows missing, added or reordered copies with
  their surrounding history. Use `--differences` to limit terminal output
  and start the HTML with this filter on. The totals still cover both
  files. **The HTML still contains every source**, including titles if
  requested. The filter is reversible and provides no redaction.

The report and terminal output show numbers and labels by default.
They omit the original text, addresses, dates, search terms and titles.
Adding `--titles` with `--html` includes one title per source in the
file. Counts, titles and filenames can reveal sensitive information.
The HTML is **unencrypted**, even when both backups are protected.
Keep it private. The comparison does not replace a full backup.

## Reopen part of a workspace

![A seven-tab workspace with an open tab and a sleeping tab](workspace.png)

1. In a standard window choose **Data → Open Missing Tabs** or use Research
   Workspaces. Save a workspace first if the list is empty.
2. Highlight a row. Read its full encoded address below the table. A
   repeated address requires a separate matching tab for each occurrence.
   Queries, fragments and even empty query or fragment markers matter.
3. Use **Only this site** to check missing entries with the same scheme,
   host and effective port. **Only this pair** checks the missing sides of
   that split. Both turn off extra copies. **Space** toggles the current
   missing row, even from another column. **All missing** and **Clear** let
   you start over.
4. When both sides are new, the saved split can be rebuilt. If one side is
   already open, **Open extra copies to pair tabs** can load it again in a
   new tab. This is off initially. Review the extra rows and final count.
   An unchecked missing tab stays unchecked.
5. Only **Open … in background** visits the selected addresses. These are
   real navigations with ordinary network and site behavior. Existing
   tabs keep their state. **Refresh** rebuilds the preview if the workspace
   or window changed. If opening stops partway through, inspect the tabs
   already added before retrying.

When a URL appears in several splits, the initial plan maximizes complete
new pairs without increasing the missing count. The browser never repurposes
an existing tab for a new split. Sleeping standard tabs can satisfy a match
without waking. Private and generated pages are excluded. Credentials in
an address, internal destinations and unsupported schemes are unavailable.
The browser also warns when the recovery limit would be exceeded. Use
**Open Alongside** or **Replace Ordinary Tabs** for the original behaviors.

## Profile, privacy and rollback

The three tools run on demand in a standard tab. They introduce no preference
or database migration. They do not opt you into Cortex, cloud summaries,
feedback or telemetry. A search does not visit a site. The browser checks
the saved collection again before using a result. If it changed, rerun the
search. Closing a review or switching away to a private tab cancels access.

**Reports are unencrypted.** Terms, dates and counts are always visible
and can identify a topic. **Include source details** adds titles, full
addresses, IDs and text hashes. Clipboard citations always include source
details. Check for sensitive queries, URL parameters and private notes
before copying or saving anything. Protect the original backup passwords
and files separately.

The [Windows downloads](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.3)
target x64 and are **unsigned**. Check the supplied SHA-256 values
against your files and expect possible Windows publisher
warnings. To try it separately, use `--timeline-demo` or `--temporary`.
A normal launch uses the usual profile. Back up Saved Pages, research
data and your closed profile before upgrading. Close the browser fully
before switching back to 4.2. Restore into a separate copy if you want
to compare an unchanged profile. A report is a reading aid and cannot be
imported as a backup.

With a trusted `SHA256SUMS.txt`, use the [PowerShell checker](../../packaging/verify_downloads.ps1)
from the source folder. Supply your own path to the downloads folder.

```powershell
.\packaging\verify_downloads.ps1 -Directory .\release
.\packaging\verify_downloads.ps1 -Directory .\release -Part Portable
```

The first command checks all three downloads. The second checks one file.
`Installer` and `Source` are also supported. The checker reads files
without launching them. A matching hash detects corruption. If the
checksum list came from the same folder, it cannot establish who built
the files.

## Integrate and reproduce

The [matching code](../../octobrowse/phrase_match.py) counts and locates
literal occurrences. The [timeline](../../octobrowse/phrase_timeline.py)
streams saved versions, stores counts and verifies the original before
returning a span. [Transfer review](../../octobrowse/transfer_review.py)
works on existing quotation tracks. [Workspace planning](../../octobrowse/workspace_plan.py)
uses saved and ordinary tab records. The [Qt adapter](../../octobrowse_ui/workspace_open.py)
rechecks the window before loading anything.

```mermaid
flowchart LR
    S[Saved copies] --> T[Phrase counts in saved order]
    T --> C[Verified original passage]
    C --> N[Review a note]
    T --> R[Review one report]
    B[Board and available versions] --> G[Review gaps]
    G --> X[Existing transfer preview]
    W[Workspace and ordinary tab list] --> P[Check missing occurrences]
    P --> O[Explicit background open]
```

The [validation guide](VALIDATION.md) lists commands, actual test environments,
performance tradeoffs and packaging limits. The [evaluation plan](PROTOCOL.md)
defines what each synthetic comparison measures.
