# OctoBrowse 4.5

4.5 helps you find your place in a long page, across a split view, in a
tab’s Back and Forward list and in earlier copies of a saved page.

## Downloads

| Download | What it includes |
| --- | --- |
| [Portable EXE for Windows x64](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5.exe) | Run without installing. Leave room for the runtime to unpack on each launch. |
| [Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5-Setup.exe) | Install OctoBrowse for your Windows account. |
| [OctoBrowse 4.5 source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5-source.zip) | Source code, tests, the offline field guide and tools for comparing saved pages. |

Both Windows downloads are **unsigned**. Windows may show a publisher
warning. Close OctoBrowse and back up your profile before upgrading.
A normal launch uses that profile, even from the portable EXE.

Check downloads against [SHA256SUMS.txt](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/SHA256SUMS.txt).
The [build manifest](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5-build-manifest.json)
and [source checksum](https://github.com/kai9987kai/Octo-browse/releases/download/v4.5/OctoBrowse-4.5-source.zip.sha256)
support the [full package check](docs/maps/VALIDATION.md#check-the-downloads).

## Try the museum railway

To try the new tools in a disposable profile, open PowerShell in the
folder with the portable EXE and run

```powershell
.\OctoBrowse-4.5.exe --map-demo
```

Open the [offline field guide](docs/maps/START.html) after extracting
the source ZIP. Choose from 13 exercises, reports and studies about
the railway, ferry and last tram. The guide works without installation.

Open [Ridge Line](docs/maps/RIDGE.html) from the extracted source folder.
Choose **Carriage**. The first and last guides both advertise the glass
carriage. The middle editions explain what happened to it. Switch to
**Order** and compare guides 4 and 5. The flags and the clock trade places.

From source, run `python main.py --map-demo` with the
[desktop dependencies](README.md#install) installed. On Windows you can
also start [try_map.cmd](packaging/try_map.cmd) from the source folder.

Choose **Next stop** twice, then **Explore six saves** and **Returned**.
Select the glass carriage, open **Reading plan** and choose **This
paragraph only**. Three visits show the disappearance and return.
Closing the lesson discards its temporary profile.
Files you export and text you copy can remain outside it.

To see when the second pane should wait, open the
[scrolling comparison](docs/maps/PAUSES.html) locally. Try **Large gap**
and **Order swap**, then switch direction. The charts show the distance
to the intended passage on six measured layouts, including the cases
where proportional scrolling came closer.

In [Which guides can you skip?](docs/maps/STOPS.html), build your own
plan for one paragraph or all nine changed passages. Select a number
in any row to add or remove that guide everywhere. Try covering each
change in as few visits as possible, then reveal the shortest plans.

## New tools

Press **Ctrl+K** and enter a tool’s name, or use the menus.

- **View → Page Map** searches headings and passages in the loaded tab.
  Pin places and jump between them. **Here** locates the reading line.
  The map has its own Back and Forward buttons.
- **View → Match Pane Scrolling** lines up passages shared by two split
  pages. **See pair** previews an alignment. Use **Pair** to add your own
  matches, **Only my pairs** to use those alone and **Undo pair** to step
  back. **Review pairs** shows which matches could be exchanged in an
  equally long alignment. Try **Skip ties** or make one of the alternatives
  a manual pair. **Pause at gaps** starts on. The original proportional link
  remains available on the split toolbar.
- **Data → Revision Map** tracks exact paragraphs through consecutive
  saved versions. Find returns, temporary passages, repeats and changes
  in reading order. **Compare section** shows the wording between shared
  boundaries. **Trace paragraph** goes back to a particular occurrence.
  Check a quote, copy a citation, start a note or read the saved page
  offline. You can also select text in Saved Pages to begin.
  **Reading plan** finds the fewest visits that show each run of
  paragraph counts and both sides of adjacent order reversals. Review
  the reasons, choose among equivalent stops and follow the plan in
  the map. In **Include saves**, request one or more specific dates.
  A preview shows which stops can move together, which dates appear
  in every shortest plan and which would cost one extra visit.
  Use `examples/revision_map.py` with a local backup and `--plan` or
  `--routes` to inspect these choices in a terminal.
- **View → Tab Journey** searches up to 50 steps each way on the active
  tab. Find repeated addresses and changes of origin, including the port.
  Go to a particular visit using the browser’s own history. Visiting a
  stop may reload that site.

## Number Trails in narrow windows

After **Find fields**, narrowing the window could briefly leave the list
wider than the view when the vertical scrollbar appeared. The search
controls and field list now resize together. You can keep the same row
selected and open its trace after resizing.

## More reliable settings saves

A brief file lock on Windows could interrupt a save. Each save now
writes a separate temporary file in the profile folder. If Windows
briefly blocks replacement, the browser retries just that step up to
three times. If the lock persists, the old file stays in place and the
browser still reports the error. A successful save uses the same JSON
format. Concurrent edits from different windows do not merge.

## Privacy, limits and upgrades

The new tools are on demand in standard tabs. The maps and search terms
are temporary. Navigation, a private switch or a changed document can
clear the live map. Some sites and sensitive addresses are excluded.
Scrolling a live page can trigger its normal loading behavior. Matching
uses visible text and order, so identical wording can align unrelated
sections. Check the two passages before relying on a match.

Revision Map describes the copies in your library. It cannot tell what
happened between saves. Reports start with counts and positions. Check
the preview before including exact text and source information. HTML
exports are unencrypted. An exact file check compares the selected data
and cannot establish authorship.

The new tools require no account, API key, model download or database
migration. Use `--temporary` for a disposable session without the lesson.
See the [walkthrough and rollback steps](docs/maps/README.md#upgrade-and-rollback)
before changing versions.
The [4.4 release](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.4)
remains available.

## What we checked

All 1,164 unit tests passed on four local Python and Qt combinations,
including all 1,015 tests from 4.4. Two environments needed a full
rerun of the browser checks. All 176 commands passed on those reruns
with the same code and time limits.

All 2,660 files extracted from Setup matched the tested application
folder. The portable EXE, folder build and extracted app each passed
nine launch modes on Windows 11 running x64 applications on ARM64.
One earlier portable run timed out during cleanup. Windows held some
temporary runtime files. The same EXE passed the full repeat. Installation,
uninstallation and native ARM64 packaging remain untested.

[Validation and limitations](docs/maps/VALIDATION.md) ·
[Compare 4.4 and 4.5](https://github.com/kai9987kai/Octo-browse/compare/v4.4...v4.5)
