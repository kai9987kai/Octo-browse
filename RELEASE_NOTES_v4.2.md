# OctoBrowse 4.2

**Evidence Trails** follows a quotation across the copies you saved. Compare the
editions on either side of a correction, then choose which copies to share with
your research board.

## Downloads

| Download | What it includes |
| --- | --- |
| [Portable EXE for Windows x64](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/OctoBrowse-4.2.exe) | Run without installing. Allow about 500 MB for the temporary runtime, plus space for your profile. |
| [Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/OctoBrowse-4.2-Setup.exe) | Install OctoBrowse for your Windows account. |
| [OctoBrowse 4.2 source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/OctoBrowse-4.2-source.zip) | Python source, tests, offline examples, guides and measurements. |

Both Windows programs are **unsigned**. Windows may display a SmartScreen
warning. Check your download against [SHA256SUMS.txt](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/SHA256SUMS.txt).
The [build manifest](https://github.com/kai9987kai/Octo-browse/releases/download/v4.2/build-manifest.json)
lists the Windows versions, input hashes and checks.

Back up your notes, boards and saved pages, then close OctoBrowse before
upgrading. A normal launch uses your existing profile, including when you run
the portable EXE.

## Try the tram lesson

Run the following in PowerShell from the portable EXE's download folder.

```powershell
.\OctoBrowse-4.2.exe --trails-demo
```

In a temporary profile, follow a fictional timetable change from 23:40 to
23:15. Choose **Changes** to see the original and corrected passages together.
You can also run `python main.py --trails-demo` from source. The lesson
works offline without an account or API key.

![The original departure time and its correction shown side by side](docs/trails/changes.png)

For the two interactive guides, extract the source ZIP and open
`docs/trails/TRAM.html` or `docs/trails/TRANSFERS.html` in a browser.

[Illustrated guide](docs/trails/README.md) ·
[Measured results](docs/trails/RESULTS.md) · [Validation](docs/trails/VALIDATION.md)

## Follow a quotation through time

Open **Data → Evidence Trails** or find it with **Ctrl+K**. Pick a board to check
its quotations against the saved versions of their sources. See what disappeared,
returned, changed spacing or appeared more than once. Move between **Last match**
and **Current** to read the exact saved text. A possible edit is a reading hint.
It never counts as a match or changes your note.

Choose **Changes** to see the adjacent versions where a match was lost or
found, text became ambiguous or spacing changed. Filter the changes, read
both passages and jump back to either original. The browser checks local
copies only. Use the existing full text comparison for other edits.

In **The last tram home**, choose **Late tickets** to see a rule disappear
and return. **Covered route** has no saved copy. You can also start the lesson
with [try_trails.cmd](packaging/try_trails.cmd) in the source ZIP.

## Transfer a board with its sources

**Transfer board** lets you review individual cards, comments, surrounding
words and entire saved versions before exporting. **Match quotes** picks
a small set with the strongest known matches. It can leave out a later
correction. **Keep changes** takes the first and latest versions and both
sides of every observed change in quotation status. **Latest**, **All
copies** and manual selection are also available.

**Data → Guided Transfer** opens the two existing backup formats together.
Review new versions, unchanged records, conflicting edits, capacity and
quotation coverage. Confirm copies and research separately. Undo the steps
in reverse order before leaving the review. Closing after the first step
keeps the copies. The individual backup dialogs are still available.

## Rehearse a restore

Run `python main.py --temporary` or `.\OctoBrowse-4.2.exe --temporary` to
try the transfer in a separate, empty profile. Open the session panel again
from the status bar to check counts or make backups. When you close the
window, **Keep working** lets you go back. **End session** closes the browser
and removes the temporary profile on normal exit. A crash or a locked file
can leave data on disk. Downloads, exports and changes on websites remain.
See [the walkthrough](docs/trails/README.md#try-a-restore-in-a-temporary-session).

## Save a passage from Cortex

Enable the optional Lab and select a live or saved article. In **Explore** use
**Save quote** to review the exact text and source before adding a normal note
and card. You can add surrounding words and version details explicitly. **Save
and trace** goes directly to the new card's history. The Lab remains off until
you enable it. The original ranking and learning defaults are unchanged.

## Organize a busy tab strip

Use **View → Tab Organizer** to preview a different order for selected background
tabs. Group by site, follow a board, or sort by title or recent use. Duplicate
addresses remain separate. Current, pinned, private, sleeping and paired tabs
keep their positions. Reopen the organizer to undo the last arrangement while
the layout is still eligible. There are no new global keyboard shortcuts.

## Search a large library

Library search now reads matches as a stream, retains a bounded set of
the best results and avoids preparing text it does not need. The SQLite
FTS5 and LIKE paths keep their existing order, snippets and fallback.
The [paired study](docs/trails/RESULTS.md#library-search) compares result
identity, timings and memory on 5,000 synthetic records.
In the final 17-query batch, median paired time fell by 75% for FTS5
and 58% for LIKE. Some selective queries and storage controls took longer.
Results vary with the library and hardware.

## Compatibility

These tools use the existing profile and archive formats. Protected transfers
write a `.octoresearch` and a `.octopagesx` file in a new folder. Keep the
password separately. A 4.1 installation can use its individual restore dialogs.
No automatic visit, sync, cloud account or model download is required.
Read the [upgrade and rollback instructions](docs/trails/README.md#upgrade-and-rollback)
before switching between versions.

All 839 tests passed in each of four local Python and Qt configurations,
including all 706 tests from 4.1. The installer was unpacked and all 2,660
files matched the tested app folder by name and SHA-256. The extracted app,
the original build folder and the portable EXE each passed six offline launch
checks. Windows installation and uninstall were not exercised. These builds
target x64 and were tested on Windows 11 under x64 emulation on ARM64.

[Compare 4.1 and 4.2](https://github.com/kai9987kai/Octo-browse/compare/v4.1...v4.2)
