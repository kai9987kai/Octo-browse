# Find your place in OctoBrowse 4.5

[Offline field guide](START.html) · [Open the railway](RIDGE.html) ·
[Try a reading plan](STOPS.html) ·
[Compare pane scrolling](PAUSES.html) · [Check the results](VALIDATION.md) ·
[Release notes](../../RELEASE_NOTES_v4.5.md) · [All browser features](../../README.md)

Use **Page Map** to get around a long page. Use **Revision Map** if you
saved several copies of the same page. Use **Tab Journey** to retrace
the path through a particular tab. All three work without an account,
an API key or a trained model.

## Choose an offline example

Open [START.html](START.html) in a browser after extracting the source
folder. Use **Exercises** to try five tasks, **Reports** to inspect six
example exports, or **Studies** for two measured comparisons. Choose
**All examples** to see everything from the museum railway, island ferry
and last tram together. Use Tab to reach the filters, arrow keys to
change group and Enter to open a selected example. Use Back to return.
Printing keeps the selected group.

The field guide works without scripts or external assets. Keep the
sibling folders together when using the source edition. A prepared
portable companion folder has its own copy of **START.html** beside
the 13 examples. You can check both sets of links with
`python -I -S -B examples/field_guide.py --check`.

## Try the six railway guides

The Ridge Line is a fictional museum railway. Six editions of its guide
tell slightly different stories. Download or extract the source folder
first. Open [RIDGE.html](RIDGE.html) locally in a browser for an
illustrated exercise with no scripts, downloads or remote fonts. Select
a clue, then use the numbered editions to compare the wording.

| Look for | What to check |
| --- | --- |
| Glass carriage | The Sunday service appears in 1 and 2, disappears in 3 and 4, and returns in 5 and 6. [Count report](RETURN.html) |
| Paper lanterns | The exhibition appears only in 2, 3 and 4. Comparing the first and last guides alone misses it entirely. |
| Signal flags | Between 4 and 5 the flags and clock trade places. Both sentences remain word for word. [Order report with quotations](ORDER.html) |
| Folded ticket | The ticket sentence occurs twice in guides 2, 3 and 6. Check which occurrence you are reading. |
| Journey time | Look between the same two paragraphs. The wording changes from 18 to 15 minutes. |

To work in OctoBrowse itself, follow the [install instructions](../../README.md#install).
From the source root run `python main.py --map-demo`, or on Windows
use [try_map.cmd](../../packaging/try_map.cmd). The [portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5.exe)
also accepts `.\OctoBrowse-4.5.exe --map-demo` in PowerShell.

![Two views of the railway with Page Map and the lesson controls](ridge.png)

1. Choose **Next stop** twice. Both guides reach **The carriage shed**
   despite the extra introductory paragraph in the right pane.
2. Choose **Review pairs** and select **Tied**. Follow the two crossing
   lines. The guides put the flags and the clock in a different order.
   Select either line or list item to see its context. Close the dialog
   to leave the original pairing in place.
3. Select **Explore six saves**, then **Returned**. Step along the six
   bars with the arrow keys. A dash indicates an absent paragraph.
4. With the glass carriage selected, open **Compare section**.
   **Different** takes you to a save with a different sequence of
   paragraphs between the same boundaries. Choose the workshop notice,
   then **Trace paragraph** to see its own history.
5. Try **Order reversed** and switch the comparison to the adjacent saves
   4 and 5. **Earlier** and **Later** select the two sides of that change.
   Use **Report** for a reviewable copy of the evidence.

The desktop lesson starts in a disposable window. Its two guide tabs
block network requests. Reloading or replacing a guide ends guided jumps.
Reopen the lesson to start again. You can also choose **Try Ridge Line**
in Revision Map without adding any examples to your own Saved Pages.
Files you export and text you copy may remain after closing the lesson.

## Navigate a long page

Open a standard web article and choose **View → Page Map**. You can
also press **Ctrl+K** and type the command name. Use **Read tab** for
a fresh map of the active page. A new reading clears the previous map.

- Start in **Headings**, or switch to **All text**. Each result must
  contain all your search words. Repeated headings get separate rows.
  The short bars show the relative positions of passages.
- Selecting a result shows its text. **Jump** scrolls the passage toward
  a line 18% down the viewport, subject to the page's scroll limits.
  **Here** selects the closest passage at or above the line.
- **Pin** keeps an occurrence for this reading. Select **Pins** to return
  to it. **Back** and **Forward** in the dock retrace up to 32 map jump
  positions per pane. The address bar's history stays separate.
- **Clear** forgets the reading and keeps the dock open. **Close** hides
  the dock and forgets the reading. The dock's **Guide** explains the
  controls without opening another page.

### Match two panes

Split two loaded articles with **Ctrl+Shift+E**. Open **Page Map** and
choose **Read both** to inspect them first, or choose **View → Match
Pane Scrolling** to request a link immediately. The ordinary percentage
link remains on the split toolbar. Enabling either link turns the other
off. Use **Unlink** to browse independently.

![The two equally long ways to pair the flags and clock passages](alternatives.png)

- Check which pane leads. Scroll the other pane to take over. Use
  **See A** or **See B** to see the corresponding passage in the dock
  without moving the pages.
- In **Review pairs**, **Always chosen** means every longest in-order
  alignment under the current choices contains that pair. **Tied** means
  one equally long alternative leaves it out. **Shorter** shows how many
  matches choosing that pair would cost. **Blocked** means it would cross
  or reuse a manual pair. **Different headings** is a useful context check.
- **Show in map** selects a passage in the dock. **Set manual pair**
  makes it a constraint. **Skip ties** drops optional pairs until you
  choose **Include ties** or make a new map. Changing a link can move
  the following pane. Review or unlink before editing.
- To line up translations, choose **Only my pairs**. Select a passage,
  choose **Pair**, select the corresponding passage on the other side
  and choose **Pair here**. Repeat with another pair farther down. Choose
  **Match scroll**. **Cancel** abandons a pending pair. **Undo pair**
  removes the latest completed pair.
- A scroll link needs two usable pairs strictly inside both scroll ranges
  and in the same vertical order. A passage too close to the edge can be
  listed yet unusable as a scroll stop. A partial map needs manual pairs.
  There can be up to 32 manual pairs.

**Pause at gaps** starts on. It can hold the following pane near the
ends, across skipped or reordered material, or between very different
spans. Continue to another match to resume. If you turn pausing off, the
position between matches is an estimate. Equal words can describe
different things. Read both passages, especially on rearranged pages.

Open the [scrolling field guide](PAUSES.html) offline. Start with
**Order swap** and switch direction. Follow a row across the three
columns. Shorter bars mean the same passage landed closer to the
reading line. **Held** means the second pane waited and received no
score. Use the arrow keys within any group and print the current view
to keep the comparison. The guide uses measurements on two fictional
pages and contains no scripts. Rebuild its numbers with
`python examples/pause_report.py --verify` and check the displayed
guide with `python examples/pause_guide.py --check`.

## Follow a paragraph across saves

Choose **Data → Revision Map**. Pick a source and two endpoints, then
**Map versions**. This includes every saved copy of that source in the
interval, in the library’s order. Timestamps can disagree with that order
after a restore. In **Saved Pages**, selecting a short passage before
opening Revision Map can prefill the filter.

![The glass carriage at v6 with gaps in v3 and v4](return.png)

The bars count exact occurrences. **v1** means the first version you
selected. The **#** number identifies a saved copy. You can choose a
particular occurrence when a passage appears twice. **Change** moves
across count changes. In the order view, use **Earlier** and **Later**
to jump between the saves that show a reversal.

| Filter | What qualifies |
| --- | --- |
| All changes | A count changes or a supported order reversal exists. |
| Same end counts, varied inside | The endpoint counts agree but an intermediate count differs. |
| Only between | The paragraph occurs inside the interval and at neither end. |
| Returned | Both ends contain the paragraph and at least one inner save lacks it. |
| Added by end / Gone by end | Only the last / only the first endpoint contains the paragraph. |
| Count varied / Same count | Every version contains the paragraph. The count varies / stays constant. |
| Repeated in a save | At least one edition contains more than one copy. |
| Order reversed | Two unique paragraphs occur in the opposite order in adjacent saves or at the endpoints. |
| Order reversed at ends | The first and last saves show the reversal. |

An insertion higher on a page can change a paragraph number without
moving that paragraph past another. A reversal therefore shows a second
paragraph as evidence. It does not prove which paragraph the author moved.
When either wording is repeated in a compared save, the order check
declines to guess which occurrence corresponds.

### Find the fewest saves to read

Before opening the app, try [Which guides can you skip?](STOPS.html)
in a local browser. Keep the first and last editions and pick guides 3
and 4. Five of the six checks now have a witness. Select the missing
number in the last row and see why a fifth visit matters. Switch to
**Ticket** and try to cover the count changes with fewer guides.
The plan updates without a script or a network connection. Printing
keeps the selected route. The file contains only the fictional lesson.

Choose **All changes** and select the glass carriage. **Reading plan**
suggests five of the six guides for the nine changed paragraphs. Select
the second stop. A solid marker means a planned visit. The hollow marker
at v2 means it can stand in for v3 with the other visits fixed.

![A five-stop reading plan with two alternative guides for the folded ticket](reading-plan.png)

Choose **This paragraph only**. You now need three visits. The first
and last guides show the glass carriage and either v3 or v4 shows its
absence. Select **v3** on the strip or in the version menu, then **Show
in map**. Try **Compare section** to see what the guide said instead.

![The second stop shows the carriage wording missing in guide 3](reading-walk.png)

- Use the stop menu, **Previous** or **Next** to visit the other stops.
  You can look around freely. **Show** brings you back to this stop.
- Open **Reading plan** again to adjust a choice. Available alternatives
  update after each change. **Reset choices** restores the suggested
  versions for that scope. **Show in map** applies your edits. Closing
  the dialog leaves the previous plan as it was.
- **End plan** keeps the paragraph and version you are viewing. End the
  plan before starting one for another row. Changing the interval or
  filter, refreshing the map or closing it discards the plan.
- **Copy plan** copies version numbers, row numbers and reasons as plain
  text. It omits the query, quotations, addresses, dates and titles. The
  clipboard can outlive this window. The numbers apply to this interval.

The plan includes both ends. For each selected paragraph it covers every
uninterrupted run of the same count, including zero. If a pair of unique
paragraphs switches order across adjacent saves, it includes both saves
when either paragraph is in scope. Each interior stop has a reason you
can check. Other changes can fall outside that scope. **Keep every save**
when completeness matters. A plan never removes a copy from the library.

### Include several dates

The stop menu holds the other visits fixed. **Include saves** can move
several stops together. Select the glass carriage and **This paragraph
only**. Open **Include saves**, select v3, then press **Space**. Three
visits still suffice. Also request v4. Now the plan needs four visits.
You can review the effects before changing your plan.

- The upper line shows the current plan. The lower line previews the new
  one. Rings mark your requests. On very dense charts, a taller mark
  serves the same purpose. Choose a date on the chart or in the list.
- **Every shortest plan** means the save is unavoidable with your
  current requests. **Some shortest plans** means it can fit at the same
  number of visits. **One extra visit** means it would increase that
  minimum by one. Adding a request can change the other labels.
- **Undo** reverses one change to your requests. **Clear choices**
  removes all requests. The preview keeps as many existing stops as
  possible. For a full reset, use **Reset choices** in the parent dialog.
- On a narrow screen, switch between **Review visits** and **Choose
  saves**. Check the added and omitted versions. An omitted stop stays in
  the library. **Cancel** discards the preview. **Use plan** brings your
  choices back to the reading plan. Follow them with **Show in map**.

![Moving two stops together to include a specific edition](include.png)

The illustration uses six fictional tram notices. One line appears only
in saves 2–3, a second in 3–4 and a third in 4–5. Try requesting saves 2
and 5 together. The [worked example](VALIDATION.md#can-i-include-several-dates-together)
explains the extra visit. These choices are per selection and temporary.
A visit in the plan says nothing about whether you have read the page.

### Inspect the surrounding section

Choose **Compare section** to keep two unchanged boundaries in view.
The tool looks for a unique paragraph on either side that appears in every
selected save and has no detected reversal. If the selected paragraph is
absent, it uses the nearest occurrence as the reference, preferring the
earlier save in a tie. Check the displayed reference and boundary numbers.

![Comparing the words between stable paragraphs in two local copies](section.png)

Each **Group** has the same sequence of exact paragraphs between those
boundaries, including repetitions. **Different** skips saves in the same
group. Select a line in either column and choose **Trace paragraph** to
return to its original occurrence in Revision Map. This clears the search
filter. If no boundaries qualify, choose a narrower interval or another
reference paragraph. A new paragraph near a missing one might be a
replacement, a correction or an unrelated insertion.

### Keep a citation or check a report

- **Copy citation** includes the exact paragraph, the full address, save
  date, offsets and saved-text hash. For your own saved pages, **Read
  offline** opens that version and **New note** starts a note on an
  eligible passage. These two actions are unavailable on the sample.
- **Report** previews counts, positions and the selected order comparison.
  The checkbox adds the original wording, titles, full addresses, dates,
  character offsets and hashes. **Copy report** puts text on the clipboard.
  **Save HTML** creates an unencrypted, script-free file.
- To verify an export, restore the same interval, row, comparison and
  detail choice. Use **Check file**. A match establishes byte equality
  with that rendering. It says nothing about who wrote the page or if
  the page was accurate. A changed selection, a different source ID or
  even edited whitespace can cause a mismatch.
- If the underlying saves change during inspection, refresh and map the
  interval again. Long excerpts can be shortened in the preview. Check
  the original before quoting.

## Retrace one tab

Choose **View → Tab Journey** on a loaded standard web page. The strip
shows up to 50 steps on either side of the current stop. A circle marks
the current entry. A bar below the strip marks your selection. Connecting
lines join adjacent entries on the same origin.

![Tab Journey with the current stop, nearby visits and their actual distances](journey.png)

Search by title or address. Narrow the view to **Back only**, **Forward
only**, **Current origin**, **Other origins**, **Repeated addresses** or
**Origin changes**. An origin includes the scheme, hostname and effective
port. Repeat counts use exact encoded addresses within the eligible
window, including fragments. **Other origin** selects an earlier or later
visible entry on a different origin. **Here** clears filters.

Filtering keeps the real step distances. **Back 3** still means three
steps even if two entries are hidden. Redirects, sensitive routes and
non-web stops can be omitted. The dialog reads the active tab’s own
history and never queries the global history database. **Go**, Enter
on a list item or a double-click revisits an entry. The site can load
again using ordinary browser behavior. The current page, profile, tab
and eligible history entries are checked again before travel. If the
tab changed, reopen Tab Journey.

## Keyboard controls

| Where | Keys |
| --- | --- |
| Standard browser | **Ctrl+K** opens the palette. **Ctrl+Shift+E** opens the existing split command. |
| Page Map search | **Up** and **Down** choose a result. **Enter** jumps. |
| Page Map strip | **Left** and **Right** choose passages. **Up** and **Down** choose panes. **Home** and **End** go to the ends of the outline. **Enter** or **Space** jumps. |
| Review pairs | Search or use the list with arrow keys. **Tab** reaches **Show in map**, **Set manual pair** and the tie control. |
| Revision Map | **Ctrl+F** focuses the local filter. On the count strip, use **Left**, **Right**, **Home** or **End** to select a save. |
| Include saves | **Up** and **Down** select versions. **Space** toggles a request. **Tab** reaches Undo, Clear choices, Use plan and Cancel. **Esc** cancels. |
| Reading plan | On the strip, use **Left**, **Right**, **Home** and **End** to move between stops. **Tab** to the version menu for alternative saves. In the map, **Up** and **Down** in the stop menu follow the plan. |
| Tab Journey | **Enter** in search focuses the list. **Left**, **Right**, **Home** and **End** on the strip select visible entries. **Enter** in the list visits the selection. |
| Dialogs | **Tab** and **Shift+Tab** move between controls. **Space** activates buttons. **Esc** cancels. |

No new global shortcuts are required. Page Find continues to work in
the selected pane.

## Reproduce the history without opening a profile

Run these commands in an extracted source tree. The fictional example
and ordinary backups need only the standard library. The first command
lists the changed paragraphs. The second checks the selected reversal
against the included report. The third makes two practice backups,
the illustrated exercise, two reports and a checksum list. Choose a
folder that does not already exist.

```bash
python -I -S -B examples/revision_map.py --example --list changed
python -I -S -B examples/revision_map.py --example --row 9 --turn 2 --details --check docs/maps/ORDER.html
python -I -S -B examples/ridge_workspace.py --output RidgePractice
python -I -S -B examples/revision_map.py --backup RidgePractice/01-Ends.octopages --list returned
python -I -S -B examples/revision_map.py --backup RidgePractice/02-All-six.octopages --list returned
```

The two-edition file has no returns. The six-edition file has one.
Use `--plan` on its own with a source for all changes, with `--row`
for one paragraph or with `--list` to plan for another filter.

```bash
python -I -S -B examples/revision_map.py --example --plan
python -I -S -B examples/revision_map.py --backup RidgePractice/02-All-six.octopages --row 4 --plan
python -I -S -B examples/revision_map.py --example --list order --plan
```

These give five, three and four visits respectively.

Use `--routes` to see how many shortest plans pass through each version.
Supply one or more dates by their version number within the selected
interval to require those visits. Both ends are included even if you
leave them out of the list.

```bash
python -I -S -B examples/revision_map.py --example --routes
python -I -S -B examples/revision_map.py --backup RidgePractice/02-All-six.octopages --row 4 --routes 3 4
```

The first command shows two five-stop plans. The second needs four
visits for the glass carriage when both middle dates are requested.
The output omits titles, dates, queries, URLs and quotations.

`python -I -S -B examples/ridge_workspace.py --check` verifies the merge
and undo in a temporary library. It leaves your profile alone.

With the desktop dependencies installed, run
`python -I -B examples/check_ridge_workspace.py` for the full exercise
in disposable windows. It restores the endpoints, merges four saves,
undoes the merge and restores the password-protected archive. It then
checks that Revision Map can verify the counts report and Number Trails
can locate the change from 18 to 15 minutes in the fifth edition.

For another backup, replace the path and use `--sources` to see source
numbers and counts. The most recently saved source comes first.
`--details` also displays titles or previews, which may be sensitive.
Choose a source and an inclusive interval with one-based numbers.
Rows are numbered in order of first appearance within that interval.
The backup tool uses absolute positions in the archive as copy IDs,
because the database's internal IDs are not in the backup.

```bash
python -I -S -B examples/revision_map.py --backup RidgePractice/02-All-six.octopages --sources
python -I -S -B examples/revision_map.py --backup RidgePractice/02-All-six.octopages --source 1 --interval 1 6 --list order
python -I -S -B examples/revision_map.py --backup RidgePractice/02-All-six.octopages --row 9 --turn 2 --html Flags.html
python -I -S -B examples/revision_map.py --backup RidgePractice/02-All-six.octopages --row 9 --turn 2 --check Flags.html
```

Use a new file for `--html`. **Protected backups** require the desktop
dependencies and an interactive terminal. Omit `-S` and select the
`.octopagesx` file. Enter its passphrase only at the hidden prompt.
Use `--ask` with `--list` to keep a query out of shell history.
The command does not restore the archive, launch a browser or fetch a URL.

## Integrate

The two text engines have different jobs. The live map matches visible
blocks after NFC normalization and whitespace folding. Case and punctuation
still matter for pairing. Revision Map treats the exact saved spelling,
spacing and case as evidence. Two or more consecutive line feeds separate
paragraphs. A single line feed remains part of the text. Search is
case-insensitive in both tools.

```python
from octobrowse.reading_plan import plan
from octobrowse.reading_routes import routes
from octobrowse.revision_map import scan
from octobrowse.ridge_lesson import GLASS, guides
from octobrowse.section_history import section

pages = guides()
chart = scan(pages)
row, = chart.select("returned", GLASS)
assert chart.tracks[row].counts(6) == (1, 1, 0, 0, 1, 1)
where = chart.locate(pages[5], row, 5)
assert pages[5].page.text[where.start:where.end] == GLASS
group = section(chart, row, 0)
assert group.different(0, 1) == 2
initial = plan(chart, (row,))
assert routes(initial, ()).total == 2
assert routes(initial, (2, 3)).preview.stops == (0, 2, 3, 5)
```

Python row and version indices start at zero. Occurrence and paragraph
numbers start at one. Offsets are Unicode character indices with the end
excluded. Use `locate` on the original saved copy before using offsets.
`scan_file` streams a chosen run of saved IDs from the local library.
`scan` accepts an ordered iterable of copies from one source.

```mermaid
flowchart LR
    A[Selected tab or split] --> B[Visible text and geometry]
    B --> C[Ordered pairs]
    C --> D[Review and manual choices]
    C --> E[Linked positions]
    D --> E
    F[Selected saved versions] --> G[Exact paragraph history]
    G --> H[Order and section checks]
    H --> I[Citation or report]
    G --> M[Reading plan]
    M --> N[Include saves]
    N --> O[Preview and walk]
    J[Active tab history] --> K[Filtered entries]
    K --> L[Recheck on Go]
```

The desktop entry points in [main.py](../../main.py) load the UI on
request. See [landmarks](../../octobrowse/landmarks.py),
[order choices](../../octobrowse/pair_choices.py),
[map session](../../octobrowse_ui/map_session.py),
[revision history](../../octobrowse/revision_map.py),
[section comparison](../../octobrowse/section_history.py),
[reading plans](../../octobrowse/reading_plan.py),
[including specific saves](../../octobrowse/reading_routes.py) and
[tab history](../../octobrowse/journey.py).

## Privacy and troubleshooting

- **Page Map unavailable** — choose an active, loaded HTTP or HTTPS
  article in a standard tab. Leave page fullscreen. Loading, sleeping,
  private, internal and generated pages are excluded. The reader checks
  for common sign-in and payment markers and excludes controls, frames
  and marked private elements. These checks cannot recognize every
  sensitive page. Use the map only on text you intend to inspect.
- **Partial or empty map** — the reader uses visible top-level article
  blocks. It can miss canvas text, closed panels, nested scroll regions,
  frames or dynamically loaded content. Each pane is limited to 800
  blocks, 4,096 characters per block and 120,000 characters in total,
  with additional time and traversal limits. A jump can trigger lazy
  loading or other normal site behavior.
- **Map cleared** — the map is bound to a page, tab, profile and
  document generation. Navigation, a change of page or pane, detected
  changes to content, a renderer failure or a timeout can end the
  reading. Wait for the page to settle and read again. The map never
  wakes a sleeping tab to recover.
- **Interval too large** — the library allows 250 saved copies and
  12 million characters. Revision Map also bounds an interval at
  20,000 distinct paragraphs and 80,000 occurrences. Narrow the range
  if it exceeds either limit. HTML reports are limited to 8 MiB.
- **Missing text** — compare the exact stored body. A dash means that
  wording is absent from that save. Unsaved intermediate versions cannot
  be reconstructed. Try **Phrase Timeline** for a phrase within a longer
  paragraph, or **Number Trails** to follow labelled measurements.
- **Persistence** — the new maps, pins, manual pairs, filters and
  selections are temporary. Normal navigation can still update browser
  history. Saving notes, copying text and exporting reports are explicit
  actions. These tools do not turn on Cortex, upload text or create a
  separate browsing log.

## Upgrade and rollback

OctoBrowse 4.5 needs no new profile fields, database migration, extension
or service. Use `--temporary` to try the browser with a disposable
profile. A normal portable launch uses your usual data. Close other
copies of OctoBrowse and back up the complete profile before switching
builds. An exported Saved Pages archive covers only saved pages.

To go back, close 4.5 and reopen the [4.4 release](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.4).
Retain the original backup. Restore it only if necessary, after preserving
any newer work. Reports remain ordinary local HTML. Windows
packages are unsigned. See the [validation record](VALIDATION.md)
for the specific compatibility and rollback checks.
