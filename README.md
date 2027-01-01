# Octo-browse

Octo-browse is an experimental Python + PyQt6/QtWebEngine desktop browser. It
combines a normal tabbed browser surface with power tools for notes, history,
bookmarks, page source, page saving, ad blocking, private tabs, page upscaling,
text-to-speech, voice commands, on-device and cited AI page research,
weather/news side panels, named research workspaces, a session password
scratchpad, and opt-in trusted Python automation.

## OctoBrowse 4.6 · Table Lens

[Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6.exe) ·
[Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Setup.exe) ·
[Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-source.zip) ·
[SHA-256 checksums](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/SHA256SUMS.txt) ·
[Release page](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.6)

The Windows executables are **unsigned**. Close OctoBrowse and back up your
profile before upgrading. A normal portable launch uses your usual profile.
For a disposable lesson, open PowerShell in the download folder and run
`.\OctoBrowse-4.6.exe --table-demo`.

**Both routes got better. Why did the district’s on-time rate fall from 83% to 37%?**
Open [Harbor Post](docs/tables/START.html) locally. Give April and May the same
mix of deliveries, work out which shifts added 200 g of mail, then find a tie
in the storm log. The three interactive puzzles work offline in a modern browser.
For all five exercises and the earlier field guide, extract the
[offline workshop ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Workshop.zip)
and open `OPEN.html`. To build the workshop from source, run
`python -I -S examples/table_workshop.py --output TableWorkshop` and open
`TableWorkshop/OPEN.html`. This workshop needs only Python to create its files.

**Try it in the desktop app.** From a source checkout with the existing dependencies,
run `python main.py --table-demo`. This opens two fictional pages in a disposable
profile. The ordinary browser also has **Data → Table Lens** and **Ctrl+K → Table Lens**.
Opening the tool leaves your tabs untouched until you explicitly request a read.

- Filter by a value such as `1 kg`, review blanks and repeats, then open the source
  cell behind a group subtotal.
- Use **View → Compare Pane Tables** for two public pages or open local CSV, TSV
  and `.octotable` files. Match rows by up to three fields and inspect changed,
  missing, ambiguous and equivalent values. Try a subset of changes in **Totals**.
- In **Mix Check**, compare two sets of rates using the same group shares. Inspect
  the contribution from each group and the effect of changing the mix.
- Save and recheck a local report. Reports show counts by default. A full snapshot
  includes the normalized table, even rows hidden by the current filter.

**Reproduce** a comparison with `python -I -S examples/table_lens.py --example mail`.
For 3–12 ordered files, the source companion [Between editions](docs/tables/BETWEEN.md)
can reveal a change hidden by matching endpoints. Open its [example report](docs/tables/BETWEEN.html)
locally, select **Returned** and follow the blue bag through three months.
To see whether the lead survives a change in group shares, open
[How far from a tie?](docs/tables/SHIFTS.html) locally and select **Nearest tie**.
The [Share shifts calculator](docs/tables/SHIFTS.md) works with your own two tables.

**Use a file picker.** [Table Reports](docs/tables/REPORTS.md) lets you order the
inputs, match renamed columns and check a saved HTML report. Select **Compare fields**
to see what else changed on the same row, with both original positions.
Download the separate [Table Reports EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.6/OctoBrowse-4.6-Table-Reports.exe)
for Windows x64. From source, run `python -I examples/table_reports.py`
or open [table_reports.cmd](packaging/table_reports.cmd) with the desktop dependencies.

See [measurements and limitations](docs/tables/MEASUREMENTS.md) for the table checks.
**Integrate** it with your files using the [Table Lens guide](docs/tables/README.md).
The [4.6 checks](docs/tables/VALIDATION.md) cover the 4.5 comparison, migrations,
initial failures, repeated runs and Windows packaging.
See the [4.6 release notes](RELEASE_NOTES_v4.6.md) for controls, optional download checksums and privacy boundaries.

## OctoBrowse 4.5 · Page Map, Revision Map and Tab Journey

[Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5.exe) ·
[Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5-Setup.exe) ·
[Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5-source.zip) ·
[SHA-256 checksums](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/SHA256SUMS.txt) ·
[Release page](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.5)

Both Windows downloads are **unsigned**. Close OctoBrowse and back up
your profile before upgrading. A normal portable launch uses your usual
profile. For a temporary lesson, open PowerShell in the download folder
and run `.\OctoBrowse-4.5.exe --map-demo`.

**What happened between two identical notices?** In the fictional Ridge
Line guides, a glass carriage vanishes for two editions and returns. Two
other paragraphs swap places without changing a word. Open
[Ridge Line](docs/maps/RIDGE.html) **locally** and choose **Carriage**
or **Order**. The six editions, diagrams and controls work offline
without installing OctoBrowse.

To start the same lesson from source, install the
[dependencies](#install) and run `python main.py --map-demo`. On
Windows you can also use [try_map.cmd](packaging/try_map.cmd).
Choose **Next stop** twice, then **Review pairs** to inspect the two
ways of lining up the guides. **Explore six saves** opens the same
material in Revision Map.

In **Revision Map**, select the glass carriage and open **Reading plan**.
You can cover all nine changed paragraphs in five of the six saves. Try
**This paragraph only** to see why three visits are enough for the
carriage. **Include saves** lets you pick the dates you care about.
Compare your current visits with the shortest plan through all your
choices, then use **Show in map** to follow it. The library stays intact.
You can also [try all 64 choices offline](docs/maps/STOPS.html) and
check your stops against the shortest plans.

![Two editions of the Ridge Line guide in a split, linked at matching passages](docs/maps/ridge.png)

Press **Ctrl+K** in a standard tab to find the four new commands.

| Command | What you can do |
| --- | --- |
| **Page Map** | Find a heading, pin a passage and jump back to the same occurrence without leaving the page. |
| **Match Pane Scrolling** | Line up common passages in split panes. Review crossing matches, skip ties or pair passages yourself. |
| **Revision Map** | Trace exact passages through saved versions. Plan which copies to inspect, compare the surrounding text and check a local report. |
| **Tab Journey** | Search this tab’s Back and Forward list. Find a repeat visit or a change of origin and choose which entry to revisit. |

The ordinary split link, per-tab Find, page comparison, saved-page search
and existing shortcuts remain available. Maps are temporary. A jump may
trigger a site's normal loading behavior. Review both passages when
matching pages, especially when the order or meaning has changed.

[Browse all 13 offline examples](docs/maps/START.html) ·
[Walkthrough and keyboard controls](docs/maps/README.md) ·
[Interactive scrolling comparison](docs/maps/PAUSES.html) ·
[Measurements and limits](docs/maps/VALIDATION.md) ·
[4.5 release notes](RELEASE_NOTES_v4.5.md)

## OctoBrowse 4.4 · Number Trails and Link Basket

[Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/OctoBrowse-4.4-Setup.exe) ·
[Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/OctoBrowse-4.4.exe) ·
[Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/OctoBrowse-4.4-source.zip) ·
[SHA-256 checksums](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/SHA256SUMS.txt) ·
[Release page](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.4)

Both Windows downloads are **unsigned**. Close OctoBrowse and back up your
profile before upgrading. A normal launch opens your usual profile, even
from the portable EXE. The lesson below uses a temporary profile.

### Try the island crossing

**Did the ferry get faster?** Extract the source ZIP and open
[docs/numbers/ISLAND.html](docs/numbers/ISLAND.html) locally in a browser.
Pick a notice, read its original wording and move the time limit. No install,
account or internet connection is needed.

With the [desktop dependencies](#install) installed, run
`python main.py --numbers-demo`. On Windows you can also use
[try_numbers.cmd](packaging/try_numbers.cmd) from the source folder or run
`.\OctoBrowse-4.4.exe --numbers-demo` in PowerShell from the portable EXE's
folder. Choose **Select only**
and **Number Trails**. **Next crossing** takes you to the change from
90 to 75 minutes. Pin it and press **End** on the chart to compare it
with the last notice. The two gaps keep the missing and repeated fields visible.

![A pinned comparison of 75 and 55 minutes across two gaps in the saved notices](docs/numbers/crossing.png)

In a standard tab, press **Ctrl+K** and search for either tool.

- **Number Trails** finds labelled amounts in saved copies. Sort fields
  by changes, compare the latest readings, follow one source or attach a
  note to an exact passage. Preview a report and check its bytes later.
  [Sample HTML report](docs/numbers/CROSSING.html)
- **Link Basket** brings tabs, saved pages, pasted links and workspaces
  into one temporary list. See which tabs are missing and which pages
  have offline copies. Preview optional campaign tag edits and undo them.
  Review full destinations before opening anything. You can also save a
  new workspace or export an offline reader.

The source ZIP also includes [Between backups](docs/numbers/BETWEEN.html).
It shows which sources gained copies, where a field changed and whether
it returned to its starting value. Run it directly on two backups
[without importing them](docs/numbers/README.md#compare-two-backups).

### What the checks showed

The changes kept all 925 previous tests and added 90. Four Python
and Qt combinations passed all 1,015. On a 12-million-character
fixture, selecting 20 of 250 saved copies reduced peak Python
allocations from 12.85 to 0.34 MiB. Scanning the whole collection
also used less memory, with a small time cost. See the
[paired results and limitations](docs/numbers/VALIDATION.md#memory-and-speed-when-selecting-saved-pages).

### Reproduce the exercise

The first three commands use the Python standard library alone. The last
one uses Qt to run the restore, undo, link review and report checks in a
disposable profile.

```bash
python -I -S -B examples/number_trails.py --example --check docs/numbers/CROSSING.html
python -I -S -B examples/ferry_workspace.py --check
python -I -S -B examples/check_number_trails.py --verify
python -I -B examples/check_ferry_workspace.py
```

### Integrate with saved research

Start from a selection in **Saved Pages**, or choose **With saved copies**
in **Link Basket**. Reports omit source details by default. Review all
copied text, query strings and unencrypted exports for private data.
These tools use the existing saved text and workspace formats. They do
not enable Cortex, cloud summaries or background visits.

See the [illustrated workshop and Python API](docs/numbers/README.md),
[measurements and limits](docs/numbers/VALIDATION.md) and
[4.4 release notes](RELEASE_NOTES_v4.4.md).

## OctoBrowse 4.3 · Phrase Timeline

[Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/OctoBrowse-4.3-Setup.exe) ·
[Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/OctoBrowse-4.3.exe) ·
[Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/OctoBrowse-4.3-source.zip) ·
[SHA-256 checksums](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/SHA256SUMS.txt) ·
[Release page](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.3)

Both Windows downloads are **unsigned**. Back up your data and close
OctoBrowse before upgrading. A normal launch uses your existing profile,
including when you run the portable EXE.

**When did the wording change?** Open **Data → Phrase Timeline** and
choose **Try the tram example**. Select the second column to see the last
departure move from 23:40 to 23:15. Both highlighted passages come from
the saved text. The example uses fictional pages and works offline.

![The original and revised departures in Phrase Timeline](docs/timeline/phrases.png)

Try the [interactive field guide](docs/timeline/TIMELINE.html) in a browser
after extracting the source ZIP. With [dependencies installed](#install),
run `python main.py --timeline-demo` for a disposable profile. On Windows
you can also run `.\OctoBrowse-4.3.exe --timeline-demo` in PowerShell or
use [try_timeline.cmd](packaging/try_timeline.cmd).

- **Follow a phrase.** Start from a selection in Saved Pages or a quote
  in Evidence Trails. Find a disappearance, a return or a switch between
  two phrases. Step through repeated matches, take a note on the right
  occurrence or review an offline report for one source.
- **Review a transfer.** From the example choose **Try transfer → Review
  gaps**. With room for two more copies, which changes can you keep?
  Inspect the suggestion, add copies or undo the additions. The original
  selection presets and both backup formats still work.
- **Resume a workspace.** Open **Data → Open Missing Tabs**. Check
  which pages are already open or sleeping. Choose one site, one saved
  pair or any missing tabs. Only the final button loads pages. The new
  tabs open in the background.
- **Compare two backups before restoring.** Open the [sample comparison](docs/timeline/BACKUPS.html)
  or run the [source utility](docs/timeline/README.md#compare-two-backups)
  to see shared copies, changes in order and optional phrase counts.
  Plain and password-protected backups can be compared together.

Use **Ctrl+K** to find either new command. See the
[illustrated walkthrough](docs/timeline/README.md),
[4.3 notes](RELEASE_NOTES_v4.3.md), [measurements and compatibility
checks](docs/timeline/VALIDATION.md) and [evaluation plan](docs/timeline/PROTOCOL.md).
Version 4.3 keeps the existing profile and backup formats.

## OctoBrowse 4.2 · Evidence Trails

[Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/OctoBrowse-4.2-Setup.exe) ·
[Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/OctoBrowse-4.2.exe) ·
[Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/OctoBrowse-4.2-source.zip) ·
[SHA-256 checksums](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/SHA256SUMS.txt) ·
[Release page](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.2)

The last tram used to leave at 23:40. Your note still says
23:40. Which saved edition moved the departure to 23:15? **Data → Evidence
Trails** checks each quotation on a research board against the copies you
already have. Choose **Changes** to read the two editions side by side.

![The saved Friday and Saturday timetables, with the changed minutes highlighted](docs/trails/changes.png)

### Try the tram lesson

Extract the source ZIP and open [the interactive guide](docs/trails/TRAM.html)
in a modern browser, or [install dependencies](#install) and run
`python main.py --trails-demo`. On Windows you can also use
[try_trails.cmd](packaging/try_trails.cmd) or `.\OctoBrowse-4.2.exe --trails-demo`
with the portable EXE. The demo uses a temporary profile and fictional articles.
No account, API key or network access is needed.

1. Switch between **Last match** and **Current**. Follow **Late tickets**
   to see a rule disappear and return.
2. Choose **Transfer board → Match quotes**. Two older copies contain five
   of the six quotations. The corrected timetable is missing.
3. Choose **Keep changes** to bring the correction along. Review what each
   file includes before you decide whether to save a transfer.

See [which days travel with a board](docs/trails/TRANSFERS.html) in the
offline comparison. Pick a rate of change and switch between transfer
options. The calendar shows how much evidence each choice keeps.

**Want to try restoring a backup without touching your usual profile?** Run
`python main.py --temporary`, `.\OctoBrowse-4.2.exe --temporary` or
[try_temporary.cmd](packaging/try_temporary.cmd). Select **Guided Transfer**,
inspect the imported board and close the window to review what will go away.
This uses a separate on-disk profile. Downloads, exports and activity on
websites can persist. Read [what happens on exit](docs/trails/README.md#try-a-restore-in-a-temporary-session).

In your regular browser, **Data → Guided Transfer** previews both backups together.
**View → Tab Organizer** previews and undoes a new order for selected background
tabs. If you use the optional Cortex Lab, **Explore → Save quote** moves a
passage into a board after you review it. Library search now keeps a bounded
set of the best results as it scans matches. The search order and index
format stay the same.

In the [final paired tests](docs/trails/VALIDATION.md#final-paired-measurements),
17 searches across 5,000 fictional records took 75% less time with FTS5
and 58% less with LIKE at the paired median. Some workloads were slower.
See [the measurements](docs/trails/RESULTS.md#library-search) for details.

See the [illustrated guide](docs/trails/README.md),
[4.2 notes](RELEASE_NOTES_v4.2.md), [measurements](docs/trails/RESULTS.md)
and [compatibility checks](docs/trails/VALIDATION.md). Both Windows downloads
are **unsigned**. Normal launches use your regular profile. Back up notes,
boards and saved pages before upgrading. The 4.1 downloads remain available below.

## OctoBrowse 4.1 · OCTO-CORTEX

[Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.1/OctoBrowse-4.1-Setup.exe) ·
[Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.1/OctoBrowse-4.1.exe) ·
[Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.1/OctoBrowse-4.1-source.zip) ·
[SHA-256 checksums](https://github.com/kai9987kai/Octo-browse/releases/download/v4.1/SHA256SUMS.txt) ·
[Release page](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.1)

Both Windows downloads are **unsigned** and may trigger SmartScreen.
The installer sets up OctoBrowse for the current user. The portable EXE
runs without installation and unpacks its runtime into temporary storage.
Both use your normal OctoBrowse profile unless you start a temporary demo.

Two reports on one harbor survey disagree by five nests. A third repeats
one of them. Find the quoted counts, see how the boundaries differ and
decide what to check next. The new **Cortex Research Lab** runs offline
on sources you select. It starts off and requires no API key.

![The two reports side by side with their original source references](docs/images/harbor-compare.png)

### Try

Run `.\OctoBrowse-4.1.exe --cortex-demo` with the portable download.
From source, [install dependencies](#install) and run `python main.py --cortex-demo`
or use [try_cortex.cmd](packaging/try_cortex.cmd) on Windows. This lesson
has a temporary profile. For your own public articles use **Data → Cortex
Research Lab** or **Ctrl+K**, then type `Cortex`. Choose **This page** or
**Saved copy**. Explore the original order, switch to Cortex, inspect
passages, compare versions and try a reversible reading preview.
Closing the Lab clears the session. Votes and saved preferences need
separate opt-ins.

To see why a passage moved, choose [Compare rankings…](docs/cortex/REVIEW.md).
Filter to changed positions, inspect the exact wording and jump back to that
passage. Your question, comments and inspection history stay in place.

For a question with two parts, try [Two questions](docs/cortex/TWO_QUESTIONS.md).
Type both questions in **Explore**, choose **Review two questions…** and
confirm the split. The Lab alternates matches for A and B on the same
passages. Reprints stay available for side-by-side review.

### Reproduce

```powershell
python -I -S -B examples/cortex_lab.py --check
python -m research.cortex.reproduce
python -S -B -m research.cortex.serving --check
python -S -B -m research.cortex.reprints --verify docs/cortex/validation
python -S -B -m research.cortex.two_questions --verify docs/cortex/validation
python -m research.cortex.report --check
python -m unittest discover -s tests
```

On [384 held-out SQuAD questions](docs/cortex/RESULTS.md) the deterministic
Cortex order raised mean nDCG@10 from 0.823 to 0.894. Experimental PICO
scored 0.874. This measures where a labeled paragraph appeared. The
original order remains the default. Open the [interactive comparison](docs/cortex/REPORT.html)
from the unpacked source. See [all results](docs/cortex/TABLES.md),
[desktop CPU and memory checks](docs/cortex/WORKER.md),
[finding two passages among reprints](docs/cortex/REPRINTS.md),
[the missing-article control](docs/cortex/TWO_QUESTIONS.md),
[Windows checks](docs/cortex/LEDGER.md) and [known limits](docs/cortex/MODEL_CARD.md).

### Integrate

[Use the pure Python API](docs/cortex/README.md#integrate) with immutable
documents, bounded workers and exact source spans. The optional
[C99 adapter](native/cortex/README.md) accepts only the pinned model.
The desktop app and source work without a compiler, GPU or training tools.
See [installation, privacy and rollback](docs/cortex/README.md),
[reproduction instructions](docs/cortex/REPRODUCE.md) and
[4.1 notes](RELEASE_NOTES_v4.1.md). The earlier 4.0 preview and 3.9
downloads are listed below.

## OctoBrowse 4.0 development preview

Collect passages from different tabs on one board, then check which quotes
still appear in your saved copies. Open an earlier version at the passage,
read it offline and export the cards you want to share.

![Research board with three highlighted passages and a fourth card from another report](docs/images/research-boards-4.0.png)

**Try it in a temporary profile.** Run `python main.py --research-demo`
after [installing the dependencies](#install), or open
[try_boards.cmd](packaging/try_boards.cmd) on Windows. The sample starts
with two local field reports and four cards. Choose **Review** and find
the lost match. **Quote history** shows where the passage was last saved.
Files you choose to download or export will remain on disk.

| Shortcut | Action |
| --- | --- |
| Ctrl+Alt+R | Open Research Boards beside the page |
| Ctrl+Alt+H | Save the selected passage as a linked note on the current board |
| Ctrl+Alt+N | Write a note with a quote and optionally add it to a board |
| F9 | Read the current page with a paragraph guide and searchable passages |
| Alt+Up / Alt+Down | Move between passages in Reader View |
| Ctrl+K | Find a command by name, keyword or shortcut. Use Ctrl+D in the palette to pin it |
| F1 | Search, run or copy the current keyboard shortcuts |
| Ctrl+Alt+B | Back up Saved Pages with optional password protection |

Use **Data > Research Backup** to protect notes and boards separately.
See the [illustrated guide](docs/research-boards.md), an exported
[HTML board](docs/examples/sample-board-4.0.html) or
[print sample](docs/examples/sample-board-4.0.pdf), the
[4.0 changes](RELEASE_NOTES_v4.0.md) and [local checks](docs/validation/4.0.md).

## Previous Windows release 3.9

[Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/OctoBrowse-3.9-Setup.exe) ·
[Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/OctoBrowse-3.9.exe) ·
[Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/OctoBrowse-3.9-source.zip) ·
[SHA-256 checksums](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/SHA256SUMS.txt)

Both Windows downloads are unsigned. The installer sets up OctoBrowse for
the current user. The single-file EXE unpacks about 480 MB into temporary
storage on each launch. Both use your normal OctoBrowse profile.

Find a phrase across open pages and read two of the results side by side.
Compare the exact wording, then jump from a difference to the passage in
each live tab. You can also back up the whole Saved Pages collection,
review incoming versions and restore only the sources you choose.

![Two live field reports in an OctoBrowse split, with independent addresses and form drafts](docs/images/split-view-3.9.png)

**Try a temporary demo.** From a source checkout with the dependencies
installed, open [try_demo.cmd](packaging/try_demo.cmd) on Windows or run
`python examples/compare_tabs.py`. Two local articles open side by side.
Choose **Find sandpipers**, **Compare text** or **Try restore**. The demo
uses a fresh profile. Files you deliberately export remain on disk.
See the [demo walkthrough](docs/comparing-tabs.md#try-the-sample-workspace).

| Shortcut | Action |
| --- | --- |
| Ctrl+Shift+E | Pair two tabs, open a new tab beside this one or end a split |
| Ctrl+Shift+Space | Focus the other pane |
| Ctrl+Alt+F | Find a phrase across loaded web tabs, optionally only this split |
| Ctrl+Shift+X | Align the two panes and filter differences or shared text |
| Ctrl+Alt+B | Create or review a Saved Pages backup, restore sources and undo the last restore |

See the [illustrated guide](docs/comparing-tabs.md),
[validation results](docs/validation/3.9.md) and
[3.9 release notes](RELEASE_NOTES_v3.9.md). The earlier
[3.8 release](https://github.com/kai9987kai/Octo-browse/releases/tag/v3.8)
remains available.

## New in 3.8

Save the readable text of a page, find an older passage after the site
changes, and compare saved versions with your notes. Research Workspaces
shows which sources you can read offline and checks quotes against the latest
saved text without reopening the sites. Choose specific versions and optional
notes to make a self-contained, printable [offline reader](docs/examples/shorebird-reader.html).

![OctoBrowse dashboard in dark mode with the workspace rail and library search](docs/images/dashboard.png)

| Shortcut | Action |
| --- | --- |
| Ctrl+Alt+S | Review and save the current standard web page as searchable text |
| Ctrl+Shift+Y | Read, compare, export or delete saved versions |
| Ctrl+Shift+F | Search the library, including the full text of saved revisions |
| Ctrl+Shift+A | Switch tabs, filter duplicates, pin, mute or reopen a closed tab |
| Ctrl+Shift+B | Switch between a labelled and icon-only workspace rail |
| Ctrl+F, F3, Shift+F3 | Find in this tab, move forward or move backward |
| Ctrl+Shift+S | Save the existing MHTML snapshot and its provenance sidecar |

See the [illustrated workflow guide](docs/saved-pages.md),
[print example](docs/examples/shorebird-reader.pdf), [local validation results](docs/validation/README.md)
and [3.8 release notes](RELEASE_NOTES_v3.8.md).

## Entry points

- `main.py` is the maintained application.
- `alpha.py` is now a compatibility launcher that starts the same maintained
  app. The previous alpha-only features were merged into `main.py`.

## Key features

- Follow quotations through saved versions on a research board, inspect
  changes, choose which copies to keep and preview a two-file transfer.
- Reorder selected background tabs by site, board, title or recent use with
  a preview and undo. Find the new tools by name in **Ctrl+K**.
- Tabbed browsing with movable/closable tabs, dynamic page titles, Ctrl+Tab /
  Ctrl+1-9 tab navigation, and per-tab audio mute.
- Pair tabs in the same profile. Drag, stack, swap or balance the panes.
  Right-click a web link, bookmark, reading-list item or history entry to
  open it alongside an unpaired tab. Optional linked scrolling follows the
  relative vertical position on each page until navigation.
- Standard sessions and workspaces remember complete pairs, layout, pane
  order and divider position. Private pairs stay in the current window.
- **Find across tabs** scans readable text on request without waking
  sleeping tabs. Preview matching passages and select two results to pair.
  **Compare pane text** aligns two independently loaded pages. It can find
  the opening words of a selected row in each page.
- **Saved Pages backup** writes all readable versions, source details and
  dates in the original plain `.octopages` format or, in 4.0, a
  password-protected `.octopagesx` file. Inspect the text, preview
  differences, merge missing copies and undo the last restore. Existing
  sources keep their current version by default.
- **Research Boards** arrange notes into evidence, questions, ideas and
  follow-ups. The same note can appear on several boards. Locate a quote
  on a live source, check changes across local versions and export selected
  cards as Markdown or printable HTML. Research Backup saves boards and notes
  together in a password-protected `.octoresearch` file.
- **Reader View** opens readable text from the current tab or any saved
  version. Adjust type, spacing, width and colors, follow a paragraph at a
  time and use a highlighted passage to make a note with the source address.
- A searchable tab switcher groups open tabs by the current profile. Find
  duplicates, playing or muted tabs, pinned tabs and sleeping tabs. Reopen
  one of the last 20 standard tabs with its position, pin, mute and zoom.
- Activity-safe background-tab hibernation uses Qt's recommended lifecycle
  state, skips pinned tabs and pages with active content or forms, and reloads
  discarded tabs automatically when reselected.
- Named Research Workspaces save ordinary tabs, order, active position, and
  pinned state; workspaces can be reopened alongside the current session,
  restored as a replacement, searched from Library Search, or exported as
  Markdown or as a research pack containing matching notes. Private tabs are
  never captured.
- A workspace can also be reviewed offline. Repeated tabs share one source
  check, and you can read a saved copy or copy a report of addresses and
  counts. Selecting a different workspace cancels pending checks.
- **Export offline reader** combines chosen versions into a printable HTML
  file with a table of contents for multiple sources. Preview the text and
  choose whether to include notes for each address. Notes start unchecked.
  The document is unencrypted, contains no scripts and needs no server.
- Selection-anchored Research Notes (`Ctrl+Alt+N`) preserve source title, URL,
  quoted evidence, commentary, timestamps, and kind in a versioned bounded
  format. Legacy notes migrate automatically; notes can be viewed, edited,
  copied as Markdown, deleted, and exported with a workspace. Private-tab and
  internal-page content is rejected by the shared persistence path used by the
  UI, AI summaries, and plugins.
- Quote Check revisits saved selections and on-device summary sentences against
  the currently loaded source (Data > Check Saved Quotes, the command palette,
  or a note's Check Quotes button). It checks complete quotes and reports exact,
  whitespace-normalized, ambiguous, or missing text with current context.
  Anchors survive saving and editing notes; source/profile mismatches and
  navigation during extraction cancel the action. Checks run locally and are
  observations of text presence, not factual verification.
- Verifiable Offline Snapshots (`Ctrl+Shift+S`) save the complete active page
  as one portable MHTML archive, then create an adjacent provenance sidecar
  with the source, capture time, runtime versions, byte size, and SHA-256.
  Verification runs off the UI thread and rejects unsafe sidecar paths or
  modified archives. Private-page capture requires an explicit disk-persistence
  warning and never enters standard download history. The sidecar provides
  local integrity checking, not signer authentication.
- A shared, bounded readability pipeline prefers visible semantic
  `<article>`/`<main>` content, removes navigation, advertisements, dialogs,
  and other page furniture, and safely falls back to bounded plain text. It
  runs in Qt's isolated Application World and returns text rather than
  untrusted HTML. Reader View, Page Insights, Read Aloud, cited summaries, and
  page Q&A now use the same document-bound extraction result.
- Frecency-ranked address suggestions (Mozilla-style visit-count x recency
  scoring) backed by titled history entries with visit counts and timestamps.
- Configurable default search engine: Google, DuckDuckGo, Bing, Brave, or
  Startpage.
- HTTPS-only mode, Global Privacy Control through both `Sec-GPC` and
  `navigator.globalPrivacyControl`, optional legacy DNT, and an optional strict
  third-party cookie/storage filter.
- Per-site permission prompts (camera, microphone, location, notifications)
  now respect Qt's real permission lifetimes: persistent standard-profile
  choices can be reviewed and reset, while camera, microphone, screen, and
  private-tab choices are never written to OctoBrowse settings.
- Clickable Site Trust Center with exact origin/profile state, honest HTTPS
  wording, per-site tracker and popup counts, permission state, and shortcuts
  to content controls. Gesture-driven new windows open as tabs while automatic
  script popups are blocked.
- A named persistent standard profile retains normal site logins, storage,
  and cache across restarts. Private tabs remain isolated in a separate
  off-the-record profile with separate privacy telemetry.
- A non-executing Manifest V3 inspector audits extension folders and ZIPs for
  required and optional API/host access plus content-script matches. It rejects
  legacy manifests, unsafe ZIP paths, duplicate entries, and oversized packages
  before any code can run.
- Per-tab Find with a live match counter and case toggle, HTML5 fullscreen for video players, built-in PDF
  viewer, and render-process crash auto-recovery.
- Cleaner browser chrome with a compact navigation toolbar, left workspace rail,
  full menu bar, status badges, a command palette (`Ctrl+K`), and in-page find
  (`Ctrl+F`).
- Dashboard tab with recent history, bookmarks, todo counts, weather status,
  shortcuts, saved-tab counts, downloads, ad-block stats, and clickable action
  tiles for the main browser workspaces.
- Feature Audit page for checking that merged main/alpha-era features and newer
  Octo Browser capabilities are present.
- Transactional SQLite/FTS5 Library Search (`Ctrl+Shift+F`) for fast ranked
  search across ordinary open tabs, history, bookmarks, reading-list items,
  research-note titles/quotes/commentary, tasks, and workspaces. Filter by
  collection and search every version in Saved Pages. Unchanged metadata
  rows are reused. Search falls back when FTS5 is unavailable and excludes
  private tabs.
- Smart address commands: `octo:dashboard`, `octo:identity`, `octo:tabs`,
  `octo:features`, `octo:library`, `octo:downloads`, `octo:reading`,
  `octo:history`, `octo:bookmarks`, `octo:todos`, `octo:notes`,
  `octo:permissions`, `octo:extensions`, `octo:workspaces`, `octo:saved`,
  `octo:switch`, plus bang searches
  like `!yt`, `!gh`, `!w`, `!maps`, `!news`, `!pypi`, and `!mdn`.
- Address-bar autocomplete for Octo commands, bang searches, history,
  bookmarks, and reading list items.
- Standard and private tabs. Private tabs use a separate off-the-record
  `QWebEngineProfile`.
- Ad and tracker blocking through `QWebEngineUrlRequestInterceptor`, with
  O(host-labels) suffix matching, an expanded tracker domain list, and an
  in-session privacy report covering blocks and HTTPS upgrades.
- EasyList-compatible filter list support: `||domain^` rules, path-level `@@`
  exceptions, hosts-file lines, wildcard/separator patterns, resource-type
  options, inverse types, and first/third-party constraints. Literal-token
  indexing keeps matching fast. Lists load from Tools > Update EasyList or an
  imported Adblock-format file and refresh weekly.
- Network filters support `$domain=include.example|~exclude.example`, using the
  initiating frame's origin where Qt exposes it. Cosmetic element-hiding rules
  (`##selector`) support included/excluded domains and exact-selector `#@#`
  exceptions. Subscription updates and toggling blocking refresh existing tabs,
  including removing stale injected CSS when a page becomes excepted.
- Trusted Python automation API: plugins are Python files with a `MANIFEST`
  and `activate(api)` entry point. Declared capabilities document intended API
  use, but arbitrary Python cannot be sandboxed in-process. Execution is off by
  default and requires explicit Developer Mode; only run code you trust. See
  `examples/page_word_count.py`.
- `examples/mv3_hello` is a permission-free package for verifying the Manifest
  V3 inspector without contacting the network.
- SQLite-backed browsing history (one upsert per visit instead of rewriting a
  JSON blob), with automatic migration from the old format.
- Download manager with pause/resume/cancel, open file/folder actions, and a
  persistent download history.
- Per-site content controls: disable JavaScript or image loading for chosen
  sites (Tools > Site Controls). Standard choices persist; private-tab choices
  stay in memory and never enter the settings file.
- Persistent settings, workspaces, bookmarks, versioned research notes, and
  todos stored as JSON under the platform app-data directory. History lives in
  `history.sqlite` and the rebuildable unified-search index in
  `library.sqlite`; API keys use the OS credential vault through `keyring` when
  available.
- Saved Pages keeps reviewed text, address, title, byline, extraction details
  and time in a separate, unencrypted `saved-pages.sqlite` file. There is no
  automatic capture. The limits are 120,000 readable characters per copy,
  250 copies and 12 million readable characters overall. Use **Data > Saved
  Pages** to remove copies. Clearing history leaves them intact.
- Crash-resilient, versioned session restore preserves as many as 50 standard
  tabs, including order, duplicate URLs, titles, pinned state, and the active
  position, with an atomic 30-second autosave. Legacy URL-only sessions migrate
  automatically and closing all ordinary tabs persists an empty session.
- Reopen recently closed tabs with `Ctrl+Shift+T`.
- Download handling with a save prompt, progress state, and downloads panel.
- Persistent reading list panel for pages to revisit later.
- User-initiated target-blank and popup-style requests open as normal tabs;
  script-only popup requests are blocked per tab.
- Sidebar panels for structured research notes, calendar, todos, history,
  news, bookmarks, and extension code. Page-aware AI chat has its own focused
  dialog.
- Page tools: save page HTML, save and verify complete MHTML research snapshots,
  view source, open current page in a new tab, semantic reader view, article
  insights,
  screenshot saving, upscaled screenshot preview, native PDF export, zoom controls,
  duplicate tab, copy URL, copy Markdown link, tab overview, browser identity,
  site info, custom user agent, themes, and fullscreen.
- Native Qt WebEngine identity avoids contradictory User-Agent and Client Hint
  spoofing; the identity page reports the actual Chromium runtime and security
  patch base. A custom User-Agent remains available for compatibility testing.
- On-device page summaries need no API key and no network. They run in-process
  with only the standard library, are deterministic, and quote the page
  verbatim with source offsets, so a bullet can always be checked against the
  text it came from and nothing can be invented. Because no data leaves the
  process they work in private tabs with no consent prompt.
- Optional OpenAI summaries and page Q&A select relevant labelled excerpts,
  require evidence citations, isolate untrusted page instructions, set
  `store=False`, and require per-use consent before sending private-tab text.
- Optional weather and news fetches run off the UI thread, with timeouts.
- Python automation is treated as trusted local code. A reduced-builtins path
  helps prevent accidents, while the full-access path retains an explicit
  warning; neither path is presented as a security sandbox.

## Requirements

- Python 3.10+
- PyQt6 and PyQt6-WebEngine 6.8+ (modern permission APIs)
- See `requirements.txt` for the full dependency list.

Optional system/runtime notes:

- Voice commands usually require a working microphone and PyAudio support for
  `SpeechRecognition`.
- Text-to-speech uses the cloud-based `gTTS` service off the UI thread, opens
  the generated audio with the OS, and removes its temporary file. Private-tab
  text is sent only after confirmation on every use.
- Weather needs an OpenWeather API key.
- News needs a NewsAPI key.
- Cloud AI features need an OpenAI API key. On-device summaries do not.
- `openai`, `gTTS`, `SpeechRecognition`, `requests` and `cryptography` are
  imported on first use rather than at startup, so a session that never opens
  those features never pays for them.

## Install

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

The compatibility launcher still works:

```bash
python alpha.py
```

## Building the Windows release

The one-command release pipeline compiles and tests the source, builds both
application formats and checks versions, modules, icons and QtWebEngine
resources. It compares each application code object with the current source
and verifies the bundled assets, runtime files and Python library members.
Both frozen applications run startup, offline workflow, research boards,
Evidence Trails, temporary profile, Phrase Timeline, Number Trails and
Cortex lesson tests. The pipeline then builds the Inno Setup installer and writes
SHA-256 checksums and a JSON build manifest.

```powershell
# Requires Inno Setup: winget install --id JRSoftware.InnoSetup
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_release.ps1
```

The release outputs are:

- `release\OctoBrowse-<version>.exe`: standalone portable x64 executable.
- `release\OctoBrowse-<version>-Setup.exe`: per-user installer with shortcuts,
  upgrade handling, Add/Remove Programs registration, and an uninstaller.
- `release\SHA256SUMS.txt` and `release\build-manifest.json`: integrity and
  provenance records.
- `dist\OctoBrowse\OctoBrowse.exe`: onedir application used by the installer;
  it requires the adjacent `_internal` folder and is not standalone.

Individual stages remain available as `build_app.ps1`, `build_portable.ps1`,
`build_inno.ps1`, and `verify_release.ps1`. The IExpress builder is retained as
a clearly named fallback package when Inno Setup is unavailable.

Run `verify_release.ps1 -BuildInstaller` to finish a build from both frozen
application formats. Omit `-BuildInstaller` to check an existing installer.
The portable EXE unpacks the runtime on each launch. The verification script
checks available space on the temporary drive before each portable test.
If necessary, point `TEMP` and `TMP` to a folder with room for the extracted
files and a temporary browser profile.

For parallel local versions, `-VersionedReports` on the build or verification
script prefixes the two reports with `OctoBrowse-<version>-`. This leaves
earlier release reports intact. To produce an additional source ZIP and
checksum from a clean Git checkout, run the following after verification.

```powershell
python packaging\build_source.py --manifest release\build-manifest.json
```

Pass the prefixed manifest path when using versioned reports. For a local
preview, review `git status` first and add `--preview` to include untracked
project files. The builder checks paths, archive bytes, and the application
file hashes in the supplied manifest. Add `--verify` to compare an existing
ZIP and its checksum with the same source tree without writing either file.

Before publishing, check the two executable hashes, versions and byte counts
against the reports. Add `-IncludeSource` to check and include the source ZIP
and its companion checksum. Supply `-VersionedReports` for prefixed reports.
The following command only reads local files.

```powershell
powershell -ExecutionPolicy Bypass -File packaging\publish_release.ps1 -CheckOnly -IncludeSource
```

To publish a GitHub release (requires an authenticated `gh auth login`):

```powershell
powershell -ExecutionPolicy Bypass -File packaging\publish_release.ps1
```

The publication command accepts the same `-IncludeSource` and
`-VersionedReports` options. The binaries are unsigned unless the build
uses a code-signing certificate. The manifest records the Authenticode status.

## Configuration

You can configure keys in the Settings dialog, or set environment variables
before launching:

```bash
OPENAI_API_KEY=...
OCTOBROWSE_OPENAI_MODEL=gpt-5.6-luna
OPENWEATHER_API_KEY=...
NEWS_API_KEY=...
```

API keys entered in the app are stored in the operating-system credential
vault through `keyring`. If no usable keyring backend exists, OctoBrowse falls
back to the legacy JSON fields and the Settings dialog should not be treated as
a secure vault on that system.

## Security notes

- Local research data remains readable in the profile. Use the
  [4.0 backup guide](docs/research-boards.md#move-your-research-to-another-profile)
  to create protected copies. A site may detect highlights. Close the board
  or turn off **Show highlights** before opening a sensitive page. The
  profile remembers this choice. **Locate once** temporarily marks only
  the selected card on the current page.
- Python plugins and the extension lab run in-process as trusted automation.
  They are disabled by default behind Developer Mode. Manifest permissions and
  reduced builtins are usability guardrails, not a security boundary.
- The trusted extension action runs code with full Python access and should be
  treated like running a local script.
- The session password scratchpad is in-memory only. It is not a persistent
  password manager.
- Private tabs share a separate off-the-record profile for the current app
  session; none of that profile's storage is made persistent. This prototype
  should not be treated as a hardened privacy browser.
- The Manifest V3 inspector does not install or execute extension code. Native
  extension runtime support remains disabled until the underlying Qt/PyQt
  enablement path is stable on supported Windows builds.
- Read Aloud uses Google Text-to-Speech. Standard pages are sent when the action
  is invoked; private pages require an explicit confirmation every time.
- The filter engine implements a practical subset of Adblock Plus syntax;
  advanced procedural cosmetic and scriptlet rules are still skipped, so
  coverage remains below a full uBlock Origin.

## Architecture map

- [Evidence Trails](docs/trails/README.md#how-it-fits-together) uses the
  existing quotation matcher, board and saved-page stores. The Qt windows
  load on demand. `octobrowse/trail_changes.py` indexes changes between
  adjacent copies, and `trail_pack.py` chooses versions for a transfer.
- `octobrowse/tab_order.py` plans moves within eligible positions.
  `octobrowse_ui/tab_moves.py` checks the live strip before moving or undoing.
- `OctoBrowse(QMainWindow)`: main window, toolbars, tabs, sidebars, actions.
- `OctoRequestInterceptor`: ad/tracker blocking, HTTPS-only upgrades, and
  Global Privacy Control headers with per-session stats.
- `octobrowse/filtering.py` / `FilterParseWorker`: testable EasyList-subset
  parsing and indexed matching, parsed off the UI thread.
- `octobrowse/public_suffix.py`: committed offline Public Suffix List subset
  giving registrable-domain identity, so `$third-party` rules distinguish
  sibling subdomains on shared hosting platforms.
- `octobrowse/blockstats.py`: lock-guarded blocked-request and HTTPS-upgrade
  tallies, written from Chromium's IO thread and read from Qt slots.
- `octobrowse/local_summary.py`: deterministic stdlib-only extractive
  summarization returning verbatim sentences with source offsets.
- `octobrowse/optional_deps.py`: deferred loading for the heavy optional
  dependencies, keeping them off the cold-start path.
- `octobrowse/quote_anchor.py`: W3C-style relocatable quote anchors — exact
  text plus surrounding context, so a saved quote is still findable after the
  page changes, and reports failure rather than guessing when it is gone.
- `octobrowse/evidence.py`: bounded full-quote presence checks with strict source
  identity, whitespace-only normalization, complete-context disambiguation,
  and one-time text preparation for batches. No external model or API is used.
- `octobrowse/frecency.py`: bucketed visit-count/recency ranking for address
  suggestions, with a stable tie-break.
- `octobrowse/ai_context.py`: source chunking, deterministic relevance
  selection, bounded broad-page sampling, citations, and untrusted-content
  prompt boundaries.
- `octobrowse/extensions.py`: defensive, non-executing Manifest V3 directory/ZIP
  inspection, normalization, size/path limits, and permission review.
- `octobrowse/library_index.py`: bounded transactional SQLite/FTS5 metadata
  search with sanitized prefix queries, deterministic ranking, and LIKE
  fallback.
- `octobrowse/saved_pages.py` manages separate versioned text and its optional
  external-content FTS5 index. `octobrowse/page_changes.py` compares extracted
  passages and quote status. `octobrowse/workspace_review.py` groups sources
  and checks the planned copies. `octobrowse/offline_reader.py` emits selected
  versions and optional source notes as self-contained HTML.
- `octobrowse_ui/` contains the native browser controls, dashboard, search,
  tab switcher, offline reader, workspace review and packaged runtime probe.
- `octobrowse_ui/split.py` manages the two live views. `link_split.py` adds
  link menus and `linked_scroll.py` synchronizes vertical scroll fractions.
  `tab_search.py` and `pane_compare.py` bind each read to its original
  document and profile. `octobrowse/passages.py` maps folded hits to
  original text, and `page_changes.py` aligns paragraphs.
- `octobrowse/page_archive.py` reads, verifies and plans a backup merge.
  `saved_pages.py` applies it in SQLite. `octobrowse_ui/backups.py` runs
  the file and database work in a separate thread.
- `octobrowse/boards.py` stores ordered links to notes. `board_review.py`
  checks current and previous copies, `evidence.py` matches quotations
  and `board_export.py` builds selected-card documents.
- `octobrowse/research_archive.py` validates and merges boards and notes.
  Both kinds of protected backup use `protected_backup.py`.
- `octobrowse/reader.py` renders bounded article text. `octobrowse_ui/reader.py`
  manages per-tab controls. `octobrowse/commands.py` ranks commands and
  `octobrowse_ui/commands.py` builds the searchable shortcut list.
- `octobrowse/research.py`: versioned research-note migration, validation, and
  Markdown/workspace research-pack export.
- `octobrowse/readability.py`: bounded semantic DOM scoring, text-only article
  extraction, trusted source binding, and malformed-result normalization.
- `octobrowse/snapshots.py`: portable snapshot naming, atomic provenance
  sidecars, streamed SHA-256 hashing, and path-safe integrity verification.
- `octobrowse/workspaces.py`: versioned workspace validation and Markdown
  export.
- `octobrowse/urls.py`: exact internal URL trust-boundary classification.
- `OctoPluginAPI`: intended-capability API passed to trusted Python automation.
- `HistoryDatabase`: SQLite visit store (url, title, visit count, last visit)
  with legacy JSON import.
- `SettingsStore` / `CredentialStore`: atomic JSON state, malformed-data
  recovery, legacy migration, and OS-keyring secret storage.
- `ApiFetchWorker`: weather/news requests on a worker thread.
- `OpenAIWorker`: bounded, non-stored Responses API calls on a worker thread.
- `CommandPalette`: keyboard-first command discovery and execution.
- `LibrarySearchDialog`: indexed search across tabs and saved browser
  collections, with note/workspace-aware result routing.
- `SettingsDialog`: homepage, model, location, and API-key settings.

## Roadmap

- [Guided Transfer](docs/trails/README.md) is available in 4.2.
  Next, evaluate how well people can spot an omitted correction before export.
- Procedural cosmetic filters (`#?#`) and scriptlet compatibility.
- Revisit native extension execution after Qt/PyQt provides a stable Windows
  enablement path; retain provenance and permission review before activation.

See the [3.9 guide](docs/comparing-tabs.md), [3.8 workflow and validation](docs/saved-pages.md) and
[3.7 research notes](docs/research-advance.md) for the earlier design work.

## Tests

```bash
python -m unittest discover -s tests -v
python -m compileall -q main.py alpha.py octobrowse octobrowse_ui tests
python tests/live_ui_smoke.py
python tests/live_workflow_smoke.py
python tests/live_39_smoke.py
python tests/live_40_smoke.py
python tests/live_trails_smoke.py
python tests/live_tab_organizer.py
python tests/live_reader_smoke.py
python examples/compare_tabs.py --check
python examples/research_boards.py --check
python -I -S -B examples/evidence_trails.py --check
python -I -S -B examples/trail_guide.py --check
python -I -B examples/check_trail_guide.py
python -I -S -B examples/transfer_guide.py --check
python -I -S -B examples/check_transfer_plans.py --verify
python -I -B examples/check_transfer_files.py --verify
python -I -B examples/check_transfer_guide.py
python -I -S -B tests/benchmark_trails.py --verify
python -I -S -B tests/benchmark_changes.py --verify
python main.py --workflow-smoke
python main.py --demo-smoke
python main.py --trails-smoke
python tests/benchmark_search.py
python tests/benchmark_saved_pages.py
python tests/benchmark_saved_pages.py --protected
python tests/benchmark_research.py
```

Lint and coverage use the settings in `pyproject.toml`:

```bash
ruff check .
coverage run -m unittest discover -s tests
coverage report
coverage report --include="octobrowse/*" --fail-under=90
coverage report --include="octobrowse_ui/*" --fail-under=80
```

GitHub Actions runs ruff, the unit regression suite on Python 3.10 and 3.13
under coverage floors, and a Windows job covering the tests, isolated
application probes, the live suites and packaging-script analysis. The
packaged workflow saves and verifies a local MHTML archive and checks
that the download completes even during Python garbage collection. The
live smoke additionally constructs both profile types, exercises isolated
semantic extraction and the encoded Reader View budget, saves overlapping
standard/private verified snapshots, checks private-history isolation, and
drives the real MV3 inspector against the bundled permission-free sample.
It also saves and reloads summary anchors, inspects the rendered Quote Check
dialog, and confirms that cosmetic exceptions restore previously hidden content.
The workflow suite additionally checks native tab recovery, dashboard actions,
per-tab Find, storage consent, revision routing, quote changes, workspace
coverage and cancellation. It opens an exported reader at desktop and phone
widths, counts external requests and prints a PDF. It writes synthetic
examples to `build/qa/`.
The 3.9 live suite also checks both Chromium surfaces, profile isolation,
linked scrolling, comparison jumps, backups and layout restoration.
The 4.0 suites add highlights, quote review, selective document export,
protected restores, commands, shortcuts and Reader View from live and
saved pages. See [4.0 validation](docs/validation/4.0.md) for results.
The [4.2 checks](docs/trails/VALIDATION.md) cover the previous release,
transfer between profiles in both directions, tab identity and undo,
search equivalence and all four copy selections in the offline lesson.
See [3.9 validation](docs/validation/3.9.md) for paired benchmarks, coverage,
older-profile tests and Windows packaging checks.
